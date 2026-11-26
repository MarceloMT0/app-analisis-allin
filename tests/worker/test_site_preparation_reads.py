from datetime import UTC, datetime

from allin_core.sites import VERSION
from allin_persistence import Base, CalculationRun, ImportBatch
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


def _verify_shared_site_provenance(session, expected_reads):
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
    previous, evidence, current = (run.id for run in runs)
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
