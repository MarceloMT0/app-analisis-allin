"""End-to-end API/worker tests with synthetic XLSX and isolated SQLite only."""

import asyncio
import hashlib
from collections import defaultdict
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import httpx
import pytest
from allin_api.config import get_settings
from allin_api.database import get_session
from allin_api.main import app
from allin_core.source_fingerprints import VERSION as SOURCE_VERSION
from allin_imports import PREVENTIVOS_SOURCE_SPECS, build_batch_manifest
from allin_imports.upload import job_directory
from allin_persistence import (
    Actor,
    AlertAction,
    AlertCase,
    AuditEvent,
    Base,
    CalculationRun,
    ExcelImportJob,
    ImportBatch,
    ImportedOdometerReading,
    ImportedSourceRow,
    MaintenanceRecord,
    build_session_factory,
)
from allin_worker import excel_imports
from allin_worker.calculate_preventivos import calculate_preventivos
from allin_worker.import_batch import import_batch
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.datetime import to_excel
from openpyxl.worksheet.table import Table
from sqlalchemy import create_engine, func, select
from test_compatibility_api import db as db

KM = "BD_Kilometraje_Allin.xlsx"
PREFIX = "/preventivos/importaciones/excel"


def _sources(folder, *, sales_date=date(2026, 9, 1)):
    specs_by_file = defaultdict(list)
    for spec in PREVENTIVOS_SOURCE_SPECS:
        specs_by_file[spec.file_name].append(spec)
    values = {
        "PADRON": "500",
        "RECORRIDO": 1000,
        "FECHA": date(2026, 9, 1),
        "FECHA_PREVENTIVO": date(2026, 8, 1),
        "Fecha Movimiento": sales_date,
        "TIPO_PREVENTIVO": "MP1",
        "STATUS": "OPERATIVO",
    }
    for name, specs in specs_by_file.items():
        workbook = Workbook()
        workbook.remove(workbook.active)
        for index, spec in enumerate(specs):
            sheet = workbook.create_sheet(f"source{index}")
            sheet.append(list(spec.required_columns))
            sheet.append([values.get(column, "X") for column in spec.required_columns])
            # Match the real cutoff contract without changing production thresholds.
            # Keep the original row for padrón 500 and add 20 other buses on that day.
            if name in (KM, "BD_SalidasERP.xlsx", "BD_Flota_Allin.xlsx"):
                for padron in range(501, 521):
                    sheet.append(
                        [
                            str(padron)
                            if column in ("PADRON", "Padron")
                            else values.get(column, "X")
                            for column in spec.required_columns
                        ]
                    )
            sheet.add_table(
                Table(
                    displayName=spec.table_name,
                    ref=f"A1:{get_column_letter(len(spec.required_columns))}{sheet.max_row}",
                )
            )
        workbook.save(folder / name)
        workbook.close()


def _km(path, rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["FECHA", "PADRON", "RECORRIDO"])
    for row in rows:
        sheet.append(row)
    # Preserve enough valid readings at the unchanged common cutoff in partial uploads.
    coverage_day = min([date(2026, 9, 1), *(row[0] for row in rows)])
    for padron in range(501, 521):
        sheet.append([coverage_day, str(padron), 1000])
    sheet.add_table(Table(displayName="tblBDKilometrajeAllin", ref=f"A1:C{sheet.max_row}"))
    workbook.save(path)
    workbook.close()


def request(method, path="", **kwargs):
    async def invoke():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.request(method, PREFIX + path, **kwargs)

    return asyncio.run(invoke())


@pytest.fixture
def env(tmp_path, monkeypatch, request):
    root = tmp_path / "batches"
    base = root / "initial"
    base.mkdir(parents=True)
    _sources(base, **getattr(request, "param", {}))
    (base / "manifest.json").write_text(
        build_batch_manifest(base).model_dump_json(), encoding="utf-8"
    )
    url = f"sqlite+pysqlite:///{(tmp_path / 'test.db').as_posix()}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    imported = import_batch(base, url)
    calculate_preventivos(url)
    actor_id = get_settings().allin_local_user_id
    with factory() as session:
        actor = session.get(Actor, actor_id)
        if actor is None:
            session.add(Actor(id=actor_id, display_name="QA"))
            session.flush()
        session.add(
            MaintenanceRecord(
                padron="500",
                maintenance_type="MP1",
                performed_on=date(2026, 8, 2),
                odometer_km=900,
                work_order="QA-OP",
                status="confirmed",
                created_by=actor_id,
                updated_by=actor_id,
            )
        )
        alert = session.scalar(select(AlertCase).limit(1))
        session.add(AlertAction(alert_case_id=alert.id, status="reviewed", actor_id=actor_id))
        session.commit()

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override
    monkeypatch.setattr(get_settings(), "allin_source_batch_root", root)
    yield root, url, factory, imported.batch_id, tmp_path
    app.dependency_overrides.clear()
    engine.dispose()


