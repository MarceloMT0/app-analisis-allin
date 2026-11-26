import logging
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from allin_persistence import Actor, CalculationRun, DerivedAnalysisMovement, RecalculationJob
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CalculationProductReference,
    PublishedQueryData,
)
from allin_persistence.stock import enqueue_stock, stock_origin
from allin_worker import stock
from allin_worker.calculate_preventivos import close_worker_resources
from sqlalchemy import select
from test_compatibility_api import db as db
from test_stock_view import seed_stock


def _new_preventive(session, batch):
    now = datetime.now(UTC)
    run = CalculationRun(
        batch_id=batch,
        calculation_type="preventive_status",
        status="published",
        rules_version="qa",
        operations_cutoff_at=now,
        published_at=now,
    )
    session.add(run)
    session.flush()
    return run


@pytest.mark.parametrize(
    "missing_record", [False, True], ids=["legacy-manifest", "missing-manifest"]
)
def test_stock_requires_frozen_selection_to_materialize_a_new_pair(db, missing_record):
    factory, _, batch = db
    original, snapshot_id, _ = seed_stock(factory, batch, count=1)
    with factory.begin() as session:
        run = _new_preventive(session, batch)
        if not missing_record:
            session.add(
                CalculationInputSnapshot(
                    calculation_run_id=run.id,
                    signature="qa",
                    payload={"preventive_cutoff": {"effective_date": "2026-10-28"}},
                )
            )
        with pytest.raises(ValueError, match="no conserva los datos de selección"):
            stock.prepare_stock(session, snapshot_id, run.id)
        assert session.scalars(
            select(CalculationRun.id).where(CalculationRun.calculation_type == "stock_coverage")
        ).all() == [original]


def test_stock_jobs_report_materialized_or_associated_results_and_preserve_pinned_metadata(
    db, monkeypatch, caplog
):
    factory, url, batch = db
    _, snapshot_id, first_id = seed_stock(factory, batch, count=1)
    cutoff = date(2026, 10, 28)
    with factory.begin() as session:
        first = session.get(CalculationRun, first_id)
        source = session.get(CalculationInputSnapshot, first_id).payload
        selection = source["projection_selection_inputs"]
        stock.publish_coverage_inputs(session, first, cutoff, selection)
        session.flush()
        materialized = stock.prepare_stock(session, snapshot_id, first_id)
        successor = _new_preventive(session, batch)
        session.add(
            CalculationInputSnapshot(
                calculation_run_id=successor.id, signature="qa", payload=source
            )
        )
        session.add_all(
            CalculationProductReference(
                calculation_run_id=successor.id,
                product=product,
                source_run_id=first_id,
                signature="qa",
            )
            for product in ("analysis", "historical_demand", "projection_queries")
        )
        session.flush()
        stock.publish_coverage_inputs(session, successor, cutoff, selection)
        session.add(Actor(id=uuid4(), display_name="QA Stock"))
        session.flush()
        first_job = enqueue_stock(session, stock_id=snapshot_id, preventive=first)
        second_job = enqueue_stock(session, stock_id=snapshot_id, preventive=successor)
        first_job_id, second_job_id, successor_id = first_job.id, second_job.id, successor.id

    def unexpected(*args, **kwargs):
        raise AssertionError("La misma cobertura no necesita nuevas filas")

    monkeypatch.setattr(stock, "build_scope", unexpected)
    clock = iter((1.0, 1.125, 2.0, 2.250))
    monkeypatch.setattr(stock, "perf_counter", lambda: next(clock))
    try:
        with caplog.at_level(logging.INFO, logger="allin.worker.performance"):
            exact = stock.calculate_stock(url, first_job_id)
            associated = stock.calculate_stock(url, second_job_id)
    finally:
        close_worker_resources()
    assert exact.status == "published" and exact.calculation_run_id == materialized
    assert associated.status == "reused" and associated.calculation_run_id != materialized
    assert "ms=125.00 reused_coverage=False" in caplog.text
    assert "ms=250.00 reused_coverage=True" in caplog.text
    with factory() as session:
        source_run = session.get(CalculationRun, materialized)
        reused = session.get(CalculationRun, associated.calculation_run_id)
        assert reused.row_count == source_run.row_count
        assert stock_origin(session, reused.id) == source_run.id
        marker = session.get(PublishedQueryData, (reused.id, "stock-ready", ""))
        assert marker.payload["preventive_calculation_id"] == str(successor_id)
        assert marker.payload["stock_snapshot_id"] == str(snapshot_id)
        for job_id, run_id in (
            (first_job_id, exact.calculation_run_id),
            (second_job_id, reused.id),
        ):
            job = session.get(RecalculationJob, job_id)
            assert job.status == "completed" and job.calculation_run_id == run_id
        assert stock.prepare_stock(session, snapshot_id, successor_id) == reused.id


