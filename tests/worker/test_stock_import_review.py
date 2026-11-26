import json
from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace

import pytest
from allin_api.routes import excel_imports
from allin_persistence.office_models import SourceCapture, StockRow, StockSnapshot
from allin_worker import stock_import
from allin_worker.excel_imports import process_next_excel_import
from openpyxl import load_workbook
from sqlalchemy import event, func, select
from sqlalchemy.engine import Engine
from test_compatibility_api import request
from test_stock_import import db as db
from test_stock_import import upload, workbook

METADATA = {"captured_at": "2026-10-28T12:00:00-05:00", "timezone": "America/Lima"}


def _different_quantities(data):
    book = load_workbook(BytesIO(data))
    try:
        book.active["G2"] = 19
        result = BytesIO()
        book.save(result)
        return result.getvalue()
    finally:
        book.close()


def test_manual_stock_review_rejects_a_file_replaced_after_its_rows_were_read(
    db, tmp_path, monkeypatch
):
    factory, url, _ = db
    root = tmp_path / "uploads"
    monkeypatch.setattr(
        excel_imports, "get_settings", lambda: SimpleNamespace(allin_source_batch_root=root)
    )
    original = workbook()
    changed = _different_quantities(original)
    scan = stock_import.stock_rows

    def replace_after_reading(path):
        yield from scan(path)
        path.write_bytes(changed)

    monkeypatch.setattr(stock_import, "stock_rows", replace_after_reading)
    identity = upload(original, METADATA)
    assert process_next_excel_import(url, root)
    document = request("GET", f"/preventivos/importaciones/excel/{identity}").json()

    assert document["status"] == "failed"
    assert "cambió durante la revisión" in document["error_message"]
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(StockSnapshot)) == 0


def test_stock_rejects_a_changed_file_before_reviewing_or_publishing(tmp_path):
    original = workbook()
    uploaded = sha256(original).hexdigest()
    path = tmp_path / "stock.xlsx"
    path.write_bytes(_different_quantities(original))
    job = SimpleNamespace(
        uploaded_files={"stock.xlsx": {"sha256": uploaded}},
        report={"stock_metadata": METADATA, "sha256": uploaded},
    )
    with pytest.raises(ValueError, match="después de cargarlo"):
        stock_import.review_stock(None, job, tmp_path)
    with pytest.raises(ValueError, match="después de la revisión"):
        stock_import.publish_stock(None, job, tmp_path)


@pytest.mark.parametrize("warehouse", ["A", "B"])
def test_stock_review_checks_the_declared_warehouse(tmp_path, warehouse):
    path = tmp_path / "stock.xlsx"
    data = workbook()
    path.write_bytes(data)
    digest = sha256(data).hexdigest()
    job = SimpleNamespace(
        uploaded_files={"stock.xlsx": {"sha256": digest}},
        report={
            "stock_metadata": {**METADATA, "scope": {"kind": "warehouse", "warehouse": warehouse}}
        },
    )
    if warehouse == "B":
        with pytest.raises(ValueError, match="depósitos distintos"):
            stock_import.review_stock(None, job, tmp_path)
    else:
        stock_import.review_stock(None, job, tmp_path)
        assert job.status == "ready"
        assert job.report["warehouses"] == ["A"]
        assert job.report["sha256"] == digest


def _confirm(root, url, data):
    identity = upload(data, METADATA)
    assert process_next_excel_import(url, root)
    response = request(
        "POST",
        f"/preventivos/importaciones/excel/{identity}/confirmar",
        json={"capture_confirmed": True, "accept_warnings": True},
    )
    assert response.status_code == 200
    return identity


def test_manual_stock_publication_rolls_back_if_only_the_file_digest_changes_during_read(
    db, tmp_path, monkeypatch
):
    factory, url, _ = db
    root = tmp_path / "uploads"
    monkeypatch.setattr(
        excel_imports, "get_settings", lambda: SimpleNamespace(allin_source_batch_root=root)
    )
    data = workbook()
    identity = _confirm(root, url, data)
    replacement = _different_quantities(data)
    scan = stock_import.stock_rows

    def replace_after_reading(path):
        yield from scan(path)
        path.write_bytes(replacement)

    monkeypatch.setattr(stock_import, "stock_rows", replace_after_reading)
    assert process_next_excel_import(url, root)
    state = request("GET", f"/preventivos/importaciones/excel/{identity}").json()
    assert state["status"] == "failed"
    assert "cambió durante la lectura" in state["error_message"]
    with factory() as session:
        for model in (SourceCapture, StockSnapshot, StockRow):
            assert session.scalar(select(func.count()).select_from(model)) == 0


def test_manual_stock_publish_preserves_batch_sizes_and_canonical_capture_identity(
    db, tmp_path, monkeypatch
):
    factory, url, _ = db
    root = tmp_path / "uploads"
    monkeypatch.setattr(
        excel_imports, "get_settings", lambda: SimpleNamespace(allin_source_batch_root=root)
    )
    book = load_workbook(BytesIO(workbook()))
    try:
        row = tuple(cell.value for cell in book.active[2])
        for _ in range(998):
            book.active.append(row)
        buffer = BytesIO()
        book.save(buffer)
        data = buffer.getvalue()
    finally:
        book.close()
    identity = _confirm(root, url, data)
    batch_sizes = []

    def observe(_connection, _cursor, statement, params, _context, many):
        if statement.startswith("INSERT INTO stock_rows"):
            batch_sizes.append(len(params) if many else 1)

    event.listen(Engine, "before_cursor_execute", observe)
    try:
        assert process_next_excel_import(url, root)
    finally:
        event.remove(Engine, "before_cursor_execute", observe)
    state = request("GET", f"/preventivos/importaciones/excel/{identity}").json()
    assert state["status"] == "completed"
    digest = sha256(data).hexdigest()
    expected = sha256(
        json.dumps([digest, state["report"]["stock_metadata"]], sort_keys=True).encode()
    ).hexdigest()
    assert batch_sizes == [500, 500, 1]
    with factory() as session:
        capture = session.scalar(select(SourceCapture))
        assert (capture.identity, capture.manifest["row_count"]) == (expected, 1001)
        assert session.scalar(select(func.count()).select_from(StockRow)) == 1001
