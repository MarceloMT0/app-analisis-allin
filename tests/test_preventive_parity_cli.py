import json
import os
import subprocess
import sys
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from allin_persistence import CalculationRun, DerivedPreventiveStatus, ImportedSourceRow
from allin_persistence.models import ImportedOdometerReading, ImportedVehicle
from openpyxl import Workbook
from sqlalchemy import event, select
from test_compatibility_api import db as db


@pytest.fixture
def parity_command(tmp_path, monkeypatch, db):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_preventive_parity as script

    factory, url, batch_id = db
    monkeypatch.setattr(script, "get_settings", lambda: SimpleNamespace(database_url=url))
    path = tmp_path / "reference.xlsx"
    book = Workbook()
    sheet = book.active
    sheet.title = "Preventivo"
    sheet.append(
        [
            "PADRON",
            "FAMILIA_BUS",
            "ESTADO",
            "MP_ESPERADO",
            "ULTIMO_MP",
            "FECHA_CRUCE_MP",
            "KM_TOTAL",
        ]
    )
    sheet.append([805, "QA", "Revisar", "MP2", "MP1", date(2026, 11, 1), 50000])
    sheet.append([814, "OTRA", "Al día", "MP1", "MP2", None, None])
    book.save(path)
    book.close()
    return script, factory, batch_id, path


def test_parity_disposes_the_connection_when_there_is_no_publication(parity_command, monkeypatch):
    script, factory, _, path = parity_command
    engine = factory.kw["bind"]
    disposed = []
    event.listen(engine, "engine_disposed", lambda _: disposed.append(True))
    monkeypatch.setattr(script, "build_engine", lambda _: engine)
    try:
        with pytest.raises(ValueError, match="No existe un calculo preventivo publicado"):
            script.check_parity(path)
        assert disposed == [True]
    finally:
        engine.dispose()


def test_parity_reports_differences_and_missing_vehicles(parity_command):
    script, factory, batch_id, path = parity_command
    now = datetime.now(UTC)
    with factory.begin() as session:
        run = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=now,
            published_at=now,
        )
        session.add(run)
        session.flush()
        for padron in ("805", "999"):
            session.add(
                DerivedPreventiveStatus(
                    calculation_run_id=run.id,
                    batch_id=batch_id,
                    padron=padron,
                    family="QA",
                    operational_status="Operativo",
                    current_odometer_km=50000,
                    last_maintenance_type="MP1",
                    next_maintenance_type="MP2",
                    base_state="Vencido",
                    display_state="Vencido",
                    crossing_date=date(2026, 11, 1),
                    issues=[{"message": "Revisar kilometraje"}],
                )
            )
        identity = str(run.id)
    result = script.check_parity(path)
    assert result["calculation_run_id"] == identity
    assert result["missing_in_app"] == ["814"] and result["missing_in_excel"] == ["999"]
    assert result["difference_count"] == 2
    assert result["differences"] == [
        {"padron": "805", "field": "ESTADO", "excel": "Revisar", "app": "Vencido"},
        {"padron": "805", "field": "ALERTA", "excel": "", "app": "Revisar kilometraje"},
    ]


def test_preventive_parity_cli_reports_incomplete_results_with_nonzero_status(
    parity_command, monkeypatch, capsys
):
    script, _, _, workbook = parity_command
    expected = {"difference_count": 0, "missing_in_app": ["805-Ñ"], "missing_in_excel": []}

    def inspect(path):
        assert path == workbook.resolve()
        return expected

    monkeypatch.setattr(script, "check_parity", inspect)
    monkeypatch.setattr(sys, "argv", ["check_preventive_parity.py", str(workbook)])
    with pytest.raises(SystemExit) as result:
        script.main()
    assert result.value.code == 1
    output = capsys.readouterr().out
    assert "805-Ñ" in output
    assert json.loads(output) == expected

    monkeypatch.setattr(
        sys, "argv", ["check_preventive_parity.py", str(workbook.with_suffix(".xlsm"))]
    )
    with pytest.raises(FileNotFoundError):
        script.main()


