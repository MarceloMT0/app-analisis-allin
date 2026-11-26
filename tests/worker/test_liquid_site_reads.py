from datetime import UTC, date, datetime
from unittest.mock import patch

from allin_persistence import Base, CalculationRun, ImportBatch
from allin_persistence.liquid_models import LiquidOutputEvidence
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.sites import select_liquid_windows
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


def test_liquid_window_site_filter_reads_only_distinct_evidence_inside_each_window():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            _verify_liquid_site_read_budget(session, 4)
    finally:
        engine.dispose()


def _verify_liquid_site_read_budget(session, expected_rows):
    now = datetime.now(UTC)
    batch = ImportBatch(
        batch_key="QA",
        source_path="synthetic",
        status="published",
        source_created_at=now,
        published_at=now,
        manifest={},
    )
    session.add(batch)
    session.flush()
    run = CalculationRun(
        batch_id=batch.id,
        calculation_type="preventive_status",
        status="published",
        rules_version="QA",
        operations_cutoff_at=now,
        published_at=now,
    )
    session.add(run)
    session.flush()
    run_id = run.id
    session.add(
        PublishedQueryData(
            calculation_run_id=run_id,
            kind="sites-ready",
            identity="",
            payload={"sites_available": True},
        )
    )
    outputs = (
        [("100", 2, "BERLIN")] * 3
        + [("100", 4, "COGORNO"), ("100", 5, None)]
        + [("100", 10, "BERLIN")] * 40
        + [("100", 22, "MANCHAY"), ("200", 2, "BERLIN"), ("200", 23, "COGORNO")]
        + [("300", 3, "BERLIN")]
    )
    session.add_all(
        LiquidOutputEvidence(
            calculation_run_id=run_id,
            liquid_id="motor",
            source_row=identity,
            padron=padron,
            day=date(2026, 1, day),
            unit="GLN",
            quantity=1,
            payload={"site": site} if site else {},
        )
        for identity, (padron, day, site) in enumerate(outputs, start=1)
    )
    session.commit()
    windows = [
        {"padron": padron, "rank": rank, "window_start": start, "window_end": end}
        for rank, (padron, start, end) in enumerate(
            [
                ("100", date(2026, 1, 1), date(2026, 1, 5)),
                ("100", date(2026, 1, 20), date(2026, 1, 25)),
                ("200", date(2026, 1, 20), date(2026, 1, 25)),
                ("300", None, date(2026, 1, 25)),
                ("300", date(2026, 1, 1), None),
            ],
            start=1,
        )
    ]
    execute = session.execute
    materialized = []
    query_bounds = []

    def count_rows(statement, *args, **kwargs):
        result = execute(statement, *args, **kwargs)
        if LiquidOutputEvidence.__tablename__ not in str(statement):
            return result
        query_bounds.append(list(statement.compile().params.values()))
        rows = result.all()
        materialized.append(len(rows))
        return iter(rows)

    with patch.object(session, "execute", count_rows):
        actual = select_liquid_windows(session, run_id, run_id, "motor", windows, ["BERLIN"])
    assert actual == [{**windows[0], "sites": ["BERLIN", "COGORNO"]}]
    assert materialized == [expected_rows]
    (bounds,) = query_bounds
    assert "300" not in bounds
