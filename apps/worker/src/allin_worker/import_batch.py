from __future__ import annotations

from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from allin_core import (
    normalize_identifier,
    normalize_maintenance_type,
    parse_decimal,
    parse_excel_date,
)
from allin_core.source_fingerprints import source_value
from allin_imports import (
    PREVENTIVOS_SOURCE_SPECS,
    BatchManifest,
    load_and_verify_batch_manifest,
)
from allin_imports.prepared_rows import VERSION as READER_VERSION
from allin_imports.prepared_rows import read_source_index, reviewed_rows
from allin_persistence import (
    Actor,
    ImportBatch,
    ImportedMaintenance,
    ImportedOdometerReading,
    ImportedSourceRow,
    ImportedVehicle,
    ImportFile,
    build_engine,
    build_session_factory,
)
from allin_persistence.bulk_publication import copy_table_rows
from pydantic import BaseModel
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

INSERT_CHUNK_SIZE = 1_000
COPY_CHUNK_SIZE = 10_000


class ImportBatchResult(BaseModel):
    batch_id: UUID
    batch_key: str
    status: str
    total_rows: int
    rows_by_source: dict[str, int]


def _text(value: Any) -> str | None:
    normalized = normalize_identifier(value)
    return normalized or None


def _optional_int(value: Any) -> int | None:
    number = parse_decimal(value)
    return int(number) if number is not None else None


def _raw_row(batch_id: UUID, alias: str, row_number: int, values: dict[str, Any]):
    return {
        "batch_id": batch_id,
        "source_alias": alias,
        "source_row_number": row_number,
        "payload": {key: source_value(value) for key, value in values.items()},
    }


def _vehicle_row(batch_id: UUID, row_number: int, values: dict[str, Any]):
    padron = normalize_identifier(values.get("PADRON"))
    if not padron:
        return None
    return {
        "batch_id": batch_id,
        "source_row_number": row_number,
        "padron": padron,
        "plate": _text(values.get("PLACA")),
        "operational_status": _text(values.get("STATUS")),
        "family": _text(values.get("FAMILIA_BUS")),
        "brand": _text(values.get("MARCA_UNIDAD")),
        "manufacture_year": _optional_int(values.get("ANIO_FABRICACION")),
        "fuel": _text(values.get("COMBUSTIBLE")),
    }


def _odometer_row(batch_id: UUID, row_number: int, values: dict[str, Any]):
    padron = normalize_identifier(values.get("PADRON"))
    reading_date = parse_excel_date(values.get("FECHA"))
    distance = parse_decimal(values.get("RECORRIDO"))
    if not padron or reading_date is None or distance is None:
        return None
    return {
        "batch_id": batch_id,
        "source_row_number": row_number,
        "padron": padron,
        "reading_date": reading_date,
        "distance_km": distance,
    }


def _maintenance_row(batch_id: UUID, row_number: int, values: dict[str, Any]):
    padron = normalize_identifier(values.get("PADRON"))
    performed_on = parse_excel_date(values.get("FECHA_PREVENTIVO"))
    maintenance_type = normalize_maintenance_type(values.get("TIPO_PREVENTIVO"))
    if not padron or performed_on is None or not maintenance_type:
        return None
    return {
        "batch_id": batch_id,
        "source_row_number": row_number,
        "padron": padron,
        "performed_on": performed_on,
        "maintenance_type": maintenance_type,
        "work_order": _text(values.get("OT")),
        "notes": _text(values.get("OBSERVACION")),
    }


def _normalized_row(alias: str, batch_id: UUID, row_number: int, values: dict[str, Any]):
    if alias == "Flota":
        return ImportedVehicle, _vehicle_row(batch_id, row_number, values)
    if alias == "Kilometraje":
        return ImportedOdometerReading, _odometer_row(batch_id, row_number, values)
    if alias == "HistoricoPreventivo":
        return ImportedMaintenance, _maintenance_row(batch_id, row_number, values)
    return None, None


