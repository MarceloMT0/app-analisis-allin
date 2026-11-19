from datetime import UTC, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace

from allin_api.routes import excel_imports
from allin_imports.captures import STOCK_HEADERS
from allin_persistence import ImportBatch, ImportedSourceRow
from allin_persistence.office_models import StockRow, StockSnapshot
from allin_worker.excel_imports import process_next_excel_import
from openpyxl import Workbook
from sqlalchemy import func, select
from test_compatibility_api import db as db
from test_compatibility_api import request


def workbook(headers=STOCK_HEADERS):
    book = Workbook()
    book.active.append(headers)
    for q in (6, 6, -1):
        book.active.append(["T", "P.N", "Producto", "UN", "A", "S", q, None, None, None, None])
    stream = BytesIO()
    book.save(stream)
    book.close()
    return stream.getvalue()


def upload(data, metadata):
    response = request(
        "POST",
        "/preventivos/importaciones/excel",
        json={"selected_files": ["stock.xlsx"], "stock_metadata": metadata},
    )
    assert response.status_code == 201, response.text
    identity = response.json()["id"]
    assert (
        request(
            "PUT", f"/preventivos/importaciones/excel/{identity}/archivos/stock.xlsx", content=data
        ).status_code
        == 200
    )
    assert (
        request("POST", f"/preventivos/importaciones/excel/{identity}/validar").status_code == 200
    )
    return identity


def test_manual_review_confirm_is_independent_idempotent_and_audited(db, tmp_path, monkeypatch):
    factory, url, _ = db
    root = tmp_path / "uploads"
    monkeypatch.setattr(
        excel_imports, "get_settings", lambda: SimpleNamespace(allin_source_batch_root=root)
    )
    metadata = {
        "captured_at": "2026-10-28T12:00:00-05:00",
        "timezone": "America/Lima",
    }
    with factory() as s:
        before = s.scalar(select(func.count()).select_from(ImportedSourceRow))
        batches = s.scalar(select(func.count()).select_from(ImportBatch))
    data = workbook()
    for i in range(2):
        identity = upload(data, metadata if i == 0 else {**metadata, "scope": {"kind": "all"}})
        assert process_next_excel_import(url, root)
        result = request("GET", f"/preventivos/importaciones/excel/{identity}").json()
        assert result["status"] == "ready" and result["report"]["row_count"] == 3
        assert result["report"]["stock_metadata"]["scope"] == {"kind": "all", "warehouse": ""}
        assert len(result["report"]["warnings"]) == 2
        rejected = request(
            "POST",
            f"/preventivos/importaciones/excel/{identity}/confirmar",
            json={"complete_sources": True},
        )
        assert rejected.status_code == 422
        assert (
            request(
                "POST",
                f"/preventivos/importaciones/excel/{identity}/confirmar",
                json={"capture_confirmed": True, "accept_warnings": True},
            ).status_code
            == 200
        )
        assert process_next_excel_import(url, root)
        result = request("GET", f"/preventivos/importaciones/excel/{identity}").json()
        assert result["status"] == ("completed" if i == 0 else "unchanged")
    with factory() as s:
        assert s.scalar(select(func.count()).select_from(StockSnapshot)) == 1
        assert list(s.scalars(select(StockRow.quantity).order_by(StockRow.row_number))) == [
            6,
            6,
            -1,
        ]
        assert s.scalar(select(func.count()).select_from(ImportedSourceRow)) == before
        assert s.scalar(select(func.count()).select_from(ImportBatch)) == batches
    assert request("GET", "/preventivos/importaciones/excel").json()["jobs"] == []
    assert (
        len(
            request("GET", "/preventivos/importaciones/excel", params={"kind": "stock"}).json()[
                "jobs"
            ]
        )
        == 2
    )


def test_stock_metadata_rejects_missing_zone_future_or_inconsistent_scope(db):
    base = {
        "captured_at": "2026-10-28T12:00:00-05:00",
        "timezone": "America/Lima",
        "scope": {"kind": "all"},
    }
    invalid = [
        {**base, "captured_at": "2026-10-28T12:00:00"},
        {**base, "captured_at": "2026-10-28T12:00:00Z"},
        {**base, "captured_at": (datetime.now(UTC) + timedelta(days=1)).isoformat()},
        {**base, "scope": {"kind": "warehouse"}},
    ]
    for metadata in invalid:
        response = request(
            "POST",
            "/preventivos/importaciones/excel",
            json={"selected_files": ["stock.xlsx"], "stock_metadata": metadata},
        )
        assert response.status_code == 422


