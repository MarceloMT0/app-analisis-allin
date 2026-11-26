"""Select the same current publication for status, reads and derived work."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from allin_persistence.models import CalculationRun, ImportBatch


def published_run(session: Session, identity: UUID, *kinds: str) -> CalculationRun | None:
    run = session.get(CalculationRun, identity)
    if run is None or run.status != "published" or run.published_at is None:
        return None
    return run if run.calculation_type in kinds else None


def latest_batch_statement():
    return (
        select(ImportBatch)
        .where(ImportBatch.status == "published")
        .order_by(ImportBatch.published_at.desc().nulls_last(), ImportBatch.id)
        .limit(1)
    )


def latest_batch(session: Session) -> ImportBatch | None:
    return session.scalar(latest_batch_statement())


def latest_run_statement(kind: str, batch_id: UUID | None = None):
    query = select(CalculationRun).where(
        CalculationRun.calculation_type == kind,
        CalculationRun.status == "published",
        CalculationRun.published_at.is_not(None),
    )
    if batch_id is not None:
        query = query.where(CalculationRun.batch_id == batch_id)
    return query.order_by(CalculationRun.published_at.desc(), CalculationRun.id).limit(1)


def latest_run(session: Session, kind: str, batch_id: UUID | None = None) -> CalculationRun | None:
    return session.scalar(latest_run_statement(kind, batch_id))
