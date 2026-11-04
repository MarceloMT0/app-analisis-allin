"""End-to-end API/worker tests with synthetic XLSX and isolated SQLite only."""

import asyncio
import hashlib
from collections import defaultdict
from datetime import UTC, date, datetime

import httpx
import pytest
from allin_api.config import get_settings
from allin_api.database import get_session
from allin_api.main import app
from allin_imports import PREVENTIVOS_SOURCE_SPECS, build_batch_manifest
from allin_imports.upload import job_directory
from allin_persistence import (
    Actor,
    AlertAction,
    AlertCase,
    AuditEvent,
    Base,
    CalculationRun,
    ImportBatch,
    ImportedOdometerReading,
    MaintenanceRecord,
    build_session_factory,
)
from allin_worker import excel_imports
from allin_worker.calculate_preventivos import calculate_preventivos
from allin_worker.import_batch import import_batch
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table
from sqlalchemy import create_engine, func, select

KM = "BD_Kilometraje_Allin.xlsx"
PREFIX = "/preventivos/importaciones/excel"


def _sources(folder):
    specs_by_file = defaultdict(list)
    for spec in PREVENTIVOS_SOURCE_SPECS:
        specs_by_file[spec.file_name].append(spec)
    values = {
        "PADRON": "500",
        "RECORRIDO": 1000,
        "FECHA": date(2026, 9, 1),
        "FECHA_PREVENTIVO": date(2026, 8, 1),
        "Fecha Movimiento": date(2026, 9, 1),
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
            sheet.add_table(
                Table(
                    displayName=spec.table_name,
                    ref=f"A1:{get_column_letter(len(spec.required_columns))}2",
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
    sheet.add_table(Table(displayName="tblBDKilometrajeAllin", ref=f"A1:C{len(rows) + 1}"))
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
def env(tmp_path, monkeypatch):
    root = tmp_path / "batches"
    base = root / "initial"
    base.mkdir(parents=True)
    _sources(base)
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


@pytest.mark.parametrize("warning", [False, True])
def test_office_pair_reuses_review_and_publication_after_restart(env, warning):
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
        book.active["A2"] = date(2026, 8, 1)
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
    assert excel_imports.process_next_excel_import(url, root)
    process_office_ingestion(url, shared, root)
    assert _latest(factory) != original_id
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ExcelImportJob)) == 1
        assert set(session.scalars(select(SourceCapture.status))) == {"published"}
        assert session.scalar(select(func.count()).select_from(MaintenanceRecord)) == 1
    assert not process_office_ingestion(url, shared, root)


def test_partial_upload_preview_atomic_publication_and_operations_preserved(env, monkeypatch):
    root, url, factory, old_id, _ = env
    before_hash = hashlib.sha256((root / "initial" / KM).read_bytes()).hexdigest()
    job_id = _upload(env, [(date(2026, 9, 1), "500", 1000), (date(2026, 9, 2), "500", 1100)])
    assert excel_imports.process_next_excel_import(url, root)
    job = request("GET", f"/{job_id}").json()
    assert job["status"] == "ready", job
    km = next(table for table in job["report"]["tables"] if table["source"] == "Kilometraje")
    assert km["last_valid_date"] == "2026-09-02"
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
