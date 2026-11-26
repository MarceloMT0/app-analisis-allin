from contextlib import contextmanager
from datetime import UTC, date, datetime
from itertools import count
from shutil import copy2
from types import SimpleNamespace
from uuid import uuid4

import pytest
from allin_contracts.alerts import AlertThresholds
from allin_core.component_progress import build_component_context
from allin_imports import build_batch_manifest
from allin_persistence import (
    Actor,
    Base,
    CalculationRun,
    DerivedHistoricalLifeSnapshot,
    DerivedPreventiveStatus,
    DerivedProjectionSnapshot,
    ImportBatch,
    ImportedSourceRow,
    ImportedVehicle,
    PlanSequenceIntervalOverride,
    RecalculationJob,
)
from allin_persistence.alert_models import OperationalAlertSettings
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.products import product_run_id
from allin_worker import calculate_preventivos as worker
from allin_worker import historical_publication, movement_publication, phase_cache
from allin_worker.import_batch import import_batch
from openpyxl import load_workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from test_import_batch import _create_source_workbooks
from test_preventive_inputs import _publish_phases, _published_batch
from test_preventive_inputs import preventive_database as preventive_database


def test_historical_publication_writes_each_summary_and_its_empty_origin_marker(
    preventive_database, monkeypatch
):
    cutoff = date(2026, 9, 3)
    snapshots = [
        {"component": name, "system": "MOTOR", "summaries": []}
        for name in ("FILTRO", "BOMBA", "FAJA")
    ]

    def computed(*args, **kwargs):
        return [], snapshots

    ticks = iter((2.0, 2.25))
    monkeypatch.setattr(worker, "perf_counter", lambda: next(ticks))
    monkeypatch.setattr(worker, "INSERT_CHUNK_SIZE", 2)
    monkeypatch.setattr(historical_publication, "calculate_incremental_history", computed)
    context = build_component_context([], [], [], {}, {}, cutoff)

    with preventive_database.begin() as session:
        batch = _published_batch(session, "qa-historical-writes")
        with _publish_phases(session, batch) as phases:
            worker._prepare_historical(phases, context, {}, [], [], cutoff)
            assert phases.metrics["write_historical"] == {
                "ms": 250.0,
                "summaries": 3,
                "intervals": 0,
                "intervals_copied": 0,
            }
            run_id = phases.run.id
        rows = {
            (row.component, row.system): row.payload
            for row in session.scalars(
                select(DerivedHistoricalLifeSnapshot).where(
                    DerivedHistoricalLifeSnapshot.calculation_run_id == run_id
                )
            )
        }
        assert rows.pop(("", ""))["cutoff_date"] == cutoff.isoformat()
        assert rows == {(row["component"], row["system"]): row for row in snapshots}


def test_analytic_publication_keeps_new_and_copied_movement_counts_separate(
    preventive_database, monkeypatch
):
    from allin_persistence import sites

    inserted = []
    row_index = object()
    copied = {"padrones": {"500"}}

    def publish(
        _session, run, _movements, _signatures, _serialize, _chunk, *, previous, site_blocks
    ):
        inserted.append(run.id)
        site_blocks.update(copied)
        return row_index, {
            "insert_movement_ms": 4,
            "insert_attribution_ms": 2,
            "rows": 11,
            "rows_copied": 8,
        }

    site_preparation = []

    def prepare(_session, run, *, index, copied_blocks):
        site_preparation.append((run.id, index, copied_blocks))
        return {}

    monkeypatch.setattr(movement_publication, "publish_movements", publish)
    monkeypatch.setattr(sites, "prepare_sites", prepare)
    with preventive_database.begin() as session:
        batch = _published_batch(session, "qa-movement-writes")
        with _publish_phases(session, batch) as phases:
            worker._publish_analytic_rows(phases, [], {}, None)
            assert phases.metrics["write_movements"] == {"ms": 4, "rows": 3}
            first = phases.run.id
        with _publish_phases(session, batch) as phases:
            phases.reused_products.add("analysis")
            worker._publish_analytic_rows(phases, [], {}, None)
            assert "write_movements" not in phases.metrics
            second = phases.run.id
    assert inserted == [first]
    assert site_preparation == [(first, row_index, copied), (second, None, {})]


def test_published_queries_keep_projection_and_history_on_their_compatible_origin(
    preventive_database,
):
    day = date(2026, 9, 3)
    product = {"rows": [{"code": "QA.N"}], "events": [], "cutoff_date": day.isoformat()}

    def prepare(phases, projection):
        phases.metrics["projection"] = {"signature": "stable projection"}
        historical_demand = phases.call(
            "historical_demand",
            (),
            lambda: product,
            product="historical_demand",
            reuse_value=None,
            across_batches=True,
        )
        worker._prepare_published_queries(phases, {}, {}, "same sales", historical_demand)
        assert phases.metrics["projection_queries"]["rows_written"] == projection

    with preventive_database.begin() as session:
        batch = _published_batch(session, "qa-query-artifacts")
        with _publish_phases(session, batch) as phases:
            first = phases.run.id
            session.add(
                DerivedProjectionSnapshot(
                    calculation_run_id=first,
                    batch_id=batch,
                    horizon_days=90,
                    payload={"vehicles": [], "demand": []},
                )
            )
            prepare(phases, 1)
        current = _published_batch(session, "qa-query-artifacts-next")
        with _publish_phases(session, current) as phases:
            prepare(phases, 0)
            second = phases.run.id
            assert phases.metrics["analysis_queries"]["rows_written"] == 2

        assert product_run_id(session, second, "projection_queries") == first
        assert product_run_id(session, second, "historical_demand") == first
        assert session.get(PublishedQueryData, (first, "projection-summary", "")) is not None
        row = session.get(PublishedQueryData, (first, "historical-demand-row", "000000000"))
        assert row.payload == product["rows"][0]
        assert session.get(PublishedQueryData, (second, "historical-demand-ready", "")) is None
        assert session.get(PublishedQueryData, (second, "ready", "")) is not None


