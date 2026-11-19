import json
from uuid import UUID

from allin_imports.capture_policy import automatic_sources
from allin_persistence import AuditEvent, ExcelImportJob
from allin_persistence.office_models import SourceCapture
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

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


@router.get("/sources")
def sources(request: Request):
    # Public freshness has no file paths, receipts, credentials or operational payloads.
    result = []
    bridge = get_settings().allin_shared_root / "bridge/bridge-status.json"
    try:
        bridge_status = json.loads(bridge.read_text("utf-8"))
    except (OSError, ValueError):
        bridge_status = {}
    with get_session_factory()() as db:
        for source in automatic_sources(get_settings().allin_shared_root):
            latest = db.scalar(
                select(SourceCapture)
                .where(SourceCapture.source == source)
                .order_by(SourceCapture.captured_at.desc())
                .limit(1)
            )
            success = db.scalar(
                select(SourceCapture)
                .where(
                    SourceCapture.source == source,
                    SourceCapture.status.in_(["published", "stored"]),
                )
                .order_by(SourceCapture.captured_at.desc())
                .limit(1)
            )
            status = latest.status if latest else "pending"
            if bridge_status.get(source, {}).get("status") == "pending":
                status = "source_pending"
            result.append(
                {
                    "source": source,
                    "status": status,
                    "target_day": latest.target_day if latest else None,
                    "captured_at": latest.captured_at if latest else None,
                    "loaded_at": latest.loaded_at if latest else None,
                    "published_at": success.published_at if success else None,
                    "last_success_day": success.target_day if success else None,
                }
            )
    return result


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
