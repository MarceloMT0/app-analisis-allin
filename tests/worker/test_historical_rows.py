from dataclasses import replace
from datetime import UTC, date, datetime

import pytest
from allin_core.historical_life import HistoricalLifeInterval
from allin_persistence import Base, CalculationRun, ImportBatch
from allin_persistence.models import DerivedHistoricalLifeInterval
from allin_worker.historical_rows import HistoricalPublicationBlocks, publish_historical_rows
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session


def test_historical_write_keeps_order_and_provenance_on_recalculation():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        _verify_historical_rows(engine)
    finally:
        engine.dispose()


def _verify_historical_rows(engine):
    interval = HistoricalLifeInterval(
        padron="A",
        family="QA",
        component="FILTRO",
        system="MOTOR",
        code="FILTRO.N",
        condition="NUEVO",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 3),
        start_km=1000.0005,
        end_km=2000.0005,
        distance_km=1000.0,
        valid=True,
        issue="",
        evidence={"start_work_order": "QA-01", "end_work_order": "QA-02", "source_rows": [2, 3]},
    )
    other = replace(interval, padron="B")
    changed = replace(
        other,
        distance_km=1500,
        end_km=2500.0005,
        evidence={**other.evidence, "end_work_order": "QA-03", "source_rows": [2, 4]},
    )
    postgres = engine.dialect.name == "postgresql"
    with Session(engine) as session:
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
        batch_id = batch.id

        def run():
            record = CalculationRun(
                batch_id=batch_id,
                calculation_type="preventive_status",
                status="published",
                rules_version="QA",
                operations_cutoff_at=now,
                published_at=now,
            )
            session.add(record)
            session.flush()
            return record

        def publish(intervals, blocks):
            record = run()
            run_id = record.id
            metrics = publish_historical_rows(session, record, intervals, blocks, 1)
            session.commit()
            return run_id, metrics

        model = DerivedHistoricalLifeInterval

        def rows(run_id):
            return session.execute(
                select(
                    model.id,
                    model.padron,
                    model.start_km,
                    model.end_km,
                    model.distance_km,
                    model.evidence,
                )
                .where(model.calculation_run_id == run_id)
                .order_by(model.id)
            ).all()

        old, _ = publish([interval, other], HistoricalPublicationBlocks())
        before = rows(old)
        reused, metrics = publish(
            [interval, changed], HistoricalPublicationBlocks(old, {("A", "FILTRO", "MOTOR")})
        )
        full, _ = publish([interval, changed], HistoricalPublicationBlocks())
        partial_rows, complete_rows = rows(reused), rows(full)

        assert metrics == {"intervals": 2, "intervals_copied": int(postgres)}
        assert [row[1:] for row in partial_rows] == [row[1:] for row in complete_rows]
        assert [row.padron for row in partial_rows] == ["A", "B"]
        assert partial_rows[0][1:] == before[0][1:]
        assert partial_rows[0].id != before[0].id and rows(old) == before

        empty, metrics = publish([], HistoricalPublicationBlocks())
        assert metrics == {"intervals": 0, "intervals_copied": 0}
        assert rows(empty) == []

        if postgres:
            failed = run()
            failed_id = failed.id
            kept = HistoricalPublicationBlocks(
                old, {("A", "FILTRO", "MOTOR"), ("C", "FILTRO", "MOTOR")}
            )
            with pytest.raises(ValueError, match="todas las cadenas históricas"):
                publish_historical_rows(
                    session, failed, [interval, replace(interval, padron="C")], kept, 1
                )
            session.rollback()
            assert rows(failed_id) == [] and rows(old) == before
