"""Structural budgets and equivalence, independent of machine-specific timings."""

from dataclasses import asdict
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from allin_core.component_management import summarize_erp_descriptions
from allin_core.maintenance_package import PlanSourceRow
from allin_persistence import CalculationRun, DerivedProjectionSnapshot, ImportedSourceRow
from allin_persistence.erp_summary import evidence_for_codes, prepare_erp, raw_descriptions
from allin_persistence.job_queue import enqueue_job
from allin_persistence.performance_models import (
    CalculationProductReference,
    ErpDescriptionSummary,
    PhaseArtifact,
    PublishedQueryData,
    RecalculationTrigger,
)
from allin_persistence.published_queries import prepare_publication
from allin_worker.phase_cache import CachedPhases, canonical, decode
from sqlalchemy import func, select
from test_analysis_outputs import seed as seed_analysis
from test_compatibility_api import db as db
from test_compatibility_api import request


def test_panel_sorts_and_filters_the_pinned_projection_with_an_inclusive_cutoff(db):
    factory, _, batch = db
    source, pinned, other = [seed_analysis(factory, batch, 0) for _ in range(3)]
    with factory.begin() as session:
        session.add(
            CalculationProductReference(
                calculation_run_id=pinned,
                product="projection_queries",
                source_run_id=source,
                signature="test-projection",
            )
        )
        session.add(
            PublishedQueryData(
                calculation_run_id=source,
                kind="projection-summary",
                identity="",
                payload={"cutoff_date": "2026-10-01"},
            )
        )
        for identity, kind, padron, day, issues in (
            (source, "projection-vehicle", "2", "2026-10-31", ["Fecha provisional"]),
            (source, "projection-vehicle", "1", "2026-11-01", []),
            (source, "projection-need", "3", "2026-10-01", []),
            (other, "projection-vehicle", "1", "2026-09-01", []),
        ):
            session.add(
                PublishedQueryData(
                    calculation_run_id=identity,
                    kind=kind,
                    identity=padron,
                    payload={"projected_date": day, "issues": issues},
                )
            )

    path = "/preventivos/panel"
    params = {"calculation_id": str(pinned), "sort": "projected_date_asc", "limit": 2}
    ordered = request("GET", path, params=params)
    assert ordered.status_code == 200, ordered.text
    rows = ordered.json()["items"]
    assert [(row["padron"], row["projected_date"]) for row in rows] == [
        ("2", "2026-10-31"),
        ("1", "2026-11-01"),
    ]
    assert rows[0]["projection_issues"] == ["Fecha provisional"]
    assert rows[1]["projection_issues"] == []
    inclusive = request("GET", path, params={**params, "period_days": 30})
    assert inclusive.status_code == 200, inclusive.text
    assert inclusive.json()["total"] == 1
    assert [row["padron"] for row in inclusive.json()["items"]] == ["2"]
    assert request("GET", path, params={**params, "period_days": 45}).status_code == 422
    no_match = request("GET", path, params={**params, "query": "*inexistente*"}).json()
    assert no_match["total"] == 0 and no_match["items"] == []
    missing = request(
        "GET", path, params={**params, "calculation_id": str(other), "period_days": 30}
    )
    assert missing.status_code == 503, missing.text


def test_erp_summary_matches_core_and_preserves_raw_descriptions(db):
    factory, _, batch = db
    values = [
        {
            "Codigo Producto": " X ",
            "Descripcion": "Aceite  10W40",
            "Fecha Movimiento": "2026-01-02",
        },
        {"Codigo Producto": "X", "Descripcion": "ACEITE 10W40", "Fecha Movimiento": "2026-02-02"},
        {"Codigo Producto": "X", "Descripcion": "Otro", "Fecha Movimiento": "invalid"},
    ]
    sources = [PlanSourceRow(100 + i, v) for i, v in enumerate(values)]
    with factory() as session:
        for row in sources:
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Salidas",
                    source_row_number=row.row_number,
                    payload=row.values,
                )
            )
        session.flush()
        assert prepare_erp(session, batch)
        assert evidence_for_codes(session, batch, {"X"})["X"] == [
            asdict(v) for v in summarize_erp_descriptions(sources, "X")
        ]
        assert raw_descriptions(session, batch, {"X"})["X"] == sorted(
            {v["Descripcion"] for v in values}
        )
        count = session.scalar(select(func.count()).select_from(ErpDescriptionSummary))
        assert not prepare_erp(session, batch)
        assert session.scalar(select(func.count()).select_from(ErpDescriptionSummary)) == count


