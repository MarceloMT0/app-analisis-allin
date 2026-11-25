from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace

import pytest
from allin_imports import captures
from openpyxl import Workbook
from openpyxl.worksheet.table import Table


def test_concurrent_staging_of_same_receipt_reuses_complete_packet(tmp_path, monkeypatch):
    source = tmp_path / "source.xlsx"
    workbook = Workbook()
    workbook.active.append(captures.STOCK_HEADERS)
    workbook.save(source)
    workbook.close()
    inbox = tmp_path / "inbox"
    monkeypatch.setattr(captures.shutil, "disk_usage", lambda _: SimpleNamespace(free=32 * 1024**3))
    both_ready = Barrier(2)
    rename = Path.rename

    def publish(path, target):
        if path.name.startswith(".pending-"):
            both_ready.wait(timeout=10)
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", publish)
    args = (inbox, "stock", source, date.today(), datetime.now(UTC), "one-receipt", {})
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(captures.stage_capture, *args, stable_seconds=0) for _ in range(2)]
        first, second = [stage.result() for stage in pending]

    assert first == second
    assert list(inbox.iterdir()) == [first]
    assert captures.verify_packet(first).receipt_id == "one-receipt"


def test_odometer_capture_checks_receipt_day_against_latest_valid_source_date(tmp_path):
    path = tmp_path / "km.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(("FECHA", "PADRON", "RECORRIDO"))
    sheet.append((date(2026, 11, 1), "800", 50))
    sheet.append((True, "800", 100))
    sheet.append((date(2026, 11, 4), "800", 40))
    sheet.add_table(Table(displayName="tblBDKilometrajeAllin", ref="A1:C4"))
    workbook.save(path)
    workbook.close()

    assert captures.validate_file(path, "kilometraje", date(2026, 11, 4)) == 3
    assert captures.validate_file(path, "kilometraje") == 3
    with pytest.raises(ValueError, match="no llega al dia acreditado"):
        captures.validate_file(path, "kilometraje", date(2026, 11, 5))


@pytest.mark.parametrize("amount", [True, "anotación", None])
def test_stock_rows_reject_non_numeric_quantities_and_report_the_row(tmp_path, amount):
    path = tmp_path / "stock.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(captures.STOCK_HEADERS)
    sheet.append((None,) * len(captures.STOCK_HEADERS))
    sheet.append(("stock", "P.N", "Pieza", "UN", "D001", None, amount, None, None, None, None))
    workbook.save(path)
    workbook.close()

    with pytest.raises(ValueError, match="cantidad o producto invalido en fila 3"):
        list(captures.stock_rows(path))


def test_verification_distinguishes_altered_bytes_and_incorrect_row_counts(tmp_path, monkeypatch):
    path = tmp_path / "stock.xlsx"
    workbook = Workbook()
    workbook.active.append(captures.STOCK_HEADERS)
    workbook.save(path)
    workbook.close()
    monkeypatch.setattr(captures.shutil, "disk_usage", lambda _: SimpleNamespace(free=32 * 1024**3))
    folder = captures.stage_capture(
        tmp_path / "inbox",
        "stock",
        path,
        date.today(),
        datetime.now(UTC),
        "recibo",
        {},
        stable_seconds=0,
    )
    manifest = captures.verify_packet(folder)
    original = (folder / manifest.file_name).read_bytes()
    (folder / manifest.file_name).write_bytes(b"?" + original[1:])
    with pytest.raises(ValueError, match="Captura alterada"):
        captures.verify_packet(folder)

    (folder / manifest.file_name).write_bytes(original)
    wrong_count = manifest.model_copy(update={"row_count": manifest.row_count + 1})
    (folder / "capture.json").write_text(wrong_count.model_dump_json(), encoding="utf-8")
    with pytest.raises(ValueError, match="El conteo cambio"):
        captures.verify_packet(folder)
