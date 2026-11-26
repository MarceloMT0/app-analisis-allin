from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

from allin_persistence import (
    Actor,
    CalculationRun,
    ImportBatch,
    ImportedSourceRow,
    IndependentComponentPolicy,
)
from allin_persistence.component_catalog import (
    active_independent_policies,
    observed_erp_codes,
    plan_source_rows,
)
from allin_persistence.performance_models import CalculationInputSnapshot
from allin_persistence.stock import content_digest, stock_publication, stock_scope_key
from test_compatibility_api import db as db


def test_component_sources_keep_batch_alias_and_active_status(db):
    factory, _, batch = db
    now = datetime.now(UTC)
    with factory.begin() as session:
        another = ImportBatch(
            batch_key="qa-catalog-scope",
            status="published",
            source_created_at=now,
            source_path="synthetic",
            published_at=now,
            manifest={},
        )
        actor = Actor(id=uuid4(), display_name="QA fuentes")
        session.add_all([another, actor])
        session.flush()
        session.add_all(
            ImportedSourceRow(
                batch_id=batch_id,
                source_alias=alias,
                source_row_number=number,
                payload={"Codigo Producto": code},
            )
            for batch_id, alias, number, code in (
                (batch, "Salidas", 5, "ACTUAL"),
                (batch, "PlanComponentes", 9, "PLAN 2"),
                (batch, "PlanComponentes", 8, "PLAN 1"),
                (another.id, "Salidas", 5, "OTRO LOTE"),
                (another.id, "PlanComponentes", 8, "OTRO PLAN"),
            )
        )
        session.add_all(
            IndependentComponentPolicy(
                component=component,
                default_frequency_km=15000,
                is_active=active,
                reason="QA",
                created_by=actor.id,
                updated_by=actor.id,
            )
            for component, active in (("VIGENTE", True), ("RETIRADO", False))
        )
        assert observed_erp_codes(session, batch) == ["ACTUAL"]
        rows = plan_source_rows(session, batch, "PlanComponentes")
        assert [(row.row_number, row.values["Codigo Producto"]) for row in rows] == [
            (8, "PLAN 1"),
            (9, "PLAN 2"),
        ]
        assert [policy.component for policy in active_independent_policies(session)] == ["VIGENTE"]


def test_stock_digest_is_stable_across_order_and_keeps_unicode():
    encoded_scope = '["Depósito", "Revisión"]'.encode()
    encoded_content = '{"a":"Revisión","z":"Depósito"}'.encode()
    assert stock_scope_key("Depósito", "Revisión") == sha256(encoded_scope).hexdigest()[:24]
    assert content_digest({"z": "Depósito", "a": "Revisión"}) == sha256(encoded_content).hexdigest()
    assert content_digest({"a": "Revisión", "z": "Depósito"}) == sha256(encoded_content).hexdigest()


def test_stock_publication_requires_the_published_pair_snapshot(db):
    factory, _, batch = db
    now = datetime.now(UTC)
    with factory.begin() as session:
        runs = {}
        for label, kind, status, published_at, has_snapshot in (
            ("ready", "stock_coverage", "published", now, True),
            ("empty", "stock_coverage", "published", now, False),
            ("undated", "stock_coverage", "published", None, True),
            ("failed", "stock_coverage", "failed", now, True),
            ("other", "preventive_status", "published", now, True),
        ):
            run = CalculationRun(
                batch_id=batch,
                calculation_type=kind,
                status=status,
                rules_version="qa",
                operations_cutoff_at=now,
                published_at=published_at,
            )
            session.add(run)
            session.flush()
            runs[label] = run
            if has_snapshot:
                session.add(
                    CalculationInputSnapshot(
                        calculation_run_id=run.id,
                        signature="qa-stock:" + label,
                        payload={"status": label},
                    )
                )
        session.flush()
        assert stock_publication(session, runs["ready"].id) == (runs["ready"], {"status": "ready"})
        for label in ("empty", "undated", "failed", "other"):
            assert stock_publication(session, runs[label].id) is None