def test_stock_uses_the_same_half_open_window_for_published_and_in_memory_movements(db):
    factory, _, batch = db
    cutoff = date(2026, 10, 28)
    start = cutoff - timedelta(days=90)
    prepared = [
        SimpleNamespace(code=code, movement_date=day)
        for code, day in (
            ("EXCLUDED-START", start),
            ("INCLUDED-FIRST", start + timedelta(days=1)),
            ("INCLUDED-LAST", cutoff),
            ("EXCLUDED-FUTURE", cutoff + timedelta(days=1)),
        )
    ]
    with factory.begin() as session:
        analysis, foreign, older = (_new_preventive(session, batch) for _ in range(3))
        for run_id, code, day in (
            *((analysis.id, row.code, row.movement_date) for row in prepared),
            (foreign.id, "WRONG-RUN", cutoff),
            (older.id, "EXCLUDED-OLD", start - timedelta(days=1)),
        ):
            session.add(
                DerivedAnalysisMovement(
                    calculation_run_id=run_id,
                    batch_id=batch,
                    padron="1",
                    family="QA",
                    component="FILTRO",
                    system="MOTOR",
                    code=code,
                    unit="UN",
                    movement_date=day,
                    movement_month=day.strftime("%Y-%m"),
                    work_order=code,
                    description="Sintético",
                    quantity=1,
                    movement_count=1,
                    currency="PEN",
                )
            )
        expected = {"INCLUDED-FIRST", "INCLUDED-LAST"}
        assert stock.recent_codes(session, analysis.id, cutoff) == expected
        assert stock.recent_codes(session, older.id, cutoff) == set()
        empty = _new_preventive(session, batch)
        assert stock.recent_codes(session, empty.id, cutoff) is None
        assert stock._analysis_coverage_input(session, analysis.id, cutoff, None) == sorted(
            expected
        )
        assert stock._analysis_coverage_input(session, analysis.id, cutoff, prepared) == sorted(
            expected
        )
        assert stock._analysis_coverage_input(session, analysis.id, cutoff, []) is None


def test_stock_uses_the_published_query_origin_and_filters_historical_need_rows(db):
    factory, _, batch = db
    cutoff = date(2026, 10, 28)
    first, last = {"need_id": "A"}, {"need_id": "Z"}
    expected = {"kind": "need", "code": "N"}
    with factory.begin() as session:
        consumer, queries, raw = (_new_preventive(session, batch) for _ in range(3))
        session.add_all(
            CalculationProductReference(
                calculation_run_id=consumer.id,
                source_run_id=origin,
                product=product,
                signature="qa",
            )
            for origin, product in (
                (queries.id, "projection_queries"),
                (raw.id, "projection"),
                (raw.id, "historical_demand"),
            )
        )
        evidence = (
            (queries.id, "projection-need", "Z", last),
            (queries.id, "projection-need", "A", first),
            (queries.id, "projection-summary", "", {"not_a_need": True}),
            (raw.id, "projection-need", "WRONG", {"need_id": "WRONG"}),
            (raw.id, "historical-demand-row", "1", expected),
            (raw.id, "historical-demand-row", "2", {"kind": "summary"}),
            (raw.id, "historical-demand-ready", "", {"cutoff": cutoff.isoformat()}),
        )
        session.add_all(
            PublishedQueryData(calculation_run_id=run, kind=kind, identity=key, payload=payload)
            for run, kind, key, payload in evidence
        )
        assert stock.facts(session, consumer.id, "projection", "projection-need") == [first, last]
        assert stock.facts(session, consumer.id, "historical_demand", "historical-demand-row") == [
            expected,
            {"kind": "summary"},
        ]
        assert stock._coverage_product_input(
            session, queries.id, "projection", cutoff, None, None, None
        ) == [first, last]
        assert stock._coverage_product_input(
            session, queries.id, "projection", cutoff, None, {"needs": [last, first]}, None
        ) == [first, last]
        assert stock._coverage_product_input(
            session, raw.id, "historical_demand", cutoff, None, None, None
        ) == [True, [expected]]
        assert stock._coverage_product_input(
            session,
            consumer.id,
            "historical_demand",
            cutoff,
            None,
            None,
            {"rows": [expected, {"kind": "summary"}]},
        ) == [True, [expected]]
        assert stock._coverage_product_input(
            session, queries.id, "historical_demand", cutoff, None, None, None
        ) == [False, []]
