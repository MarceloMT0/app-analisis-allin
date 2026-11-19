"""Consume immutable bridge packets and reuse the existing review/publication pipeline."""

import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from allin_imports.capture_policy import automatic_sources
from allin_imports.captures import STOCK_HEADERS, CaptureManifest, sha256, stock_rows, verify_packet
from allin_imports.upload import job_directory
from allin_persistence import Actor, AuditEvent, ExcelImportJob, ImportBatch
from allin_persistence.office_models import SourceCapture, StockRow, StockSnapshot
from sqlalchemy import insert, select, text

from allin_worker.calculate_preventivos import worker_resources
from allin_worker.capacity import check_capacity

SYSTEM_ACTOR = UUID("00000000-0000-0000-0000-000000000002")


def ingest_packet(db, folder: Path):
    manifest = verify_packet(folder)
    existing = db.scalar(select(SourceCapture).where(SourceCapture.identity == manifest.identity))
    if existing:
        return existing
    if db.get(Actor, SYSTEM_ACTOR) is None:
        db.add(Actor(id=SYSTEM_ACTOR, display_name="Actualizacion diaria appAllin"))
        db.flush()
    capture = SourceCapture(
        identity=manifest.identity,
        source=manifest.source,
        target_day=manifest.target_day,
        captured_at=manifest.captured_at,
        manifest=manifest.model_dump(mode="json"),
        packet_path=str(folder),
        status="verified",
    )
    db.add(capture)
    db.flush()
    if manifest.source == "stock":
        snapshot = StockSnapshot(
            capture_id=capture.id,
            captured_at=manifest.captured_at,
            row_count=manifest.row_count,
            original_sha256=manifest.sha256,
            headers=list(STOCK_HEADERS),
        )
        db.add(snapshot)
        db.flush()
        buffer = []
        for number, amount, payload in stock_rows(folder / manifest.file_name):
            buffer.append(
                {
                    "snapshot_id": snapshot.id,
                    "row_number": number,
                    "quantity": amount,
                    "payload": payload,
                }
            )
            if len(buffer) >= 1000:
                db.execute(insert(StockRow), buffer)
                buffer = []
        if buffer:
            db.execute(insert(StockRow), buffer)
        if sha256(folder / manifest.file_name) != manifest.sha256:
            raise ValueError("El stock cambio durante la lectura; no se guardo la instantanea.")
        capture.status = "stored"
        capture.loaded_at = datetime.now(UTC)
    db.add(
        AuditEvent(
            actor_id=SYSTEM_ACTOR,
            entity_type="source_capture",
            entity_id=str(capture.id),
            action=f"capture_{capture.status}",
            new_values={
                "source": manifest.source,
                "sha256": manifest.sha256,
                "rows": manifest.row_count,
            },
        )
    )
    return capture


def _synchronize(db):
    published = False
    for capture in db.scalars(select(SourceCapture).where(SourceCapture.job_id.is_not(None))):
        job = db.get(ExcelImportJob, capture.job_id)
        if job.status == "ready":
            if job.report.get("warnings") or job.report.get("errors"):
                capture.status = "review_required"
            else:
                job.status = "approved"
                job.confirmed_at = datetime.now(UTC)
                capture.status = "queued"
        elif job.status in {"completed", "unchanged"}:
            published = published or capture.status != "published"
            capture.status = "published"
            capture.loaded_at = capture.loaded_at or job.completed_at
            capture.published_at = job.completed_at
        elif job.status in {"failed", "cancelled"}:
            capture.status = "review_required"
            capture.error = job.error_message
        elif job.status == "importing":
            capture.status = "loading"
    return published


