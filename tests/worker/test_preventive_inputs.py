import gzip
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import NamedTuple
from uuid import uuid4

import pytest
from allin_core import OdometerReading, PreventiveStatus
from allin_core.analysis import AnalysisMovement
from allin_core.erp_events import salidas_netas_por_anulacion
from allin_core.maintenance_package import PlanSourceRow
from allin_core.minimum_change import apply_component_minimums
from allin_core.preventive_status import PreventivePlan, SequenceRule
from allin_core.source_fingerprints import VERSION
from allin_imports import build_batch_manifest
from allin_persistence import (
    Actor,
    AlertCase,
    AuditEvent,
    Base,
    CalculationRun,
    CompatibilitySubject,
    ComponentFrequencyOverride,
    ComponentWorkspaceSettings,
    DerivedAlertOccurrence,
    DerivedPreventiveStatus,
    ImportBatch,
    ImportedMaintenance,
    ImportedSourceRow,
    MaintenanceExecutionItem,
    MaintenanceRecord,
    RecalculationJob,
    RepeatedOutputQuotaPolicy,
)
from allin_persistence import compatibility as compatibility_store
from allin_persistence.performance_models import CalculationInputSnapshot, PhaseArtifact
from allin_worker import calculate_preventivos as worker
from allin_worker import phase_cache
from allin_worker.import_batch import import_batch
from allin_worker.preventive_inputs import source_fingerprints
from allin_worker.vehicle_sales import prepare_vehicle_sales
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from test_import_batch import _create_source_workbooks


@pytest.fixture
def preventive_database():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        engine.dispose()


def _published_batch(session, key):
    now = datetime.now(UTC)
    batch = ImportBatch(
        batch_key=key,
        source_path="synthetic",
        source_created_at=now,
        status="published",
        manifest={},
        published_at=now,
    )
    session.add(batch)
    session.flush()
    return batch.id


@contextmanager
def _publish_phases(session, batch_id, *, force=False):
    now = datetime.now(UTC)
    run = CalculationRun(
        batch_id=batch_id,
        calculation_type=worker.CALCULATION_TYPE,
        status="calculating",
        rules_version="QA",
        operations_cutoff_at=now,
    )
    session.add(run)
    session.flush()
    phases = phase_cache.CachedPhases(session, run, force=force)
    try:
        yield phases
        run.status = "published"
        run.published_at = now
        session.flush()
    finally:
        phases.close()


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


def test_workspace_output_quotas_keep_only_current_policies_and_convert_liquids(
    preventive_database,
):
    cutoff = datetime(2026, 9, 3, tzinfo=UTC)
    with preventive_database.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        for component, active, effective_at in (
            ("LEGACY", True, cutoff),
            ("INACTIVE", False, cutoff),
            ("FUTURE", True, cutoff + timedelta(seconds=1)),
            ("FILTRO", True, cutoff),
        ):
            session.add(
                RepeatedOutputQuotaPolicy(
                    component=component,
                    family="QA",
                    policy_type="installed_units",
                    unit="UN",
                    quota_quantity=2,
                    window_km=15000,
                    reason="QA",
                    is_active=active,
                    updated_at=effective_at,
                    created_by=actor.id,
                    updated_by=actor.id,
                )
            )
        for component, kind, unit in (
            ("ACEITE", "liquid", "L"),
            ("LLANTA", "installed_units", "UN"),
            ("FILTRO", "pieces", "UN"),
        ):
            subject = CompatibilitySubject(component=component, system="QA")
            session.add(subject)
            session.flush()
            session.add(
                ComponentWorkspaceSettings(
                    subject_id=subject.id,
                    updated_by=actor.id,
                    updated_at=cutoff,
                    consumption_policy={
                        "policy_type": kind,
                        "unit": unit,
                        "quota_quantity": 2,
                        "window_km": 15000,
                        "tolerance_percent": 20,
                        "minimum_samples": 10,
                    },
                )
            )
        policies = worker._output_quota_policies(session, cutoff, [SimpleNamespace(family="QA")])
    assert {(p.component, p.family): p.convert_volume_units for p in policies} == {
        ("ACEITE", "QA"): True,
        ("LLANTA", "QA"): False,
        ("LEGACY", "QA"): False,
    }


