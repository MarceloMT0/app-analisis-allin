"""Small HTTP upload steps; parsing, import and calculation stay in the worker."""

import hashlib
from datetime import UTC, datetime
from uuid import UUID

from allin_imports.source_specs import PILOT_SOURCE_FILENAMES
from allin_imports.upload import MAX_FILE_BYTES, job_directory
from allin_persistence import AuditEvent, ExcelImportJob, ImportBatch
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from allin_api.config import get_settings
from allin_api.routes.preventivos import DatabaseSession, _ensure_actor

router = APIRouter(prefix="/preventivos/importaciones/excel", tags=["importaciones"])


class UploadCreate(BaseModel):
    selected_files: list[str] = Field(min_length=1, max_length=7)


class Approval(BaseModel):
    complete_sources: bool
    accept_warnings: bool = False


def _read(job: ExcelImportJob) -> dict:
    return {
        "id": job.id,
        "status": job.status,
        "selected_files": job.selected_files,
        "uploaded_files": list(job.uploaded_files),
        "report": job.report,
        "error_message": job.error_message,
        "created_at": job.created_at,
        "confirmed_at": job.confirmed_at,
        "completed_at": job.completed_at,
        "base_batch_id": job.base_batch_id,
        "result_batch_id": job.result_batch_id,
    }


def _job(session, job_id: UUID) -> ExcelImportJob:
    job = session.scalar(
        select(ExcelImportJob).where(ExcelImportJob.id == job_id).with_for_update()
    )
    if job is None:
        raise HTTPException(404, "Importacion no encontrada.")
    return job


def _base(session) -> ImportBatch | None:
    return session.scalar(
        select(ImportBatch)
        .where(ImportBatch.status == "published")
        .order_by(ImportBatch.published_at.desc())
        .limit(1)
    )


def _audit(session, job, action, values=None) -> None:
    session.add(
        AuditEvent(
            actor_id=job.requested_by,
            entity_type="excel_import",
            entity_id=str(job.id),
            action=action,
            new_values=values,
        )
    )


@router.get("")
def catalog(session: DatabaseSession) -> dict:
    jobs = session.scalars(
        select(ExcelImportJob).order_by(ExcelImportJob.created_at.desc()).limit(20)
    )
    return {
        "file_names": PILOT_SOURCE_FILENAMES,
        "max_file_bytes": MAX_FILE_BYTES,
        "jobs": [_read(job) for job in jobs],
    }


@router.post("", status_code=201)
def create_upload(payload: UploadCreate, session: DatabaseSession) -> dict:
    selected = payload.selected_files
    if len(set(selected)) != len(selected) or not set(selected) <= set(PILOT_SOURCE_FILENAMES):
        raise HTTPException(422, "Selecciona archivos XLSX con los nombres de las bases Allin.")
    actor = _ensure_actor(session)
    # Serialize creations for the single local actor, including multiple browser tabs.
    session.refresh(actor, with_for_update=True)
    active = session.scalar(
        select(ExcelImportJob)
        .where(
            ExcelImportJob.status.in_(
                ["receiving", "queued", "validating", "ready", "approved", "importing"]
            )
        )
        .limit(1)
    )
    if active:
        raise HTTPException(409, "Ya hay una importacion abierta. Revisala o descartala primero.")
    base = _base(session)
    if base is None and set(selected) != set(PILOT_SOURCE_FILENAMES):
        raise HTTPException(422, "La primera importacion necesita las siete bases XLSX.")
    job = ExcelImportJob(
        base_batch_id=base.id if base else None,
        selected_files=selected,
        requested_by=actor.id,
        status="receiving",
    )
    session.add(job)
    session.flush()
    job_directory(get_settings().allin_source_batch_root, job.id).mkdir(
        parents=True, exist_ok=False
    )
    _audit(session, job, "upload_created", {"selected_files": selected})
    session.commit()
    return _read(job)


@router.get("/{job_id}")
def get_upload(job_id: UUID, session: DatabaseSession) -> dict:
    return _read(_job(session, job_id))


@router.put("/{job_id}/archivos/{file_name}")
async def upload_file(
    job_id: UUID, file_name: str, request: Request, session: DatabaseSession
) -> dict:
    # Waiting for a concurrent upload's row lock must not block its body stream.
    job = await run_in_threadpool(_job, session, job_id)
    if job.status != "receiving":
        raise HTTPException(409, "Esta importacion ya no admite cambios de archivos.")
    if file_name not in job.selected_files or file_name not in PILOT_SOURCE_FILENAMES:
        raise HTTPException(422, "Nombre de archivo no permitido.")
    folder = job_directory(get_settings().allin_source_batch_root, job.id)
    destination = folder / file_name
    partial = folder / f"{file_name}.part"
    if destination.is_symlink() or partial.is_symlink():
        raise HTTPException(422, "Ruta de archivo no permitida.")
    digest = hashlib.sha256()
    size = 0
    try:
        with partial.open("wb") as stream:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_FILE_BYTES:
                    raise HTTPException(413, "Cada Excel puede pesar como maximo 64 MB.")
                digest.update(chunk)
                stream.write(chunk)
        if size == 0:
            raise HTTPException(422, "El archivo esta vacio.")
        partial.replace(destination)
    finally:
        partial.unlink(missing_ok=True)
    job.uploaded_files = {
        **job.uploaded_files,
        file_name: {"sha256": digest.hexdigest(), "size_bytes": size},
    }
    session.commit()
    return _read(job)


@router.post("/{job_id}/validar")
def validate_upload(job_id: UUID, session: DatabaseSession) -> dict:
    job = _job(session, job_id)
    if job.status != "receiving":
        return _read(job)  # Safe retry after a lost response.
    if set(job.uploaded_files) != set(job.selected_files):
        raise HTTPException(422, "Todavia faltan archivos por cargar.")
    job.status = "queued"
    session.commit()
    return _read(job)


@router.post("/{job_id}/confirmar")
def confirm_upload(job_id: UUID, payload: Approval, session: DatabaseSession) -> dict:
    job = _job(session, job_id)
    if job.status in {"approved", "importing", "completed"}:
        return _read(job)
    if job.status != "ready":
        raise HTTPException(409, "Primero debe terminar la revision del Excel sin errores.")
    base = _base(session)
    if (base.id if base else None) != job.base_batch_id:
        raise HTTPException(
            409, "La base de la app cambio. Descarta esta revision y carga de nuevo."
        )
    if not payload.complete_sources or (job.report.get("warnings") and not payload.accept_warnings):
        raise HTTPException(422, "Confirma que son bases completas y revisa las advertencias.")
    job.status = "approved"
    job.confirmed_at = datetime.now(UTC)
    _audit(session, job, "upload_approved", payload.model_dump())
    session.commit()
    return _read(job)


@router.post("/{job_id}/descartar")
def cancel_upload(job_id: UUID, session: DatabaseSession) -> dict:
    job = _job(session, job_id)
    if job.status not in {"receiving", "queued", "ready", "cancelled"}:
        raise HTTPException(409, "No se puede descartar mientras se esta procesando.")
    job.status = "cancelled"
    job.completed_at = datetime.now(UTC)
    _audit(session, job, "upload_cancelled")
    session.commit()
    return _read(job)
