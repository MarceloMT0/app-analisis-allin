from collections import defaultdict
from datetime import date
from pathlib import Path
from shutil import copy2
from uuid import uuid4

import allin_worker.import_batch as batch_worker
import pytest
from allin_core.source_fingerprints import VERSION as FINGERPRINT_VERSION
from allin_imports import PREVENTIVOS_SOURCE_SPECS, build_batch_manifest
from allin_persistence import (
    Actor,
    AlertCase,
    AuditEvent,
    Base,
    CalculationRun,
    ComponentFrequencyOverride,
    DerivedAnalysisMovement,
    DerivedHistoricalLifeSnapshot,
    DerivedPreventiveStatus,
    ImportBatch,
    ImportedMaintenance,
    ImportedOdometerReading,
    ImportedSourceRow,
    ImportedVehicle,
    RecalculationJob,
    build_session_factory,
)
from allin_worker.calculate_preventivos import calculate_preventivos, run_next_job
from allin_worker.import_batch import import_batch
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table
from sqlalchemy import create_engine, event, func, insert, select, update
from sqlalchemy.orm import Session


def _sample_value(column: str):
    if column in {"PADRON", "Padron"}:
        return "500"
    if column == "FAMILIA":
        return "FAMILIA QA"
    if column == "ACTIVO_PLAN":
        return "SI"
    if column == "CODIGO_PRODUCTO":
        return "QA.N"
    if column == "TIPOS_ACTIVIDAD":
        return "CAMBIO"
    if column == "ACTIVIDADES":
        return "CAMBIAR COMPONENTE QA"
    if column == "FRECUENCIA_KM":
        return 15000
    if column == "MP_APLICA":
        return "MP1"
    if column in {"FECHA", "FECHA_PREVENTIVO", "Fecha Movimiento"}:
        return date(2026, 9, 3)
    if column == "RECORRIDO":
        return 1000
    if column == "TIPO_PREVENTIVO":
        return "MP1"
    if column == "STATUS":
        return "OPERATIVO"
    if column == "Codigo Producto":
        return "QA.N"
    if column == "Componente Controlado":
        return "COMPONENTE QA"
    if column == "Sistema":
        return "SISTEMA QA"
    if column == "Cantidad":
        return 1
    if column == "Frecuencia Km":
        return 15000
    if column == "Cantidad Minima Cambio":
        return 1
    if column == "Activo en Ficha":
        return "SI"
    return "X"


def _create_source_workbooks(batch_dir: Path) -> None:
    specs_by_file = defaultdict(list)
    for spec in PREVENTIVOS_SOURCE_SPECS:
        specs_by_file[spec.file_name].append(spec)

    for file_name, specs in specs_by_file.items():
        workbook = Workbook()
        workbook.remove(workbook.active)
        for index, spec in enumerate(specs, start=1):
            worksheet = workbook.create_sheet(f"source-{index}")
            headers = list(spec.required_columns)
            worksheet.append(headers)
            worksheet.append([_sample_value(column) for column in headers])
            # The cutoff counts raw records. Extra zero-distance readings preserve
            # padrón 500's odometer; unclassified outputs do not alter its evidence.
            if spec.alias in {"Kilometraje", "Salidas"}:
                for _ in range(19):
                    worksheet.append(
                        [
                            0
                            if column == "RECORRIDO"
                            else "COVERAGE-ONLY.N"
                            if column == "Codigo Producto"
                            else _sample_value(column)
                            for column in headers
                        ]
                    )
            last_column = get_column_letter(len(headers))
            worksheet.add_table(
                Table(displayName=spec.table_name, ref=f"A1:{last_column}{worksheet.max_row}")
            )
        workbook.save(batch_dir / file_name)


