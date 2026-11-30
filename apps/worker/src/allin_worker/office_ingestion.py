"""Consume immutable bridge packets and reuse the existing review/publication pipeline."""

import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from allin_imports.capture_policy import automatic_sources, bridge_status
from allin_imports.captures import STOCK_HEADERS, CaptureManifest, sha256, stock_rows, verify_packet
from allin_imports.upload import job_directory
from allin_persistence import Actor, AuditEvent, ExcelImportJob
from allin_persistence.office_models import SourceCapture, StockRow, StockSnapshot
from allin_persistence.publications import latest_batch
from allin_persistence.stock import enqueue_stock
from sqlalchemy import and_, insert, or_, select

from allin_worker.calculate_preventivos import worker_resources
from allin_worker.capacity import check_capacity
from allin_worker.worker_lock import worker_lock

SYSTEM_ACTOR = UUID("00000000-0000-0000-0000-000000000002")
DAILY_SOURCES = ("kilometraje", "salidas")


def _ensure_system_actor(db):
    if db.get(Actor, SYSTEM_ACTOR) is None:
        db.add(Actor(id=SYSTEM_ACTOR, display_name="Actualizacion diaria appAllin"))
        db.flush()


def ingest_packet(db, folder: Path):
    manifest = verify_packet(folder)
    existing = db.scalar(select(SourceCapture).where(SourceCapture.identity == manifest.identity))
    if existing:
        return existing
    _ensure_system_actor(db)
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
        enqueue_stock(db, stock_id=snapshot.id)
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


def _captures_to_sync(db):
    capture, job = SourceCapture, ExcelImportJob
    return db.execute(
        select(capture, job)
        .join(job, job.id == capture.job_id)
        .where(
            or_(
                job.status == "ready",
                and_(
                    job.status.in_(("completed", "unchanged")),
                    or_(
                        capture.status != "published",
                        capture.loaded_at.is_(None),
                        capture.published_at.is_distinct_from(job.completed_at),
                    ),
                ),
                and_(
                    job.status.in_(("failed", "cancelled")),
                    or_(
                        capture.status != "review_required",
                        capture.error.is_distinct_from(job.error_message),
                    ),
                ),
                and_(job.status == "importing", capture.status != "loading"),
            )
        )
    )


def _synchronize(db):
    published = False
    for capture, job in _captures_to_sync(db):
        if job.status == "ready":
            if job.report.get("warnings") or job.report.get("errors"):
                capture.status = "review_required"
            else:
                job.status = "approved"
                job.confirmed_at = datetime.now(UTC)
                capture.status = "queued"
        elif job.status in {"completed", "unchanged"}:
            published |= capture.status != "published"
            capture.status = "published"
            capture.loaded_at = capture.loaded_at or job.completed_at
            capture.published_at = job.completed_at
        elif job.status in {"failed", "cancelled"}:
            capture.status = "review_required"
            capture.error = job.error_message
        elif job.status == "importing":
            capture.status = "loading"
    return published


def _quarantine_packet(shared, folder, error):
    # Preserve evidence; one corrupt packet must not starve other jobs.
    quarantine = shared / "bridge/quarantine"
    quarantine.mkdir(exist_ok=True)
    if folder.is_symlink() or folder.resolve().parent != (shared / "bridge/inbox").resolve():
        raise ValueError("Bandeja fuera de la ruta autorizada.") from None
    report = {
        "identity": folder.name,
        "error_type": type(error).__name__,
        "detected_at": datetime.now(UTC).isoformat(),
    }
    destination = quarantine / (folder.name + "-" + uuid4().hex)
    folder.rename(destination)
    (destination / "rejection.json").write_text(json.dumps(report), "utf-8")


def _ingest_inbox(db, shared, enabled):
    for folder in sorted((shared / "bridge/inbox").glob("[a-f0-9]" * 64)):
        if db.scalar(select(SourceCapture.id).where(SourceCapture.identity == folder.name)):
            continue
        # Keep space for a new complete publication, plus a local recovery copy.
        if not check_capacity(db, shared, operational=True):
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
            _quarantine_packet(shared, folder, error)
    return True


def _verified_daily_pair(db, shared, enabled):
    if not set(DAILY_SOURCES).issubset(enabled):
        return ()
    statuses = bridge_status(shared)
    target = datetime.now(ZoneInfo("America/Lima")).date() - timedelta(days=1)
    pair = []
    for source in DAILY_SOURCES:
        status = statuses.get(source, {})
        if status.get("status") != "verified" or status.get("target_day") != str(target):
            return ()
        capture = db.scalar(
            select(SourceCapture).where(
                SourceCapture.identity == status.get("identity"),
                SourceCapture.source == source,
                SourceCapture.target_day == target,
            )
        )
        if not capture or capture.status not in {"verified", "published"}:
            return ()
        pair.append(capture)
    return () if all(capture.status == "published" for capture in pair) else pair


def _create_daily_review(db, source_root, base_id, pair):
    _ensure_system_actor(db)
    job_id = uuid4()
    folder = job_directory(source_root, job_id)
    folder.mkdir(parents=True)
    files = {}
    for capture in pair:
        packet = Path(capture.packet_path)
        manifest = verify_packet(packet)
        shutil.copyfile(packet / manifest.file_name, folder / manifest.file_name)
        files[manifest.file_name] = {
            "sha256": manifest.sha256,
            "size_bytes": manifest.size_bytes,
        }
    db.add(
        ExcelImportJob(
            id=job_id,
            base_batch_id=base_id,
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


def _enqueue_daily_pair(db, shared, source_root, pair):
    if db.scalar(
        select(ExcelImportJob.id)
        .where(ExcelImportJob.status.in_(("queued", "validating", "approved", "importing")))
        .limit(1)
    ):
        return False
    base = latest_batch(db)
    if base is None or not check_capacity(db, shared, operational=True):
        return False
    _create_daily_review(db, source_root, base.id, pair)
    db.commit()
    return True


def process_office_ingestion(database_url: str, shared: Path, source_root: Path) -> bool:
    if (shared / "maintenance.json").exists():
        return False
    enabled = automatic_sources(shared)
    engine, factory = worker_resources(database_url)
    with worker_lock(engine) as acquired:
        if not acquired:
            return False
        with factory() as db:
            if _synchronize(db):
                check_capacity(db, shared, operational=True)
            db.commit()
            if not _ingest_inbox(db, shared, enabled):
                return False
            pair = _verified_daily_pair(db, shared, enabled)
            return bool(pair) and _enqueue_daily_pair(db, shared, source_root, pair)