def _upload(env, rows=None):
    root, _, _, _, tmp = env
    source = root / "initial" / KM
    if rows is not None:
        source = tmp / KM
        _km(source, rows)
    response = request("POST", json={"selected_files": [KM]})
    assert response.status_code == 201, response.text
    job = response.json()
    response = request("PUT", f"/{job['id']}/archivos/{KM}", content=source.read_bytes())
    assert response.status_code == 200, response.text
    assert request("POST", f"/{job['id']}/validar").json()["status"] == "queued"
    return job["id"]


def _approve(job_id):
    response = request(
        "POST", f"/{job_id}/confirmar", json={"complete_sources": True, "accept_warnings": True}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _latest(factory):
    with factory() as session:
        return session.scalar(
            select(ImportBatch.id)
            .where(ImportBatch.status == "published")
            .order_by(ImportBatch.published_at.desc())
            .limit(1)
        )


@pytest.mark.parametrize("unsynchronized", ["sha256", "size_bytes"])
def test_review_checks_the_uploaded_hash_and_size_independently(tmp_path, unsynchronized):
    _sources(tmp_path)
    source = next(file for file in build_batch_manifest(tmp_path).files if file.file_name == KM)
    original = {"sha256": source.sha256, "size_bytes": source.size_bytes}
    changed = {"sha256": "0" * 64, "size_bytes": source.size_bytes + 1}
    upload = {KM: {**original, unsynchronized: changed[unsynchronized]}}
    with pytest.raises(ValueError, match="archivo cambio despues de cargarlo"):
        excel_imports._verified_review_manifest(tmp_path, [KM], upload)
    assert not (tmp_path / "manifest.json").exists()
    _, files = excel_imports._verified_review_manifest(tmp_path, [KM], {KM: original})
    assert {item["file_name"] for item in files if item["origin"] == "uploaded"} == {KM}
    assert (tmp_path / "manifest.json").is_file()


def test_review_reuses_only_the_latest_completed_report_for_the_same_base_and_reader(db):
    factory, _, batch = db
    now = datetime.now(UTC)
    actor_id = UUID(int=500)
    with factory.begin() as session:
        base = session.get(ImportBatch, batch)
        base.manifest = {"reader_version": excel_imports.READER_VERSION}
        other = ImportBatch(
            batch_key="other-review-base",
            status="published",
            source_path="synthetic",
            source_created_at=now,
            published_at=now,
            manifest=base.manifest,
        )
        session.add_all([Actor(id=actor_id, display_name="QA revisión"), other])
        session.flush()
        assert excel_imports._previous_review(session, None) == {}
        assert excel_imports._previous_review(session, base) == {}
        for offset, state, result, title in (
            (1, "completed", batch, "anterior"),
            (2, "completed", batch, "vigente"),
            (3, "failed", batch, "fallido"),
            (4, "completed", other.id, "otro lote"),
        ):
            session.add(
                ExcelImportJob(
                    result_batch_id=result,
                    requested_by=actor_id,
                    selected_files=[KM],
                    completed_at=now + timedelta(minutes=offset),
                    status=state,
                    report={"summary": title},
                )
            )
        assert excel_imports._previous_review(session, base) == {"summary": "vigente"}
        base.manifest = {"reader_version": "older-reader"}
        assert excel_imports._previous_review(session, base) == {}


@pytest.mark.parametrize(
    ("text_day", "previous_sales"),
    [("2026-09-03", "2026-09-04"), ("2026-09-05", "2026-09-05")],
    ids=["latest-serial", "latest-timestamp"],
)
def test_review_compares_only_the_previous_batch_dates_for_the_same_source(
    db, text_day, previous_sales
):
    factory, _, batch = db
    now = datetime.now(UTC)
    with factory.begin() as session:
        base = session.get(ImportBatch, batch)
        foreign = ImportBatch(
            batch_key="foreign-date",
            status="published",
            source_path="synthetic",
            source_created_at=now,
            published_at=now,
            manifest={},
        )
        session.add(foreign)
        session.flush()
        for row, scope, day in (
            (1, batch, date(2026, 9, 2)),
            (2, foreign.id, date(2026, 9, 8)),
        ):
            session.add(
                ImportedOdometerReading(
                    batch_id=scope,
                    source_row_number=row,
                    padron="500",
                    reading_date=day,
                    distance_km=1000,
                )
            )
        for row, scope, alias, day in (
            (101, batch, "Salidas", text_day + "T04:00:00"),
            (102, batch, "Flota", "2026-09-07"),
            (103, foreign.id, "Salidas", "2026-09-08"),
            (104, batch, "Salidas", to_excel(date(2026, 9, 4)) + 0.5),
            (105, batch, "Salidas", "20260902"),
        ):
            session.add(
                ImportedSourceRow(
                    batch_id=scope,
                    source_alias=alias,
                    source_row_number=row,
                    payload={"Fecha Movimiento": day},
                )
            )
        report = {
            "tables": [
                {"source": "Kilometraje", "last_valid_date": "2026-09-02"},
                {"source": "Salidas", "last_valid_date": "2026-09-01"},
                {"source": "HistoricoPreventivo", "last_valid_date": "2026-09-02"},
            ],
            "warnings": [],
        }
        excel_imports._compare_source_dates(session, base, report)
        assert [table["previous_last_valid_date"] for table in report["tables"]] == [
            "2026-09-02",
            previous_sales,
            None,
        ]
        assert report["warnings"] == [f"Salidas: la ultima fecha retrocede desde {previous_sales}."]
        no_valid_rows = {"tables": [{"source": "Salidas", "last_valid_date": None}], "warnings": []}
        excel_imports._compare_source_dates(session, base, no_valid_rows)
        assert no_valid_rows["warnings"] == []


@pytest.mark.parametrize(
    "env", [{"sales_date": to_excel(date(2026, 9, 1))}], indirect=True, ids=["serial-sales"]
)
def test_partial_review_accepts_numeric_excel_dates_from_the_published_sales_workbook(env):
    root, url, factory, prior, _ = env
    job_id = _upload(env, [(date(2026, 9, 2), "500", 1100)])
    assert excel_imports.process_next_excel_import(url, root) is True
    job = request("GET", f"/{job_id}").json()
    assert job["status"] == "ready", job["error_message"]
    sales = next(table for table in job["report"]["tables"] if table["source"] == "Salidas")
    assert sales["previous_last_valid_date"] == sales["last_valid_date"] == "2026-09-01"
    assert _latest(factory) == prior


def test_review_reads_the_compatible_published_sales_dates_without_raw_rows(db):
    from sqlalchemy import event

    factory, _, batch = db
    statements = []

    def observe(_connection, _cursor, statement, _parameters, _context, _many):
        statements.append(statement)

    with factory.begin() as session:
        base = session.get(ImportBatch, batch)
        base.manifest = {
            "erp_sources": {
                "source_version": SOURCE_VERSION,
                "dates": {"2026-09-02": 3, "2026-09-03": 2},
            }
        }
        session.flush()
        report = {
            "tables": [{"source": "Salidas", "last_valid_date": "2026-09-03"}],
            "warnings": [],
        }
        engine = session.get_bind()
        event.listen(engine, "before_cursor_execute", observe)
        try:
            excel_imports._compare_source_dates(session, base, report)
        finally:
            event.remove(engine, "before_cursor_execute", observe)

        assert report["tables"][0]["previous_last_valid_date"] == "2026-09-03"
        assert report["warnings"] == []
        assert len(statements) == 1 and "import_odometer_readings" in statements[0]


def test_review_reuses_valid_unchanged_tables_and_only_parallelizes_a_changed_daily_pair(
    tmp_path, monkeypatch
):
    import shutil
    from concurrent.futures import ThreadPoolExecutor

    from allin_imports import upload
    from openpyxl import load_workbook

    previous, current = (tmp_path / name for name in ("previous", "current"))
    previous.mkdir()
    current.mkdir()
    _sources(previous)
    for path in previous.glob("*.xlsx"):
        shutil.copyfile(path, current / path.name)
    original = build_batch_manifest(previous)
    inspected = upload.inspect_sources(previous, {})
    previous_report = {
        **inspected,
        "tables": [
            {**row, "invalid_rows": 1} if row["source"] == "Flota" else row
            for row in inspected["tables"]
        ],
    }
    calls = []

    class ReviewThreads(ThreadPoolExecutor):
        def __init__(self, max_workers, *, mp_context):
            super().__init__(max_workers=max_workers)

    def inspect(*args, **kwargs):
        calls.append((kwargs["parallel_daily"], set(kwargs["reused_tables"])))
        return upload.inspect_sources(*args, **kwargs)

    monkeypatch.setattr(excel_imports, "inspect_sources", inspect)
    monkeypatch.setattr(upload, "ProcessPoolExecutor", ReviewThreads)
    sales = "BD_SalidasERP.xlsx"
    _km(current / KM, [(date(2026, 9, 2), "500", 1100)])
    first = excel_imports._inspect_review(
        current, [KM, sales], build_batch_manifest(current), original, {}, previous_report
    )
    assert calls[0][0] is False
    assert {"Salidas"} <= calls[0][1]
    assert {"Kilometraje", "Flota"}.isdisjoint(calls[0][1])
    assert "Kilometraje" in first["_prepared_rows"] and "Salidas" not in first["_prepared_rows"]

    book = load_workbook(current / sales)
    quantity = next(cell.column for cell in book.active[1] if cell.value == "Cantidad")
    book.active.cell(2, quantity).value = 5
    book.save(current / sales)
    book.close()
    manifest = build_batch_manifest(current)
    second = excel_imports._inspect_review(
        current, [KM, sales], manifest, original, {}, previous_report
    )
    assert calls[1][0] is True
    assert {"Kilometraje", "Salidas", "Flota"}.isdisjoint(calls[1][1])
    assert {"Kilometraje", "Salidas"} <= second["_prepared_rows"].keys()
    excel_imports._inspect_review(
        current, [KM, sales, "BD_Flota_Allin.xlsx"], manifest, original, {}, previous_report
    )
    assert calls[2][0] is False


def test_excel_worker_polls_one_job_with_skip_locked_and_respects_advisory_lock(
    db, tmp_path, monkeypatch
):
    from sqlalchemy import event
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.orm import Session

    factory, _, _ = db
    engine = factory.kw["bind"]
    monkeypatch.setattr(excel_imports, "worker_resources", lambda _: (engine, factory))
    statements = []

    def observe(state):
        statements.append(
            " ".join(str(state.statement.compile(dialect=postgresql.dialect())).split())
        )

    @contextmanager
    def busy(_engine):
        yield False

    event.listen(Session, "do_orm_execute", observe)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(excel_imports, "worker_lock", busy)
            assert excel_imports.process_next_excel_import("sqlite://", tmp_path) is False
        assert statements == []
        assert excel_imports.process_next_excel_import("sqlite://", tmp_path) is False
    finally:
        event.remove(Session, "do_orm_execute", observe)
    claims = [statement for statement in statements if statement.startswith("SELECT ")]
    assert len(claims) == 1 and "FOR UPDATE SKIP LOCKED" in claims[0]


@pytest.mark.parametrize("warning", [False, True])
def test_office_pair_reuses_review_and_publication_after_restart(env, monkeypatch, warning):
    import json
    from datetime import timedelta
    from zoneinfo import ZoneInfo

    from allin_imports.captures import stage_capture
    from allin_persistence import ExcelImportJob
    from allin_persistence.office_models import SourceCapture
    from allin_worker.calculate_preventivos import close_worker_resources
    from allin_worker.office_ingestion import process_office_ingestion

    root, url, factory, original_id, temporary = env
    shared = temporary / "office"
    bridge = shared / "bridge"
    target = datetime.now(ZoneInfo("America/Lima")).date() - timedelta(days=1)
    changed = temporary / KM
    rows = [(date(2026, 9, 1), "500", 1000), (target, "500", 1200)]
    _km(changed, rows)
    salidas = root / "initial/BD_SalidasERP.xlsx"
    if warning:
        from openpyxl import load_workbook

        book = load_workbook(salidas)
        for row in book.active.iter_rows(min_row=2):
            row[0].value = date(2026, 8, 1)
        salidas = temporary / "BD_SalidasERP.xlsx"
        book.save(salidas)
        book.close()
    states = {}
    for source, path in (
        ("kilometraje", changed),
        ("salidas", salidas),
    ):
        folder = stage_capture(
            bridge / "inbox",
            source,
            path,
            target,
            datetime.now(UTC),
            "office-receipt",
            {},
            stable_seconds=0,
        )
        states[source] = {"status": "verified", "identity": folder.name, "target_day": str(target)}
    (bridge / "bridge-status.json").write_text(json.dumps(states), "utf-8")
    assert process_office_ingestion(url, shared, root)
    assert excel_imports.process_next_excel_import(url, root)
    close_worker_resources()
    process_office_ingestion(url, shared, root)
    with factory() as session:
        job = session.scalar(select(ExcelImportJob))
        assert job.status == ("ready" if warning else "approved")
        if warning:
            assert job.report["warnings"]
            assert set(session.scalars(select(SourceCapture.status))) == {"review_required"}
    if warning:
        assert _latest(factory) == original_id
        return
    calculate = excel_imports.calculate_preventivos

    def verify_loaded_captures(database_url, batch_id):
        with factory() as session:
            captures = session.scalars(select(SourceCapture)).all()
            assert {capture.source for capture in captures} == {"kilometraje", "salidas"}
            assert {capture.status for capture in captures} == {"loaded"}
            assert all(capture.loaded_at is not None for capture in captures)
        return calculate(database_url, batch_id)

    monkeypatch.setattr(excel_imports, "calculate_preventivos", verify_loaded_captures)
    assert excel_imports.process_next_excel_import(url, root)
    process_office_ingestion(url, shared, root)
    assert _latest(factory) != original_id
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ExcelImportJob)) == 1
        assert set(session.scalars(select(SourceCapture.status))) == {"published"}
        assert session.scalar(select(func.count()).select_from(MaintenanceRecord)) == 1
    assert not process_office_ingestion(url, shared, root)