def test_initial_frequency_reactivates_a_missing_value_with_an_audited_version(preventive_database):
    def plan(frequency):
        return [
            PlanSourceRow(
                2,
                {
                    "FAMILIA": "QA",
                    "ACTIVO_PLAN": "SI",
                    "CODIGO_PRODUCTO": "QA.N",
                    "TIPOS_ACTIVIDAD": "CAMBIO",
                    "ACTIVIDADES": "CAMBIAR FILTRO",
                    "FRECUENCIA_KM": frequency,
                    "MP_APLICA": "MP1",
                },
            )
        ]

    master = [
        PlanSourceRow(
            3,
            {
                "Codigo Producto": "QA.N",
                "Componente Controlado": "FILTRO",
                "Sistema": "MOTOR",
                "Activo en Ficha": "SI",
            },
        )
    ]
    with preventive_database.begin() as session:
        assert worker._seed_current_plan_frequencies(session, plan(15000), master, []) == 1
        frequency = session.scalars(select(ComponentFrequencyOverride)).one()
        assert (frequency.frequency_km, frequency.is_active, frequency.version) == (15000, True, 1)

        assert worker._seed_current_plan_frequencies(session, plan(20000), master, []) == 0
        assert (frequency.frequency_km, frequency.is_active, frequency.version) == (15000, True, 1)

        frequency.is_active = False
        frequency.version = 2
        session.flush()
        assert worker._seed_current_plan_frequencies(session, plan(20000), master, []) == 1
        assert (frequency.frequency_km, frequency.is_active, frequency.version) == (20000, True, 3)

        changes = {audit.action: audit for audit in session.scalars(select(AuditEvent))}
        assert set(changes) == {"frequency_seeded", "frequency_reinitialized"}
        assert changes["frequency_seeded"].previous_values is None
        assert changes["frequency_reinitialized"].previous_values == {
            "frequency_km": 15000.0,
            "active": False,
            "version": 2,
        }
        assert changes["frequency_reinitialized"].new_values["version"] == 3
        assert {audit.entity_id for audit in changes.values()} == {str(frequency.id)}


def test_imported_source_rows_keep_the_exact_batch_alias_and_original_order(preventive_database):
    with preventive_database.begin() as session:
        selected = _published_batch(session, "qa-sources-current")
        previous = _published_batch(session, "qa-sources-previous")
        for batch, alias, row, value in (
            (selected, "Parametros", 20, "second"),
            (previous, "Parametros", 1, "previous batch"),
            (selected, "Maestro", 2, "different alias"),
            (selected, "Parametros", 3, "first"),
        ):
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias=alias,
                    source_row_number=row,
                    payload={"value": value},
                )
            )
        assert worker._source_rows(session, selected, "Parametros") == [
            {"value": "first"},
            {"value": "second"},
        ]


def test_worker_persists_every_state_batch_and_only_alerts_for_operating_buses(
    preventive_database, monkeypatch
):
    cutoff = date(2026, 9, 3)
    plan = PreventivePlan({}, {})
    statuses = [
        worker.calculate_preventive_status(
            padron=padron,
            family="QA",
            operational_status=operation,
            readings=[],
            maintenance_events=[],
            plan=plan,
            cutoff_date=cutoff,
        )
        for padron, operation in (
            ("500", " operativo "),
            ("501", "INOPERATIVO"),
            ("502", "OPERATIVO"),
        )
    ]
    packages = {result.padron: {"padron": result.padron} for result in statuses}
    sheets = {result.padron: {"state": result.display_state} for result in statuses}
    ticks = iter((1.0, 1.125))
    monkeypatch.setattr(worker, "perf_counter", lambda: next(ticks))
    monkeypatch.setattr(worker, "INSERT_CHUNK_SIZE", 2)

    with preventive_database.begin() as session:
        batch = _published_batch(session, "qa-state-publication")
        with _publish_phases(session, batch) as phases:
            worker._write_vehicle_status(phases, statuses, packages, sheets)
            assert phases.metrics["write_states_and_sheets"] == {"ms": 125.0, "rows": 3}
            assert worker._publish_alerts(session, phases.run.id, statuses) == 2
            original = phases.run.id
        stored = {row.padron: row for row in session.scalars(select(DerivedPreventiveStatus))}
        assert set(stored) == set(packages)
        for padron, row in stored.items():
            assert row.next_maintenance_package == packages[padron]
            assert row.vehicle_component_sheet == sheets[padron]

        with _publish_phases(session, batch) as phases:
            assert worker._publish_alerts(session, phases.run.id, statuses[:2]) == 1
            later = phases.run.id
        cases = {case.id: case.padron for case in session.scalars(select(AlertCase))}
        assert set(cases.values()) == {"500", "502"}
        assert {
            (occurrence.calculation_run_id, cases[occurrence.alert_case_id])
            for occurrence in session.scalars(select(DerivedAlertOccurrence))
        } == {
            (original, "500"),
            (original, "502"),
            (later, "500"),
        }


