import json
import sqlite3
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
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
    receipt.update(modo="prueba", estado="completo")
    assert not erp_completed(receipt, "salidas")


@pytest.fixture
def office_sources(tmp_path, monkeypatch):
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
            INSERT INTO dias_procesados VALUES ('qa', '2026-10-26'), ('qa', '2026-10-27');
            """
        )
    requests = {}

    def stage(inbox, source, path, day, captured_at, receipt_id, evidence, rows, digest):
        requests[source] = {
            "path": path,
            "day": day,
            "captured_at": captured_at,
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
    return SimpleNamespace(
        config=config,
        control=control,
        erp_receipt=erp / "latest.json",
        km_receipt=km / "ejecuciones/latest.json",
        root=root,
        shared=shared,
        requests=requests,
        now=now,
        target=target,
    )


@pytest.mark.parametrize("missing_day", [False, True])
def test_office_sources_keep_independent_receipts_and_evidence(office_sources, missing_day):
    office = office_sources
    if missing_day:
        with sqlite3.connect(office.control) as db:
            db.execute("DELETE FROM dias_procesados WHERE fecha='2026-10-26'")
    status = collect(office.config, office.now)
    assert status == json.loads((office.shared / "bridge-status.json").read_text("utf-8"))
    assert status["kilometraje"]["status"] == status["stock"]["status"] == "verified"
    assert office.requests["kilometraje"]["path"] == office.root / "km.xlsx"
    assert office.requests["kilometraje"]["receipt_id"] == "km-receipt"
    assert office.requests["kilometraje"]["captured_at"].isoformat() == "2026-10-28T06:30:00-05:00"
    assert office.requests["kilometraje"]["evidence"] == {
        "receipt_status": "success",
        "data_complete": True,
        "timestamp_basis": "receipt_end",
    }
    assert office.requests["stock"]["day"] == office.now.date()
    assert office.requests["stock"]["rows"] == 4 and office.requests["stock"]["digest"] == "a" * 64
    if missing_day:
        assert status["salidas"]["status"] == "pending" and "salidas" not in office.requests
    else:
        assert status["salidas"]["status"] == "verified"
        assert status["salidas"]["target_day"] == office.target
        assert office.requests["salidas"]["evidence"] == {
            "receipt_status": "completo",
            "timestamp_basis": "receipt_end",
            "coverage_from": "2026-10-26",
            "coverage_through": office.target,
            "salidas_period_confirmed": True,
        }


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        [],
        {"estado": "guardado y verificado", "archivo": None, "fecha_descarga": "2026-10-28"},
    ],
)
def test_malformed_stock_evidence_does_not_interrupt_km_or_salidas(office_sources, invalid):
    office = office_sources
    receipt = json.loads(office.erp_receipt.read_text("utf-8"))
    receipt["stock"] = invalid
    office.erp_receipt.write_text(json.dumps(receipt), "utf-8")

    status = collect(office.config, office.now)

    assert status == json.loads((office.shared / "bridge-status.json").read_text("utf-8"))
    assert status["kilometraje"]["status"] == status["salidas"]["status"] == "verified"
    assert status["stock"]["status"] == "pending"
    assert set(office.requests) == {"kilometraje", "salidas"}


def test_malformed_km_workbook_path_does_not_interrupt_erp_sources(office_sources):
    office = office_sources
    receipt = json.loads(office.km_receipt.read_text("utf-8"))
    receipt["workbook"] = None
    office.km_receipt.write_text(json.dumps(receipt), "utf-8")

    status = collect(office.config, office.now)

    assert status == json.loads((office.shared / "bridge-status.json").read_text("utf-8"))
    assert status["kilometraje"]["status"] == "pending"
    assert status["salidas"]["status"] == status["stock"]["status"] == "verified"
    assert set(office.requests) == {"salidas", "stock"}


def test_non_object_receipt_does_not_interrupt_the_independent_km_source(office_sources):
    office = office_sources
    office.erp_receipt.write_text("null", "utf-8")

    status = collect(office.config, office.now)

    assert status == json.loads((office.shared / "bridge-status.json").read_text("utf-8"))
    assert status["kilometraje"]["status"] == "verified"
    assert status["salidas"]["status"] == status["stock"]["status"] == "pending"
    assert set(office.requests) == {"kilometraje"}


def test_capture_days_and_receipts_use_lima_at_the_utc_day_boundary(office_sources):
    office = office_sources
    now = datetime(2026, 10, 29, 1, tzinfo=UTC)

    status = collect(office.config, now)

    assert all(value["status"] == "verified" for value in status.values())
    assert status["kilometraje"]["target_day"] == status["salidas"]["target_day"] == "2026-10-27"
    assert status["stock"]["target_day"] == "2026-10-28"


def test_erp_sources_share_one_read_per_receipt_and_choose_independent_attempts(
    office_sources, monkeypatch
):
    from allin_worker import capture_bridge as bridge

    office = office_sources
    valid = json.loads(office.erp_receipt.read_text("utf-8"))
    stock = office.erp_receipt.with_name("stock.json")
    stock.write_text(
        json.dumps({**valid, "id": "stock-only", "tipo": "stock", "creado": "2026-10-28T07:00"}),
        "utf-8",
    )
    preview = office.erp_receipt.with_name("preview.json")
    preview.write_text(
        json.dumps({**valid, "id": "preview", "modo": "prueba", "creado": "2026-10-28T08:00"}),
        "utf-8",
    )
    read, requests = bridge.read, Counter()

    def observe(path):
        requests[path] += 1
        return read(path)

    monkeypatch.setattr(bridge, "read", observe)
    status = collect(office.config, office.now)

    assert all(value["status"] == "verified" for value in status.values())
    assert office.requests["salidas"]["receipt_id"] == "erp-receipt"
    assert office.requests["stock"]["receipt_id"] == "stock-only"
    assert requests == Counter((office.km_receipt, office.erp_receipt, stock, preview))


def test_malformed_stock_attempt_timestamp_preserves_the_salidas_receipt(office_sources):
    office = office_sources
    valid = json.loads(office.erp_receipt.read_text("utf-8"))
    stock = office.erp_receipt.with_name("stock.json")
    stock.write_text(json.dumps({**valid, "tipo": "stock", "creado": "invalid"}), "utf-8")

    status = collect(office.config, office.now)

    assert status["kilometraje"]["status"] == status["salidas"]["status"] == "verified"
    assert office.requests["salidas"]["receipt_id"] == "erp-receipt"
    assert status["stock"]["status"] == "pending"


def test_disabling_erp_preserves_km_and_never_reads_erp_receipts(office_sources, monkeypatch):
    from allin_worker import capture_bridge as bridge

    office = office_sources
    (office.shared.parent / "automatic-sources.json").write_text(
        '{"sources":["kilometraje"]}', "utf-8"
    )
    read = bridge.read

    def only_km(path):
        assert path == office.km_receipt
        return read(path)

    monkeypatch.setattr(bridge, "read", only_km)
    status = collect(office.config, office.now)

    assert status["kilometraje"]["status"] == "verified"
    assert status["salidas"]["status"] == status["stock"]["status"] == "disabled"


@pytest.mark.parametrize(
    "change",
    [
        {"status": "error"},
        {"data_complete": False},
        {"target_day": "2026-10-26"},
        {"workbook": "another.xlsb"},
        {"workbook": {"name": "not-a-path.xlsb"}},
        {"workbook": ""},
        {"start": "2026-10-27T06:00:00-05:00"},
    ],
)
def test_each_failed_km_precondition_blocks_only_km(office_sources, change):
    office = office_sources
    receipt = json.loads(office.km_receipt.read_text("utf-8"))
    office.km_receipt.write_text(json.dumps({**receipt, **change}), "utf-8")

    status = collect(office.config, office.now)

    assert status["kilometraje"]["status"] == "pending"
    assert status["salidas"]["status"] == status["stock"]["status"] == "verified"
    assert set(office.requests) == {"salidas", "stock"}


@pytest.mark.parametrize(
    "changes",
    [
        "DELETE FROM ejecuciones_periodos",
        "INSERT INTO ejecuciones_periodos VALUES (2,'qa','error','2026-10-26','2026-10-27')",
        "INSERT INTO ejecuciones_periodos VALUES (2,'qa','confirmado','2026-10-26','2026-10-26')",
        "DELETE FROM seguimiento_periodos",
        "UPDATE seguimiento_periodos SET inicio='2026-10-28' WHERE identidad='qa'",
        "DELETE FROM dias_procesados WHERE fecha='2026-10-27'",
    ],
)
def test_salidas_requires_the_latest_sqlite_attempt_and_coverage_through_yesterday(
    office_sources, changes
):
    office = office_sources
    with sqlite3.connect(office.control) as db:
        db.execute(changes)

    status = collect(office.config, office.now)

    assert status["salidas"]["status"] == "pending"
    assert status["kilometraje"]["status"] == status["stock"]["status"] == "verified"
    assert set(office.requests) == {"kilometraje", "stock"}


def test_salidas_accepts_a_single_confirmed_day(office_sources):
    office = office_sources
    with sqlite3.connect(office.control) as db:
        db.execute("UPDATE seguimiento_periodos SET inicio=?", (office.target,))
        db.execute("DELETE FROM dias_procesados WHERE fecha!=?", (office.target,))

    status = collect(office.config, office.now)

    assert status["salidas"]["status"] == "verified"
    assert office.requests["salidas"]["evidence"]["coverage_from"] == office.target


def test_bridge_cli_publishes_status_before_signaling_pending_sources(
    tmp_path, monkeypatch, capsys
):
    from allin_worker import capture_bridge as bridge

    shared = tmp_path / "shared" / "bridge"
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps({"shared_root": str(shared), "automation_root": str(tmp_path / "automation")}),
        "utf-8",
    )
    monkeypatch.setattr(sys, "argv", ["capture_bridge", str(config)])

    with pytest.raises(SystemExit) as error:
        bridge.main()

    assert error.value.code == 2
    status_file = shared / "bridge-status.json"
    status = json.loads(status_file.read_text("utf-8"))
    assert status == json.loads(capsys.readouterr().out)
    assert all(value["status"] == "pending" for value in status.values())
    assert not (shared / "bridge-status.pending").exists()

    (shared.parent / "automatic-sources.json").write_text('{"sources":[]}', "utf-8")
    bridge.main()
    status = json.loads(status_file.read_text("utf-8"))
    assert status == json.loads(capsys.readouterr().out)
    assert all(value["status"] == "disabled" for value in status.values())