def test_daily_pair_reads_workbooks_once_and_reconciles_late_correction(env, monkeypatch, caplog):
    from collections import Counter
    from concurrent.futures import ThreadPoolExecutor

    from allin_imports import excel_tables, upload
    from allin_persistence import DerivedAnalysisMovement, ImportedSourceRow
    from openpyxl import load_workbook
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    caplog.set_level("INFO", logger="allin.worker.performance")
    root, url, factory, _, temporary = env
    sales = "BD_SalidasERP.xlsx"
    original_load = excel_tables.load_workbook
    opened = Counter()

    def load(path, *args, **kwargs):
        opened[path.name] += 1
        return original_load(path, *args, **kwargs)

    monkeypatch.setattr(excel_tables, "load_workbook", load)

    class ReviewThreads(ThreadPoolExecutor):
        def __init__(self, max_workers, *, mp_context):
            super().__init__(max_workers=max_workers)

    # Keep the workbook counter local. The subprocess path is covered separately.
    monkeypatch.setattr(upload, "ProcessPoolExecutor", ReviewThreads)
    queries = []

    def record(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().startswith("SELECT") and "FROM import_odometer_readings" in statement:
            queries.append(statement)

    def publish():
        event.listen(Engine, "before_cursor_execute", record)
        try:
            return excel_imports.process_next_excel_import(url, root)
        finally:
            event.remove(Engine, "before_cursor_execute", record)

    first_day, later = date(2026, 9, 1), date(2026, 9, 2)
    spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Salidas")

    for late in (False, True):
        book = Workbook()
        sheet = book.active
        sheet.append([*spec.required_columns, "Descripcion Formulario", "Sede"])
        for padron in range(500, 521):
            row = [first_day, "OT", "QA.N", "Repuesto", 2, str(padron), "Salida", "BERLIN"]
            sheet.append(row)
            if padron == 500:
                sheet.append(row)
        if late:
            sheet.append([later, "OT", "QA.N", "Repuesto", 2, "500", "Anulacion", "BERLIN"])
            for padron in range(501, 520):
                sheet.append(
                    [later, "OT-2", "QA.N", "Repuesto", 1, str(padron), "Salida", "BERLIN"]
                )
        sheet.add_table(Table(displayName=spec.table_name, ref=f"A1:H{sheet.max_row}"))
        book.save(temporary / sales)
        book.close()
        _km(temporary / KM, [(first_day, "500", 1700 if late else 1000)])
        if late:
            km_book = load_workbook(temporary / KM)
            km_sheet = km_book.active
            for padron in range(500, 521):
                km_sheet.append([later, str(padron), 100])
            km_sheet.tables["tblBDKilometrajeAllin"].ref = f"A1:C{km_sheet.max_row}"
            km_book.save(temporary / KM)
            km_book.close()

        created = request("POST", json={"selected_files": [sales, KM]})
        assert created.status_code == 201
        job = created.json()["id"]
        for name in (sales, KM):
            assert (
                request(
                    "PUT", f"/{job}/archivos/{name}", content=(temporary / name).read_bytes()
                ).status_code
                == 200
            )
        assert request("POST", f"/{job}/validar").json()["status"] == "queued"
        opened.clear()
        queries.clear()
        assert excel_imports.process_next_excel_import(url, root)
        _approve(job)
        reviewed = opened.copy()
        assert reviewed[sales] == reviewed[KM] == 1
        if late:
            assert set(reviewed) == {sales, KM}
        assert publish()
        assert request("GET", f"/{job}").json()["status"] == "completed"
        assert opened == reviewed
        assert len(queries) == 1
        if late:
            assert any("'km_series_only': 1" in record.getMessage() for record in caplog.records)

        batch = _latest(factory)
        with factory() as session:
            source_rows = session.scalars(
                select(ImportedSourceRow).where(
                    ImportedSourceRow.batch_id == batch,
                    ImportedSourceRow.source_alias == "Salidas",
                )
            ).all()
            originals = [
                row
                for row in source_rows
                if row.payload["Padron"] == "500"
                and row.payload["Descripcion Formulario"] == "Salida"
            ]
            assert len(originals) == 2
            assert originals[0].payload == originals[1].payload
            result = session.scalar(
                select(DerivedAnalysisMovement).where(
                    DerivedAnalysisMovement.batch_id == batch,
                    DerivedAnalysisMovement.padron == "500",
                )
            )
            assert result.quantity == (2 if late else 4)
            assert result.movement_count == (1 if late else 2)
            assert result.odometer_km == (1700 if late else 1000)

    from allin_persistence.models import DerivedAnalysisSite
    from allin_persistence.products import product_run_id

    def latest_run(session, batch_id):
        return session.scalar(
            select(CalculationRun.id)
            .where(
                CalculationRun.batch_id == batch_id,
                CalculationRun.calculation_type == "preventive_status",
                CalculationRun.status == "published",
            )
            .order_by(CalculationRun.published_at.desc())
            .limit(1)
        )

    previous_batch = _latest(factory)
    book = load_workbook(temporary / sales)
    sheet = book.active
    for row in sheet.iter_rows(min_row=2):
        if row[5].value == "500":
            row[7].value = "COGORNO"
    book.save(temporary / sales)
    book.close()
    job = request("POST", json={"selected_files": [sales]}).json()["id"]
    assert (
        request(
            "PUT", f"/{job}/archivos/{sales}", content=(temporary / sales).read_bytes()
        ).status_code
        == 200
    )
    assert request("POST", f"/{job}/validar").json()["status"] == "queued"
    opened.clear()
    queries.clear()
    assert excel_imports.process_next_excel_import(url, root)
    _approve(job)
    assert publish()
    assert request("GET", f"/{job}").json()["status"] == "completed"
    assert opened == {sales: 1}
    assert not queries
    new_batch = _latest(factory)
    with factory() as session:
        previous = latest_run(session, previous_batch)
        current = latest_run(session, new_batch)
        for product in ("historical", "repeated", "projection", "historical_demand"):
            assert product_run_id(session, current, product) == product_run_id(
                session, previous, product
            )
        attribution = session.scalar(
            select(DerivedAnalysisSite.site)
            .join(
                DerivedAnalysisMovement,
                DerivedAnalysisMovement.id == DerivedAnalysisSite.movement_id,
            )
            .where(
                DerivedAnalysisMovement.calculation_run_id == current,
                DerivedAnalysisMovement.padron == "500",
            )
        )
        assert attribution == "COGORNO"


def test_parallel_review_matches_sequential_and_recovers_after_failure(tmp_path, monkeypatch):
    import gzip
    import shutil
    from concurrent.futures import Future
    from concurrent.futures.process import BrokenProcessPool

    from allin_imports import prepared_rows, upload

    sequential, parallel = (tmp_path / name for name in ("sequential", "parallel"))
    sequential.mkdir()
    parallel.mkdir()
    _sources(sequential)
    specs = [spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias in upload.DAILY_REVIEW_SOURCES]
    for spec in specs:
        shutil.copyfile(sequential / spec.file_name, parallel / spec.file_name)
    original = upload.inspect_sources(sequential, {})
    counts = {table["source"]: table["row_count"] + 1 for table in original["tables"]}
    reused = {
        table["source"]: table
        for table in original["tables"]
        if table["source"] not in upload.DAILY_REVIEW_SOURCES
    }
    fingerprints = {
        spec.file_name: prepared_rows.digest(sequential / spec.file_name) for spec in specs
    }

    def inspect(folder, parallel_daily):
        hashes = {}
        report = upload.inspect_sources(
            folder,
            counts,
            fingerprints=fingerprints,
            prepared_hashes=hashes,
            reused_tables=reused,
            parallel_daily=parallel_daily,
        )
        return report, hashes

    expected, expected_hashes = inspect(sequential, False)
    (parallel / KM).write_bytes(b"invalid workbook")
    with pytest.raises(ValueError, match="no es un XLSX valido"):
        inspect(parallel, True)
    assert not list(parallel.glob(".review-*"))
    assert not list(parallel.glob(".prepared-*"))

    shutil.copyfile(sequential / KM, parallel / KM)
    actual, actual_hashes = inspect(parallel, True)
    assert actual == expected
    for spec in specs:
        files = [prepared_rows.prepared_path(folder, spec) for folder in (sequential, parallel)]
        assert gzip.decompress(files[0].read_bytes()) == gzip.decompress(files[1].read_bytes())
        assert prepared_rows.digest(files[1]) == actual_hashes[spec.alias]["rows"]
        index_args = (spec, fingerprints[spec.file_name])
        assert prepared_rows.read_source_index(
            parallel, *index_args, actual_hashes[spec.alias]["index"]
        ) == prepared_rows.read_source_index(
            sequential, *index_args, expected_hashes[spec.alias]["index"]
        )

    class CrashedReviewPool:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exception):
            pass

        def submit(self, function, batch_dir, prepared_dir, *args):
            (prepared_dir / "unfinished").touch()
            future = Future()
            future.set_exception(BrokenProcessPool("review process ended"))
            return future

    monkeypatch.setattr(upload, "ProcessPoolExecutor", CrashedReviewPool)
    fallback, fallback_hashes = inspect(parallel, True)
    assert fallback == expected
    assert fallback_hashes.keys() == expected_hashes.keys()
    assert not list(parallel.glob(".review-*"))