def _create_or_reopen_batch(
    session: Session,
    batch_dir: Path,
    manifest: BatchManifest,
) -> ImportBatch:
    existing = session.scalar(select(ImportBatch).where(ImportBatch.batch_key == manifest.batch_id))
    if existing is not None:
        recorded = {
            item["file_name"]: (item["sha256"].lower(), item["size_bytes"])
            for item in existing.manifest["files"]
        }
        received = {
            item.file_name: (item.sha256.lower(), item.size_bytes) for item in manifest.files
        }
        if recorded != received:
            raise ValueError(f"El identificador {manifest.batch_id} ya registra fuentes distintas.")
        if existing.status in {"published", "staged"}:
            return existing
        if existing.status == "importing":
            raise ValueError(f"El lote {manifest.batch_id} ya figura en proceso.")
        existing.status = "importing"
        existing.failed_at = None
        existing.error_message = None
        existing.row_count = 0
        session.execute(delete(ImportFile).where(ImportFile.batch_id == existing.id))
        batch = existing
    else:
        batch = ImportBatch(
            batch_key=manifest.batch_id,
            source_path=str(batch_dir),
            status="importing",
            source_created_at=manifest.created_at,
            manifest=manifest.model_dump(mode="json"),
        )
        session.add(batch)
        session.flush()

    for fingerprint in manifest.files:
        session.add(
            ImportFile(
                batch_id=batch.id,
                file_name=fingerprint.file_name,
                sha256=fingerprint.sha256,
                size_bytes=fingerprint.size_bytes,
            )
        )
    session.commit()
    return batch


def _write_source_rows(session, model, rows, *, use_copy):
    if use_copy:
        copy_table_rows(session, model.__table__, tuple(rows[0]), rows)
    else:
        session.execute(insert(model), rows)


def _import_sources(
    session: Session,
    batch: ImportBatch,
    batch_dir: Path,
    fingerprints,
    prepared_hashes,
    base_batch_id,
) -> dict[str, int]:
    rows_by_source: dict[str, int] = {}
    from allin_persistence.import_copy import copy_source

    base = session.get(ImportBatch, base_batch_id) if base_batch_id else None
    base_files = {}
    if base and base.manifest.get("reader_version") == READER_VERSION:
        base_files = {item["file_name"]: item["sha256"] for item in base.manifest["files"]}
    postgres = session.get_bind().dialect.name == "postgresql"
    for spec in PREVENTIVOS_SOURCE_SPECS:
        sha256 = fingerprints[spec.file_name]
        if base_files.get(spec.file_name) == sha256:
            rows_by_source[spec.alias] = copy_source(session, base.id, batch.id, spec.alias)
            continue
        use_copy = postgres and spec.alias in {"Salidas", "Kilometraje"}
        chunk_size = COPY_CHUNK_SIZE if use_copy else INSERT_CHUNK_SIZE
        count = 0
        with reviewed_rows(batch_dir, spec, sha256, prepared_hashes.get(spec.alias)) as (
            headers,
            rows,
        ):
            missing = sorted(set(spec.required_columns) - set(headers))
            if missing:
                raise ValueError(
                    f"{spec.file_name}/{spec.table_name}: faltan columnas {', '.join(missing)}."
                )

            raw_chunk: list[dict[str, Any]] = []
            normalized_chunks: dict[type[Any], list[dict[str, Any]]] = {}
            for row in rows:
                raw_chunk.append(_raw_row(batch.id, spec.alias, row.source_row_number, row.values))
                model, normalized = _normalized_row(
                    spec.alias, batch.id, row.source_row_number, row.values
                )
                if model is not None and normalized is not None:
                    normalized_chunks.setdefault(model, []).append(normalized)
                count += 1

                if len(raw_chunk) >= chunk_size:
                    _write_source_rows(session, ImportedSourceRow, raw_chunk, use_copy=use_copy)
                    raw_chunk = []
                for normalized_model, normalized_rows in tuple(normalized_chunks.items()):
                    if len(normalized_rows) >= chunk_size:
                        _write_source_rows(
                            session, normalized_model, normalized_rows, use_copy=use_copy
                        )
                        normalized_chunks[normalized_model] = []

            if raw_chunk:
                _write_source_rows(session, ImportedSourceRow, raw_chunk, use_copy=use_copy)
            for normalized_model, normalized_rows in normalized_chunks.items():
                if normalized_rows:
                    _write_source_rows(
                        session, normalized_model, normalized_rows, use_copy=use_copy
                    )
        rows_by_source[spec.alias] = count
    return rows_by_source