def test_identical_source_copy_reuses_mileage_and_fleet_evidence(tmp_path):
    first_dir = tmp_path / "20260903-120445"
    next_dir = tmp_path / "20260903-120446"
    first_dir.mkdir()
    next_dir.mkdir()
    _create_source_workbooks(first_dir)
    for path in first_dir.glob("*.xlsx"):
        copy2(path, next_dir / path.name)
    for directory in (first_dir, next_dir):
        manifest = build_batch_manifest(directory)
        (directory / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'test.db').as_posix()}"
    engine = create_engine(database_url)
    try:
        Base.metadata.create_all(engine)
        first = import_batch(first_dir, database_url, publish=False)
        fleet_counts = {"500": 20}
        mileage_counts = {"2026-09-03": 20}
        with Session(engine) as session, session.begin():
            original = session.get(ImportBatch, first.batch_id)
            original.manifest = {
                **original.manifest,
                "calculation_sources": {
                    "version": FINGERPRINT_VERSION,
                    "km_dates": mileage_counts,
                    "km_padrones": fleet_counts,
                },
            }
        copied = import_batch(
            next_dir, database_url, publish=False, prepared_hashes={}, base_batch_id=first.batch_id
        )
        assert copied.batch_id != first.batch_id
        assert copied.rows_by_source == first.rows_by_source
        with Session(engine) as session:
            staged = session.get(ImportBatch, copied.batch_id)
            evidence = staged.manifest["calculation_sources"]
            assert evidence["km_dates"] == mileage_counts
            assert evidence["km_padrones"] == fleet_counts
            assert evidence["erp_digest"] == staged.manifest["erp_sources"]["digest"]
    finally:
        engine.dispose()


@pytest.mark.parametrize("publish", [False, True])
def test_batch_key_rejects_different_sources_after_an_identical_retry(
    tmp_path, publish, monkeypatch
):
    batch_dir = tmp_path / "20260903-120445"
    batch_dir.mkdir()
    _create_source_workbooks(batch_dir)

    def save_manifest():
        manifest = build_batch_manifest(batch_dir)
        (batch_dir / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")

    save_manifest()
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'test.db').as_posix()}"
    engine = create_engine(database_url)
    Base.metadata.create_all(engine)
    first = import_batch(batch_dir, database_url, publish=publish)
    save_manifest()
    retry = import_batch(batch_dir, database_url, publish=publish)
    assert retry.batch_id == first.batch_id and retry.total_rows == first.total_rows

    workbook_path = batch_dir / "BD_SalidasERP.xlsx"
    workbook = load_workbook(workbook_path)
    workbook.active["A2"] = date(2026, 9, 4)
    workbook.save(workbook_path)
    workbook.close()
    save_manifest()

    disposed = []
    event.listen(engine, "engine_disposed", disposed.append)
    with monkeypatch.context() as patch:
        patch.setattr(batch_worker, "build_engine", lambda _: engine)
        with pytest.raises(ValueError, match="fuentes distintas"):
            import_batch(batch_dir, database_url, publish=publish)
    assert disposed == [engine]

    with build_session_factory(engine)() as session:
        batch = session.get(ImportBatch, first.batch_id)
        assert batch.status == first.status and batch.row_count == first.total_rows


@pytest.mark.parametrize("kind", ["preventive_status", "component_compatibility"])
def test_worker_records_job_completion_in_publication_commit(tmp_path, kind):
    class Interrupted(BaseException):
        pass

    batch_dir = tmp_path / "20260903-120445"
    batch_dir.mkdir()
    _create_source_workbooks(batch_dir)
    manifest = build_batch_manifest(batch_dir)
    (batch_dir / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'test.db').as_posix()}"
    engine = create_engine(database_url)
    Base.metadata.create_all(engine)
    batch = import_batch(batch_dir, database_url)
    factory = build_session_factory(engine)
    with factory.begin() as session:
        job = session.scalar(select(RecalculationJob))
        job.job_type = kind
        job_id = job.id

    def interrupt(session):
        if any(
            isinstance(row, CalculationRun)
            and row.batch_id == batch.batch_id
            and row.calculation_type == kind
            and row.status == "published"
            for row in session.identity_map.values()
        ):
            raise Interrupted

    event.listen(Session, "after_commit", interrupt)
    try:
        with pytest.raises(Interrupted):
            run_next_job(database_url)
    finally:
        event.remove(Session, "after_commit", interrupt)

    with factory() as session:
        job = session.get(RecalculationJob, job_id)
        assert job.status == "completed" and job.completed_at is not None
        assert job.calculation_run_id is not None
        publication = session.get(CalculationRun, job.calculation_run_id)
        assert publication.status == "published" and publication.batch_id == batch.batch_id
    assert run_next_job(database_url) is None