def test_partial_upload_preview_atomic_publication_and_operations_preserved(
    env, monkeypatch, caplog
):
    root, url, factory, old_id, _ = env
    clock = iter((1.0, 1.125, 2.0, 2.250))
    monkeypatch.setattr(excel_imports, "perf_counter", lambda: next(clock))
    caplog.set_level("INFO", logger="allin.worker.performance")
    before_hash = hashlib.sha256((root / "initial" / KM).read_bytes()).hexdigest()
    job_id = _upload(env, [(date(2026, 9, 1), "500", 1000), (date(2026, 9, 2), "500", 1100)])
    assert excel_imports.process_next_excel_import(url, root)
    job = request("GET", f"/{job_id}").json()
    assert job["status"] == "ready", job
    km = next(table for table in job["report"]["tables"] if table["source"] == "Kilometraje")
    assert km["last_valid_date"] == "2026-09-02"
    assert km["previous_row_count"] == 21
    assert len([file for file in job["report"]["files"] if file["origin"] == "previous"]) == 6
    assert (
        request("POST", f"/{job_id}/confirmar", json={"complete_sources": False}).status_code == 422
    )
    assert _latest(factory) == old_id
    _approve(job_id)
    _approve(job_id)  # idempotent approval
    original = excel_imports.calculate_preventivos

    def checked_calculate(database_url, batch_id):
        assert _latest(factory) == old_id
        with factory() as session:
            assert session.get(ImportBatch, batch_id).status == "staged"
        return original(database_url, batch_id)

    monkeypatch.setattr(excel_imports, "calculate_preventivos", checked_calculate)
    assert excel_imports.process_next_excel_import(url, root)
    job = request("GET", f"/{job_id}").json()
    assert job["status"] == "completed", job
    assert _latest(factory) != old_id
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(MaintenanceRecord)) == 1
        assert session.scalar(select(func.count()).select_from(AlertAction)) == 1
        assert session.scalar(select(func.count()).select_from(AuditEvent)) >= 4
        assert session.scalar(select(func.max(ImportedOdometerReading.reading_date))) == date(
            2026, 9, 2
        )
    assert hashlib.sha256((root / "initial" / KM).read_bytes()).hexdigest() == before_hash
    assert "stage=review ms=125.00 status=ready" in caplog.text
    assert "stage=import ms=250.00" in caplog.text
    assert not excel_imports.process_next_excel_import(url, root)


