import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from os import utime
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest
from allin_imports import captures
from openpyxl import Workbook
from openpyxl.worksheet.table import Table


def _stock_file(path, *records):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(captures.STOCK_HEADERS)
    for product, description, quantity in records:
        sheet.append(("stock", product, description, "UN", "D001", None, quantity))
    workbook.save(path)
    workbook.close()


def _stage_stock(inbox, source, **kwargs):
    return captures.stage_capture(
        inbox,
        "stock",
        source,
        date.today(),
        datetime.now(UTC),
        "recibo",
        {},
        stable_seconds=0,
        **kwargs,
    )


def test_capture_checks_the_exact_reserve_and_reuses_an_existing_nested_inbox(
    tmp_path, monkeypatch
):
    path = tmp_path / "stock.xlsx"
    _stock_file(path, ("P.N", "Pieza", 0))
    inbox = tmp_path / "capturas" / "inbox"
    digest = sha256(path.read_bytes()).hexdigest()
    reserve = 16 * 1024**3 + 2 * path.stat().st_size
    free = SimpleNamespace(free=reserve - 1)
    monkeypatch.setattr(captures.shutil, "disk_usage", lambda _: free)

    with pytest.raises(ValueError, match="Espacio insuficiente"):
        _stage_stock(inbox, path)
    assert list(inbox.iterdir()) == []
    free.free = reserve
    with pytest.raises(ValueError, match="fuente no coincide"):
        _stage_stock(inbox, path, expected_sha="f" * 64)
    with pytest.raises(ValueError, match="conteo no coincide"):
        _stage_stock(inbox, path, expected_sha=digest, expected_rows=0)
    assert list(inbox.iterdir()) == []
    first = _stage_stock(inbox, path, expected_sha=digest, expected_rows=1)
    assert _stage_stock(inbox, path, expected_sha=digest, expected_rows=1) == first
    assert list(inbox.iterdir()) == [first]
    assert captures.verify_packet(first).row_count == 1


def test_capture_manifest_uses_stable_identity_and_checks_name_clock_and_timezone(monkeypatch):
    now = datetime(2026, 11, 26, 12, 30, 0, 500_000, tzinfo=UTC)

    class FrozenClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    monkeypatch.setattr(captures, "datetime", FrozenClock)
    boundary = now.replace(microsecond=0) + timedelta(minutes=5)
    data = {
        "source": "stock",
        "target_day": date(2026, 11, 26),
        "captured_at": boundary,
        "receipt_id": "recibo",
        "file_name": "stock.xlsx",
        "sha256": "a" * 64,
        "size_bytes": 100,
        "row_count": 0,
        "evidence": {},
    }
    canonical = (
        '{"receipt_id": "recibo", "sha256": "'
        + "a" * 64
        + '", "source": "stock", "target_day": "2026-11-26"}'
    )
    assert captures.CaptureManifest(**data).identity == sha256(canonical.encode()).hexdigest()
    for patch in ({"file_name": "otro.xlsx"}, {"captured_at": boundary.replace(tzinfo=None)}):
        with pytest.raises(ValueError, match="Archivo o zona horaria"):
            captures.CaptureManifest(**(data | patch))
    with pytest.raises(ValueError, match="Captura futura"):
        captures.CaptureManifest(**(data | {"captured_at": boundary + timedelta(microseconds=1)}))


def test_concurrent_staging_of_same_receipt_reuses_complete_packet(tmp_path, monkeypatch):
    source = tmp_path / "source.xlsx"
    _stock_file(source)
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


@pytest.mark.parametrize(
    ("product", "amount"), [("P.N", True), ("P.N", "anotación"), ("P.N", None), ("", 1)]
)
def test_stock_rows_reject_invalid_product_or_quantity_and_report_the_row(
    tmp_path, product, amount
):
    path = tmp_path / "stock.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(captures.STOCK_HEADERS)
    sheet.append((None,) * len(captures.STOCK_HEADERS))
    sheet.append(("stock", product, "Pieza", "UN", "D001", None, amount, None, None, None, None))
    workbook.save(path)
    workbook.close()

    with pytest.raises(ValueError, match="cantidad o producto invalido en fila 3"):
        list(captures.stock_rows(path))


def test_stock_rows_keep_signed_quantities_and_read_formula_cells_as_values(tmp_path):
    path = tmp_path / "stock.xlsx"
    _stock_file(path, ("P.N", "=1+2", -0.25), ("Q.N", "Pieza", 0))
    first, second = captures.stock_rows(path)
    assert (first[0], first[1], first[2]["Producto"], first[2]["Descripción"]) == (
        2,
        Decimal("-0.25"),
        "P.N",
        None,
    )
    assert (second[0], second[1], second[2]["Producto"]) == (3, Decimal(0), "Q.N")