def test_preventive_parity_uses_cached_values_and_rejects_an_irregular_row(
    parity_command, monkeypatch, tmp_path
):
    script, _, _, _ = parity_command
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Preventivo")
    sheet.append(["PADRON", "KM_TOTAL"])
    sheet.append([805, "=2+2"])
    valid = tmp_path / "formula.xlsx"
    workbook.save(valid)

    opened = []
    load_workbook = script.load_workbook

    def load(path, **options):
        book = load_workbook(path, **options)
        opened.append(book.read_only)
        return book

    monkeypatch.setattr(script, "load_workbook", load)
    assert script._excel_rows(valid) == {"805": {"PADRON": 805, "KM_TOTAL": None}}
    assert opened == [True]

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Preventivo")
    sheet.append(["PADRON", "KM_TOTAL"])
    sheet.append([805])
    irregular = tmp_path / "irregular.xlsx"
    workbook.save(irregular)
    with pytest.raises(ValueError, match="shorter than"):
        script._excel_rows(irregular)


@pytest.mark.parametrize("amount", [100, 101])
def test_preventive_parity_reports_exact_difference_limit(parity_command, monkeypatch, amount):
    script, _, _, path = parity_command
    fields = {"ESTADO": "base_state"}
    excel = {str(index): {"ESTADO": "Al día"} for index in range(amount)}
    calculated = {key: SimpleNamespace(base_state="Vencido", issues=[]) for key in excel}
    monkeypatch.setattr(script, "FIELD_MAP", fields)
    monkeypatch.setattr(script, "_excel_rows", lambda _: excel)
    monkeypatch.setattr(script, "_published_rows", lambda _: ("fija", calculated))
    result = script.check_parity(path)
    assert result["difference_count"] == amount
    assert len(result["differences"]) == 100
    assert result["truncated"] is (amount == 101)


def test_next_mp_parity_pins_preventive_publication_after_alerts(db, tmp_path):
    factory, url, batch = db
    now = datetime.now(UTC)
    item = {
        "system": "MOTOR",
        "component": "ACEITE MOTOR",
        "code": "OIL15",
        "description": "ACEITE MOTOR 15W40",
        "activity": "Cambiar aceite",
        "quantity": 4,
        "unit": "LT",
    }
    package = {"changes": [item], "tasks": [], "pending": []}
    with factory.begin() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="PlanComponentes",
                source_row_number=2,
                payload={
                    "FAMILIA": "QA",
                    "CODIGO_PRODUCTO": "OIL15",
                    "MP_APLICA": "MP2",
                    "TIPOS_ACTIVIDAD": "CAMBIO",
                    "ACTIVIDADES": "Cambiar aceite",
                    "CANTIDAD": 4,
                    "UNIDAD": "LT",
                },
            )
        )
        for index, kind in enumerate(("preventive_status", "operational_alerts")):
            run = CalculationRun(
                batch_id=batch,
                calculation_type=kind,
                status="published",
                rules_version="qa",
                operations_cutoff_at=now,
                published_at=now + timedelta(seconds=index),
            )
            session.add(run)
            session.flush()
            if kind == "preventive_status":
                expected_id = str(run.id)
                session.add(
                    DerivedPreventiveStatus(
                        calculation_run_id=run.id,
                        batch_id=batch,
                        padron="805",
                        family="QA",
                        operational_status="Operativo",
                        current_odometer_km=50000,
                        last_maintenance_type="MP1",
                        next_maintenance_type="MP2",
                        base_state="Vencido",
                        display_state="Vencido",
                        issues=[],
                        next_maintenance_package=package,
                    )
                )
    root = Path(__file__).resolve().parents[1]
    env = {
        **os.environ,
        "APP_ENV": "test",
        "ALLIN_CONFIG_FILE": str(tmp_path / "empty.env"),
        "DATABASE_URL": url,
    }
    for comparison, missing, different in (
        (package, 0, 0),
        (None, 1, 0),
        ({**package, "changes": [{**item, "quantity": 7}]}, 0, 1),
    ):
        with factory.begin() as session:
            record = session.scalar(select(DerivedPreventiveStatus))
            record.next_maintenance_package = comparison
        completed = subprocess.run(
            [sys.executable, "scripts/check_next_mp_parity.py"],
            cwd=root,
            env=env,
            capture_output=True,
            encoding="utf8",
            timeout=40,
            check=False,
        )
        assert completed.returncode == int(bool(missing or different)), completed.stderr
        report = json.loads(completed.stdout)
        assert report["calculation_id"] == expected_id
        assert report["vehicles"] == 1
        assert report["planned_changes"] == 1 - missing
        assert report["missing_packages"] == missing
        assert report["different_packages"] == different
        assert report["additional_plan_tasks"] == report["pending_plan_codes"] == 0