def test_identical_upload_is_noop(env):
    root, url, factory, old_id, _ = env
    job_id = _upload(env)
    excel_imports.process_next_excel_import(url, root)
    assert request("GET", f"/{job_id}").json()["status"] == "unchanged"
    assert _latest(factory) == old_id
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ImportBatch)) == 1
        assert session.scalar(select(func.count()).select_from(CalculationRun)) == 1


def test_excel_review_accepts_the_same_published_batch_chosen_by_the_api_when_dates_tie(env):
    root, url, factory, original_id, _ = env
    preferred = UUID(int=0)
    with factory.begin() as session:
        original = session.get(ImportBatch, original_id)
        session.add(
            ImportBatch(
                id=preferred,
                batch_key="same-publication-time",
                source_path=original.source_path,
                status="published",
                source_created_at=original.source_created_at,
                published_at=original.published_at,
                manifest=original.manifest,
            )
        )

    job_id = _upload(env)
    assert request("GET", f"/{job_id}").json()["base_batch_id"] == str(preferred)
    assert excel_imports.process_next_excel_import(url, root) is True
    job = request("GET", f"/{job_id}").json()
    assert job["status"] == "unchanged", job["error_message"]
    assert job["report"]["base_batch_key"] == "same-publication-time"


@pytest.mark.parametrize("value", [None, "NaN", "infinity", "pendiente"])
def test_missing_or_nonfinite_km_never_published(env, value):
    root, url, factory, old_id, _ = env
    job_id = _upload(env, [(date(2026, 9, 2), "500", value)])
    excel_imports.process_next_excel_import(url, root)
    job = request("GET", f"/{job_id}").json()
    assert job["status"] == "failed"
    assert any("Kilometraje" in error for error in job["report"]["errors"])
    assert _latest(factory) == old_id
    assert (
        request("POST", f"/{job_id}/confirmar", json={"complete_sources": True}).status_code == 409
    )


