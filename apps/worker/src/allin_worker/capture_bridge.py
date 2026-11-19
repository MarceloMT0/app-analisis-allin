"""Read-only adapter for the existing office receipts. Never launches extractors."""

import argparse
import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from allin_imports.capture_policy import automatic_sources
from allin_imports.captures import stage_capture

LIMA = ZoneInfo("America/Lima")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def stamp(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed.replace(tzinfo=LIMA) if parsed.tzinfo is None else parsed


def newest(paths, field, predicate=None):
    values = [read(path) for path in paths]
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
        and receipt.get("stock", {}).get("estado") == "error"
        and receipt.get("resultado", {}).get("periodo_confirmado") is True
    )


def collect(config: dict, now: datetime | None = None):
    now = now or datetime.now(LIMA)
    target = now.astimezone(LIMA).date() - timedelta(days=1)
    shared = Path(config["shared_root"])
    shared.mkdir(parents=True, exist_ok=True)
    root = Path(config["automation_root"])
    results = {}
    enabled = automatic_sources(shared.parent)
    for source in ("kilometraje", "salidas", "stock"):
        if source not in enabled:
            results[source] = {"status": "disabled", "checked_at": now.isoformat()}
            continue
        try:
            spec = config[source]
            if source == "kilometraje":
                # A new unsuccessful attempt invalidates an older successful receipt.
                receipt = newest((root / "km/Registros/ejecuciones").glob("*.json"), "start")
                if (
                    receipt.get("status") != "success"
                    or not receipt.get("data_complete")
                    or receipt.get("target_day") != str(target)
                    or Path(receipt["workbook"]).resolve() != Path(spec["workbook"]).resolve()
                    or stamp(receipt["start"]).astimezone(LIMA).date() != now.date()
                ):
                    raise ValueError("La ultima ejecucion no acredita kilometraje hasta ayer.")
                lock = root / "km/Registros/ejecucion.lock"
                if lock.exists():
                    with lock.open("rb"):
                        pass
                receipt_id = str(receipt["id"])
                captured_at = stamp(receipt["end"])
                expected_rows, expected_sha = None, None
                evidence = {
                    "receipt_status": "success",
                    "data_complete": True,
                    "timestamp_basis": "receipt_end",
                }
                path = Path(spec["file"])
            else:
                receipt = newest(
                    (root / "Salidas/Control/Chrome/Ejecuciones").glob("*.json"),
                    "creado",
                    lambda item, source=source: (
                        item.get("modo") == "produccion"
                        and (source == "stock" or item.get("tipo") != "stock")
                    ),
                )
                if not erp_completed(receipt, source):
                    raise ValueError("El ultimo intento ERP no termino correctamente.")
                receipt_id = str(receipt["id"])
                captured_at = stamp(receipt["terminado"])
                if captured_at.astimezone(LIMA).date() != now.date():
                    raise ValueError("No hay una captura ERP verificada de hoy.")
                expected_rows, expected_sha = None, None
                evidence = {"receipt_status": receipt["estado"], "timestamp_basis": "receipt_end"}
                if source == "stock":
                    stock = receipt["stock"]
                    if stock["estado"] != "guardado y verificado":
                        raise ValueError("Stock no verificado.")
                    path = Path(stock["archivo"])
                    expected_rows, expected_sha = stock["registros"], stock["sha256"]
                    evidence["filters"] = stock.get("filtros", "")
                    evidence["download_day"] = stock["fecha_descarga"]
                else:
                    if receipt.get("tipo") == "stock" or receipt.get("fin") != str(target):
                        raise ValueError("El ultimo intento no acredita salidas hasta ayer.")
                    uri = Path(spec["control_db"]).resolve().as_uri() + "?mode=ro"
                    with sqlite3.connect(uri, uri=True, timeout=5) as db:
                        identity = spec["period_identity"]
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
                        days = {
                            row[0]
                            for row in db.execute(
                                "SELECT fecha FROM dias_procesados WHERE identidad=? AND fecha<=?",
                                (identity, str(target)),
                            )
                        }
                        day = datetime.fromisoformat(start[0]).date()
                        while day <= target:
                            if str(day) not in days:
                                raise ValueError("Falta un periodo de salidas por confirmar.")
                            day += timedelta(days=1)
                    evidence["coverage_from"] = start[0]
                    evidence["coverage_through"] = str(target)
                    evidence["salidas_period_confirmed"] = True
                    path = Path(spec["file"])
            capture_day = now.date() if source == "stock" else target
            packet = stage_capture(
                shared / "inbox",
                source,
                path,
                capture_day,
                captured_at,
                receipt_id,
                evidence,
                expected_rows,
                expected_sha,
            )
            results[source] = {
                "status": "verified",
                "identity": packet.name,
                "target_day": str(capture_day),
                "checked_at": now.isoformat(),
            }
        except (OSError, ValueError, KeyError, sqlite3.Error) as error:
            results[source] = {
                "status": "pending",
                "target_day": str(now.date() if source == "stock" else target),
                "checked_at": now.isoformat(),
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