def test_component_progress_parity_uses_preventive_cutoff_and_reads_odometer_once(
    db, monkeypatch, capsys
):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_component_progress_parity as command

    factory, url, batch_id = db
    engine = factory.kw["bind"]
    monkeypatch.setattr(command, "get_settings", lambda: SimpleNamespace(database_url=url))
    monkeypatch.setattr(command, "build_engine", lambda _: engine, raising=False)
    cutoff = date(2026, 9, 30)
    now = datetime.now(UTC)
    with factory.begin() as session:
        expected_vehicles = len(list(session.scalars(select(ImportedVehicle.id)))) + 2
        preventive = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            status="published",
            operations_cutoff_at=now,
            published_at=now,
            rules_version="test",
        )
        session.add(preventive)
        session.add(
            CalculationRun(
                batch_id=batch_id,
                calculation_type="operational_alerts",
                status="published",
                operations_cutoff_at=now,
                published_at=now + timedelta(seconds=1),
                rules_version="test",
            )
        )
        session.flush()
        expected_id = str(preventive.id)
        for index, padron in enumerate(("805", "814")):
            session.add(ImportedVehicle(batch_id=batch_id, padron=padron, source_row_number=index))
            session.add(
                ImportedOdometerReading(
                    batch_id=batch_id,
                    padron=padron,
                    source_row_number=index,
                    reading_date=cutoff,
                    distance_km=500,
                )
            )
        session.add(
            DerivedPreventiveStatus(
                calculation_run_id=preventive.id,
                batch_id=batch_id,
                padron="814",
                family="QA",
                operational_status="Operativo",
                current_odometer_km=500,
                last_maintenance_type="MP1",
                next_maintenance_type="MP1",
                base_state="Al día",
                display_state="Al día",
                issues=[],
                next_maintenance_package={
                    "status": "no_family_plan",
                    "cutoff_date": cutoff.isoformat(),
                },
            )
        )
        session.add(
            DerivedPreventiveStatus(
                calculation_run_id=preventive.id,
                batch_id=batch_id,
                padron="805",
                family="QA",
                operational_status="Operativo",
                current_odometer_km=500,
                last_maintenance_type="MP1",
                next_maintenance_type="MP1",
                base_state="Al día",
                display_state="Al día",
                issues=[],
            )
        )

    reads = []

    def record_queries(_conn, _cursor, sql, _params, _context, _many):
        if "from import_odometer_readings" in sql.lower():
            reads.append(sql)

    event.listen(engine, "before_cursor_execute", record_queries)
    try:
        command.main()
    finally:
        event.remove(engine, "before_cursor_execute", record_queries)

    report = json.loads(capsys.readouterr().out)
    assert report["calculation_id"] == expected_id
    assert report["cutoff"] == "2026-09-30"
    assert report["vehicles"] == expected_vehicles
    assert report["rule_differences"] == 0
    assert len(reads) == 1


@pytest.mark.parametrize(
    ("codes", "flag", "condition", "resolution"),
    [
        ("A.R", "Reparado", "Reparado", "Codigo unico"),
        ("A", "Nuevo", "Nuevo", "Codigo unico"),
        ("A | B", "Doble salida, revisar", "Nuevo", "Multicodigo uniforme"),
        ("A.U | B.R", "Doble salida, revisar", "Reparado", "Multicodigo uniforme"),
        ("A | B.U", "Doble salida, revisar", "Reparado", "Multicodigo; prevalece reparado"),
    ],
)
def test_progress_parity_accepts_only_the_approved_erp_condition_differences(
    monkeypatch, codes, flag, condition, resolution
):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_component_progress_parity as command

    actual = list(range(15))
    actual[3] = codes
    actual[10], actual[13], actual[14] = flag, condition, resolution
    frozen = actual.copy()
    frozen[13] = "condición anterior"
    assert command._compare_events([actual], [frozen]) == 1
    assert command._compare_events([actual], [actual.copy()]) == 0

    frozen[2] = "otro padrón"
    with pytest.raises(AssertionError, match="approved condition fields"):
        command._compare_events([actual], [frozen])


