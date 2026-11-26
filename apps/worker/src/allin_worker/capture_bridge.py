"""Read-only adapter for the existing office receipts. Never launches extractors."""

import argparse
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import cache
from pathlib import Path
from zoneinfo import ZoneInfo

from allin_imports.capture_policy import SOURCES, automatic_sources
from allin_imports.captures import stage_capture

LIMA = ZoneInfo("America/Lima")


@dataclass(frozen=True, slots=True)
class _CaptureInput:
    path: Path
    captured_at: datetime
    receipt_id: str
    evidence: dict
    expected_rows: int | None = None
    expected_sha: str | None = None


def _receipt_object(value):
    if not isinstance(value, dict):
        raise ValueError("Se esperaba un objeto en el recibo o configuracion.")
    return value


def _receipt_path(value):
    if not isinstance(value, str) or not value:
        raise ValueError("El recibo no acredita una ruta de archivo valida.")
    return Path(value)


def read(path):
    return _receipt_object(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def stamp(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed.replace(tzinfo=LIMA) if parsed.tzinfo is None else parsed


def newest(paths, field, predicate=None):
    return _newest_receipt([read(path) for path in paths], field, predicate)


def _newest_receipt(values, field, predicate=None):
    if predicate:
        values = [value for value in values if predicate(value)]
    if not values:
        raise ValueError("No hay recibos de la fuente.")
    return max(values, key=lambda value: stamp(value[field]))


def erp_completed(receipt: dict, source: str) -> bool:
    if receipt.get("modo") != "produccion":
        return False
    if receipt.get("estado") == "completo":
        return True
    # The legacy host changes the global state to error when only stock fails.
    # Confirmed salidas remain usable, subject to the separate SQLite coverage check.
    return (
        source == "salidas"
        and receipt.get("estado") == "error"
        and _receipt_object(receipt.get("stock", {})).get("estado") == "error"
        and _receipt_object(receipt.get("resultado", {})).get("periodo_confirmado") is True
    )


def _kilometraje_capture(root, spec, today, target):
    # A new unsuccessful attempt invalidates an older successful receipt.
    receipt = newest((root / "km/Registros/ejecuciones").glob("*.json"), "start")
    if (
        receipt.get("status") != "success"
        or not receipt.get("data_complete")
        or receipt.get("target_day") != str(target)
        or _receipt_path(receipt["workbook"]).resolve() != Path(spec["workbook"]).resolve()
        or stamp(receipt["start"]).astimezone(LIMA).date() != today
    ):
        raise ValueError("La ultima ejecucion no acredita kilometraje hasta ayer.")
    lock = root / "km/Registros/ejecucion.lock"
    if lock.exists():
        with lock.open("rb"):
            pass
    return _CaptureInput(
        path=Path(spec["file"]),
        captured_at=stamp(receipt["end"]),
        receipt_id=str(receipt["id"]),
        evidence={
            "receipt_status": "success",
            "data_complete": True,
            "timestamp_basis": "receipt_end",
        },
    )


def _erp_receipt(receipts, source, today):
    receipt = _newest_receipt(
        receipts,
        "creado",
        lambda item: (
            item.get("modo") == "produccion" and (source == "stock" or item.get("tipo") != "stock")
        ),
    )
    if not erp_completed(receipt, source):
        raise ValueError("El ultimo intento ERP no termino correctamente.")
    captured_at = stamp(receipt["terminado"])
    if captured_at.astimezone(LIMA).date() != today:
        raise ValueError("No hay una captura ERP verificada de hoy.")
    return receipt, captured_at


def _erp_attempts(root, sources, today):
    try:
        paths = (root / "Salidas/Control/Chrome/Ejecuciones").glob("*.json")
        receipts = [read(path) for path in paths]
    except (OSError, ValueError) as error:
        return dict.fromkeys(sources, error.with_traceback(None))
    attempts = {}
    for source in sources:
        try:
            attempts[source] = _erp_receipt(receipts, source, today)
        except (KeyError, ValueError) as error:
            attempts[source] = error.with_traceback(None)
    return attempts


def _verified_period_start(control_db, identity, target: date):
    uri = Path(control_db).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
        attempt = db.execute(
            "SELECT estado,inicio,fin FROM ejecuciones_periodos "
            "WHERE identidad=? ORDER BY id DESC LIMIT 1",
            (identity,),
        ).fetchone()
        if not attempt or attempt[0] != "confirmado" or attempt[2] != str(target):
            raise ValueError("El ultimo periodo SQLite no esta confirmado.")
        start = db.execute(
            "SELECT inicio FROM seguimiento_periodos WHERE identidad=?", (identity,)
        ).fetchone()
        if not start:
            raise ValueError("Identidad de destinos no configurada.")
        day = datetime.fromisoformat(start[0]).date()
        if day > target:
            raise ValueError("El seguimiento empieza despues del periodo acreditado.")
        days = {
            row[0]
            for row in db.execute(
                "SELECT fecha FROM dias_procesados WHERE identidad=? AND fecha<=?",
                (identity, str(target)),
            )
        }
    while day <= target:
        if str(day) not in days:
            raise ValueError("Falta un periodo de salidas por confirmar.")
        day += timedelta(days=1)
    return start[0]


def _erp_capture(spec, source, target, attempt):
    if isinstance(attempt, Exception):
        raise attempt
    receipt, captured_at = attempt
    receipt_id = str(receipt["id"])
    evidence = {"receipt_status": receipt["estado"], "timestamp_basis": "receipt_end"}
    if source == "stock":
        stock = _receipt_object(receipt["stock"])
        if stock["estado"] != "guardado y verificado":
            raise ValueError("Stock no verificado.")
        evidence.update(filters=stock.get("filtros", ""), download_day=stock["fecha_descarga"])
        return _CaptureInput(
            path=_receipt_path(stock["archivo"]),
            captured_at=captured_at,
            receipt_id=receipt_id,
            evidence=evidence,
            expected_rows=stock["registros"],
            expected_sha=stock["sha256"],
        )
    if receipt.get("fin") != str(target):
        raise ValueError("El ultimo intento no acredita salidas hasta ayer.")
    evidence.update(
        coverage_from=_verified_period_start(spec["control_db"], spec["period_identity"], target),
        coverage_through=str(target),
        salidas_period_confirmed=True,
    )
    return _CaptureInput(
        path=Path(spec["file"]), captured_at=captured_at, receipt_id=receipt_id, evidence=evidence
    )


def collect(config: dict, now: datetime | None = None):
    now = now or datetime.now(LIMA)
    today = now.astimezone(LIMA).date()
    target = today - timedelta(days=1)
    shared = Path(config["shared_root"])
    shared.mkdir(parents=True, exist_ok=True)
    root = Path(config["automation_root"])
    results = {}
    enabled = automatic_sources(shared.parent)

    @cache
    def erp_attempts():
        return _erp_attempts(root, set(enabled) - {"kilometraje"}, today)

    checked_at = now.isoformat()
    for source in SOURCES:
        if source not in enabled:
            results[source] = {"status": "disabled", "checked_at": checked_at}
            continue
        capture_day = today if source == "stock" else target
        try:
            spec = config[source]
            capture = (
                _kilometraje_capture(root, spec, today, target)
                if source == "kilometraje"
                else _erp_capture(spec, source, target, erp_attempts()[source])
            )
            packet = stage_capture(
                shared / "inbox",
                source,
                capture.path,
                capture_day,
                capture.captured_at,
                capture.receipt_id,
                capture.evidence,
                capture.expected_rows,
                capture.expected_sha,
            )
            results[source] = {
                "status": "verified",
                "identity": packet.name,
                "target_day": str(capture_day),
                "checked_at": checked_at,
            }
        except (OSError, ValueError, KeyError, sqlite3.Error) as error:
            results[source] = {
                "status": "pending",
                "target_day": str(capture_day),
                "checked_at": checked_at,
                "error_type": type(error).__name__,
            }
    pending = shared / "bridge-status.pending"
    pending.write_text(json.dumps(results, indent=2), encoding="utf-8")
    pending.replace(shared / "bridge-status.json")
    return results


def main():
    parser = argparse.ArgumentParser(description="Capturar resultados existentes sin reejecutarlos")
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    result = collect(read(args.config))
    print(json.dumps(result, indent=2))
    if any(item["status"] not in {"verified", "disabled"} for item in result.values()):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
