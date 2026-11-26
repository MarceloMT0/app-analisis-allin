"""Durable, restart-safe review and publication of user-uploaded source snapshots."""

import logging
import shutil
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from allin_core import parse_excel_date
from allin_core.source_fingerprints import VERSION as SOURCE_VERSION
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
from allin_persistence.publications import latest_batch_statement
from sqlalchemy import Integer, case, cast, func, select, update

from allin_worker.calculate_preventivos import calculate_preventivos, worker_resources
from allin_worker.import_batch import import_batch
from allin_worker.worker_lock import worker_lock

logger = logging.getLogger("allin.worker.performance")


def _latest_id(session):
    return session.scalar(latest_batch_statement().with_only_columns(ImportBatch.id))


def _inherit_review_sources(session, base, selected_files, folder):
    if base is None:
        return None, {}
    base_dir = Path(base.source_path)
    previous_manifest = load_and_verify_batch_manifest(base_dir)
    for file in previous_manifest.files:
        if file.file_name not in selected_files:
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
    return previous_manifest, previous_counts


def _verified_review_manifest(folder, selected_files, uploaded_files):
    manifest = build_batch_manifest(folder)
    files = []
    for fingerprint in manifest.files:
        selected = fingerprint.file_name in selected_files
        if selected:
            uploaded = uploaded_files[fingerprint.file_name]
            if (
                uploaded["sha256"] != fingerprint.sha256
                or uploaded["size_bytes"] != fingerprint.size_bytes
            ):
                raise ValueError("Un archivo cambio despues de cargarlo. Inicia otra importacion.")
        files.append(
            {
                "file_name": fingerprint.file_name,
                "sha256": fingerprint.sha256,
                "origin": "uploaded" if selected else "previous",
            }
        )
    manifest_path = folder / "manifest.json"
    if manifest_path.is_symlink():
        raise ValueError("Ruta de manifiesto no permitida.")
    manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    return manifest, files


def _previous_review(session, base):
    if base is None or base.manifest.get("reader_version") != READER_VERSION:
        return {}
    previous = session.scalar(
        select(ExcelImportJob.report)
        .where(
            ExcelImportJob.result_batch_id == base.id,
            ExcelImportJob.status == "completed",
        )
        .order_by(ExcelImportJob.completed_at.desc())
        .limit(1)
    )
    return previous or {}


def _inspect_review(folder, selected_files, manifest, previous_manifest, counts, previous_report):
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
        for table in previous_report.get("tables", [])
        if table["source"] in unchanged_aliases and not table["invalid_rows"]
    }
    prepared_hashes = {}
    daily_pair_changed = set(selected_files) == {
        "BD_SalidasERP.xlsx",
        "BD_Kilometraje_Allin.xlsx",
    } and all(current_files[name] != previous_files.get(name) for name in selected_files)
    report = inspect_sources(
        folder,
        counts,
        fingerprints=current_files,
        prepared_hashes=prepared_hashes,
        reused_tables=reused_tables,
        reused_sites=previous_report.get("sites"),
        parallel_daily=daily_pair_changed,
    )
    report["_prepared_rows"] = prepared_hashes
    return report


def _legacy_sales_days(session, batch_id):
    payload = ImportedSourceRow.payload
    day = payload["Fecha Movimiento"]
    if session.get_bind().dialect.name == "sqlite":
        kind = func.json_type(payload, '$."Fecha Movimiento"')
        text, number = kind == "text", kind.in_(("integer", "real"))
        serial = cast(day.as_float(), Integer)
    else:
        kind = func.jsonb_typeof(day)
        text, number = kind == "string", kind == "number"
        serial = func.trunc(day.as_float())
    # Match the date parser's text prefix and truncate serials before transferring distinct days.
    statement = (
        select(case((text, func.substr(day.as_string(), 1, 10))), case((number, serial)))
        .where(ImportedSourceRow.batch_id == batch_id, ImportedSourceRow.source_alias == "Salidas")
        .distinct()
        .execution_options(yield_per=1000)
    )
    return session.execute(statement)


def _previous_sales_date(session, base):
    evidence = base.manifest.get("erp_sources")
    if isinstance(evidence, dict) and evidence.get("source_version") == SOURCE_VERSION:
        dates = evidence.get("dates")
        if isinstance(dates, dict):
            return max(dates, default=None)
    parsed = (
        parse_excel_date(text if text is not None else serial)
        for text, serial in _legacy_sales_days(session, base.id)
    )
    return max((day.isoformat() for day in parsed if day is not None), default=None)


def _compare_source_dates(session, base, report):
    if base is None:
        return
    old_km = session.scalar(
        select(func.max(ImportedOdometerReading.reading_date)).where(
            ImportedOdometerReading.batch_id == base.id
        )
    )
    old_dates = {
        "Kilometraje": str(old_km) if old_km else None,
        "Salidas": _previous_sales_date(session, base),
    }
    for table in report["tables"]:
        before = old_dates.get(table["source"])
        table["previous_last_valid_date"] = before
        if before and table["last_valid_date"] and table["last_valid_date"] < before:
            report["warnings"].append(
                f"{table['source']}: la ultima fecha retrocede desde {before}."
            )


def _review(session, job: ExcelImportJob, folder: Path) -> None:
    selected_files = job.selected_files
    if selected_files == ["stock.xlsx"]:
        from allin_worker.stock_import import review_stock

        review_stock(session, job, folder)
        return
    if _latest_id(session) != job.base_batch_id:
        raise ValueError("La base de la app cambio. Carga los archivos de nuevo.")
    base = session.get(ImportBatch, job.base_batch_id) if job.base_batch_id else None
    previous_manifest, previous_counts = _inherit_review_sources(
        session, base, selected_files, folder
    )
    manifest, files = _verified_review_manifest(folder, selected_files, job.uploaded_files)
    report = {"base_batch_key": base.batch_key if base else None, "files": files}
    if previous_manifest and manifest.files == previous_manifest.files:
        job.report = {**report, "tables": [], "errors": [], "warnings": []}
        job.status = "unchanged"
        job.completed_at = datetime.now(UTC)
        return
    report.update(
        _inspect_review(
            folder,
            selected_files,
            manifest,
            previous_manifest,
            previous_counts,
            _previous_review(session, base),
        )
    )
    _compare_source_dates(session, base, report)
    job.report = report
    if report["errors"]:
        job.status = "failed"
        job.error_message = (
            "Corrige las filas indicadas en Excel y vuelve a cargarlo. No se aplico ningun cambio."
        )
        job.completed_at = datetime.now(UTC)
    else:
        job.status = "ready"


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
    engine, factory = worker_resources(database_url)
    with worker_lock(engine) as acquired:
        if not acquired:
            return False
        return _process_locked(database_url, root, factory)


def _process_locked(database_url, root, factory) -> bool:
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
