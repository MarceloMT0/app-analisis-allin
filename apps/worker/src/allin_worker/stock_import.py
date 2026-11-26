"""Review/confirm stock without publishing or replacing a preventive import batch."""

import hashlib
import json
from datetime import UTC, datetime

from allin_contracts.stock import StockUploadMetadata
from allin_core.stock import REASONS, normalize_positions
from allin_imports.captures import STOCK_HEADERS, sha256, stock_rows
from allin_imports.upload import validate_archive
from allin_persistence.office_models import SourceCapture, StockRow, StockSnapshot
from allin_persistence.stock import enqueue_stock
from sqlalchemy import insert, select


def review_stock(session, job, folder):
    path = folder / "stock.xlsx"
    uploaded_sha = job.uploaded_files["stock.xlsx"]["sha256"]
    if sha256(path) != uploaded_sha:
        raise ValueError("El archivo cambió después de cargarlo.")
    validate_archive(path)
    metadata = StockUploadMetadata.model_validate(job.report["stock_metadata"])
    rows = [dict(row_number=n, quantity=str(q), payload=p) for n, q, p in stock_rows(path)]
    positions = normalize_positions(rows, {})
    if metadata.scope.kind == "warehouse" and any(
        p["warehouse"] != metadata.scope.warehouse for p in positions
    ):
        raise ValueError("El reporte contiene depósitos distintos al declarado.")
    counts = {key: sum(key in p["issues"] for p in positions) for key in REASONS}
    warnings = [f"{REASONS[key]} Filas: {count}." for key, count in counts.items() if count]
    if metadata.scope.kind == "partial":
        warnings.append(
            "Reporte parcial: no permite confirmar disponibilidad completa "
            "ni interpretar ausencias como cero."
        )
    if sha256(path) != uploaded_sha:
        raise ValueError("El archivo cambió durante la revisión.")
    job.report = {
        "stock_metadata": metadata.model_dump(mode="json"),
        "row_count": len(rows),
        "warehouses": sorted({p["warehouse"] for p in positions}),
        "units": sorted({p["source_unit"] for p in positions}),
        "warnings": warnings,
        "errors": [],
        "sha256": uploaded_sha,
    }
    job.status = "ready"


def publish_stock(session, job, folder):
    path = folder / "stock.xlsx"
    if sha256(path) != job.report["sha256"]:
        raise ValueError("El archivo cambió después de la revisión.")
    metadata = StockUploadMetadata.model_validate(job.report["stock_metadata"])
    identity = hashlib.sha256(
        json.dumps(
            [job.report["sha256"], metadata.model_dump(mode="json")], sort_keys=True
        ).encode()
    ).hexdigest()
    capture = session.scalar(select(SourceCapture).where(SourceCapture.identity == identity))
    if capture:
        snapshot = session.scalar(
            select(StockSnapshot).where(StockSnapshot.capture_id == capture.id)
        )
        if not snapshot:
            raise ValueError("La captura previa no está completa.")
        job.status = "unchanged"
    else:
        capture = SourceCapture(
            identity=identity,
            source="stock",
            target_day=metadata.captured_at.date(),
            captured_at=metadata.captured_at,
            status="stored",
            manifest={
                "file_name": "stock.xlsx",
                "sha256": job.report["sha256"],
                "row_count": job.report["row_count"],
                "evidence": {
                    "scope": metadata.scope.model_dump(),
                    "timezone": metadata.timezone,
                    "timestamp_basis": "operator_declared",
                },
            },
            packet_path=str(folder),
            job_id=job.id,
            loaded_at=datetime.now(UTC),
        )
        session.add(capture)
        session.flush()
        snapshot = StockSnapshot(
            capture_id=capture.id,
            captured_at=metadata.captured_at,
            row_count=job.report["row_count"],
            original_sha256=job.report["sha256"],
            headers=list(STOCK_HEADERS),
        )
        session.add(snapshot)
        session.flush()
        buffer = []
        count = 0
        for n, q, p in stock_rows(path):
            buffer.append(dict(snapshot_id=snapshot.id, row_number=n, quantity=q, payload=p))
            count += 1
            if len(buffer) == 500:
                session.execute(insert(StockRow), buffer)
                buffer.clear()
        if buffer:
            session.execute(insert(StockRow), buffer)
        if count != job.report["row_count"] or sha256(path) != job.report["sha256"]:
            raise ValueError("La captura cambió durante la lectura; no se guardó.")
        job.status = "completed"
    job.report = {**job.report, "stock_snapshot_id": str(snapshot.id)}
    job.completed_at = datetime.now(UTC)
    enqueue_stock(session, stock_id=snapshot.id)
