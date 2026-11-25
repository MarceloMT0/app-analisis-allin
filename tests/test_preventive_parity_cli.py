import json
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from allin_persistence import CalculationRun, DerivedPreventiveStatus
from openpyxl import Workbook
from sqlalchemy import event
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


def test_next_mp_parity_pins_preventive_publication_after_alerts(db, tmp_path, monkeypatch, capsys):
    from datetime import timedelta

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_next_mp_parity as command

    factory, url, batch = db
    now = datetime.now(UTC)
    with factory.begin() as session:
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
                        next_maintenance_package={"changes": [], "tasks": [], "pending": []},
                    )
                )
    reference_file = tmp_path / "reference.py"
    reference_file.write_text("# synthetic reference", encoding="utf-8")
    monkeypatch.setattr(command, "LEGACY_PATH", reference_file)
    monkeypatch.setattr(command, "get_settings", lambda: SimpleNamespace(database_url=url))
    monkeypatch.setattr(
        command,
        "load_reference",
        lambda: SimpleNamespace(
            build_preventive_tracking=lambda *args, **kwargs: {"Seguimiento Padron": [[], []]}
        ),
    )
    command.main()
    report = json.loads(capsys.readouterr().out)
    assert report["calculation_id"] == expected_id
    assert report["vehicles"] == 1