def process_office_ingestion(database_url: str, shared: Path, source_root: Path) -> bool:
    if (shared / "maintenance.json").exists():
        return False
    enabled = automatic_sources(shared)
    engine, factory = worker_resources(database_url)
    with engine.connect() as guard:
        postgres = guard.dialect.name == "postgresql"
        if postgres and not guard.scalar(text("SELECT pg_try_advisory_lock(856710321)")):
            return False
        try:
            with factory() as db:
                if _synchronize(db):
                    check_capacity(db, shared)
                db.commit()
                for folder in sorted((shared / "bridge/inbox").glob("[a-f0-9]" * 64)):
                    if db.scalar(
                        select(SourceCapture.id).where(SourceCapture.identity == folder.name)
                    ):
                        continue
                    # Keep space for a new complete publication, plus a local recovery copy.
                    if not check_capacity(db, shared):
                        return False
                    try:
                        policy_manifest = CaptureManifest.model_validate_json(
                            (folder / "capture.json").read_text("utf-8")
                        )
                        if policy_manifest.source not in enabled:
                            continue
                        ingest_packet(db, folder)
                        db.commit()
                    except (ValueError, OSError) as error:
                        db.rollback()
                        # Preserve evidence; one corrupt packet must not starve other jobs.
                        quarantine = shared / "bridge/quarantine"
                        quarantine.mkdir(exist_ok=True)
                        if (
                            folder.is_symlink()
                            or folder.resolve().parent != (shared / "bridge/inbox").resolve()
                        ):
                            raise ValueError("Bandeja fuera de la ruta autorizada.") from None
                        report = {
                            "identity": folder.name,
                            "error_type": type(error).__name__,
                            "detected_at": datetime.now(UTC).isoformat(),
                        }
                        destination = quarantine / (folder.name + "-" + uuid4().hex)
                        folder.rename(destination)
                        (destination / "rejection.json").write_text(json.dumps(report), "utf-8")
                status_file = shared / "bridge/bridge-status.json"
                if not {"kilometraje", "salidas"}.issubset(enabled):
                    return False
                if not status_file.exists():
                    return False
                statuses = json.loads(status_file.read_text("utf-8"))
                target = datetime.now(ZoneInfo("America/Lima")).date() - timedelta(days=1)
                pair = []
                for source in ("kilometraje", "salidas"):
                    status = statuses.get(source, {})
                    if status.get("status") != "verified" or status.get("target_day") != str(
                        target
                    ):
                        return False
                    capture = db.scalar(
                        select(SourceCapture).where(
                            SourceCapture.identity == status.get("identity")
                        )
                    )
                    if not capture or capture.status not in {"verified", "published"}:
                        return False
                    pair.append(capture)
                if all(capture.status == "published" for capture in pair):
                    return False
                if db.scalar(
                    select(ExcelImportJob.id).where(
                        ExcelImportJob.status.in_(["queued", "validating", "approved", "importing"])
                    )
                ):
                    return False
                base = db.scalar(
                    select(ImportBatch)
                    .where(ImportBatch.status == "published")
                    .order_by(ImportBatch.published_at.desc())
                    .limit(1)
                )
                if not base:
                    return False
                if not check_capacity(db, shared):
                    return False
                if db.get(Actor, SYSTEM_ACTOR) is None:
                    db.add(Actor(id=SYSTEM_ACTOR, display_name="Actualizacion diaria appAllin"))
                    db.flush()
                job_id = uuid4()
                folder = job_directory(source_root, job_id)
                folder.mkdir(parents=True)
                files = {}
                for capture in pair:
                    manifest = verify_packet(Path(capture.packet_path))
                    shutil.copyfile(
                        Path(capture.packet_path) / manifest.file_name, folder / manifest.file_name
                    )
                    files[manifest.file_name] = {
                        "sha256": manifest.sha256,
                        "size_bytes": manifest.size_bytes,
                    }
                db.add(
                    ExcelImportJob(
                        id=job_id,
                        base_batch_id=base.id,
                        status="queued",
                        selected_files=list(files),
                        uploaded_files=files,
                        report={},
                        requested_by=SYSTEM_ACTOR,
                    )
                )
                db.flush()
                for capture in pair:
                    capture.job_id = job_id
                    capture.status = "queued"
                db.commit()
                return True
        finally:
            if postgres:
                guard.execute(text("SELECT pg_advisory_unlock(856710321)"))