def test_inbox_does_not_read_controlled_detail(db, monkeypatch):
    import allin_api.routes.component_workspace as workspace

    monkeypatch.setattr(workspace, "_controlled_detail", lambda *a: pytest.fail("heavy detail"))
    response = request(
        "GET",
        "/preventivos/componentes/mesa/bandeja",
        params={"component": "ACEITE MOTOR", "system": "MOTOR"},
    )
    assert response.status_code == 200, response.text
    assert "frequency_results" not in response.json()
    assert "settings" not in response.json()


def test_phase_codec_closed_registry_and_immutable_origin(db, monkeypatch):
    import json

    factory, _, batch = db
    value = {(date_key := datetime(2026, 1, 1, tzinfo=UTC).date(), "X"): (1.5, {"a", "b"})}
    assert decode(json.loads(canonical(value))) == value
    with pytest.raises(KeyError):
        decode({"@": "class", "name": "os.system", "fields": {}})
    with factory() as session:
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        first = CachedPhases(session, run)
        assert first.call("qa", date_key, lambda: value, product="analysis") == value
        session.commit()
        origin = run.id
        run2 = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(run2)
        session.flush()
        second = CachedPhases(session, run2)
        assert (
            second.call("qa", date_key, lambda: pytest.fail("recomputed"), product="analysis")
            == value
        )
        monkeypatch.setattr(
            "allin_worker.phase_cache.decode", lambda value: pytest.fail("Unused artifact decoded")
        )
        assert (
            second.call(
                "qa",
                date_key,
                lambda: pytest.fail("recomputed"),
                product="analysis",
                reuse_value=[],
            )
            == []
        )
        session.flush()
        assert (
            session.get(CalculationProductReference, (run2.id, "analysis")).source_run_id == origin
        )
        assert session.scalar(select(func.count()).select_from(PhaseArtifact)) == 1
        session.rollback()
        assert session.scalar(select(func.count()).select_from(CalculationProductReference)) == 0


def test_queue_coalesces_and_preserves_triggers(db):
    from allin_persistence import Actor, RecalculationJob

    factory, _, batch = db
    with factory() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        first = enqueue_job(session, batch, actor.id, "preventive_status", "frequency", "A")
        second = enqueue_job(session, batch, actor.id, "preventive_status", "frequency", "B")
        assert first.id == second.id
        assert first.not_before > first.requested_at
        session.flush()
        assert session.scalar(select(func.count()).select_from(RecalculationTrigger)) == 2
        first.status = "running"
        session.flush()
        third = enqueue_job(session, batch, actor.id, "preventive_status", "frequency", "C")
        assert third.id != first.id
        pinned = enqueue_job(
            session, batch, actor.id, "preventive_status", "import", "D", pinned=True
        )
        assert pinned.id != third.id and pinned.target_mode == "pinned"
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 3


