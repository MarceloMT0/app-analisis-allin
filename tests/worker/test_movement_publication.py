from dataclasses import replace
from datetime import UTC, date, datetime

from allin_core.analysis import AnalysisMovement
from allin_persistence import (
    Base,
    CalculationRun,
    DerivedAnalysisMovement,
    ImportBatch,
    build_session_factory,
)
from allin_persistence.models import DerivedAnalysisSite
from allin_worker.calculate_preventivos import _analysis_row
from allin_worker.movement_publication import movement_block_signatures, publish_movements
from sqlalchemy import create_engine, select


def test_publish_movements_keeps_order_origin_and_site_attributions():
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
        if engine.dialect.name == "postgresql":
            assert metrics["rows_copied"] == 1
            assert site_blocks == {"analysis_origin": original.id, "padrones": {"A"}}
        else:
            assert metrics["rows_copied"] == 0 and site_blocks == {}
