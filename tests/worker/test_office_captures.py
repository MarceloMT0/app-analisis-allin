import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from allin_imports.captures import (
    DAILY_CAPTURE_TABLES,
    SOURCE_FILES,
    STOCK_HEADERS,
    stage_capture,
    verify_packet,
)
from allin_imports.upload import job_directory
from allin_persistence import (
    Actor,
    Base,
    CalculationRun,
    ExcelImportJob,
    ImportBatch,
    RecalculationJob,
    build_session_factory,
)
from allin_persistence.office_models import SourceCapture, StockRow, StockSnapshot
from allin_worker import office_ingestion
from allin_worker.office_ingestion import ingest_packet
from openpyxl import Workbook
from openpyxl.worksheet.table import Table
from sqlalchemy import create_engine, event, func, select


@pytest.fixture
def office_database(tmp_path, monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    monkeypatch.setattr(office_ingestion, "worker_resources", lambda _: (engine, factory))
    monkeypatch.setattr(office_ingestion, "check_capacity", lambda *_: True)
    shared = tmp_path / "shared"
    shared.mkdir()
    sources = tmp_path / "sources"
    target = datetime.now(ZoneInfo("America/Lima")).date() - timedelta(days=1)
    try:
        yield factory, shared, sources, target
    finally:
        engine.dispose()


def _published_batch(factory):
    now = datetime.now(UTC)
    with factory.begin() as session:
        batch = ImportBatch(
            batch_key="daily-capture-base",
            source_path="synthetic",
            status="published",
            source_created_at=now,
            published_at=now,
            manifest={},
        )
        session.add(batch)
        session.flush()
        return batch.id


def _daily_packet(shared, source, day):
    table, headers = DAILY_CAPTURE_TABLES[source]
    path = shared.parent / SOURCE_FILES[source]
    book = Workbook()
    sheet = book.active
    sheet.append(headers)
    values = (day, "1", 123) if source == "kilometraje" else (day, "OT", "PRUEBA", 1, "1")
    sheet.append(values)
    sheet.add_table(Table(displayName=table, ref=sheet.dimensions))
    book.save(path)
    book.close()
    return stage_capture(
        shared / "bridge/inbox", source, path, day, datetime.now(UTC), source, {}, stable_seconds=0
    )


def _write_daily_status(shared, target, packets, **changes):
    states = {
        source: {"status": "verified", "target_day": str(target), "identity": path.name}
        for source, path in packets.items()
    }
    for source, patch in changes.items():
        states[source].update(patch)
    (shared / "bridge/bridge-status.json").write_text(json.dumps(states), "utf-8")


def _verified_workbooks(factory, shared, target):
    packets = {
        source: _daily_packet(shared, source, target) for source in ("kilometraje", "salidas")
    }
    with factory.begin() as session:
        for path in packets.values():
            ingest_packet(session, path)
    return packets


@pytest.mark.parametrize("mismatch", ["source", "day"])
def test_office_daily_pair_requires_each_persisted_source_and_its_actual_day(
    office_database, mismatch
):
    factory, shared, sources, target = office_database
    _published_batch(factory)
    mileage_day = target - timedelta(days=1) if mismatch == "day" else target
    packets = {
        "kilometraje": _daily_packet(shared, "kilometraje", mileage_day),
        "salidas": _daily_packet(shared, "salidas", target),
    }
    if mismatch == "source":
        packets["salidas"] = packets["kilometraje"]
    _write_daily_status(shared, target, packets)

    queued = office_ingestion.process_office_ingestion("sqlite://", shared, sources)
    with factory() as session:
        assert [
            (job.status, job.selected_files) for job in session.scalars(select(ExcelImportJob))
        ] == []
        assert set(session.scalars(select(SourceCapture.status))) == {"verified"}
        assert session.scalar(select(func.count()).select_from(SourceCapture)) == 2
    assert queued is False


def test_office_queues_the_exact_pair_with_its_original_files_and_reuses_it(office_database):
    factory, shared, sources, target = office_database
    base_id = _published_batch(factory)
    packets = _verified_workbooks(factory, shared, target)
    _write_daily_status(shared, target, packets)

    assert office_ingestion.process_office_ingestion("sqlite://", shared, sources) is True
    assert office_ingestion.process_office_ingestion("sqlite://", shared, sources) is False
    with factory() as session:
        job = session.scalars(select(ExcelImportJob)).one()
        assert job.status == "queued" and job.base_batch_id == base_id
        assert job.selected_files == [SOURCE_FILES["kilometraje"], SOURCE_FILES["salidas"]]
        for source, path in packets.items():
            manifest = verify_packet(path)
            original = path / manifest.file_name
            staged = job_directory(sources, job.id) / manifest.file_name
            assert staged.read_bytes() == original.read_bytes()
            assert job.uploaded_files[manifest.file_name] == {
                "sha256": manifest.sha256,
                "size_bytes": manifest.size_bytes,
            }
            capture = session.scalar(select(SourceCapture).where(SourceCapture.source == source))
            assert capture.job_id == job.id and capture.status == "queued"


@pytest.mark.parametrize("blocked", ["active-job", "missing-base", "capacity", "disabled-source"])
def test_office_preserves_a_verified_pair_while_publication_is_blocked(
    office_database, monkeypatch, blocked
):
    factory, shared, sources, target = office_database
    if blocked != "missing-base":
        _published_batch(factory)
    packets = _verified_workbooks(factory, shared, target)
    _write_daily_status(shared, target, packets)
    active = None
    if blocked == "active-job":
        with factory.begin() as session:
            job = ExcelImportJob(
                status="validating", selected_files=[], requested_by=office_ingestion.SYSTEM_ACTOR
            )
            session.add(job)
            session.flush()
            active = job.id
    elif blocked == "capacity":
        monkeypatch.setattr(office_ingestion, "check_capacity", lambda *_: False)
    elif blocked == "disabled-source":
        (shared / "automatic-sources.json").write_text(
            json.dumps({"sources": ["kilometraje"]}), "utf-8"
        )

    assert office_ingestion.process_office_ingestion("sqlite://", shared, sources) is False
    with factory() as session:
        assert session.scalars(select(ExcelImportJob.id)).all() == ([active] if active else [])
        assert {(row.status, row.job_id) for row in session.scalars(select(SourceCapture))} == {
            ("verified", None)
        }
    assert all(path.exists() for path in packets.values())


@pytest.mark.parametrize(
    "state",
    ["unverified-status", "stale-status", "missing-capture", "capture-loading", "published"],
)
def test_office_requires_both_fresh_bridge_statuses_and_unprocessed_evidence(
    office_database, state
):
    factory, shared, sources, target = office_database
    _published_batch(factory)
    packets = _verified_workbooks(factory, shared, target)
    updates = {
        "unverified-status": {"status": "failed"},
        "stale-status": {"target_day": str(target - timedelta(days=1))},
        "missing-capture": {"identity": uuid4().hex},
    }
    _write_daily_status(shared, target, packets, salidas=updates.get(state, {}))
    if state in {"capture-loading", "published"}:
        with factory.begin() as session:
            for row in session.scalars(select(SourceCapture)):
                if state == "published":
                    row.status = "published"
                elif row.source == "salidas":
                    row.status = "loading"

    assert office_ingestion.process_office_ingestion("sqlite://", shared, sources) is False
    with factory() as session:
        assert session.scalars(select(ExcelImportJob.id)).all() == []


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


def test_capture_sync_reads_only_unsynchronized_captures_in_one_query(tmp_path, monkeypatch):
    from allin_worker import office_ingestion as worker

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    monkeypatch.setattr(worker, "worker_resources", lambda _: (engine, factory))
    monkeypatch.setattr(worker, "check_capacity", lambda *_: True)
    now = datetime.now(UTC)
    with factory.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)

        def add(job_status, capture_status, **fields):
            job_id = uuid4()
            capture_id = uuid4()
            session.add(
                ExcelImportJob(
                    id=job_id,
                    selected_files=[],
                    status=job_status,
                    completed_at=now,
                    error_message="missing rows" if job_status == "failed" else None,
                    requested_by=actor.id,
                )
            )
            session.add(
                SourceCapture(
                    id=capture_id,
                    identity=capture_id.hex,
                    source="salidas",
                    target_day=now.date(),
                    captured_at=now,
                    status=capture_status,
                    manifest={},
                    packet_path="synthetic",
                    job_id=job_id,
                    **fields,
                )
            )
            return capture_id

        for _ in range(10):
            add("completed", "published", loaded_at=now, published_at=now)
            add("failed", "review_required", error="missing rows")
        newly_published = add("completed", "queued")
        changed_error = add("failed", "review_required")

    loaded = []
    queries = []

    def capture_loaded(capture, context):
        loaded.append(capture.id)

    def record_query(conn, cursor, statement, params, context, many):
        if statement.startswith("SELECT") and (
            "source_captures" in statement or "excel_import_jobs" in statement
        ):
            queries.append(statement)

    event.listen(SourceCapture, "load", capture_loaded)
    event.listen(engine, "before_cursor_execute", record_query)
    try:
        worker.process_office_ingestion("sqlite://", tmp_path, tmp_path / "sources")
    finally:
        event.remove(SourceCapture, "load", capture_loaded)
        event.remove(engine, "before_cursor_execute", record_query)

    assert len(queries) == 1, (len(queries), len(loaded))
    assert set(loaded) == {newly_published, changed_error}
    with factory() as session:
        capture = session.get(SourceCapture, newly_published)
        assert capture.status == "published" and capture.loaded_at == capture.published_at
        assert capture.published_at is not None
        assert session.get(SourceCapture, changed_error).error == "missing rows"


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