def _reuse_source_counts(session, batch, base_id, fingerprints):
    from allin_core.source_fingerprints import VERSION

    base = session.get(ImportBatch, base_id) if base_id else None
    prior = base.manifest.get("calculation_sources", {}) if base else {}
    if prior.get("version") != VERSION or base.manifest.get("reader_version") != READER_VERSION:
        return
    previous = {item["file_name"]: item["sha256"] for item in base.manifest["files"]}
    names = {
        spec.file_name
        for spec in PREVENTIVOS_SOURCE_SPECS
        if spec.alias in {"Kilometraje", "Flota"}
    }
    if any(fingerprints[name] != previous.get(name) for name in names):
        return
    erp = batch.manifest["erp_sources"]
    batch.manifest = {
        **batch.manifest,
        "calculation_sources": {
            "version": VERSION,
            "erp_digest": erp["digest"],
            "erp_operational_digest": erp["operational_digest"],
            "salidas_dates": erp["dates"],
            "km_dates": prior["km_dates"],
            "km_padrones": prior["km_padrones"],
        },
    }


def import_batch(
    batch_dir: Path,
    database_url: str,
    *,
    publish: bool = True,
    prepared_hashes=None,
    base_batch_id=None,
) -> ImportBatchResult:
    batch_dir = batch_dir.resolve(strict=True)
    manifest = load_and_verify_batch_manifest(batch_dir)
    engine = build_engine(database_url)

    with ExitStack() as resources:
        resources.callback(engine.dispose)
        session = resources.enter_context(build_session_factory(engine)())
        batch = _create_or_reopen_batch(session, batch_dir, manifest)
        if batch.status in {"published", "staged"}:
            return ImportBatchResult(
                batch_id=batch.id,
                batch_key=batch.batch_key,
                status=batch.status,
                total_rows=batch.row_count,
                rows_by_source={},
            )

        try:
            fingerprints = {item.file_name: item.sha256 for item in manifest.files}
            rows_by_source = _import_sources(
                session,
                batch,
                batch_dir,
                fingerprints,
                prepared_hashes or {},
                base_batch_id,
            )
            batch.manifest = {**batch.manifest, "reader_version": READER_VERSION}
            if prepared_hashes:
                batch.manifest = {
                    **batch.manifest,
                    "review_indexes": {
                        spec.alias: [fingerprints[spec.file_name], artifact["index"]]
                        for spec in PREVENTIVOS_SOURCE_SPECS
                        if isinstance(artifact := prepared_hashes.get(spec.alias), dict)
                        and "index" in artifact
                    },
                }
            from allin_persistence.erp_summary import prepare_erp

            sales_spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Salidas")
            sales_index = batch.manifest.get("review_indexes", {}).get("Salidas")
            source = (
                read_source_index(batch_dir, sales_spec, *sales_index).get("erp")
                if sales_index
                else None
            )
            prepare_erp(
                session,
                batch.id,
                base_id=base_batch_id,
                record_sources=prepared_hashes is not None,
                source=source,
            )
            if prepared_hashes is not None:
                _reuse_source_counts(session, batch, base_batch_id, fingerprints)
            total_rows = sum(rows_by_source.values())
            batch.status = "published" if publish else "staged"
            batch.row_count = total_rows
            batch.published_at = datetime.now(UTC) if publish else None
            if publish:
                from allin_persistence.compatibility import enqueue

                actor_id = UUID("00000000-0000-0000-0000-000000000001")
                if session.get(Actor, actor_id) is None:
                    session.add(Actor(id=actor_id, display_name="Administrador local"))
                    session.flush()
                enqueue(session, batch.id, actor_id, "import_batch", batch.id)
            session.commit()
        except Exception as exc:
            session.rollback()
            failed_batch = session.get(ImportBatch, batch.id)
            if failed_batch is not None:
                failed_batch.status = "failed"
                failed_batch.failed_at = datetime.now(UTC)
                failed_batch.error_message = str(exc)[:4_000]
                session.commit()
            raise

    return ImportBatchResult(
        batch_id=batch.id,
        batch_key=batch.batch_key,
        status=batch.status,
        total_rows=total_rows,
        rows_by_source=rows_by_source,
    )
