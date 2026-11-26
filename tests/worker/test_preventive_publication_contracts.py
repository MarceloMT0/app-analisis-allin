from datetime import date

from allin_core.component_progress import build_component_context
from allin_persistence import DerivedHistoricalLifeSnapshot, DerivedProjectionSnapshot
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.products import product_run_id
from allin_worker import calculate_preventivos as worker
from allin_worker import historical_publication, movement_publication
from sqlalchemy import select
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