def test_stock_rejects_populated_columns_beyond_the_header_without_a_sheet_dimension(tmp_path):
    path = tmp_path / "stock.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(captures.STOCK_HEADERS)
    sheet.append(["stock", "P.N", "Pieza", "UN", "D001", None, 1, *([None] * 4), "extra"])
    sized_path = tmp_path / "sized.xlsx"
    workbook.save(sized_path)
    workbook.close()

    with ZipFile(sized_path) as sized, ZipFile(path, "w") as unsized:
        for name in sized.namelist():
            content = sized.read(name)
            if name == "xl/worksheets/sheet1.xml":
                root = ElementTree.fromstring(content)
                root.remove(root.find("{*}dimension"))
                content = ElementTree.tostring(root)
            unsized.writestr(name, content)

    with pytest.raises(ValueError):
        captures.validate_file(path, "stock")


def test_stage_refuses_changed_timestamp_even_if_bytes_stay_the_same(tmp_path, monkeypatch):
    path = tmp_path / "stock.xlsx"
    _stock_file(path)
    inbox = tmp_path / "inbox"
    original = path.stat()
    monkeypatch.setattr(captures.shutil, "disk_usage", lambda _: SimpleNamespace(free=32 * 1024**3))
    monkeypatch.setattr(
        captures.time,
        "sleep",
        lambda _: utime(path, ns=(original.st_atime_ns, original.st_mtime_ns + 5_000_000_000)),
    )
    with pytest.raises(ValueError, match="fuente sigue cambiando"):
        _stage_stock(inbox, path)
    assert path.stat().st_size == original.st_size
    assert list(inbox.iterdir()) == []


def test_stage_refuses_a_changed_copy_and_cleans_the_pending_folder(tmp_path, monkeypatch):
    path = tmp_path / "stock.xlsx"
    _stock_file(path)
    inbox = tmp_path / "inbox"
    original = path.read_bytes()
    copyfile = captures.shutil.copyfile
    monkeypatch.setattr(captures.shutil, "disk_usage", lambda _: SimpleNamespace(free=32 * 1024**3))

    def copy_and_change(source, destination):
        assert source == path and destination.resolve().is_relative_to(inbox.resolve())
        copyfile(source, destination)
        destination.write_bytes(original + b"changed")

    monkeypatch.setattr(captures.shutil, "copyfile", copy_and_change)
    with pytest.raises(ValueError, match="fuente cambio durante la copia"):
        _stage_stock(inbox, path)
    assert path.read_bytes() == original
    assert list(inbox.iterdir()) == []


@pytest.mark.parametrize(
    ("name", "message"),
    [("capture.json", "Enlace no permitido"), ("stock.xlsx", "Captura incompleta")],
)
def test_verification_refuses_any_packet_member_flagged_as_a_link(
    tmp_path, monkeypatch, name, message
):
    path = tmp_path / "stock.xlsx"
    _stock_file(path)
    monkeypatch.setattr(captures.shutil, "disk_usage", lambda _: SimpleNamespace(free=32 * 1024**3))
    folder = _stage_stock(tmp_path / "inbox", path)
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda value: value == folder / name or original(value))
    with pytest.raises(ValueError, match=message):
        captures.verify_packet(folder)


def test_stage_refuses_to_clean_a_pending_folder_flagged_as_a_link(tmp_path, monkeypatch):
    path = tmp_path / "stock.xlsx"
    _stock_file(path)
    inbox = tmp_path / "inbox"
    monkeypatch.setattr(captures.shutil, "disk_usage", lambda _: SimpleNamespace(free=32 * 1024**3))
    original = Path.is_symlink
    monkeypatch.setattr(
        Path,
        "is_symlink",
        lambda value: (
            (value.parent == inbox and value.name.startswith(".pending-")) or original(value)
        ),
    )
    with pytest.raises(ValueError, match="carpeta temporal salio"):
        _stage_stock(inbox, path, expected_sha="f" * 64)
    (pending,) = inbox.iterdir()
    assert pending.parent == inbox and pending.name.startswith(".pending-")


def test_verification_distinguishes_altered_bytes_and_incorrect_row_counts(tmp_path, monkeypatch):
    path = tmp_path / "stock.xlsx"
    _stock_file(path)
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


def test_yielding_a_stock_prefix_uses_bounded_allocations(tmp_path):
    path = tmp_path / "stock.xlsx"
    _stock_file(path, *((f"P{index}.N", "Pieza", index) for index in range(4_000)))

    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    baseline = tracemalloc.get_traced_memory()[0]
    tracemalloc.reset_peak()
    rows = captures.stock_rows(path)
    try:
        number, quantity, payload = next(rows)
    finally:
        rows.close()
        peak = tracemalloc.get_traced_memory()[1]
        if not was_tracing:
            tracemalloc.stop()

    assert (number, quantity, payload["Producto"]) == (2, Decimal(0), "P0.N")
    assert peak - baseline < 4 * 1024**2
