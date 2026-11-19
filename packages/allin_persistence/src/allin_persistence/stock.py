"""Schedule fixed stock/demand pairs without changing running jobs or business data."""

import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from allin_contracts.sites import VERSION as SITE_VERSION
from allin_core.compatibility import VERSION as COMPATIBILITY_VERSION
from allin_core.stock import VERSION
from sqlalchemy import select, text

from allin_persistence.models import CalculationRun, RecalculationJob
from allin_persistence.office_models import StockSnapshot
from allin_persistence.performance_models import CalculationInputSnapshot
from allin_persistence.products import product_run_id


def content_digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def coverage_signature(session, snapshot_id, preventive_id):
    """Read only the small manifest, including for old preventive publications."""
    from allin_persistence.performance_models import PublishedQueryData

    marker = session.get(PublishedQueryData, (preventive_id, "stock-coverage-inputs", ""))
    return content_digest(
        [
            "coverage-v3-shared-review",
            VERSION,
            SITE_VERSION,
            COMPATIBILITY_VERSION,
            str(snapshot_id),
            marker.payload if marker else str(preventive_id),
        ]
    )


def stock_origin(session, identity):
    return product_run_id(session, identity, "stock_coverage")


def enqueue_stock(session, stock_id=None, *, preventive=None):
    if session.bind.dialect.name == "postgresql":
        session.execute(text("SELECT pg_advisory_xact_lock(856710325)"))
    stock = (
        session.get(StockSnapshot, stock_id)
        if stock_id
        else session.scalar(
            select(StockSnapshot)
            .order_by(
                StockSnapshot.captured_at.desc(), StockSnapshot.created_at.desc(), StockSnapshot.id
            )
            .limit(1)
        )
    )
    if not stock:
        return None
    run = preventive or session.scalar(
        select(CalculationRun)
        .where(
            CalculationRun.calculation_type == "preventive_status",
            CalculationRun.status == "published",
        )
        .order_by(CalculationRun.published_at.desc(), CalculationRun.id)
        .limit(1)
    )
    if not stock or not run:
        return None
    signature = coverage_signature(session, stock.id, run.id)
    key = f"stock:{signature}:{run.id}"
    if session.scalar(
        select(RecalculationJob.id).where(RecalculationJob.coalesce_key == key).limit(1)
    ):
        return None
    # The snapshot's source capture has an audited actor; reuse that identity.
    from allin_persistence.models import Actor
    from allin_persistence.office_models import SourceCapture

    capture = session.get(SourceCapture, stock.capture_id)
    actor_id = UUID("00000000-0000-0000-0000-000000000002")
    if session.get(Actor, actor_id) is None:
        actor_id = session.scalar(select(Actor.id).order_by(Actor.created_at).limit(1))
    if capture.job_id:
        from allin_persistence.models import ExcelImportJob

        actor_id = session.get(ExcelImportJob, capture.job_id).requested_by
    job = RecalculationJob(
        id=uuid4(),
        batch_id=run.batch_id,
        requested_batch_id=run.batch_id,
        target_mode="pinned",
        job_type="stock_coverage",
        status="pending",
        requested_by=actor_id,
        coalesce_key=key,
        trigger_entity_type="stock_pair",
        trigger_entity_id=f"{stock.id}:{run.id}",
        requested_at=datetime.now(UTC),
    )
    session.add(job)
    return job


def stock_publication(session, identity):
    run = session.get(CalculationRun, identity)
    if (
        not run
        or run.status != "published"
        or run.calculation_type != "stock_coverage"
        or not run.published_at
    ):
        return None
    snapshot = session.get(CalculationInputSnapshot, identity)
    return (run, snapshot.payload) if snapshot else None
