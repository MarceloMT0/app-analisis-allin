"""Durable, restart-safe review and publication of user-uploaded source snapshots."""

import logging
import shutil
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from allin_imports import build_batch_manifest, load_and_verify_batch_manifest
from allin_imports.prepared_rows import VERSION as READER_VERSION
from allin_imports.source_specs import PREVENTIVOS_SOURCE_SPECS
from allin_imports.upload import inspect_sources, job_directory
from allin_persistence import (
    AuditEvent,
    ExcelImportJob,
    ImportBatch,
    ImportedOdometerReading,
    ImportedSourceRow,
)
from sqlalchemy import func, select, text, update

from allin_worker.calculate_preventivos import calculate_preventivos, worker_resources
from allin_worker.import_batch import import_batch

logger = logging.getLogger("allin.worker.performance")


def _latest_id(session):
    return session.scalar(
        select(ImportBatch.id)
        .where(ImportBatch.status == "published")
        .order_by(ImportBatch.published_at.desc())
        .limit(1)
    )


def _review(session, job: ExcelImportJob, folder: Path) -> None:
    if job.selected_files == ["stock.xlsx"]:
        from allin_worker.stock_import import review_stock

        review_stock(session, job, folder)
        return
    if _latest_id(session) != job.base_batch_id:
        raise ValueError("La base de la app cambio. Carga los archivos de nuevo.")
    base = session.get(ImportBatch, job.base_batch_id) if job.base_batch_id else None
    previous_counts = {}
    previous_manifest = None
    if base:
        base_dir = Path(base.source_path)
        previous_manifest = load_and_verify_batch_manifest(base_dir)
        for file in previous_manifest.files:
            if file.file_name not in job.selected_files:
                destination = folder / file.file_name
                if destination.is_symlink():
                    raise ValueError("Ruta de archivo no permitida.")
                shutil.copyfile(base_dir / file.file_name, destination)
        previous_counts = dict(
            session.execute(
                select(ImportedSourceRow.source_alias, func.count())
                .where(ImportedSourceRow.batch_id == base.id)
                .group_by(ImportedSourceRow.source_alias)
            ).all()
        )
    manifest = build_batch_manifest(folder)
    for fingerprint in manifest.files:
        if fingerprint.file_name in job.selected_files:
            uploaded = job.uploaded_files[fingerprint.file_name]
            if (
                uploaded["sha256"] != fingerprint.sha256
                or uploaded["size_bytes"] != fingerprint.size_bytes
            ):
                raise ValueError("Un archivo cambio despues de cargarlo. Inicia otra importacion.")
    manifest_path = folder / "manifest.json"
    if manifest_path.is_symlink():
        raise ValueError("Ruta de manifiesto no permitida.")
    manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    report = {
        "base_batch_key": base.batch_key if base else None,
        "files": [
            {
                "file_name": item.file_name,
                "sha256": item.sha256,
                "origin": "uploaded" if item.file_name in job.selected_files else "previous",
            }
            for item in manifest.files
        ],
    }
    if previous_manifest and manifest.files == previous_manifest.files:
        job.report = {**report, "tables": [], "errors": [], "warnings": []}
        job.status = "unchanged"
        job.completed_at = datetime.now(UTC)
        return
    previous_report = None
    if base and base.manifest.get("reader_version") == READER_VERSION:
        previous_report = session.scalar(
            select(ExcelImportJob.report)
            .where(
                ExcelImportJob.result_batch_id == base.id,
                ExcelImportJob.status == "completed",
            )
            .order_by(ExcelImportJob.completed_at.desc())
            .limit(1)
        )
    current_files = {item.file_name: item.sha256 for item in manifest.files}
    previous_files = (
        {item.file_name: item.sha256 for item in previous_manifest.files}
        if previous_manifest
        else {}
    )
    unchanged_aliases = {
        spec.alias
        for spec in PREVENTIVOS_SOURCE_SPECS
        if current_files[spec.file_name] == previous_files.get(spec.file_name)
    }
    reused_tables = {
        table["source"]: table
        for table in (previous_report or {}).get("tables", [])
        if table["source"] in unchanged_aliases and not table["invalid_rows"]
    }
    prepared_hashes = {}
    daily_pair_changed = set(job.selected_files) == {
        "BD_SalidasERP.xlsx",
        "BD_Kilometraje_Allin.xlsx",
    } and all(current_files[name] != previous_files.get(name) for name in job.selected_files)
    report.update(
        inspect_sources(
            folder,
            previous_counts,
            fingerprints=current_files,
            prepared_hashes=prepared_hashes,
            reused_tables=reused_tables,
            reused_sites=(previous_report or {}).get("sites"),
            parallel_daily=daily_pair_changed,
        )
    )
    report["_prepared_rows"] = prepared_hashes
    if base:
        old_km = session.scalar(
            select(func.max(ImportedOdometerReading.reading_date)).where(
                ImportedOdometerReading.batch_id == base.id
            )
        )
        old_salidas = session.scalar(
            select(func.max(ImportedSourceRow.payload["Fecha Movimiento"].as_string())).where(
                ImportedSourceRow.batch_id == base.id, ImportedSourceRow.source_alias == "Salidas"
            )
        )
        old_dates = {
            "Kilometraje": str(old_km) if old_km else None,
            "Salidas": old_salidas[:10] if old_salidas else None,
        }
        for table in report["tables"]:
            before = old_dates.get(table["source"])
            table["previous_last_valid_date"] = before
            if before and table["last_valid_date"] and table["last_valid_date"] < before:
                report["warnings"].append(
                    f"{table['source']}: la ultima fecha retrocede desde {before}."
                )
    job.report = report
    job.status = "failed" if report["errors"] else "ready"
    if report["errors"]:
        job.error_message = (
            "Corrige las filas indicadas en Excel y vuelve a cargarlo. No se aplico ningun cambio."
        )
        job.completed_at = datetime.now(UTC)


