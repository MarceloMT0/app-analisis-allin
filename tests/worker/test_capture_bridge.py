import json
from datetime import datetime
from zoneinfo import ZoneInfo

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
