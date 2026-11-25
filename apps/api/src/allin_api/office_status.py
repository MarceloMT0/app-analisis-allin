import json
from uuid import UUID

from allin_imports.capture_policy import automatic_sources, bridge_status
from allin_persistence import AuditEvent, ExcelImportJob
from allin_persistence.office_models import SourceCapture
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import literal, select, union_all

from allin_api.config import get_settings
from allin_api.database import get_session_factory

router = APIRouter(prefix="/system", tags=["office"])


@router.get("/capacity")
def capacity(request: Request):
    who = getattr(request.state, "identity", None)
    if get_settings().allin_auth_enabled and (not who or who["role"] != "admin"):
        raise HTTPException(403)
    try:
        return json.loads((get_settings().allin_shared_root / "capacity.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {"status": "not_measured"}


@router.get("/version")
def version():
    settings = get_settings()
    return {
        "version": settings.allin_version,
        "maintenance": (settings.allin_shared_root / "maintenance.json").exists(),
    }


def _most_recent_capture(source, successful):
    query = select(
        SourceCapture.source,
        literal(successful).label("successful"),
        SourceCapture.status,
        SourceCapture.target_day,
        SourceCapture.captured_at,
        SourceCapture.loaded_at,
        SourceCapture.published_at,
    ).where(SourceCapture.source == source)
    if successful:
        query = query.where(SourceCapture.status.in_(["published", "stored"]))
    latest = query.order_by(SourceCapture.captured_at.desc(), SourceCapture.id).limit(1)
    return select(latest.subquery())


def _capture_summary(source, bridge, captures):
    latest = captures.get((source, False), {})
    success = captures.get((source, True), {})
    status = latest.get("status", "pending")
    if bridge.get("status") == "pending":
        status = "source_pending"
    return {
        "source": source,
        "status": status,
        "target_day": latest.get("target_day"),
        "captured_at": latest.get("captured_at"),
        "loaded_at": latest.get("loaded_at"),
        "published_at": success.get("published_at"),
        "last_success_day": success.get("target_day"),
    }


@router.get("/sources")
def sources():
    shared = get_settings().allin_shared_root
    enabled = automatic_sources(shared)
    if not enabled:
        return []
    statuses = bridge_status(shared)
    selections = [
        _most_recent_capture(source, successful)
        for source in enabled
        for successful in (False, True)
    ]
    with get_session_factory()() as db:
        rows = db.execute(union_all(*selections)).mappings()
        captures = {(row["source"], row["successful"]): row for row in rows}
    return [_capture_summary(source, statuses.get(source, {}), captures) for source in enabled]


@router.get("/ingestions")
def ingestions(request: Request):
    who = getattr(request.state, "identity", None)
    if get_settings().allin_auth_enabled and (not who or who["role"] != "admin"):
        raise HTTPException(403)
    with get_session_factory()() as db:
        rows = db.scalars(
            select(SourceCapture).order_by(SourceCapture.captured_at.desc()).limit(100)
        )
        return [
            {
                "id": str(row.id),
                "source": row.source,
                "status": row.status,
                "target_day": row.target_day,
                "error": row.error,
                "job_id": str(row.job_id) if row.job_id else None,
            }
            for row in rows
        ]


@router.post("/ingestions/{capture_id}/retry")
def retry_ingestion(capture_id: UUID, request: Request):
    from allin_api.routes.preventivos import _ensure_actor

    with get_session_factory()() as db:
        db.info["actor_id"] = getattr(request.state, "actor_id", None)
        capture = db.get(SourceCapture, capture_id)
        if not capture or capture.status != "review_required" or not capture.job_id:
            raise HTTPException(409, "Esta captura no admite un reintento.")
        job = db.get(ExcelImportJob, capture.job_id)
        if job.status not in {"failed", "cancelled"}:
            raise HTTPException(409, "Revisa y confirma las advertencias en Importaciones.")
        related = list(db.scalars(select(SourceCapture).where(SourceCapture.job_id == job.id)))
        for row in related:
            row.status, row.job_id, row.error = "verified", None, None
        actor = _ensure_actor(db)
        db.add(
            AuditEvent(
                actor_id=actor.id,
                entity_type="source_capture",
                entity_id=str(capture_id),
                action="ingestion_retry",
                new_values={"previous_job": str(job.id)},
            )
        )
        db.commit()
    return {"ok": True}
