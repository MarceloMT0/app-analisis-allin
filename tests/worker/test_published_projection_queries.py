from datetime import UTC, datetime
from unittest.mock import patch

from allin_persistence import Base, CalculationRun, DerivedProjectionSnapshot, ImportBatch
from allin_persistence.performance_models import CalculationProductReference
from allin_persistence.published_queries import (
    get_payload,
    prepare_publication,
    projection_query_origin,
    query_rows,
    unresolved_projection_need_ids,
)
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


def test_prepared_projection_uses_its_pinned_snapshot_and_only_its_requested_period():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            _verify_projection_query_origins(session)
    finally:
        engine.dispose()


def _verify_projection_query_origins(session):
    now = datetime.now(UTC)
    batch = ImportBatch(
        batch_key="QA",
        status="published",
        source_path="synthetic",
        source_created_at=now,
        manifest={},
    )
    session.add(batch)
    session.flush()
    origin, current, unprepared = [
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
    session.add_all([origin, current, unprepared])
    session.flush()
    vehicles = [
        {"padron": padron, "family": "QA", "within_horizon": within, "issues": issues, "lines": []}
        for padron, within, issues in [
            ("Upcoming", True, []),
            ("Review", True, ["MISSING_DATA"]),
            ("Outside", False, []),
        ]
    ]
    payload = {
        "cutoff_date": "2026-01-01",
        "horizon_days": 90,
        "vehicles": vehicles,
        "demand": [],
        "needs": [{"need_id": f"need-{index}"} for index in range(501)],
        "unresolved": [{"need_id": "full"}],
        "unresolved_periods": {
            "30": [{"need_id": "early"}],
            "60": [{"need_id": "middle"}],
            "90": [{"need_id": "full"}],
        },
    }
    session.add_all(
        [
            DerivedProjectionSnapshot(
                calculation_run_id=origin.id, batch_id=batch.id, horizon_days=90, payload=payload
            ),
            DerivedProjectionSnapshot(
                calculation_run_id=origin.id,
                batch_id=batch.id,
                horizon_days=30,
                payload={"vehicles": [], "demand": [], "horizon_days": 30},
            ),
            CalculationProductReference(
                calculation_run_id=current.id,
                product="projection",
                source_run_id=origin.id,
                signature="QA",
            ),
        ]
    )
    assert prepare_publication(session, origin)
    assert projection_query_origin(session, current.id) == origin.id
    before = get_payload(session, current.id, "projection-summary")
    assert before["horizon_days"] == 90
    assert before["upcoming_count"] == before["review_count"] == 1
    assert get_payload(session, current.id, "ready") is None
    assert {
        row.payload["padron"]
        for row in session.scalars(query_rows(current.id, "projection-vehicle"))
    } == {"Upcoming", "Review", "Outside"}

    batches = []
    execute = session.execute

    def record_projection_inserts(statement, params=None, **options):
        if isinstance(params, list) and params and params[0]["kind"].startswith("projection-"):
            batches.append(len(params))
        return execute(statement, params, **options)

    with patch.object(session, "execute", record_projection_inserts):
        assert prepare_publication(session, current)
    assert batches == [500, 8]
    assert projection_query_origin(session, current.id) == current.id
    assert get_payload(session, current.id, "projection-summary") == before
    assert unresolved_projection_need_ids(session, current.id, 30) == ["early"]
    assert unresolved_projection_need_ids(session, current.id, 60) == ["middle"]
    assert unresolved_projection_need_ids(session, current.id, 90) == ["full"]
    assert unresolved_projection_need_ids(session, current.id, 15) == []
    assert not prepare_publication(session, current)

    assert prepare_publication(session, unprepared)
    assert session.get(CalculationProductReference, (unprepared.id, "projection_queries")) is None
    assert get_payload(session, unprepared.id, "projection-summary") is None