def test_maintenance_adapters_freeze_confirmed_rows_at_the_shared_utc_cutoff(preventive_database):
    cutoff = datetime(2026, 3, 8, 3, tzinfo=UTC)
    previous = cutoff - timedelta(minutes=1)
    day = cutoff.date()
    with preventive_database.begin() as session:
        batch = _published_batch(session, "qa-maintenance")
        older = _published_batch(session, "qa-maintenance-old")
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        for imported_batch, order in ((batch, "IMPORTED"), (older, "OLD BATCH")):
            session.add(
                ImportedMaintenance(
                    batch_id=imported_batch,
                    source_row_number=2,
                    padron="500",
                    performed_on=day,
                    maintenance_type="MP1",
                    work_order=order,
                )
            )
        for rows_offset, (order, status, created, updated) in enumerate(
            (
                ("AT CUTOFF", "confirmed", cutoff, cutoff),
                ("PREVIOUS", "confirmed", previous, cutoff),
                ("FUTURE", "confirmed", cutoff, cutoff + timedelta(microseconds=1)),
                ("DRAFT", "draft", cutoff, cutoff),
            )
        ):
            record = MaintenanceRecord(
                id=uuid4(),
                padron="500",
                maintenance_type="MP1",
                performed_on=day,
                work_order=order,
                odometer_km=80000,
                status=status,
                created_at=created,
                updated_at=updated,
                created_by=actor.id,
                updated_by=actor.id,
            )
            session.add(record)
            for row, kind, completed in (
                (2, "change", True),
                (3, "task", True),
                (4, "change", False),
            ):
                session.add(
                    MaintenanceExecutionItem(
                        maintenance_record_id=record.id,
                        plan_source_row=row + rows_offset * 10,
                        item_kind=kind,
                        code="QA.N",
                        description="Filtro",
                        component="FILTRO",
                        system="MOTOR",
                        activity="QA",
                        activity_types=[],
                        quantity=1,
                        unit="UN",
                        completed=completed,
                        observation=None if completed else "Sin pieza",
                    )
                )

        events = worker._maintenance_by_padron(session, batch, cutoff)["500"]
        changes = worker._recorded_component_changes(session, cutoff)

    status = worker.calculate_preventive_status(
        padron="500",
        family="QA",
        operational_status="OPERATIVO",
        readings=[OdometerReading(day, 85000)],
        maintenance_events=events,
        plan=PreventivePlan({("QA", "MP1"): SequenceRule("QA", "MP1", "MP2", 20000)}, {}),
        cutoff_date=day,
    )
    assert status.last_work_order == "AT CUTOFF", status.last_work_order
    assert {(change.work_order, change.plan_source_row) for change in changes} == {
        ("AT CUTOFF", 2),
        ("PREVIOUS", 12),
    }
    assert {(event.source, event.work_order, event.source_order) for event in events} == {
        ("excel", "IMPORTED", 2),
        ("app", "AT CUTOFF", int(cutoff.timestamp() * 1_000_000)),
        ("app", "PREVIOUS", int(previous.timestamp() * 1_000_000)),
    }


def test_sheet_tracking_reuses_unchanged_scope_and_applies_removals():
    scope = ("FILTRO", "MOTOR")
    master = [
        PlanSourceRow(
            2, {"Componente Controlado": "FILTRO", "Sistema": "MOTOR", "Activo en Ficha": "SI"}
        )
    ]
    results = [SimpleNamespace(padron="500")]
    sheets = {"500": {"components": [{"component": "FILTRO", "system": "MOTOR"}]}}

    def build_sheet(*args):
        pytest.fail("These tracking changes do not build any component")

    phases = SimpleNamespace(force=False)
    assert (
        worker._tracked_sheets(
            SimpleNamespace(force=True), results, sheets, master, {}, build_sheet
        )
        is sheets
    )
    assert (
        worker._tracked_sheets(phases, results, sheets, master, {scope: True}, build_sheet)
        is sheets
    )
    hidden = worker._tracked_sheets(phases, results, sheets, master, {scope: False}, build_sheet)
    assert hidden["500"]["components"] == []
    assert sheets["500"]["components"]