def test_failure_after_import_keeps_last_good_batch(env, monkeypatch):
    root, url, factory, old_id, _ = env
    job_id = _upload(env, [(date(2026, 9, 2), "500", 1100)])
    excel_imports.process_next_excel_import(url, root)
    _approve(job_id)

    def fail(*args):
        raise RuntimeError("sensitive payload must not appear")

    monkeypatch.setattr(excel_imports, "calculate_preventivos", fail)
    excel_imports.process_next_excel_import(url, root)
    job = request("GET", f"/{job_id}").json()
    assert job["status"] == "failed"
    assert "sensitive" not in job["error_message"]
    assert _latest(factory) == old_id
    with factory() as session:
        assert (
            session.scalar(select(ImportBatch.status).where(ImportBatch.id != old_id)) == "staged"
        )


def test_crash_after_publication_recovers_without_duplicate_import(env, monkeypatch):
    root, url, factory, old_id, _ = env
    job_id = _upload(env, [(date(2026, 9, 2), "500", 1100)])
    excel_imports.process_next_excel_import(url, root)
    _approve(job_id)
    original = excel_imports._publish

    def crash(*args):
        original(*args)
        raise SystemExit("simulated process exit after DB publication")

    monkeypatch.setattr(excel_imports, "_publish", crash)
    with pytest.raises(SystemExit):
        excel_imports.process_next_excel_import(url, root)
    assert _latest(factory) != old_id
    monkeypatch.setattr(excel_imports, "_publish", original)
    excel_imports.process_next_excel_import(url, root)
    assert request("GET", f"/{job_id}").json()["status"] == "completed"
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ImportBatch)) == 2
        assert session.scalar(select(func.count()).select_from(CalculationRun)) == 2


