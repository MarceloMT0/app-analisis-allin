"""Atomic, content-addressed handoff from interactive automation to the worker."""

import hashlib
import json
import math
import os
import shutil
import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Literal
from uuid import uuid4

from openpyxl import load_workbook
from pydantic import BaseModel, ConfigDict, Field, model_validator

from allin_imports.manifest import sha256_file as sha256

STOCK_HEADERS = (
    "Tipo",
    "Producto",
    "Descripción",
    "Unidad",
    "Depósito",
    "Sector",
    "Stock",
    "Equivalente",
    "Desc. Equivalente",
    "Serie",
    "Atributo",
)
SOURCE_FILES = {
    "kilometraje": "BD_Kilometraje_Allin.xlsx",
    "salidas": "BD_SalidasERP.xlsx",
    "stock": "stock.xlsx",
}
DAILY_CAPTURE_TABLES = {
    "kilometraje": ("tblBDKilometrajeAllin", ("FECHA", "PADRON", "RECORRIDO")),
    "salidas": (
        "tblBDSalidasERP",
        ("Fecha Movimiento", "Orden Mantenimiento", "Codigo Producto", "Cantidad", "Padron"),
    ),
}


class CaptureManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    source: Literal["kilometraje", "salidas", "stock"]
    target_day: date
    captured_at: datetime
    receipt_id: str = Field(min_length=1, max_length=200)
    file_name: str
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    size_bytes: int = Field(ge=1, le=128 * 1024**2)
    row_count: int = Field(ge=0, le=1048575)
    evidence: dict

    @model_validator(mode="after")
    def valid(self):
        if self.file_name != SOURCE_FILES[self.source] or self.captured_at.tzinfo is None:
            raise ValueError("Archivo o zona horaria no validos.")
        if self.captured_at > datetime.now(UTC).replace(microsecond=0) + timedelta(minutes=5):
            raise ValueError("Captura futura.")
        return self

    @property
    def identity(self) -> str:
        stable = {
            "source": self.source,
            "target_day": str(self.target_day),
            "receipt_id": self.receipt_id,
            "sha256": self.sha256,
        }
        return hashlib.sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest()


def _stock_quantity(product, amount, row_number):
    if (
        not product
        or isinstance(amount, bool)
        or not isinstance(amount, (int, float))
        or not math.isfinite(amount)
    ):
        raise ValueError(f"Stock: cantidad o producto invalido en fila {row_number}.")
    return Decimal(str(amount))


def stock_rows(path: Path):
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        if len(workbook.worksheets) != 1:
            raise ValueError("Stock: se esperaba una hoja.")
        rows = workbook.worksheets[0].iter_rows(values_only=True)
        if tuple(next(rows, ())) != STOCK_HEADERS:
            raise ValueError("Stock: encabezados no validos.")
        for number, values in enumerate(rows, 2):
            if not any(value is not None and value != "" for value in values):
                continue
            quantity = _stock_quantity(values[1], values[6], number)
            # JSON strings retain textual source values; Numeric retains signed quantity.
            yield number, quantity, dict(zip(STOCK_HEADERS, values, strict=True))
    finally:
        workbook.close()


def _count_daily_rows(rows, required_day):
    from allin_core import parse_excel_date

    count = 0
    covered = required_day is None
    for row in rows:
        count += 1
        if not covered:
            day = parse_excel_date(row.values["FECHA"])
            covered = day is not None and day >= required_day
    if not covered:
        raise ValueError("La base de kilometraje no llega al dia acreditado por el recibo.")
    return count


def validate_file(path: Path, source: str, required_day: date | None = None) -> int:
    from allin_imports.excel_tables import open_excel_table
    from allin_imports.upload import validate_archive

    validate_archive(path)
    if source == "stock":
        return sum(1 for _ in stock_rows(path))
    table_name, required = DAILY_CAPTURE_TABLES[source]
    with open_excel_table(path, table_name) as (headers, rows):
        if not set(required).issubset(headers):
            raise ValueError("Estructura de la base incompatible.")
        return _count_daily_rows(rows, required_day if source == "kilometraje" else None)


def verify_packet(folder: Path) -> CaptureManifest:
    if folder.is_symlink() or (folder / "capture.json").is_symlink():
        raise ValueError("Enlace no permitido.")
    manifest = CaptureManifest.model_validate_json((folder / "capture.json").read_text("utf-8"))
    source = folder / manifest.file_name
    if source.is_symlink() or source.stat().st_size != manifest.size_bytes:
        raise ValueError("Captura incompleta.")
    if sha256(source) != manifest.sha256 or folder.name != manifest.identity:
        raise ValueError("Captura alterada.")
    if validate_file(source, manifest.source, manifest.target_day) != manifest.row_count:
        raise ValueError("El conteo cambio.")
    return manifest


def _copy_stable_source(path, destination, expected_sha, stable_seconds):
    before = sha256(path)
    first = path.stat()
    if expected_sha and before != expected_sha:
        raise ValueError("La fuente no coincide con su recibo.")
    time.sleep(stable_seconds)
    last = path.stat()
    if first.st_size != last.st_size or first.st_mtime_ns != last.st_mtime_ns:
        raise ValueError("La fuente sigue cambiando.")
    shutil.copyfile(path, destination)
    if sha256(path) != before or sha256(destination) != before:
        raise ValueError("La fuente cambio durante la copia.")
    return before


def _publish_capture(temporary, final):
    if not final.exists():
        try:
            temporary.rename(final)
        except OSError:
            if not final.exists():
                raise
        else:
            return final
    verify_packet(final)
    return final


def stage_capture(
    inbox: Path,
    source: str,
    path: Path,
    target_day: date,
    captured_at: datetime,
    receipt_id: str,
    evidence: dict,
    expected_rows: int | None = None,
    expected_sha: str | None = None,
    stable_seconds: float = 2,
) -> Path:
    inbox.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(inbox).free < 16 * 1024**3 + path.stat().st_size * 2:
        raise ValueError("Espacio insuficiente para capturar sin afectar las consultas.")
    temporary = inbox / (".pending-" + uuid4().hex)
    temporary.mkdir()
    try:
        destination = temporary / SOURCE_FILES[source]
        verified_hash = _copy_stable_source(path, destination, expected_sha, stable_seconds)
        count = validate_file(destination, source, target_day)
        if expected_rows is not None and count != expected_rows:
            raise ValueError("El conteo no coincide con el recibo.")
        manifest = CaptureManifest(
            source=source,
            target_day=target_day,
            captured_at=captured_at,
            receipt_id=receipt_id,
            file_name=destination.name,
            sha256=verified_hash,
            size_bytes=destination.stat().st_size,
            row_count=count,
            evidence=evidence,
        )
        with (temporary / "capture.json").open("x", encoding="utf-8") as stream:
            stream.write(manifest.model_dump_json(indent=2))
            stream.flush()
            os.fsync(stream.fileno())
        return _publish_capture(temporary, inbox / manifest.identity)
    finally:
        if temporary.exists():
            if temporary.is_symlink() or temporary.resolve().parent != inbox.resolve():
                raise ValueError("La carpeta temporal salio de la bandeja privada.")
            shutil.rmtree(temporary)