def test_worker_imports_complete_batch_atomically(tmp_path: Path, monkeypatch) -> None:
    batch_dir = tmp_path / "20260903-120445"
    batch_dir.mkdir()
    _create_source_workbooks(batch_dir)
    manifest = build_batch_manifest(batch_dir)
    (batch_dir / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")

    database_path = tmp_path / "test.db"
    database_url = f"sqlite+pysqlite:///{database_path.as_posix()}"
    engine = create_engine(database_url)
    Base.metadata.create_all(engine)

    monkeypatch.setattr(batch_worker, "INSERT_CHUNK_SIZE", 3)
    result = import_batch(batch_dir, database_url)
    assert result.status == "published"
    assert result.total_rows == len(PREVENTIVOS_SOURCE_SPECS) + 38

    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(ImportBatch)) == 1
        assert connection.scalar(select(func.count()).select_from(ImportedSourceRow)) == 48
        assert connection.scalar(select(func.count()).select_from(ImportedVehicle)) == 1
        assert connection.scalar(select(func.count()).select_from(ImportedOdometerReading)) == 20
        assert connection.scalar(select(func.count()).select_from(ImportedMaintenance)) == 1

    repeated = import_batch(batch_dir, database_url)
    assert repeated.batch_id == result.batch_id
    assert repeated.status == "published"

    calculation = calculate_preventivos(database_url)
    assert calculation.status == "published"
    assert calculation.vehicle_count == 1
    with engine.connect() as connection:
        package = connection.scalar(select(DerivedPreventiveStatus.next_maintenance_package))
        assert package["rules_version"] == "maintenance-package-v1"
        assert len(package["sources"]) == 5
        assert package["progress_version"] == "component-progress-v7-tracking"
        assert package["cutoff_date"]
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(CalculationRun)) == 1
        assert connection.scalar(select(func.count()).select_from(DerivedPreventiveStatus)) == 1
        assert connection.scalar(select(func.count()).select_from(DerivedAnalysisMovement)) == 2
        assert (
            connection.scalar(select(func.count()).select_from(DerivedHistoricalLifeSnapshot)) == 2
        )
        assert connection.scalar(select(func.count()).select_from(AlertCase)) == 1
        current_frequency = connection.execute(
            select(
                ComponentFrequencyOverride.component,
                ComponentFrequencyOverride.family,
                ComponentFrequencyOverride.frequency_km,
            )
        ).one()
        assert current_frequency.component == "COMPONENTE QA"
        assert current_frequency.family == "FAMILIA QA"
        assert float(current_frequency.frequency_km) == 15000
        assert (
            connection.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.action == "frequency_seeded")
            )
            == 1
        )

    compatibility = run_next_job(database_url)
    assert compatibility.vehicle_count == 1
    assert compatibility.result_count == 0
    assert run_next_job(database_url) is None
    actor_id = uuid4()
    job_id = uuid4()
    with engine.begin() as connection:
        connection.execute(insert(Actor).values(id=actor_id, display_name="QA"))
        connection.execute(
            insert(RecalculationJob).values(
                id=job_id,
                batch_id=result.batch_id,
                job_type="preventive_status",
                status="running",
                requested_by=actor_id,
            )
        )
    recovered = run_next_job(database_url)
    assert recovered is not None
    assert recovered.vehicle_count == 1
    with engine.connect() as connection:
        assert (
            connection.scalar(select(RecalculationJob.status).where(RecalculationJob.id == job_id))
            == "completed"
        )
        assert connection.scalar(select(func.count()).select_from(AlertCase)) == 1
    assert run_next_job(database_url) is None
    # A failed enrichment must leave the previous published result intact.
    with engine.begin() as connection:
        connection.execute(
            update(ImportedSourceRow)
            .where(ImportedSourceRow.source_alias == "Salidas")
            .values(
                payload={
                    "Padron": "500",
                    "Fecha Movimiento": "2026-09-03",
                    "Codigo Producto": "QA.N",
                    "Cantidad": "Infinity",
                }
            )
        )
        before = connection.scalar(select(func.count()).select_from(DerivedPreventiveStatus))
        historical_before = connection.scalar(
            select(func.count()).select_from(DerivedHistoricalLifeSnapshot)
        )
    with pytest.raises(ValueError, match="no finita"):
        calculate_preventivos(database_url)
    with engine.connect() as connection:
        assert (
            connection.scalar(select(func.count()).select_from(DerivedPreventiveStatus)) == before
        )
        assert (
            connection.scalar(select(func.count()).select_from(DerivedHistoricalLifeSnapshot))
            == historical_before
        )
        assert (
            connection.scalar(
                select(func.count())
                .select_from(CalculationRun)
                .where(CalculationRun.status == "failed")
            )
            == 1
        )
    engine.dispose()
