from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

from allin_persistence import Base, CalculationRun, DerivedAnalysisMovement, ImportBatch
from allin_persistence.performance_models import CalculationProductReference, PublishedQueryData
from allin_persistence.published_queries import prepare_group
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


def test_analysis_preparation_reads_each_dimension_group_once():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            _verify_analysis_dimension_budget(session, 2)
    finally:
        engine.dispose()


def _verify_analysis_dimension_budget(session, expected_rows):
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
    origin, current = [
        CalculationRun(
            batch_id=batch.id,
            calculation_type="preventive_status",
            status="published",
            rules_version="QA",
            operations_cutoff_at=now,
            published_at=now,
        )
        for _ in range(2)
    ]
    session.add_all([origin, current])
    session.flush()
    session.add(
        CalculationProductReference(
            calculation_run_id=current.id,
            product="analysis",
            source_run_id=origin.id,
            signature="QA",
        )
    )
    start = date(2026, 1, 1)
    session.add_all(
        DerivedAnalysisMovement(
            calculation_run_id=origin.id,
            batch_id=batch.id,
            movement_date=start + timedelta(days=day + index),
            movement_month="2026-01",
            work_order="QA",
            padron=padron,
            family=family,
            code="FILTRO.N",
            description="QA",
            quantity=1,
            movement_count=1,
            component="FILTRO",
            system=system,
            currency="",
        )
        for index, (padron, family, system) in enumerate([("100", "A", "MOTOR"), ("200", "", "")])
        for day in range(20)
    )
    session.flush()
    execute = session.execute
    counts = []

    def count_rows(statement, *args, **kwargs):
        result = execute(statement, *args, **kwargs)
        if not statement.is_select or DerivedAnalysisMovement.__tablename__ not in str(statement):
            return result
        rows = result.all()
        counts.append(len(rows))
        return iter(rows)

    with patch.object(session, "execute", count_rows):
        assert prepare_group(session, current, "analysis") == 2
    options = session.get(PublishedQueryData, (current.id, "analysis-options", "")).payload
    assert options == {
        "families": ["A"],
        "systems": ["MOTOR"],
        "components": ["FILTRO"],
        "padrones": ["100", "200"],
        "min_date": "2026-01-01",
        "max_date": "2026-01-21",
    }
    components = session.get(PublishedQueryData, (current.id, "analysis-components", "")).payload
    assert components == {"items": [{"component": "FILTRO", "system": "MOTOR"}]}
    assert counts == [expected_rows]
