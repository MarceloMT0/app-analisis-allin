from collections import defaultdict
from datetime import date
from pathlib import Path
from shutil import copy2
from types import SimpleNamespace
from uuid import uuid4

import allin_worker.import_batch as batch_worker
import pytest
from allin_core.source_fingerprints import VERSION as FINGERPRINT_VERSION
from allin_imports import PREVENTIVOS_SOURCE_SPECS, build_batch_manifest
from allin_imports.excel_tables import open_excel_table
from allin_imports.prepared_rows import prepare_rows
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
    ImportFile,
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


def test_reviewed_change_reopens_only_its_source_and_reader_change_reopens_every_source(
    tmp_path, monkeypatch
):
    from allin_persistence import erp_summary

    original = tmp_path / "20260903-120445"
    changed = tmp_path / "20260904-120445"
    reader_changed = tmp_path / "20260905-120445"
    for folder in (original, changed, reader_changed):
        folder.mkdir()
    _create_source_workbooks(original)
    for source in original.glob("*.xlsx"):
        copy2(source, changed / source.name)
        copy2(source, reader_changed / source.name)

    spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Salidas")
    book = load_workbook(changed / spec.file_name)
    try:
        sheet = book.active
        quantity_column = next(cell.column for cell in sheet[1] if cell.value == "Cantidad")
        sheet.cell(2, quantity_column, 3)
        book.save(changed / spec.file_name)
    finally:
        book.close()
    manifests = {}
    for folder in (original, changed, reader_changed):
        manifest = build_batch_manifest(folder)
        (folder / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
        manifests[folder] = {item.file_name: item.sha256 for item in manifest.files}

    digest = manifests[changed][spec.file_name]
    prepared = {"Flota": "a" * 64, "Kilometraje": {"rows": "b" * 64}}
    with open_excel_table(changed / spec.file_name, spec.table_name) as (headers, rows):
        with prepare_rows(changed, spec, digest, prepared, headers, rows) as recorded:
            assert len(list(recorded)) == 20

    url = f"sqlite+pysqlite:///{(tmp_path / 'reviewed-import.sqlite').as_posix()}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    reviewed = batch_worker.reviewed_rows
    prepare_erp = erp_summary.prepare_erp
    reads = []
    indexes = []

    def capture(folder, spec, sha, artifact):
        reads.append((spec.alias, artifact))
        return reviewed(folder, spec, sha, artifact)

    def capture_erp(*args, **kwargs):
        indexes.append(kwargs["source"])
        return prepare_erp(*args, **kwargs)

    try:
        base = import_batch(original, url, publish=False)
        monkeypatch.setattr(batch_worker, "reviewed_rows", capture)
        monkeypatch.setattr(erp_summary, "prepare_erp", capture_erp)
        update = import_batch(
            changed, url, publish=False, prepared_hashes=prepared, base_batch_id=base.batch_id
        )
        assert reads == [("Salidas", prepared["Salidas"])]
        assert update.rows_by_source == base.rows_by_source
        assert indexes[0]["code_rows"]["QA.N"] == [2]
        with factory.begin() as session:
            batch = session.get(ImportBatch, update.batch_id)
            assert batch.manifest["review_indexes"] == {
                "Salidas": [digest, prepared["Salidas"]["index"]],
            }
            for batch_id, quantity in ((base.batch_id, 1), (update.batch_id, 3)):
                first = session.scalars(
                    select(ImportedSourceRow).where(
                        ImportedSourceRow.batch_id == batch_id,
                        ImportedSourceRow.source_alias == "Salidas",
                        ImportedSourceRow.source_row_number == 2,
                    )
                ).one()
                assert first.payload["Cantidad"] == quantity
            initial = session.get(ImportBatch, base.batch_id)
            initial.manifest = {**initial.manifest, "reader_version": "old-reader"}

        reads.clear()
        reread = import_batch(reader_changed, url, publish=False, base_batch_id=base.batch_id)
        assert [alias for alias, _ in reads] == [item.alias for item in PREVENTIVOS_SOURCE_SPECS]
        assert reread.rows_by_source == base.rows_by_source
        assert indexes[1] is None
    finally:
        engine.dispose()


@pytest.mark.parametrize("incompatible", [None, "fingerprints", "reader", "Flota", "Kilometraje"])
def test_import_reuses_mileage_evidence_only_when_its_inputs_are_compatible(incompatible):
    fingerprints = {item.file_name: "a" * 64 for item in PREVENTIVOS_SOURCE_SPECS}
    previous = SimpleNamespace(
        manifest={
            "reader_version": "old" if incompatible == "reader" else batch_worker.READER_VERSION,
            "files": [
                {"file_name": name, "sha256": digest} for name, digest in fingerprints.items()
            ],
            "calculation_sources": {
                "version": "old" if incompatible == "fingerprints" else FINGERPRINT_VERSION,
                "km_dates": {"2026-09-03": 20},
                "km_padrones": {"500": 20},
            },
        }
    )
    current = SimpleNamespace(
        manifest={
            "erp_sources": {"digest": "current", "operational_digest": "operational", "dates": {}},
        }
    )
    for spec in PREVENTIVOS_SOURCE_SPECS:
        if spec.alias == incompatible:
            fingerprints[spec.file_name] = "b" * 64

    batch_worker._reuse_source_counts(
        SimpleNamespace(get=lambda *_: previous), current, uuid4(), fingerprints
    )

    if incompatible is None:
        assert current.manifest["calculation_sources"] == {
            "version": FINGERPRINT_VERSION,
            "erp_digest": "current",
            "erp_operational_digest": "operational",
            "salidas_dates": {},
            "km_dates": {"2026-09-03": 20},
            "km_padrones": {"500": 20},
        }
    else:
        assert "calculation_sources" not in current.manifest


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


def test_failed_batch_rolls_back_rows_and_reopens_only_after_the_previous_attempt_ends(
    tmp_path, monkeypatch
):
    from allin_persistence import erp_summary

    folder = tmp_path / "20260903-120445"
    folder.mkdir()
    _create_source_workbooks(folder)
    manifest = build_batch_manifest(folder)
    (folder / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    url = f"sqlite+pysqlite:///{(tmp_path / 'import-recovery.sqlite').as_posix()}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)

    def fail_summary(session, *_args, **_kwargs):
        assert session.scalar(select(func.count()).select_from(ImportedSourceRow)) > 0
        raise RuntimeError("failed after reading all worksheets")

    try:
        with monkeypatch.context() as patch:
            patch.setattr(erp_summary, "prepare_erp", fail_summary)
            with pytest.raises(RuntimeError, match="after reading all worksheets"):
                import_batch(folder, url)
        with factory.begin() as session:
            failed = session.scalars(select(ImportBatch)).one()
            assert failed.status == "failed" and failed.failed_at is not None
            assert failed.error_message == "failed after reading all worksheets"
            assert session.scalar(select(func.count()).select_from(ImportedSourceRow)) == 0
            assert session.scalar(select(func.count()).select_from(ImportedVehicle)) == 0
            assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 0
            failed_id = failed.id
            failed.status = "importing"
            failed.row_count = 91

        with pytest.raises(ValueError, match="ya figura en proceso"):
            import_batch(folder, url)
        with factory.begin() as session:
            failed = session.get(ImportBatch, failed_id)
            assert failed.status == "importing" and failed.row_count == 91
            failed.status = "failed"

        import_sources = batch_worker._import_sources

        def verify_clean_retry(session, batch, *args):
            assert (batch.id, batch.status, batch.row_count) == (failed_id, "importing", 0)
            assert batch.failed_at is None and batch.error_message is None
            return import_sources(session, batch, *args)

        monkeypatch.setattr(batch_worker, "_import_sources", verify_clean_retry)
        retried = import_batch(folder, url)
        assert retried.batch_id == failed_id and retried.status == "published"
        with factory() as session:
            files = session.scalars(select(ImportFile).where(ImportFile.batch_id == failed_id))
            assert {row.file_name: (row.sha256, row.size_bytes) for row in files} == {
                file.file_name: (file.sha256, file.size_bytes) for file in manifest.files
            }
            published = session.get(ImportBatch, failed_id)
            assert published.published_at is not None and published.row_count == retried.total_rows
            assert (
                session.scalar(select(func.count()).select_from(ImportedSourceRow))
                == published.row_count
            )
            job = session.scalars(select(RecalculationJob)).one()
            assert (job.batch_id, job.status) == (failed_id, "pending")
    finally:
        engine.dispose()


def test_invalid_normalized_rows_preserve_raw_evidence_and_write_in_bounded_chunks(
    tmp_path, monkeypatch
):
    folder = tmp_path / "20260903-120445"
    folder.mkdir()
    _create_source_workbooks(folder)
    additions = {
        "Flota": [{"PADRON": " "}, {"PADRON": "501", "PLACA": " AB-123 ", "FAMILIA_BUS": " "}],
        "Kilometraje": [{"PADRON": " "}, {"FECHA": "invalid"}, {"RECORRIDO": "invalid"}],
        "HistoricoPreventivo": [
            {"PADRON": " "},
            {"FECHA_PREVENTIVO": "invalid"},
            {"TIPO_PREVENTIVO": " "},
        ],
    }
    for spec in PREVENTIVOS_SOURCE_SPECS:
        if spec.alias not in additions:
            continue
        path = folder / spec.file_name
        book = load_workbook(path)
        try:
            sheet = book.active
            headers = [cell.value for cell in sheet[1]]
            for edits in additions[spec.alias]:
                sheet.append([edits.get(column, _sample_value(column)) for column in headers])
            sheet.tables[
                spec.table_name
            ].ref = f"A1:{get_column_letter(len(headers))}{sheet.max_row}"
            book.save(path)
        finally:
            book.close()

    manifest = build_batch_manifest(folder)
    (folder / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    url = f"sqlite+pysqlite:///{(tmp_path / 'raw-evidence.sqlite').as_posix()}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    chunks = defaultdict(list)

    @event.listens_for(engine, "before_cursor_execute")
    def capture(_connection, _cursor, statement, parameters, _context, many):
        for name in ("import_source_rows", "import_odometer_readings"):
            if statement.startswith(f"INSERT INTO {name} "):
                chunks[name].append(len(parameters) if many else 1)

    monkeypatch.setattr(batch_worker, "build_engine", lambda _url: engine)
    monkeypatch.setattr(batch_worker, "INSERT_CHUNK_SIZE", 4)
    try:
        result = import_batch(folder, url, publish=False)
        assert {alias: result.rows_by_source[alias] for alias in additions} == {
            "Flota": 3,
            "Kilometraje": 23,
            "HistoricoPreventivo": 4,
        }
        assert chunks["import_odometer_readings"] == [4] * 5
        assert max(chunks["import_source_rows"]) == 4
        with Session(engine) as session:
            fleet = {
                vehicle.padron: vehicle for vehicle in session.scalars(select(ImportedVehicle))
            }
            assert set(fleet) == {"500", "501"}
            assert fleet["501"].plate == "AB-123" and fleet["501"].family is None
            assert session.scalars(
                select(ImportedOdometerReading.source_row_number).order_by(
                    ImportedOdometerReading.source_row_number
                )
            ).all() == list(range(2, 22))
            assert session.scalars(select(ImportedMaintenance.source_row_number)).all() == [2]
            assert (
                session.scalar(select(func.count()).select_from(ImportedSourceRow))
                == result.total_rows
            )
    finally:
        engine.dispose()


def test_postgres_copy_adapter_sends_only_sales_and_mileage_with_complete_last_chunks(
    tmp_path, monkeypatch
):
    _create_source_workbooks(tmp_path)
    manifest = build_batch_manifest(tmp_path)
    fingerprints = {item.file_name: item.sha256 for item in manifest.files}
    copied = defaultdict(list)
    inserted = []

    def copy(_session, table, columns, rows):
        assert tuple(rows[0]) == columns
        alias = rows[0].get("source_alias", table.name)
        copied[alias].append(len(rows))

    def execute(statement, rows):
        assert statement.table.name == "import_source_rows" or statement.table.name in {
            "import_vehicles",
            "import_maintenance_history",
        }
        inserted.append(rows[0].get("source_alias", statement.table.name))

    session = SimpleNamespace(
        get_bind=lambda: SimpleNamespace(dialect=SimpleNamespace(name="postgresql")),
        execute=execute,
    )
    monkeypatch.setattr(batch_worker, "copy_table_rows", copy)
    monkeypatch.setattr(batch_worker, "COPY_CHUNK_SIZE", 19)
    counts = batch_worker._import_sources(
        session, SimpleNamespace(id=uuid4()), tmp_path, fingerprints, {}, None
    )

    assert copied == {
        "Salidas": [19, 1],
        "Kilometraje": [19, 1],
        "import_odometer_readings": [19, 1],
    }
    assert set(inserted) == (set(counts) - {"Salidas", "Kilometraje"}) | {
        "import_vehicles",
        "import_maintenance_history",
    }
    assert counts["Salidas"] == counts["Kilometraje"] == 20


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