def test_incorrect_headers_fail_without_a_stock_snapshot(db, tmp_path, monkeypatch):
    factory, url, _ = db
    root = tmp_path / "uploads"
    monkeypatch.setattr(
        excel_imports, "get_settings", lambda: SimpleNamespace(allin_source_batch_root=root)
    )
    identity = upload(
        workbook(["Columna incorrecta"]),
        {"captured_at": "2026-10-28T12:00:00Z", "timezone": "UTC", "scope": {"kind": "partial"}},
    )
    assert process_next_excel_import(url, root)
    assert (
        request("GET", f"/preventivos/importaciones/excel/{identity}").json()["status"] == "failed"
    )
    with factory() as s:
        assert s.scalar(select(func.count()).select_from(StockSnapshot)) == 0


def test_same_capture_can_be_redeclared_complete_without_rewriting_prior_snapshot(
    db, tmp_path, monkeypatch
):
    from allin_persistence.office_models import SourceCapture

    factory, url, _ = db
    root = tmp_path / "uploads"
    monkeypatch.setattr(
        excel_imports, "get_settings", lambda: SimpleNamespace(allin_source_batch_root=root)
    )
    data = workbook()
    snapshots = []
    for scope in ("partial", "all"):
        identity = upload(
            data,
            {
                "captured_at": "2026-10-28T12:00:00-05:00",
                "timezone": "America/Lima",
                "scope": {"kind": scope},
            },
        )
        assert process_next_excel_import(url, root)
        assert (
            request(
                "POST",
                f"/preventivos/importaciones/excel/{identity}/confirmar",
                json={
                    "capture_confirmed": True,
                    "accept_warnings": True,
                },
            ).status_code
            == 200
        )
        assert process_next_excel_import(url, root)
        snapshots.append(
            request("GET", f"/preventivos/importaciones/excel/{identity}").json()["report"][
                "stock_snapshot_id"
            ]
        )
    assert snapshots[0] != snapshots[1]
    with factory() as s:
        assert s.scalar(select(func.count()).select_from(StockSnapshot)) == 2
        for scope, identity in zip(("partial", "all"), snapshots, strict=True):
            from uuid import UUID

            snapshot = s.get(StockSnapshot, UUID(identity))
            assert snapshot.row_count == 3
            assert snapshot.captured_at.date().isoformat() == "2026-10-28"
            assert (
                s.get(SourceCapture, snapshot.capture_id).manifest["evidence"]["scope"]["kind"]
                == scope
            )


def test_latest_declaration_wins_for_identical_stock_capture_time(db):
    from uuid import UUID, uuid4

    from allin_persistence import Actor, CalculationRun
    from allin_persistence.office_models import SourceCapture
    from allin_persistence.stock import enqueue_stock

    factory, _, batch = db
    captured = datetime.now(UTC) - timedelta(days=2)
    with factory() as s:
        actor = uuid4()
        s.add(Actor(id=actor, display_name="QA"))
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="QA",
            operations_cutoff_at=captured,
            published_at=captured,
        )
        s.add(run)
        ids = [UUID(int=1), UUID(int=(1 << 128) - 1)]
        for i, identity in enumerate(ids):
            capture = SourceCapture(
                identity=uuid4().hex,
                source="stock",
                target_day=captured.date(),
                captured_at=captured,
                status="stored",
                manifest={},
                packet_path="private",
            )
            s.add(capture)
            s.flush()
            s.add(
                StockSnapshot(
                    id=identity,
                    capture_id=capture.id,
                    captured_at=captured,
                    created_at=captured + timedelta(hours=i),
                    row_count=0,
                    original_sha256="same",
                    headers=[],
                )
            )
        s.flush()
        job = enqueue_stock(s)
        assert job.trigger_entity_id == f"{ids[1]}:{run.id}"
        s.flush()
        assert enqueue_stock(s) is None