def test_progress_parity_checks_published_distance_and_percentage(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_component_progress_parity as command

    progress = {
        "frequency_km": 1000,
        "distance_km": 503.125,
        "percent": 50.3,
        "evidence": {"odometer_km": 250.0},
        "over_plan": False,
    }
    totals = Counter()
    command._check_progress({"progress": progress}, 1000, 753.125, totals)
    assert totals == {"parts": 1, "calculable": 1, "over_plan": 0}

    progress["percent"] = 49.9
    with pytest.raises(AssertionError):
        command._check_progress({"progress": progress}, 1000, 753.125, Counter())
    progress.update(percent=0, distance_km=0.001)
    command._check_progress({"progress": progress}, 1000, 250.0, Counter())
    progress.update(percent=None, frequency_km=None)
    empty = Counter()
    command._check_progress({"progress": progress}, 0, 0, empty)
    assert empty == {"parts": 1, "not_calculable": 1, "over_plan": 0}


def test_progress_parity_bounds_erp_movements_and_skips_unused_fact_rows(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_component_progress_parity as command

    cutoff = date(2026, 11, 3)
    sales = [
        SimpleNamespace(values={"Fecha Movimiento": value, "reference": identity})
        for value, identity in ((cutoff, 1), (date(2026, 11, 4), 2), ("sin fecha", 3))
    ]
    selected, facts = [], []

    def reconcile(rows, fleet):
        selected.append([row["reference"] for row in rows])
        return [], []

    def events(sources, fleet, km, net, audit, include_fact_rows):
        facts.append(include_fact_rows)
        return [], [], []

    reference = SimpleNamespace(
        salidas_netas_por_anulacion=reconcile,
        build_salidas_eventos=events,
        build_family_component_frequency_lookup=command.erp.build_family_component_frequency_lookup,
        build_last_change_index=command.erp.build_last_change_index,
    )
    monkeypatch.setattr(command.erp, "salidas_netas_por_anulacion", reconcile)
    monkeypatch.setattr(command.erp, "build_salidas_eventos", events)
    sources = {"PlanComponentes": [], "Maestro": []}
    report, _ = command._verify_erp(sources, sales, {}, {}, cutoff, reference)
    assert selected == [[1], [1]]
    assert facts == [False, False]
    assert report["approved_condition_differences"] == 0


def test_progress_parity_tracks_matching_packages_and_uses_the_plan_frequency(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_component_progress_parity as command

    cutoff = date(2026, 11, 3)
    published = {
        "status": "no_family_plan",
        "changes": [
            {
                "code": "X.N",
                "component": "FILTRO",
                "progress": {"frequency_km": None, "percent": None, "over_plan": False},
            }
        ],
        "pending": [],
        "inspection_groups": [],
        "cutoff_date": cutoff.isoformat(),
        "cutoff_odometer_km": 100,
        "last_reading_date": cutoff.isoformat(),
        "progress_version": "test",
    }
    seen = []

    def enrich(package, padron, context):
        seen.append((package["status"], padron))
        return published

    def resolve(family, code, component, fallback, *frequencies):
        assert (family, code, component, fallback, frequencies) == (
            "F",
            "X.N",
            "FILTRO",
            0,
            ({}, {}),
        )
        return fallback, "QA"

    monkeypatch.setattr(command, "enrich_package", enrich)
    reference = SimpleNamespace(
        build_km_lookup=command.erp.build_km_lookup,
        km_at_date_fast=command.erp.km_at_date_fast,
        resolve_component_frequency=resolve,
    )
    status = SimpleNamespace(
        padron="815", family="F", next_maintenance_type="MP1", next_maintenance_package=published
    )
    counts = command._verify_packages([status], {}, None, reference, ({}, {}), {}, cutoff)
    assert seen == [("no_family_plan", "815")]
    assert counts["persisted_packages_checked"] == counts["not_calculable"] == 1
    assert not command._compare_persisted_package({}, published)
    with pytest.raises(AssertionError, match="cutoff_odometer_km"):
        command._compare_persisted_package(published, {**published, "cutoff_odometer_km": 101})