def test_projection_pins_publication_and_avoids_full_snapshot(db, monkeypatch):
    import allin_api.routes.projection as projection

    factory, _, batch = db
    unavailable = request("GET", "/proyeccion/preventiva")
    assert unavailable.status_code == 503, unavailable.text
    now = datetime.now(UTC)
    vehicle = {
        "padron": "1",
        "family": "QA",
        "maintenance_type": "MP1",
        "target_odometer_km": 100,
        "remaining_km": 20,
        "last_reading_date": "2026-01-01",
        "daily_average_km": 10,
        "projected_date": "2026-01-03",
        "within_horizon": True,
        "issues": [],
        "lines": [],
    }
    with factory() as session:
        run = CalculationRun(
            id=uuid4(),
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=now,
            published_at=now,
        )
        session.add(run)
        session.flush()
        session.add(
            DerivedProjectionSnapshot(
                calculation_run_id=run.id,
                batch_id=batch,
                horizon_days=90,
                payload={
                    "rules_version": "qa",
                    "cutoff_date": "2026-01-01",
                    "horizon_days": 90,
                    "vehicles": [vehicle],
                    "demand": [],
                },
            )
        )
        run_id = run.id
        session.commit()
    snapshot = request("GET", "/proyeccion/preventiva")
    assert snapshot.status_code == 200, snapshot.text
    assert snapshot.json()["calculation_id"] == str(run_id)
    assert [row["padron"] for row in snapshot.json()["vehicles"]] == ["1"]
    params = {"calculation_id": str(run_id), "family": ["QA"], "query": "*1"}
    legacy_page = request("GET", "/proyeccion/preventiva/vehiculos", params=params)
    assert legacy_page.status_code == 200, legacy_page.text
    assert legacy_page.json()["total"] == 1
    assert (
        request(
            "GET", "/proyeccion/preventiva/vehiculos", params={**params, "view": "review"}
        ).json()["total"]
        == 0
    )
    with factory.begin() as session:
        run = session.get(CalculationRun, run_id)
        assert prepare_publication(session, run)
        assert not prepare_publication(session, run)
    monkeypatch.setattr(projection, "_legacy", lambda *a: pytest.fail("full snapshot"))
    summary = request("GET", "/proyeccion/preventiva/resumen")
    assert summary.status_code == 200, summary.text
    assert "vehicles" not in summary.json() and "demand" not in summary.json()
    assert len(summary.content) < 250_000
    page = request("GET", "/proyeccion/preventiva/vehiculos", params=params)
    assert page.status_code == 200, page.text
    assert "lines" not in page.json()["items"][0]
    assert page.json()["calculation_id"] == str(run_id)
    detail = request("GET", "/proyeccion/preventiva/vehiculos/1", params=params)
    assert detail.status_code == 200 and detail.json()["total"] == 0
    assert (
        request("GET", "/proyeccion/preventiva/vehiculos/missing", params=params).status_code == 404
    )


def test_projection_demand_periods_and_need_breakdown_are_published_pages(db):
    factory, _, batch = db
    now = datetime.now(UTC)
    need = {
        "need_id": "1|MP1|12",
        "source_row": 12,
        "padron": "1",
        "family": "QA",
        "maintenance_type": "MP1",
        "projected_date": "2026-01-31",
        "original_code": "10.0001.R",
        "code": "10.0001.N",
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "description": "ACEITE MOTOR NUEVO",
        "quantity": 2,
        "unit": "GLN",
        "planned_quantity": 2,
        "planned_unit": "GLN",
        "selection_origin": "padron",
        "selection_evidence": {
            "date": "2025-12-01",
            "work_order": "OT-77",
            "padron": "1",
            "code": "10.0001.N",
            "unit": "GLN",
            "description": "ACEITE MOTOR NUEVO",
        },
        "conversion": None,
        "reference_price": 10,
        "price_unit": "GLN",
        "currency": "PEN",
        "estimated_cost": 20,
        "issues": [],
    }
    product = {
        "code": need["code"],
        "component": need["component"],
        "description": need["description"],
        "unit": "GLN",
        "quantity": 2,
        "events": 1,
        "buses": 1,
        "known_cost": 20,
        "missing_price_events": 0,
        "unresolved_code_events": 0,
        "needs": [need["need_id"]],
    }
    vehicle = {
        "padron": "1",
        "family": "QA",
        "maintenance_type": "MP1",
        "target_odometer_km": 100,
        "remaining_km": 20,
        "last_reading_date": "2026-01-01",
        "daily_average_km": 10,
        "projected_date": "2026-01-20",
        "within_horizon": True,
        "issues": [],
        "lines": [need],
    }
    with factory() as session:
        run = CalculationRun(
            id=uuid4(),
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=now,
            published_at=now,
        )
        session.add(run)
        session.flush()
        session.add(
            DerivedProjectionSnapshot(
                calculation_run_id=run.id,
                batch_id=batch,
                horizon_days=90,
                payload={
                    "rules_version": "qa",
                    "cutoff_date": "2026-01-01",
                    "horizon_days": 90,
                    "vehicles": [vehicle],
                    "demand": [product],
                    "needs": [need],
                    "demand_periods": {"30": [product], "60": [product], "90": [product]},
                    "unresolved_periods": {"30": [], "60": [], "90": []},
                },
            )
        )
        session.flush()
        assert prepare_publication(session, run)
        run_id = str(run.id)
        session.add(
            DerivedProjectionSnapshot(
                calculation_run_id=run.id,
                batch_id=batch,
                horizon_days=30,
                payload={"cutoff_date": "2025-01-01", "demand": []},
            )
        )
        session.commit()

    params = {"calculation_id": run_id, "period_days": 30}
    products = request("GET", "/proyeccion/preventiva/demanda", params=params)
    assert products.status_code == 200, products.text
    assert products.json()["items"][0]["description"] == "ACEITE MOTOR NUEVO"
    assert products.json()["items"][0]["buses"] == 1
    needs = request(
        "GET",
        "/proyeccion/preventiva/demanda/necesidades",
        params={**params, "code": "10.0001.N", "unit": "GLN"},
    )
    assert needs.status_code == 200, needs.text
    evidence = needs.json()["items"]
    assert [row["projected_date"] for row in evidence] == ["2026-01-31"]
    assert evidence[0]["selection_evidence"]["work_order"] == "OT-77"
    unresolved = request("GET", "/proyeccion/preventiva/demanda/por-resolver", params=params)
    assert unresolved.status_code == 200, unresolved.text
    assert unresolved.json()["total"] == 0
    assert unresolved.json()["offset"] == 0
    detail = request("GET", "/proyeccion/preventiva/vehiculos/1", params=params)
    assert detail.status_code == 200, detail.text
    assert detail.json()["offset"] == 0
    assert [item["need_id"] for item in detail.json()["items"]] == ["1|MP1|12"]
    for path in (
        "/proyeccion/preventiva/demanda",
        "/proyeccion/preventiva/demanda/por-resolver",
        "/proyeccion/preventiva/vehiculos/1",
    ):
        assert request("GET", path, params={**params, "limit": 0}).status_code == 422
        initial = request("GET", path, params={**params, "offset": 0})
        assert initial.status_code == 200, initial.text
        assert initial.json()["offset"] == 0
    assert (
        request(
            "GET", "/proyeccion/preventiva/vehiculos", params={**params, "limit": 101}
        ).status_code
        == 422
    )
    assert (
        request(
            "GET", "/proyeccion/preventiva/vehiculos", params={"calculation_id": str(uuid4())}
        ).status_code
        == 404
    )