def test_excel_restart_resumes_only_the_interrupted_job_and_its_batch(env):
    root, url, factory, _, _ = env
    job_id = UUID(_upload(env, [(date(2026, 9, 2), "500", 1100)]))
    with factory.begin() as session:
        job = session.get(ExcelImportJob, job_id)
        job.status = "validating"
        other = ExcelImportJob(
            status="cancelled", requested_by=job.requested_by, selected_files=[KM]
        )
        session.add(other)
        session.flush()
        unrelated_id = other.id
    assert excel_imports.process_next_excel_import(url, root) is True
    assert request("GET", f"/{job_id}").json()["status"] == "ready"
    _approve(job_id)
    folder = job_directory(root, job_id)
    manifest = build_batch_manifest(folder)
    with factory.begin() as session:
        session.get(ExcelImportJob, job_id).status = "importing"
        batch = ImportBatch(
            batch_key=folder.name,
            status="importing",
            source_created_at=manifest.created_at,
            source_path=str(folder),
            manifest=manifest.model_dump(mode="json"),
        )
        session.add(batch)
        session.flush()
        interrupted_id = batch.id
    assert excel_imports.process_next_excel_import(url, root) is True
    job = request("GET", f"/{job_id}").json()
    assert job["status"] == "completed", job["error_message"]
    assert job["result_batch_id"] == str(interrupted_id)
    assert _latest(factory) == interrupted_id
    with factory() as session:
        assert session.get(ExcelImportJob, unrelated_id).status == "cancelled"
        assert session.scalar(select(func.count()).select_from(ImportBatch)) == 2


