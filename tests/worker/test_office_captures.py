from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from allin_imports.captures import STOCK_HEADERS, stage_capture, verify_packet
from allin_persistence import (
    Base,
    CalculationRun,
    ImportBatch,
    RecalculationJob,
    build_session_factory,
)
from allin_persistence.office_models import SourceCapture, StockRow, StockSnapshot
from allin_worker.office_ingestion import ingest_packet
from openpyxl import Workbook
from sqlalchemy import create_engine, func, select


def test_stock_is_exact_idempotent_and_transactional(tmp_path):
    path = tmp_path / "source.xlsx"
    book = Workbook()
    sheet = book.active
    sheet.append(STOCK_HEADERS)
    for quantity in (-3500, -1, -1, 0, 7.125):
        sheet.append(["T", "P", "Descripción", "GLN", "D", "S", quantity, None, None, None, None])
    book.save(path)
    book.close()
    args = (
        tmp_path / "inbox",
        "stock",
        path,
        date.today(),
        datetime.now(UTC),
        "receipt-1",
        {"timestamp_basis": "download_finished"},
    )
    folder = stage_capture(*args, stable_seconds=0)
    assert stage_capture(*args, stable_seconds=0) == folder
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    with factory() as db:
        now = datetime.now(UTC)
        batch = ImportBatch(
            batch_key="stock-pair",
            source_path="synthetic",
            status="published",
            source_created_at=now,
            published_at=now,
            manifest={},
        )
        db.add(batch)
        db.flush()
        run = CalculationRun(
            batch_id=batch.id,
            calculation_type="preventive_status",
            status="published",
            rules_version="QA",
            operations_cutoff_at=now,
            published_at=now,
        )
        db.add(run)
        db.commit()
        ingest_packet(db, folder)
        db.commit()
        ingest_packet(db, folder)
        db.commit()
        assert db.scalar(select(func.count()).select_from(StockSnapshot)) == 1
        assert db.scalar(select(func.count()).select_from(SourceCapture)) == 1
        snapshot_id = db.scalar(select(StockSnapshot.id))
        job = db.scalars(select(RecalculationJob)).one()
        assert job.status == "pending" and job.target_mode == "pinned"
        assert job.trigger_entity_id == f"{snapshot_id}:{run.id}"
        rows = db.scalars(select(StockRow).order_by(StockRow.row_number)).all()
        assert [row.quantity for row in rows] == list(
            map(Decimal, ["-3500", "-1", "-1", "0", "7.125"])
        )
        assert len(rows) == 5
    (folder / "stock.xlsx").write_bytes(b"changed")
    with pytest.raises(ValueError):
        verify_packet(folder)


def test_incorrect_source_count_is_not_published(tmp_path):
    book = Workbook()
    book.active.append(STOCK_HEADERS)
    path = tmp_path / "s.xlsx"
    book.save(path)
    book.close()
    with pytest.raises(ValueError, match="conteo"):
        stage_capture(
            tmp_path / "inbox",
            "stock",
            path,
            date.today(),
            datetime.now(UTC),
            "receipt",
            {},
            expected_rows=3,
            stable_seconds=0,
        )
    assert not list((tmp_path / "inbox").iterdir())


def test_corrupt_packet_is_quarantined_and_other_stock_can_continue(tmp_path):
    from allin_worker.office_ingestion import process_office_ingestion

    shared = tmp_path / "shared"
    source = tmp_path / "stock.xlsx"
    book = Workbook()
    book.active.append(STOCK_HEADERS)
    book.active.append(["T", "P", "D", "UN", "D", "S", -1, None, None, None, None])
    book.save(source)
    book.close()
    packets = []
    for receipt in ("bad", "good"):
        packets.append(
            stage_capture(
                shared / "bridge/inbox",
                "stock",
                source,
                date.today(),
                datetime.now(UTC),
                receipt,
                {},
                stable_seconds=0,
            )
        )
    (packets[0] / "stock.xlsx").write_bytes(b"altered")
    url = f"sqlite:///{(tmp_path / 'office.db').as_posix()}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    process_office_ingestion(url, shared, tmp_path / "sources")
    with build_session_factory(engine)() as db:
        assert db.scalar(select(func.count()).select_from(StockSnapshot)) == 1
    assert len(list((shared / "bridge/quarantine").glob("*/rejection.json"))) == 1


def test_bridge_does_not_allocate_capture_when_disk_reserve_is_missing(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import allin_imports.captures as captures

    source = tmp_path / "source.xlsx"
    source.write_bytes(b"not-read-before-capacity-check")
    monkeypatch.setattr(captures.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    with pytest.raises(ValueError, match="Espacio"):
        stage_capture(
            tmp_path / "inbox",
            "stock",
            source,
            date.today(),
            datetime.now(UTC),
            "receipt",
            {},
            stable_seconds=0,
        )
    assert not list((tmp_path / "inbox").iterdir())


def test_office_worker_pauses_all_background_jobs_at_capacity_limit(tmp_path, monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace

    import allin_worker.calculate_preventivos as calculations
    import allin_worker.capacity as capacity
    import allin_worker.main as main

    class StopAfterWait:
        stopped = False

        def is_set(self):
            return self.stopped

        def wait(self, _):
            self.stopped = True

    @contextmanager
    def session():
        yield None

    def forbidden(*args, **kwargs):
        raise AssertionError("No se debe iniciar otra carga o calculo sin reserva de disco.")

    monkeypatch.setattr(main, "Event", StopAfterWait)
    monkeypatch.setattr(
        main,
        "get_worker_settings",
        lambda: SimpleNamespace(
            app_env="office", allin_shared_root=tmp_path, allin_ingestion_enabled=True
        ),
    )
    monkeypatch.setattr(calculations, "worker_resources", lambda _: (None, session))
    monkeypatch.setattr(capacity, "check_capacity", lambda *args: False)
    monkeypatch.setattr(main, "run_next_job", forbidden)
    monkeypatch.setattr(main, "process_next_excel_import", forbidden)
    monkeypatch.setattr(main, "close_worker_resources", lambda: None)
    main.work("sqlite://")


def test_disabled_stock_keeps_history_and_does_not_consume_pending_packet(tmp_path):
    import json

    from allin_worker.office_ingestion import process_office_ingestion

    shared = tmp_path / "shared"
    source = tmp_path / "stock-policy.xlsx"
    book = Workbook()
    book.active.append(STOCK_HEADERS)
    book.active.append(["T", "P", "D", "UN", "D", "S", -1, None, None, None, None])
    book.save(source)
    book.close()
    packets = [
        stage_capture(
            shared / "bridge/inbox",
            "stock",
            source,
            date.today(),
            datetime.now(UTC),
            receipt,
            {},
            stable_seconds=0,
        )
        for receipt in ("history", "pending")
    ]
    url = f"sqlite:///{(tmp_path / 'policy.db').as_posix()}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with build_session_factory(engine)() as db:
        ingest_packet(db, packets[0])
        db.commit()
    (shared / "automatic-sources.json").write_text(
        json.dumps({"sources": ["kilometraje", "salidas"]}), "utf-8"
    )
    (packets[1] / "stock.xlsx").write_bytes(b"must-not-read-or-quarantine")
    process_office_ingestion(url, shared, tmp_path / "sources")
    with build_session_factory(engine)() as db:
        assert db.scalar(select(func.count()).select_from(StockSnapshot)) == 1
    assert packets[1].exists()
    assert not (shared / "bridge/quarantine").exists()