def test_recovery_merges_with_newer_pending_request_without_losing_triggers(db):
    from allin_persistence import Actor, RecalculationJob
    from allin_persistence.job_queue import recover_interrupted_jobs

    factory, _, batch = db
    with factory() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        interrupted = enqueue_job(
            session, batch, actor.id, "preventive_status", "frequency", "first"
        )
        interrupted.status = "running"
        session.flush()
        newer = enqueue_job(session, batch, actor.id, "preventive_status", "frequency", "second")
        recover_interrupted_jobs(session)
        assert interrupted.status == "failed"
        assert newer.status == "pending"
        assert (
            session.scalar(
                select(func.count())
                .select_from(RecalculationJob)
                .where(RecalculationJob.status == "pending")
            )
            == 1
        )
        triggers = list(session.scalars(select(RecalculationTrigger)))
        assert len(triggers) == 3
        assert any(
            t.entity_type == "recovered_job" and t.entity_id == str(interrupted.id)
            for t in triggers
        )


def test_oil_proposals_cache_follows_evidence_and_declaration_revisions(db, monkeypatch):
    from allin_api.routes import compatibility
    from allin_persistence.performance_models import DomainRevision, QueryPreparation

    factory, _, batch = db
    calls = []
    monkeypatch.setattr(
        compatibility,
        "oil_proposals",
        lambda *args, **kwargs: calls.append(True) or [{"code": "A"}],
    )
    with factory() as session:
        from allin_persistence import ImportBatch

        batch = session.get(ImportBatch, batch)
        first = compatibility._cached_oil_proposals(session, batch, catalog={})
        first[0]["code"] = "changed in response"
        assert compatibility._cached_oil_proposals(session, batch, catalog={}) == [{"code": "A"}]
        assert len(calls) == 1
        row = session.get(DomainRevision, "technical")
        if row:
            row.version += 1
        else:
            session.add(DomainRevision(domain="technical", version=1))
        session.commit()
        compatibility._cached_oil_proposals(session, batch, catalog={})
        assert len(calls) == 1
        row = session.get(DomainRevision, "compatibility")
        if row:
            row.version += 1
        else:
            session.add(DomainRevision(domain="compatibility", version=1))
        session.commit()
        compatibility._cached_oil_proposals(session, batch, catalog={})
        assert len(calls) == 2
        session.add(QueryPreparation(batch_id=batch.id, kind="erp", version="next", row_count=1))
        session.commit()
        compatibility._cached_oil_proposals(session, batch, catalog={})
        assert len(calls) == 3
