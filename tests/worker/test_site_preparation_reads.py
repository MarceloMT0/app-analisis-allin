from datetime import UTC, date, datetime

import pytest
from allin_core.sites import VERSION
from allin_persistence import (
    Base,
    CalculationRun,
    DerivedAnalysisMovement,
    DerivedHistoricalLifeInterval,
    ImportBatch,
)
from allin_persistence.models import DerivedAnalysisSite
from allin_persistence.performance_models import CalculationProductReference, PublishedQueryData
from allin_persistence.products import product_run_id
from allin_persistence.sites import (
    PREPARATION_VERSION,
    evidence_map,
    prepare_sites,
    publication_sites,
)
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session


def test_site_preparation_shares_provenance_reads_for_both_domains():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            _verify_shared_site_provenance(session, 3)
    finally:
        engine.dispose()


def _site_runs(session):
    now = datetime.now(UTC)
    batch = ImportBatch(
        batch_key="QA",
        status="published",
        source_path="synthetic",
        source_created_at=now,
        published_at=now,
        manifest={},
    )
    session.add(batch)
    session.flush()
    runs = [
        CalculationRun(
            batch_id=batch.id,
            calculation_type="preventive_status",
            status="published",
            rules_version="QA",
            operations_cutoff_at=now,
            published_at=now,
        )
        for _ in range(3)
    ]
    session.add_all(runs)
    session.flush()
    return runs


def _verify_shared_site_provenance(session, expected_reads):
    previous, evidence, current = (run.id for run in _site_runs(session))
    sites = [{"value": "COGORNO", "label": "COGORNO"}]
    session.add(
        PublishedQueryData(
            calculation_run_id=previous,
            kind="sites-ready",
            identity="",
            payload={
                "version": VERSION,
                "evidence_version": PREPARATION_VERSION,
                "sites_available": True,
                "sites": sites,
            },
        )
    )
    links = [(current, product, previous) for product in ("analysis", "historical", "repeated")]
    links.extend(
        (previous, product, evidence) for product in ("historical_sites", "repeated_sites")
    )
    session.add_all(
        CalculationProductReference(
            calculation_run_id=run, product=product, source_run_id=origin, signature="QA"
        )
        for run, product, origin in links
    )
    session.commit()
    run = session.get(CalculationRun, current)
    reads = []

    def record(conn, cursor, sql, parameters, context, many):
        if sql.startswith("SELECT"):
            reads.append(sql)

    connection = session.get_bind()
    event.listen(connection, "before_cursor_execute", record)
    try:
        metrics = prepare_sites(session, run)
    finally:
        event.remove(connection, "before_cursor_execute", record)

    assert metrics["reused_domains"] == 2
    assert metrics["status"] == "reused"
    assert metrics["rebuilt_evidence"] == 0
    session.flush()
    assert product_run_id(session, current, "historical_sites") == evidence
    assert product_run_id(session, current, "repeated_sites") == evidence
    catalog = publication_sites(session, current)
    assert catalog["sites"] == sites
    assert catalog["sites_available"] is True
    assert "evidence_version" not in catalog
    assert len(reads) == expected_reads

    session.add_all(
        PublishedQueryData(
            calculation_run_id=run,
            kind=kind,
            identity=key,
            payload={"sites": names},
        )
        for run, kind, key, names in [
            (evidence, "site-evidence", "historical|10", ["COGORNO"]),
            (evidence, "site-evidence", "historical|11", ["BERLIN"]),
            (evidence, "site-evidence", "repeated|10", ["CANTA"]),
            (current, "site-evidence", "historical|10", ["MANCHAY"]),
            (evidence, "other", "historical|10", ["CAMIONETA"]),
        ]
    )
    assert evidence_map(session, current, "historical", [10, 99]) == {"10": {"sites": ["COGORNO"]}}
    assert evidence_map(session, current, "repeated", [10]) == {"10": {"sites": ["CANTA"]}}
    assert evidence_map(session, current, "historical", []) == {}


@pytest.mark.parametrize("invalidated", ["analysis_origin", "evidence_version"])
def test_site_preparation_rebuilds_only_the_domain_with_stale_provenance(invalidated):
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            _verify_partial_site_preparation(session, invalidated)
    finally:
        engine.dispose()


def _verify_partial_site_preparation(session, invalidated):
    analysis, previous, current = _site_runs(session)
    catalog = [{"value": "BERLIN", "label": "BERLIN"}]
    version = "old" if invalidated == "evidence_version" else PREPARATION_VERSION
    session.add_all(
        PublishedQueryData(
            calculation_run_id=origin.id,
            kind="sites-ready",
            identity="",
            payload={"version": VERSION, "evidence_version": evidence_version, "sites": catalog},
        )
        for origin, evidence_version in [(analysis, PREPARATION_VERSION), (previous, version)]
    )
    links = [
        (current.id, "analysis", analysis.id),
        (current.id, "repeated", analysis.id),
        (current.id, "historical", previous.id),
    ]
    if invalidated == "evidence_version":
        links.append((previous.id, "analysis", analysis.id))
    session.add_all(
        CalculationProductReference(
            calculation_run_id=run_id, product=product, source_run_id=origin, signature="QA"
        )
        for run_id, product, origin in links
    )
    day = date(2026, 1, 1)
    movement = DerivedAnalysisMovement(
        calculation_run_id=analysis.id,
        batch_id=analysis.batch_id,
        movement_date=day,
        movement_month="2026-01",
        work_order="OT-1",
        padron="100",
        family="QA",
        code="A.N",
        description="Filtro",
        quantity=1,
        movement_count=1,
        component="FILTRO",
        system="MOTOR",
        currency="",
    )
    interval = DerivedHistoricalLifeInterval(
        calculation_run_id=previous.id,
        batch_id=previous.batch_id,
        component="FILTRO",
        system="MOTOR",
        padron="100",
        family="QA",
        code="A.N",
        condition="NUEVO",
        start_date=day,
        end_date=date(2026, 1, 2),
        start_km=1000,
        end_km=2000,
        distance_km=1000,
        valid=True,
        issue="",
        evidence={"start_work_order": "OT-1", "start_codes": ["A.N"]},
    )
    session.add_all([movement, interval])
    session.flush()
    session.add(
        DerivedAnalysisSite(
            calculation_run_id=analysis.id,
            movement_id=movement.id,
            site="BERLIN",
            quantity=1,
            movement_count=1,
            source_rows=[{"row": 2}],
        )
    )

    result = prepare_sites(session, current)
    assert result["status"] == "partial"
    assert result["reused_domains"] == 1
    assert result["rebuilt_evidence"] == 1
    assert product_run_id(session, current.id, "repeated_sites") == analysis.id
    assert product_run_id(session, current.id, "historical_sites") == current.id
    assert publication_sites(session, current.id)["sites"] == catalog
    assert evidence_map(session, current.id, "historical", [interval.id]) == {
        str(interval.id): {"sites": ["BERLIN"], "start_sites": ["BERLIN"], "end_sites": []}
    }
    assert evidence_map(session, previous.id, "historical", [interval.id]) == {}
