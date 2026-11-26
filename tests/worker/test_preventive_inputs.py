from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest
from allin_core import OdometerReading, PreventiveStatus
from allin_core.maintenance_package import PlanSourceRow
from allin_core.source_fingerprints import VERSION
from allin_imports import build_batch_manifest
from allin_persistence import Actor, Base, CompatibilitySubject, ComponentWorkspaceSettings
from allin_persistence import compatibility as compatibility_store
from allin_persistence.performance_models import CalculationInputSnapshot
from allin_worker import calculate_preventivos as worker
from allin_worker import phase_cache
from allin_worker.import_batch import import_batch
from allin_worker.preventive_inputs import source_fingerprints
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from test_import_batch import _create_source_workbooks


@pytest.mark.parametrize("changed", [None, "sales", "odometer"])
def test_source_fingerprints_prepare_first_and_verify_full_sources_independently(changed):
    day = date(2026, 9, 3)
    counts = {day: 20}

    def read_sales(quantity=1):
        return [PlanSourceRow(2, {"Fecha Movimiento": day.isoformat(), "Cantidad": quantity})]

    def read_odometer(distance=1000):
        return {"500": [OdometerReading(day, distance, 2)]}, counts

    batch = SimpleNamespace(manifest={})
    full = SimpleNamespace(force=True, metrics={})
    expected = source_fingerprints(full, batch, read_sales, read_odometer)
    km, sales, operational_sales, sales_dates, km_dates = expected
    batch.manifest = {
        "calculation_sources": {
            "version": VERSION,
            "erp_digest": sales,
            "erp_operational_digest": operational_sales,
            "km_padrones": km,
            "salidas_dates": {day.isoformat(): sales_dates[day]},
            "km_dates": {day.isoformat(): km_dates[day]},
        }
    }

    def unexpected_read():
        pytest.fail("A current manifest should be checked before loading the sources")

    partial = SimpleNamespace(force=False, metrics={})
    assert source_fingerprints(partial, batch, unexpected_read, unexpected_read) == expected

    source_fingerprints(
        full,
        batch,
        lambda: read_sales(quantity=2 if changed == "sales" else 1),
        lambda: read_odometer(distance=2000 if changed == "odometer" else 1000),
    )
    assert full.metrics["verify_source_content"]["matches_import"] is (changed is None)


def test_worker_freezes_inputs_and_reuses_signatures(tmp_path, monkeypatch):
    source = tmp_path / "sources"
    source.mkdir()
    _create_source_workbooks(source)
    manifest = build_batch_manifest(source)
    (source / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    url = f"sqlite+pysqlite:///{(tmp_path / 'input-snapshot.db').as_posix()}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    batch = import_batch(source, url).batch_id
    with Session(engine) as session:
        subject = CompatibilitySubject(component="COMPONENTE QA", system="SISTEMA QA")
        session.add(subject)
        session.flush()
        session.add(
            ComponentWorkspaceSettings(
                subject_id=subject.id,
                updated_by=session.scalar(select(Actor.id)),
                frequency_exceptions={
                    "component": [
                        {
                            "id": str(uuid4()),
                            "conditions": [{"attribute": "padron", "values": ["500"]}],
                            "frequency_km": 23000,
                        }
                    ]
                },
            )
        )
        session.commit()

    writes, net_rules, profile_calls, oversized_view_keys = [], [], [], []
    original_rules = phase_cache.phase_rules
    original_profiles = compatibility_store.profiles
    original_canonical = phase_cache.canonical

    def capture_write(conn, cursor, statement, params, context, many):
        verb = statement.split()[0].upper()
        if verb in {"INSERT", "UPDATE"} and "calculation_input_snapshots" in statement:
            writes.append(verb)

    def capture_rules(name, functions):
        if name == "analysis_net" and functions[0].__name__ == "build_net_movements":
            net_rules.append(name)
        return original_rules(name, functions)

    def capture_profiles(session, batch_id):
        profile_calls.append(batch_id)
        return original_profiles(session, batch_id)

    def capture_view_signatures(value):
        if (
            isinstance(value, tuple)
            and len(value) == 3
            and isinstance(value[1], PreventiveStatus)
            and isinstance(value[2], dict)
        ):
            oversized_view_keys.append(value[1].padron)
        return original_canonical(value)

    event.listen(engine, "before_cursor_execute", capture_write)
    monkeypatch.setattr(worker, "build_engine", lambda _: engine)
    monkeypatch.setattr(phase_cache, "phase_rules", capture_rules)
    monkeypatch.setattr(compatibility_store, "profiles", capture_profiles)
    monkeypatch.setattr(worker, "canonical", capture_view_signatures)
    result = worker.calculate_preventivos(url, batch)
    with Session(engine) as session:
        snapshot = session.get(CalculationInputSnapshot, result.calculation_run_id)
        assert snapshot.payload["preventive_cutoff"]["effective_date"]
        assert snapshot.payload["source_signature"]
        assert snapshot.payload["projection_selection_inputs"]["technical_profiles"]
        assert (
            snapshot.payload["frequency_profiles"]
            == snapshot.payload["projection_selection_inputs"]["technical_profiles"]
        )
        assert any(
            row["key"] == ["500", "QA.N"] and row["value"][0] == 23000
            for row in snapshot.payload["operational_frequencies"]
        )
    assert (writes, net_rules, profile_calls) == (["INSERT"], ["analysis_net"], [batch])
    assert not oversized_view_keys


def test_frequency_view_signatures_change_only_with_effective_values():
    frequencies = {
        "QA.N": (22000, "Frecuencia del código"),
        ("500", "QA.N"): (23000, "Excepción técnica del componente"),
    }
    shared, specific = worker._effective_frequency_signatures(frequencies)
    changed, still_specific = worker._effective_frequency_signatures(
        frequencies | {"QA.N": (21000, "Frecuencia del código")}
    )
    assert specific == still_specific
    assert shared != changed
    assert specific["500"] != shared
    _, change_reason = worker._effective_frequency_signatures(
        frequencies | {("500", "QA.N"): (23000, "Excepción técnica de la variante")}
    )
    assert specific["500"] != change_reason["500"]


def test_analysis_signature_uses_effective_frequencies_without_their_rationale():
    code = "QA.N"
    same_as_code = ("500", code)
    specific = ("501", code)
    without_default = ("502", "QA.X")
    frequencies = {
        code: (22000, "Frecuencia del código"),
        same_as_code: (22000, "Excepción técnica del componente"),
        specific: (23000, "Excepción técnica del componente"),
        without_default: (24000, "Excepción técnica del componente"),
    }

    expected = {code: 22000, specific: 23000, without_default: 24000}
    different_rationale = frequencies | {specific: (23000, "Excepción técnica de la variante")}
    removed_frequency = frequencies | {same_as_code: (None, "Sin frecuencia definida")}

    assert worker._analysis_frequency_inputs(frequencies) == expected
    assert worker._analysis_frequency_inputs(different_rationale) == expected
    assert worker._analysis_frequency_inputs(removed_frequency) == expected | {same_as_code: None}


def test_preventives_disposes_the_engine_when_the_batch_is_rejected(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    disposed = []
    event.listen(engine, "engine_disposed", disposed.append)
    monkeypatch.setattr(worker, "build_engine", lambda _: engine)
    try:
        with pytest.raises(ValueError, match="El lote solicitado"):
            worker.calculate_preventivos(str(engine.url), uuid4())
        assert disposed == [engine]
    finally:
        engine.dispose()