def test_component_view_reuses_one_vehicle_and_refreshes_its_package_sources(preventive_database):
    class Vehicle(NamedTuple):
        padron: str

    first_vehicle, second_vehicle = Vehicle("500"), Vehicle("501")
    frequencies = {"QA.N": (22000, "Frecuencia del código")}
    rebuilt = []

    def build_package(vehicle, _families):
        rebuilt.append(vehicle.padron)
        return {"padron": vehicle.padron, "sources": sources}

    def build_sheet(vehicle, _master):
        return {"padron": vehicle.padron}

    with preventive_database.begin() as session:
        batch = _published_batch(session, "qa-views")
        with _publish_phases(session, batch) as phases:
            # Historical artifacts have package and sheet data but no per-vehicle keys.
            phases.call("component_views", (), lambda: ({}, {}))

        for sources, overrides, expected in (
            ([{"sha256": "before"}], {}, (0, 2)),
            ([{"sha256": "after"}], {("501", "QA.N"): (20000, "Excepción técnica")}, (1, 1)),
        ):
            with _publish_phases(session, batch) as phases:
                phases.metrics["events"] = {"signature": "identical events"}
                context = SimpleNamespace(
                    operational_frequencies=frequencies | overrides, interventions={}
                )
                packages, _ = worker._prepare_component_views(
                    phases,
                    [first_vehicle, second_vehicle],
                    (),
                    context,
                    10,
                    sources,
                    [],
                    build_package,
                    build_sheet,
                )
                metrics = phases.metrics["component_views"]
                assert (metrics["conserved"], metrics["rebuilt"]) == expected
        assert phases.metrics["component_views"]["status"] == "partial"
        assert phases.metrics["component_views"]["conserved"] == 1
        assert phases.metrics["component_views"]["rebuilt"] == 1
    assert packages["500"]["sources"] == [{"sha256": "after"}]
    assert rebuilt == ["500", "501", "501"]


def test_preventive_state_rebuilds_only_the_vehicle_with_new_odometer(preventive_database):
    cutoff = date(2026, 9, 3)
    vehicles = [
        SimpleNamespace(padron="500", family=None, operational_status=None),
        SimpleNamespace(padron="501", family="QA", operational_status="ACTIVO"),
    ]
    plan = PreventivePlan({}, {})
    readings = {v.padron: [OdometerReading(cutoff, 100)] for v in vehicles}
    signatures = {"500": "unchanged", "501": "before"}

    with preventive_database.begin() as session:
        batch = _published_batch(session, "qa-odometer")
        with _publish_phases(session, batch) as phases:
            baseline = worker._prepare_states(
                phases, vehicles, signatures, {}, plan, cutoff, lambda: readings
            )
            assert phases.metrics["state"]["conserved"] == 0
            assert phases.metrics["state"]["rebuilt"] == 2
            assert (baseline[0].family, baseline[0].operational_status) == ("", "")
            assert (baseline[1].family, baseline[1].operational_status) == ("QA", "ACTIVO")

        readings["501"] = [OdometerReading(cutoff, 350)]
        with _publish_phases(session, batch) as phases:
            current = worker._prepare_states(
                phases, vehicles, signatures | {"501": "after"}, {}, plan, cutoff, lambda: readings
            )
            assert phases.metrics["state"]["status"] == "partial"
            assert phases.metrics["state"]["conserved"] == 1
            assert phases.metrics["state"]["rebuilt"] == 1
            assert current[0] == baseline[0]
            assert current[1].current_odometer_km == 350


def test_effective_minimums_reuse_imported_event_base_across_batches(preventive_database):
    cutoff = date(2026, 9, 3)
    scope = ("FILTRO", "MOTOR")
    imported = [
        PlanSourceRow(
            2, {"Codigo Producto": "QA.N", "Componente Controlado": "FILTRO", "Sistema": "MOTOR"}
        )
    ]
    source = worker._EventSource("unchanged sales", {}, [], {}, cutoff)
    empty_index = prepare_vehicle_sales([], set(), cutoff)

    def prepare(phases, minimum):
        return worker._prepare_component_events(
            phases,
            source,
            imported,
            apply_component_minimums(imported, {scope: minimum}),
            has_minimum_overrides=True,
            recorded_changes=[],
            independent_policies={},
            liquid_families=set(),
            get_sales=list,
            get_readings=dict,
            sales_index=lambda: empty_index,
            reconcile=salidas_netas_por_anulacion,
        )

    with preventive_database.begin() as session:
        batch = _published_batch(session, "qa-events-first")
        with _publish_phases(session, batch) as phases:
            unmodified = prepare(phases, 1)
            assert "events_base" not in phases.metrics
        with _publish_phases(session, batch) as phases:
            assert prepare(phases, 2) == unmodified
            base_signature = phases.metrics["events_base"]["signature"]
            base_run = phases.run.id
        next_batch = _published_batch(session, "qa-events-next")
        with _publish_phases(session, next_batch) as phases:
            assert prepare(phases, 3) == unmodified
            assert phases.metrics["events_base"]["status"] == "reused"
            assert phases.metrics["events_base"]["signature"] == base_signature
            effective_signature = phases.metrics["events"]["signature"]
        artifact = session.get(PhaseArtifact, base_signature)
        assert artifact.source_run_id == base_run
        assert len(artifact.payload) < len(gzip.decompress(artifact.payload))

        with _publish_phases(session, batch) as phases:
            assert prepare(phases, 3) == unmodified
            assert phases.metrics["events"]["status"] == "reused"
            assert phases.metrics["events"]["signature"] == effective_signature

        with _publish_phases(session, batch, force=True) as phases:
            assert prepare(phases, 3) == unmodified
            assert "events_base" not in phases.metrics