def test_old_date_requires_acknowledgement_and_changed_base_blocks(env):
    root, url, factory, _, _ = env
    job_id = _upload(env, [(date(2026, 8, 1), "500", 950)])
    excel_imports.process_next_excel_import(url, root)
    assert request("GET", f"/{job_id}").json()["report"]["warnings"]
    assert (
        request("POST", f"/{job_id}/confirmar", json={"complete_sources": True}).status_code == 422
    )
    with factory() as session:
        session.add(
            ImportBatch(
                batch_key="newer",
                source_path="unused",
                status="published",
                source_created_at=datetime.now(UTC),
                published_at=datetime.now(UTC),
                manifest={},
            )
        )
        session.commit()
    assert (
        request(
            "POST", f"/{job_id}/confirmar", json={"complete_sources": True, "accept_warnings": True}
        ).status_code
        == 409
    )


def test_damaged_prepared_file_falls_back_to_verified_workbook(env, monkeypatch):
    from uuid import UUID

    from allin_imports import excel_tables

    root, url, factory, old_id, _ = env
    job = _upload(env, [(date(2026, 9, 1), "500", 1500)])
    assert excel_imports.process_next_excel_import(url, root)
    (job_directory(root, UUID(job)) / ".prepared-Kilometraje.jsonl.gz").write_bytes(b"broken")
    original = excel_tables.load_workbook
    opened = []

    def load(path, *args, **kwargs):
        opened.append(path.name)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(excel_tables, "load_workbook", load)
    _approve(job)
    assert excel_imports.process_next_excel_import(url, root)
    assert request("GET", f"/{job}").json()["status"] == "completed"
    assert opened == [KM]
    assert _latest(factory) != old_id


def test_filename_limits_cancel_and_tampering(env, monkeypatch):
    from allin_api.routes import excel_imports as routes

    root, url, factory, old_id, _ = env
    for names in [["../outside.xlsx"], [KM, KM], ["fake.xlsm"], []]:
        assert request("POST", json={"selected_files": names}).status_code == 422
    job = request("POST", json={"selected_files": [KM]}).json()
    assert request("POST", json={"selected_files": [KM]}).status_code == 409
    assert request("POST", f"/{job['id']}/validar").status_code == 422
    monkeypatch.setattr(routes, "MAX_FILE_BYTES", 4)
    assert request("PUT", f"/{job['id']}/archivos/{KM}", content=b"too large").status_code == 413
    assert not list(root.rglob("*.part"))
    assert request("POST", f"/{job['id']}/descartar").json()["status"] == "cancelled"
    monkeypatch.setattr(routes, "MAX_FILE_BYTES", 64 * 1024 * 1024)
    job_id = _upload(env, [(date(2026, 9, 2), "500", 1100)])
    excel_imports.process_next_excel_import(url, root)
    from uuid import UUID

    folder = job_directory(root, UUID(job_id))
    _km(folder / KM, [(date(2026, 9, 2), "500", 9999)])
    _approve(job_id)
    excel_imports.process_next_excel_import(url, root)
    assert request("GET", f"/{job_id}").json()["status"] == "failed"
    assert _latest(factory) == old_id
