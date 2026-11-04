"""Transactional coalescing keeps every trigger and never changes a running job."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select, text

from allin_persistence.models import RecalculationJob
from allin_persistence.performance_models import RecalculationTrigger


def enqueue_job(session, batch_id, actor_id, job_type, kind, identity, *, pinned=False):
    mode = "pinned" if pinned else "live"
    key = f"{job_type}:{batch_id if pinned else 'live'}"
    if session.bind.dialect.name == "postgresql":
        session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": key})
    job = session.scalar(
        select(RecalculationJob)
        .where(RecalculationJob.coalesce_key == key, RecalculationJob.status == "pending")
        .with_for_update()
    )
    now = datetime.now(UTC)
    if job is None:
        job = RecalculationJob(
            id=uuid4(),
            batch_id=batch_id,
            requested_batch_id=batch_id,
            job_type=job_type,
            status="pending",
            coalesce_key=key,
            target_mode=mode,
            requested_at=now,
            last_requested_at=now,
            requested_by=actor_id,
            trigger_entity_type=kind,
            trigger_entity_id=str(identity),
            not_before=now if pinned else now + timedelta(seconds=2),
        )
        session.add(job)
        session.flush()
    else:
        first = (
            job.requested_at.replace(tzinfo=UTC)
            if job.requested_at.tzinfo is None
            else job.requested_at
        )
        job.last_requested_at = now
        job.not_before = (
            now if pinned else min(first + timedelta(seconds=10), now + timedelta(seconds=2))
        )
    session.add(
        RecalculationTrigger(
            id=uuid4(),
            job_id=job.id,
            batch_id=batch_id,
            actor_id=actor_id,
            entity_type=kind,
            entity_id=str(identity),
            requested_at=now,
        )
    )
    if job_type in {"preventive_status", "component_compatibility"}:
        from allin_persistence.operational_alerts import enqueue_alerts

        enqueue_alerts(session, batch_id, actor_id, "source_request", job.id, pinned=pinned)
    return job


def recover_interrupted_jobs(session):
    """Called only while holding the worker advisory lock.

    A newer pending request may already share a running job's key. Retain the
    interrupted job and its triggers, linking it to that newer request instead
    of violating the unique pending-key constraint.
    """
    running = list(
        session.scalars(
            select(RecalculationJob)
            .where(RecalculationJob.status == "running")
            .order_by(RecalculationJob.coalesce_key)
        )
    )
    for job in running:
        if job.coalesce_key and session.bind.dialect.name == "postgresql":
            session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": job.coalesce_key}
            )
        successor = (
            session.scalar(
                select(RecalculationJob)
                .where(
                    RecalculationJob.status == "pending",
                    RecalculationJob.coalesce_key == job.coalesce_key,
                )
                .with_for_update()
            )
            if job.coalesce_key
            else None
        )
        if successor:
            job.status = "failed"
            job.completed_at = datetime.now(UTC)
            job.error_message = "Interrumpido; solicitud recuperada en el trabajo " + str(
                successor.id
            )
            successor.not_before = datetime.now(UTC)
            session.add(
                RecalculationTrigger(
                    id=uuid4(),
                    job_id=successor.id,
                    batch_id=job.requested_batch_id or job.batch_id,
                    actor_id=job.requested_by,
                    entity_type="recovered_job",
                    entity_id=str(job.id),
                )
            )
        else:
            job.status = "pending"
            job.started_at = None
        session.flush()


def defer_job(session, job_id, reason):
    """Wait for dependencies without colliding with a newer coalesced request."""
    job = session.get(RecalculationJob, job_id)
    successor = session.scalar(
        select(RecalculationJob)
        .where(
            RecalculationJob.coalesce_key == job.coalesce_key, RecalculationJob.status == "pending"
        )
        .with_for_update()
    )
    if successor:
        job.status = "failed"
        job.completed_at = datetime.now(UTC)
        job.error_message = "Solicitud agrupada con " + str(successor.id) + ": " + reason
        session.add(
            RecalculationTrigger(
                id=uuid4(),
                job_id=successor.id,
                batch_id=job.requested_batch_id or job.batch_id,
                actor_id=job.requested_by,
                entity_type="deferred_job",
                entity_id=str(job.id),
            )
        )
    else:
        job.status = "pending"
        job.started_at = None
        job.not_before = datetime.now(UTC) + timedelta(seconds=5)
