from dataclasses import replace
from datetime import UTC, date, datetime
from itertools import cycle
from types import SimpleNamespace

import pytest
from allin_core.analysis import AnalysisMovement
from allin_persistence import (
    Base,
    CalculationRun,
    DerivedAnalysisMovement,
    ImportBatch,
    build_session_factory,
    sites,
)
from allin_persistence.models import DerivedAnalysisSite
from allin_worker import movement_publication
from allin_worker.calculate_preventivos import _analysis_row
from allin_worker.movement_publication import movement_block_signatures, publish_movements
from sqlalchemy import create_engine, select


def test_publish_movements_keeps_order_origin_and_site_attributions(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    day = date(2026, 9, 3)
    movement = AnalysisMovement(
        movement_date=day,
        movement_month="2026-09",
        work_order="OT-01",
        padron="A",
        family="QA",
        code="QA.N",
        description="Filtro",
        quantity=1,
        unit="UN",
        condition="NUEVO",
        movement_count=1,
        component="FILTRO",
        system="MOTOR",
        frequency_km=1000,
        reference_price=None,
        currency="",
        estimated_cost=None,
        odometer_km=1000,
        site_slices=(
            {
                "site": "BERLIN",
                "quantity": "1",
                "movement_count": 1,
                "estimated_cost": None,
                "source_rows": [{"row": 2, "site_raw": "Berlin"}],
            },
        ),
    )
    other = replace(movement, work_order="OT-02", padron="B")
    changed = replace(
        other,
        quantity=2,
        site_slices=(
            dict(other.site_slices[0], site="MANCHAY", quantity="2", source_rows=[{"row": 3}]),
        ),
    )
    timings = []
    insert = movement_publication.insert_movements_with_sites
    ticks = cycle([100.0, 100.001, 100.004])
    monkeypatch.setattr(sites, "perf_counter", lambda: next(ticks))

    def measured_insert(*args):
        result = insert(*args)
        assert result[1:] == pytest.approx((1, 3))
        timings.append(result[1:])
        return result

    monkeypatch.setattr(movement_publication, "insert_movements_with_sites", measured_insert)

    def state(run):
        return session.execute(
            select(
                DerivedAnalysisMovement.id,
                DerivedAnalysisMovement.padron,
                DerivedAnalysisMovement.quantity,
                DerivedAnalysisSite.site,
                DerivedAnalysisSite.source_rows,
            )
            .join(
                DerivedAnalysisSite, DerivedAnalysisSite.movement_id == DerivedAnalysisMovement.id
            )
            .where(DerivedAnalysisMovement.calculation_run_id == run.id)
            .order_by(DerivedAnalysisMovement.id)
        ).all()

    with factory.begin() as session:
        batch = ImportBatch(
            batch_key="movements",
            status="published",
            source_path="synthetic",
            source_created_at=datetime.now(UTC),
            manifest={},
        )
        session.add(batch)
        session.flush()

        def write(movements, signatures, *, previous=None, site_blocks=None):
            first_block = len(timings)
            run = CalculationRun(
                batch_id=batch.id,
                calculation_type="preventive_status",
                status="calculating",
                rules_version="QA",
                operations_cutoff_at=datetime.now(UTC),
            )
            session.add(run)
            session.flush()
            index, metrics = publish_movements(
                session,
                run,
                movements,
                signatures,
                _analysis_row,
                1,
                previous=previous,
                site_blocks=site_blocks,
            )
            run.status = "published"
            run.published_at = datetime.now(UTC)
            session.flush()
            assert metrics["insert_movement_ms"] == sum(row[0] for row in timings[first_block:])
            assert metrics["insert_attribution_ms"] == sum(row[1] for row in timings[first_block:])
            return run, index, metrics

        assert movement_block_signatures([], {}, {}, _analysis_row) == {}
        original_signatures = movement_block_signatures(
            [movement, other], {"A": "same", "B": "old"}, {"QA.N": 1000}, _analysis_row
        )
        original, _, _ = write([movement, other], original_signatures)
        original_rows = state(original)
        site_blocks = {}
        signatures = movement_block_signatures(
            [changed, movement], {"A": "same", "B": "new"}, {"QA.N": 1000}, _analysis_row
        )
        assert signatures["A"] == original_signatures["A"]
        partial, partial_index, metrics = write(
            [changed, movement], signatures, site_blocks=site_blocks
        )
        full, full_index, _ = write([changed, movement], signatures, previous=(None, {}))

        partial_rows, full_rows = state(partial), state(full)
        assert [row[1:] for row in partial_rows] == [row[1:] for row in full_rows]
        assert [row[1:4] for row in partial_rows] == [("B", 2, "MANCHAY"), ("A", 1, "BERLIN")]
        assert partial_index == full_index and metrics["attributions"] == 2
        assert {row.id for row in partial_rows}.isdisjoint(row.id for row in original_rows)
        assert state(original) == original_rows
        assert metrics["rows_copied"] == 0 and site_blocks == {}


def test_movement_signatures_distinguish_missing_and_individual_frequency_rules():
    movement = SimpleNamespace(padron="A", code="QA.N")

    def signature(frequencies):
        return movement_block_signatures([movement], {"A": "source"}, frequencies, _analysis_row)

    assert signature({}) != signature({("A", "QA.N"): None})
    assert signature({}) != signature({"QA.N": None})
    assert signature({("A", "QA.N"): 0, "QA.N": 100}) == signature({("A", "QA.N"): 0})
    assert signature({("A", "QA.N"): 0}) != signature({"QA.N": 100})


@pytest.mark.parametrize("reuse", [True, False])
def test_postgres_movement_publication_routes_ordered_blocks_and_site_metadata(monkeypatch, reuse):
    run = SimpleNamespace(id="current", batch_id="batch")
    first = SimpleNamespace(padron="A", code="FILTRO")
    second = SimpleNamespace(padron="B", code="TANQUE")
    third = SimpleNamespace(padron="A", code="ACEITE")
    movements = [first, second, third]
    signatures = {"A": "kept", "B": "changed"}
    old_signatures = {"A": "kept" if reuse else "old", "B": "old"}
    queries = []
    site_blocks = {"unrelated": True}
    session = SimpleNamespace(
        get_bind=lambda: SimpleNamespace(dialect=SimpleNamespace(name="postgresql")),
        add=queries.append,
    )

    def previous(origin_session, product, kind):
        assert (origin_session, product, kind) == (session, "analysis", movement_publication.MARKER)
        return "previous", old_signatures

    def reserve(origin_session, count):
        assert (origin_session, count) == (session, 3)
        return [101, 102, 103]

    def copy(origin_session, origin, target, assignments, index):
        assert (origin_session, origin, target) == (session, "previous", run)
        assert assignments == ([("A", 1, 101), ("A", 2, 103)] if reuse else [])
        if assignments:
            index["A"].add("BERLIN")
        return len(assignments)

    def insert(origin_session, target, changed, serialize, index):
        assert (origin_session, target, serialize) == (session, run, _analysis_row)
        assert changed == (
            [(102, second)] if reuse else list(zip([101, 102, 103], movements, strict=True))
        )
        index["B"].add("MANCHAY")
        return 2 * len(changed), 3.0, 4.0

    ticks = iter((10.0, 10.25))
    monkeypatch.setattr(movement_publication, "previous_preventive_marker", previous)
    monkeypatch.setattr(movement_publication, "reserve_movement_ids", reserve)
    monkeypatch.setattr(movement_publication, "copy_movement_blocks", copy)
    monkeypatch.setattr(movement_publication, "copy_new_movements", insert)
    monkeypatch.setattr(movement_publication, "perf_counter", lambda: next(ticks))

    index, metrics = publish_movements(
        session, run, movements, signatures, _analysis_row, 1, site_blocks=site_blocks
    )

    assert metrics == {
        "rows": 3,
        "vehicles_copied": int(reuse),
        "rows_copied": 2 if reuse else 0,
        "attributions": 4 if reuse else 6,
        "copy_ms": 250 if reuse else 0,
        "insert_movement_ms": 3,
        "insert_attribution_ms": 4,
    }
    expected_blocks = {"unrelated": True}
    expected_index = {"B": {"MANCHAY"}}
    if reuse:
        expected_blocks.update(analysis_origin="previous", padrones={"A"})
        expected_index["A"] = {"BERLIN"}
    assert site_blocks == expected_blocks
    assert index == expected_index
    (marker,) = queries
    assert (marker.calculation_run_id, marker.kind, marker.payload) == (
        run.id,
        movement_publication.MARKER,
        signatures,
    )