def test_analysis_applies_effective_frequency_and_repeated_results_reuse_their_original_run(
    preventive_database, monkeypatch
):
    cutoff = date(2026, 9, 3)
    movement = AnalysisMovement(
        movement_date=cutoff,
        movement_month="2026-09",
        work_order="OT-1",
        padron="500",
        family="QA",
        code="QA.N",
        description="Filtro QA",
        quantity=2,
        unit="UN",
        condition="NUEVO",
        movement_count=1,
        component="FILTRO",
        system="MOTOR",
        frequency_km=15000,
        reference_price=None,
        currency="PEN",
        estimated_cost=None,
        odometer_km=1000,
    )
    source = worker._EventSource("unchanged sales", {}, [], {}, cutoff)
    frequencies = {("500", "QA.N"): (23000, "Excepción técnica")}
    context = SimpleNamespace(operational_frequencies=frequencies, km={})

    def reconciled_source(*args, **kwargs):
        return [movement], {"500": "unchanged movements"}

    monkeypatch.setattr(worker, "reconcile_analysis", reconciled_source)

    def analyze(phases):
        analysis = worker._prepare_analysis(
            phases,
            source,
            [],
            context,
            "source-v1",
            get_sales=list,
            sales_index=None,
            reconcile=None,
        )
        assert analysis.get_movements()[0].frequency_km == 23000
        assert set(analysis.movement_signatures) == {"500"}
        return analysis

    with preventive_database.begin() as session:
        batch = _published_batch(session, "qa-analysis")
        with _publish_phases(session, batch) as phases:
            analysis = analyze(phases)
            assert worker._prepare_repeated(phases, analysis, []) is not None
            prior = phases.run.id

        artifact = session.get(PhaseArtifact, analysis.net_signature)
        assert len(artifact.payload) < len(gzip.decompress(artifact.payload))
        newer = _published_batch(session, "qa-analysis-next")
        with _publish_phases(session, newer) as phases:
            analysis = analyze(phases)
            assert worker._prepare_repeated(phases, analysis, []) is None
            assert phases.metrics["repeated"]["status"] == "reused"
            signature = phases.metrics["repeated"]["signature"]
        assert session.get(PhaseArtifact, signature).source_run_id == prior


def test_late_calculation_error_preserves_published_run(preventive_database):
    with preventive_database() as session:
        batch = _published_batch(session, "qa-run-error")
        with _publish_phases(session, batch) as phases:
            run = phases.run
        session.commit()
        worker._record_calculation_failure(session, run, RuntimeError("late cleanup error"))
        session.refresh(run)
        assert run.status == "published"
        assert run.failed_at is None
        assert run.error_message is None


def test_late_job_error_preserves_completed_job(preventive_database, monkeypatch):
    with preventive_database.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        batch = _published_batch(session, "qa-job-error")
        job = RecalculationJob(
            batch_id=batch, requested_by=actor.id, job_type="preventive_status", status="pending"
        )
        session.add_all([actor, job])

    def finish_then_fail(_url, claimed):
        completed_at = datetime.now(UTC)
        with preventive_database.begin() as session:
            saved = session.get(RecalculationJob, claimed.id)
            assert saved.status == "running"
            saved.status = "completed"
            saved.completed_at = completed_at
        raise RuntimeError("late cleanup error")

    monkeypatch.setattr(worker, "_calculate_claimed_job", finish_then_fail)
    with pytest.raises(RuntimeError, match="late cleanup error"):
        worker._run_next_job("synthetic", preventive_database)
    with preventive_database() as session:
        completed = session.get(RecalculationJob, job.id)
        assert completed.status == "completed"
        assert completed.completed_at is not None
        assert completed.error_message is None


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