def _publish(database_url: str, session, job: ExcelImportJob, folder: Path) -> None:
    if job.selected_files == ["stock.xlsx"]:
        from allin_worker.stock_import import publish_stock

        publish_stock(session, job, folder)
        return
    existing = session.scalar(select(ImportBatch).where(ImportBatch.batch_key == folder.name))
    if existing and existing.status == "published":
        # The process can exit after atomic publication and before updating the job.
        job.result_batch_id = existing.id
    else:
        if _latest_id(session) != job.base_batch_id:
            raise ValueError("La base cambio despues de la revision. Inicia otra importacion.")
        manifest = load_and_verify_batch_manifest(folder)
        expected = {file["file_name"]: file["sha256"] for file in job.report["files"]}
        if {file.file_name: file.sha256 for file in manifest.files} != expected:
            raise ValueError("Los archivos cambiaron despues de la revision. No se importaron.")
        if existing and existing.status == "importing":
            # Exclusive worker lock guarantees its previous transaction no longer runs.
            existing.status = "failed"
            session.commit()
        import_started = perf_counter()
        result = import_batch(
            folder,
            database_url,
            publish=False,
            prepared_hashes=job.report.get("_prepared_rows"),
            base_batch_id=job.base_batch_id,
        )
        logger.info(
            "excel_job=%s stage=import ms=%.2f rows=%s",
            job.id,
            (perf_counter() - import_started) * 1000,
            result.total_rows,
        )
        job.result_batch_id = result.batch_id
        from allin_worker.office_ingestion import SYSTEM_ACTOR

        if job.requested_by == SYSTEM_ACTOR:
            from allin_persistence.office_models import SourceCapture

            session.execute(
                update(SourceCapture)
                .where(SourceCapture.job_id == job.id)
                .values(status="loaded", loaded_at=datetime.now(UTC))
            )
        session.commit()
        calculate_preventivos(database_url, result.batch_id)
    job.status = "completed"
    job.completed_at = datetime.now(UTC)
    from allin_persistence.compatibility import enqueue

    enqueue(session, job.result_batch_id, job.requested_by, "excel_import", job.id)


def process_next_excel_import(database_url: str, root: Path) -> bool:
    engine, _ = worker_resources(database_url)
    try:
        with engine.connect() as guard:
            postgres = guard.dialect.name == "postgresql"
            if postgres and not guard.scalar(text("SELECT pg_try_advisory_lock(856710321)")):
                return False
            try:
                return _process_locked(database_url, root, engine)
            finally:
                if postgres:
                    guard.execute(text("SELECT pg_advisory_unlock(856710321)"))
    finally:
        pass


def _process_locked(database_url, root, engine) -> bool:
    _, factory = worker_resources(database_url)
    with factory() as session:
        session.execute(
            update(ExcelImportJob)
            .where(ExcelImportJob.status == "validating")
            .values(status="queued")
        )
        session.execute(
            update(ExcelImportJob)
            .where(ExcelImportJob.status == "importing")
            .values(status="approved")
        )
        session.commit()
        job = session.scalar(
            select(ExcelImportJob)
            .where(ExcelImportJob.status.in_(["queued", "approved"]))
            .order_by(ExcelImportJob.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if job is None:
            return False
        reviewing = job.status == "queued"
        job.status = "validating" if reviewing else "importing"
        session.commit()
        try:
            folder = job_directory(root, job.id)
            if reviewing:
                started = perf_counter()
                _review(session, job, folder)
                logger.info(
                    "excel_job=%s stage=review ms=%.2f status=%s tables=%s",
                    job.id,
                    (perf_counter() - started) * 1000,
                    job.status,
                    len(job.report.get("tables", [])),
                )
            else:
                _publish(database_url, session, job, folder)
            session.add(
                AuditEvent(
                    actor_id=job.requested_by,
                    entity_type="excel_import",
                    entity_id=str(job.id),
                    action=f"upload_{job.status}",
                    new_values={
                        "result_batch_id": str(job.result_batch_id) if job.result_batch_id else None
                    },
                )
            )
            session.commit()
        except Exception as exc:
            session.rollback()
            job.status = "failed"
            # Database exception strings can contain source payloads; never show them.
            job.error_message = (
                str(exc)[:1000]
                if isinstance(exc, ValueError)
                else (
                    f"No se completo la importacion ({type(exc).__name__}). "
                    "Se conserva la ultima version publicada. "
                    "Revisa los archivos e intentalo de nuevo."
                )
            )
            job.completed_at = datetime.now(UTC)
            session.add(
                AuditEvent(
                    actor_id=job.requested_by,
                    entity_type="excel_import",
                    entity_id=str(job.id),
                    action="upload_failed",
                    new_values={"error_type": type(exc).__name__},
                )
            )
            session.commit()
        return True
