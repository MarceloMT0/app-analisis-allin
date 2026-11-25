import json
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from allin_worker.capture_bridge import collect, erp_completed, newest


def test_new_failed_receipt_invalidates_prior_success_without_launching_anything(tmp_path):
    root = tmp_path / "automation"
    receipts = root / "km/Registros/ejecuciones"
    receipts.mkdir(parents=True)
    workbook = root / "workbook.xlsb"
    common = {"target_day": "2026-10-27", "workbook": str(workbook), "data_complete": True}
    (receipts / "success.json").write_text(
        json.dumps(
            {
                **common,
                "id": "ok",
                "status": "success",
                "start": "2026-10-28T06:47:00-05:00",
                "end": "2026-10-28T07:00:00-05:00",
            }
        ),
        "utf-8",
    )
    (receipts / "failure.json").write_text(
        json.dumps(
            {
                **common,
                "id": "failure",
                "status": "error",
                "start": "2026-10-28T08:00:00-05:00",
                "end": "2026-10-28T08:01:00-05:00",
                "password": "must-never-copy",
                "token": "must-never-copy",
            }
        ),
        "utf-8",
    )
    shared = tmp_path / "bridge"
    config = {
        "shared_root": str(shared),
        "automation_root": str(root),
        "kilometraje": {"workbook": str(workbook), "file": str(tmp_path / "missing.xlsx")},
        "salidas": {},
        "stock": {},
    }
    status = collect(config, datetime(2026, 10, 28, 9, tzinfo=ZoneInfo("America/Lima")))
    assert all(source["status"] == "pending" for source in status.values())
    assert "must-never-copy" not in (shared / "bridge-status.json").read_text("utf-8")
    assert not (shared / "inbox").exists()


def test_stock_only_attempt_does_not_replace_salidas_receipt(tmp_path):
    for index, kind in enumerate(("salidas", "stock"), 1):
        (tmp_path / f"{index}.json").write_text(
            json.dumps(
                {
                    "id": str(index),
                    "tipo": kind,
                    "modo": "produccion",
                    "creado": f"2026-10-28T0{index}:00:00-05:00",
                }
            ),
            "utf-8",
        )
    receipt = newest(
        tmp_path.glob("*.json"),
        "creado",
        lambda item: item["modo"] == "produccion" and item["tipo"] != "stock",
    )
    assert receipt["id"] == "1"


def test_stock_failure_does_not_invalidate_confirmed_salidas():
    receipt = {
        "modo": "produccion",
        "estado": "error",
        "stock": {"estado": "error"},
        "resultado": {"periodo_confirmado": True},
    }
    assert erp_completed(receipt, "salidas")
    assert not erp_completed(receipt, "stock")
    receipt["resultado"]["periodo_confirmado"] = False
    assert not erp_completed(receipt, "salidas")


@pytest.mark.parametrize("missing_day", [False, True])
def test_office_sources_keep_independent_receipts_and_evidence(tmp_path, monkeypatch, missing_day):
    from allin_worker import capture_bridge as bridge

    root, shared = tmp_path / "automation", tmp_path / "bridge"
    target = "2026-10-27"
    workbook = root / "workbook.xlsb"
    km = root / "km/Registros"
    (km / "ejecuciones").mkdir(parents=True)
    (km / "ejecucion.lock").touch()
    (km / "ejecuciones/latest.json").write_text(
        json.dumps(
            {
                "status": "success",
                "data_complete": True,
                "target_day": target,
                "workbook": str(workbook),
                "start": "2026-10-28T06:00:00-05:00",
                "end": "2026-10-28T06:30:00-05:00",
                "id": "km-receipt",
            }
        ),
        "utf-8",
    )
    erp = root / "Salidas/Control/Chrome/Ejecuciones"
    erp.mkdir(parents=True)
    (erp / "latest.json").write_text(
        json.dumps(
            {
                "modo": "produccion",
                "tipo": "salidas",
                "estado": "completo",
                "fin": target,
                "creado": "2026-10-28T06:00:00-05:00",
                "terminado": "2026-10-28T06:30:00-05:00",
                "id": "erp-receipt",
                "stock": {
                    "estado": "guardado y verificado",
                    "archivo": str(root / "stock.xlsx"),
                    "registros": 4,
                    "sha256": "a" * 64,
                    "fecha_descarga": "2026-10-28",
                    "filtros": "QA",
                },
            }
        ),
        "utf-8",
    )
    control = root / "control.db"
    with sqlite3.connect(control) as db:
        db.executescript(
            """
            CREATE TABLE ejecuciones_periodos (id, identidad, estado, inicio, fin);
            CREATE TABLE seguimiento_periodos (identidad, inicio);
            CREATE TABLE dias_procesados (identidad, fecha);
            INSERT INTO ejecuciones_periodos
            VALUES (1, 'qa', 'confirmado', '2026-10-26', '2026-10-27');
            INSERT INTO seguimiento_periodos VALUES ('qa', '2026-10-26');
            INSERT INTO dias_procesados VALUES ('qa', '2026-10-27');
            """
        )
        if not missing_day:
            db.execute("INSERT INTO dias_procesados VALUES ('qa', '2026-10-26')")
    requests = {}

    def stage(inbox, source, path, day, captured_at, receipt_id, evidence, rows, digest):
        requests[source] = {
            "path": path,
            "day": day,
            "receipt_id": receipt_id,
            "evidence": evidence,
            "rows": rows,
            "digest": digest,
        }
        return Path(source)

    monkeypatch.setattr(bridge, "stage_capture", stage)
    now = datetime(2026, 10, 28, 9, tzinfo=ZoneInfo("America/Lima"))
    config = {
        "shared_root": str(shared),
        "automation_root": str(root),
        "kilometraje": {"workbook": str(workbook), "file": str(root / "km.xlsx")},
        "salidas": {
            "file": str(root / "salidas.xlsx"),
            "control_db": str(control),
            "period_identity": "qa",
        },
        "stock": {},
    }
    status = collect(config, now)
    assert status == json.loads((shared / "bridge-status.json").read_text("utf-8"))
    assert status["kilometraje"]["status"] == status["stock"]["status"] == "verified"
    assert requests["kilometraje"]["path"] == root / "km.xlsx"
    assert requests["kilometraje"]["receipt_id"] == "km-receipt"
    assert requests["stock"]["day"] == now.date()
    assert requests["stock"]["rows"] == 4 and requests["stock"]["digest"] == "a" * 64
    if missing_day:
        assert status["salidas"]["status"] == "pending" and "salidas" not in requests
    else:
        assert status["salidas"]["status"] == "verified"
        assert status["salidas"]["target_day"] == target
        assert requests["salidas"]["evidence"] == {
            "receipt_status": "completo",
            "timestamp_basis": "receipt_end",
            "coverage_from": "2026-10-26",
            "coverage_through": target,
            "salidas_period_confirmed": True,
        }
