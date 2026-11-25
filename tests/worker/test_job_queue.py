from datetime import UTC, datetime
from uuid import uuid4

from allin_persistence import Actor, RecalculationJob
from allin_persistence.job_queue import defer_job
from allin_persistence.performance_models import RecalculationTrigger
from sqlalchemy import select
from test_compatibility_api import db as db


def test_unkeyed_job_waits_independently_of_other_pending_jobs(db):
    factory, _, batch_id = db
    with factory() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        running = RecalculationJob(
            batch_id=batch_id,
            job_type="operational_alerts",
            status="running",
            requested_by=actor.id,
            started_at=datetime.now(UTC),
        )
        unrelated = RecalculationJob(
            batch_id=batch_id,
            job_type=f"alert_sim:{uuid4()}",
            status="pending",
            requested_by=actor.id,
        )
        session.add_all([running, unrelated])
        session.commit()

        defer_job(session, running.id, "Fuentes pendientes")
        session.commit()

        assert running.status == "pending"
        assert running.started_at is None and running.not_before is not None
        assert running.completed_at is None
        assert unrelated.status == "pending" and unrelated.not_before is None
        assert session.scalars(select(RecalculationTrigger)).all() == []