def test_worker_publishes_only_the_requested_batch_and_keeps_reusable_products_linked(
    tmp_path, monkeypatch
):
    first_source = tmp_path / "20260903-120445"
    next_source = tmp_path / "20260904-120445"
    first_source.mkdir()
    next_source.mkdir()
    _create_source_workbooks(first_source)
    for workbook in first_source.glob("*.xlsx"):
        copy2(workbook, next_source / workbook.name)
    parameters = next(
        spec.file_name for spec in worker.PREVENTIVOS_SOURCE_SPECS if spec.alias == "Parametros"
    )
    workbook = load_workbook(next_source / parameters)
    try:
        workbook.create_sheet("Audit note").append(["Outside imported tables"])
        workbook.save(next_source / parameters)
    finally:
        workbook.close()

    url = f"sqlite+pysqlite:///{(tmp_path / 'publication.sqlite').as_posix()}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    parameter_sha, batches = {}, []
    try:
        for directory in (first_source, next_source):
            manifest = build_batch_manifest(directory)
            (directory / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
            staged = import_batch(directory, url, publish=False)
            assert staged.status == "staged"
            batches.append(staged.batch_id)
            parameter_sha[staged.batch_id] = next(
                item.sha256 for item in manifest.files if item.file_name == parameters
            )
        assert len(set(parameter_sha.values())) == 2

        with factory.begin() as session:
            distractor = _published_batch(session, "qa-different-fleet")
            session.add(ImportedVehicle(batch_id=distractor, source_row_number=2, padron="999"))
            for vehicle in session.scalars(
                select(ImportedVehicle).where(ImportedVehicle.batch_id.in_(batches))
            ):
                vehicle.family = "FAMILIA QA"
            actor = Actor(id=uuid4(), display_name="QA")
            session.add(actor)
            session.add(
                OperationalAlertSettings(
                    scope="global",
                    thresholds=AlertThresholds().model_dump(),
                    activated_at=datetime.now(UTC),
                    updated_by=actor.id,
                )
            )
            for sequence in session.scalars(
                select(ImportedSourceRow).where(ImportedSourceRow.source_alias == "PlanSecuencia")
            ):
                sequence.payload = dict(
                    sequence.payload,
                    MP_ACTUAL="MP1",
                    MP_SIGUIENTE_BASE="MP2",
                    INTERVALO_KM=10000,
                    ACTIVO="SI",
                )
            session.add(
                PlanSequenceIntervalOverride(
                    family="FAMILIA QA",
                    current_maintenance="MP1",
                    next_maintenance="MP2",
                    interval_km=12345,
                    reason="QA",
                    created_by=actor.id,
                    updated_by=actor.id,
                )
            )

        reports = {}
        ticks = count(1, 0.125)
        monkeypatch.setattr(worker, "perf_counter", lambda: next(ticks))
        monkeypatch.setattr(
            phase_cache.CachedPhases,
            "report",
            lambda phases: reports.update({phases.run.id: phases.metrics}),
        )
        first = worker.calculate_preventivos(url, batches[0]).calculation_run_id
        same = worker.calculate_preventivos(url, batches[0]).calculation_run_id
        later = worker.calculate_preventivos(url, batches[1]).calculation_run_id

        assert reports[first]["write_and_prepare_inclusive"]["ms"] == 500
        assert reports[same]["write_and_prepare_inclusive"]["ms"] == 375
        assert all(metrics["publication"]["ms"] == 125 for metrics in reports.values())
        with factory() as session:
            for batch, run_id in zip(batches, (first, later), strict=True):
                run = session.get(CalculationRun, run_id)
                saved = session.get(ImportBatch, batch)
                assert (run.status, saved.status, saved.published_at) == (
                    "published",
                    "published",
                    run.published_at,
                )
                row = session.scalars(
                    select(DerivedPreventiveStatus).where(
                        DerivedPreventiveStatus.calculation_run_id == run_id
                    )
                ).one()
                state = row.padron, row.current_odometer_km, row.interval_km
                assert state == ("500", 1000, 12345), state
                hashes = {
                    source["file_name"]: source["sha256"]
                    for source in row.next_maintenance_package["sources"]
                }
                assert hashes[parameters] == parameter_sha[batch]
            for run_id in (same, later):
                for kind in ("projection", "historical_demand"):
                    assert product_run_id(session, run_id, kind) == first
            alert_jobs = session.scalars(
                select(RecalculationJob).where(RecalculationJob.job_type == "operational_alerts")
            )
            assert {(job.target_mode, job.batch_id) for job in alert_jobs} == {
                ("pinned", batch) for batch in batches
            }
    finally:
        engine.dispose()


def test_busy_worker_skips_recovery_and_leaves_the_next_job_unclaimed(monkeypatch):
    @contextmanager
    def busy(_engine):
        yield False

    def recover():
        pytest.fail("Queue recovery requires leadership")

    monkeypatch.setattr(worker, "worker_lock", busy)
    monkeypatch.setattr(
        worker, "worker_resources", lambda _url: (object(), SimpleNamespace(begin=recover))
    )
    assert worker.run_next_job("synthetic") is None
