import importlib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from allin_persistence import (
    Actor,
    AuditEvent,
    CalculationRun,
    CompatibilitySubject,
    ComponentClassificationOverride,
    ComponentFrequencyOverride,
    ComponentWorkspaceSettings,
    DerivedAnalysisMovement,
    DerivedPreventiveStatus,
    ImportBatch,
    ImportedSourceRow,
    IndependentComponentPolicy,
    RecalculationJob,
    RepeatedOutputQuotaPolicy,
)
from allin_persistence.performance_models import RecalculationTrigger
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from test_compatibility_api import db as db


@pytest.fixture
def command_for_policy(monkeypatch, db):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    factory, url, _ = db
    actor = uuid4()

    def command(name):
        module = importlib.import_module(name)
        monkeypatch.setattr(
            module,
            "get_settings",
            lambda: SimpleNamespace(
                database_url=url,
                allin_local_user_id=actor,
                allin_local_user_name="Prueba de inicialización",
            ),
        )
        monkeypatch.setattr(module, "build_engine", lambda _: factory.kw["bind"])
        return module

    return command


def test_independent_policy_seed_uses_only_complete_outside_plan_frequencies(
    command_for_policy, db
):
    command = command_for_policy("seed_independent_component_frequencies")
    factory, _, _ = db
    now = datetime.now(UTC)
    with factory.begin() as session:
        batch = ImportBatch(
            batch_key="QA-SEED",
            source_path="synthetic",
            status="published",
            manifest={},
            source_created_at=now,
            published_at=now + timedelta(seconds=1),
        )
        session.add(batch)
        session.flush()
        for number, (component, code, frequency) in enumerate(
            (
                ("FILTRO PRUEBA", "A.N", 12000),
                ("FILTRO PRUEBA", "B.N", 12000),
                ("PIEZA SIN FRECUENCIA", "X.N", None),
            ),
            start=2,
        ):
            session.add(
                ImportedSourceRow(
                    batch_id=batch.id,
                    source_alias="Maestro",
                    source_row_number=number,
                    payload={
                        "Codigo Producto": code,
                        "Descripcion": component,
                        "Componente Controlado": component,
                        "Sistema": "MOTOR",
                        "Activo en Ficha": "SI",
                        "Frecuencia Km": frequency,
                    },
                )
            )

    summary = command.run(apply=False)
    assert summary["batch_key"] == "QA-SEED"
    assert summary["outside_plan_components"] == 2
    assert summary["eligible_from_master"] == 1
    assert summary["uniform_base"] == 1
    assert summary["skipped_without_complete_frequency"] == 1
    assert summary["skipped_existing_policy"] == 0
    assert summary["created"] == 0
    assert command.run(apply=True)["created"] == 1
    repeated = command.run(apply=True)
    assert repeated["created"] == 0 and repeated["skipped_existing_policy"] == 1
    with factory() as session:
        records = list(session.scalars(select(IndependentComponentPolicy)))
        assert [(row.component, row.default_frequency_km, row.vary_by_code) for row in records] == [
            ("FILTRO PRUEBA", 12000, False)
        ]
        assert not records[0].vary_by_family and not records[0].restrict_codes_by_family
        assert [event.action for event in session.scalars(select(AuditEvent))] == [
            "independent_policy_seeded_from_master"
        ]
        assert [row.job_type for row in session.scalars(select(RecalculationJob))] == [
            "preventive_status"
        ]


def test_independent_policy_seed_reads_only_active_overrides_and_complete_codes(
    command_for_policy, db
):
    command = command_for_policy("seed_independent_component_frequencies")
    factory, _, _ = db
    actor_id = uuid4()
    with factory.begin() as session:
        session.add(Actor(id=actor_id, display_name="QA inicialización"))
        for active, code in ((False, "ARCHIVADO.N"), (True, "VIGENTE.N")):
            evidence = {
                "created_by": actor_id,
                "updated_by": actor_id,
                "reason": "Prueba de selección",
                "is_active": active,
            }
            session.add_all(
                [
                    ComponentClassificationOverride(
                        code=code, component="FILTRO", system="MOTOR", **evidence
                    ),
                    ComponentFrequencyOverride(
                        component="FILTRO", family=code, frequency_km=12000, **evidence
                    ),
                ]
            )
        session.flush()
        classifications, frequencies = command._effective_rules(session)
        assert [row.code for row in classifications] == ["VIGENTE.N"]
        assert [row.family for row in frequencies] == ["VIGENTE.N"]

    rows = [
        SimpleNamespace(
            values={
                "Activo en Ficha": "SI",
                "Codigo Producto": code,
                "Componente Controlado": component,
                "Frecuencia Km": 12000,
            }
        )
        for code, component in (("SIN-COMPONENTE.N", ""), ("", "SIN CÓDIGO"), ("A.N", "FILTRO"))
    ]
    assert command._master_frequency_index(rows) == {"FILTRO": {"A.N": [12000]}}


@pytest.mark.parametrize(("extra", "expected_unit"), [(False, "GLN"), (True, "LTR")])
def test_liquid_policy_seed_prefers_common_units_and_is_idempotent(
    command_for_policy, db, extra, expected_unit
):
    command = command_for_policy("seed_liquid_analysis_policies")
    factory, _, batch = db
    now = datetime.now(UTC)
    with factory.begin() as session:
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            operations_cutoff_at=now,
            published_at=now,
            rules_version="synthetic",
        )
        session.add(run)
        session.flush()
        units = ["LTR", "GLN", "UN"] + (["LTR"] if extra else [])
        for number, unit in enumerate(units, start=1):
            session.add(
                DerivedAnalysisMovement(
                    calculation_run_id=run.id,
                    batch_id=batch,
                    movement_date=date(2026, 10, 31),
                    movement_month="2026-10",
                    work_order=f"OT-{number}",
                    padron="1",
                    family="QA",
                    code="A.N",
                    description="Aceite",
                    quantity=1,
                    unit=unit,
                    movement_count=1,
                    component="ACEITE MOTOR",
                    system="MOTOR",
                    currency="PEN",
                )
            )

    preview = command.run(apply=False)
    assert preview["proposals"] == 1 and preview["skipped_existing"] == 0
    assert command.run(apply=True)["created"] == 1
    repeated = command.run(apply=True)
    assert repeated["created"] == 0 and repeated["skipped_existing"] == 1
    with factory() as session:
        records = list(session.scalars(select(RepeatedOutputQuotaPolicy)))
        assert [(row.component, row.family, row.policy_type, row.unit) for row in records] == [
            ("ACEITE MOTOR", "QA", "liquid", expected_unit)
        ]
        audit = session.scalars(select(AuditEvent)).one().new_values
        assert audit["evidence_count"] == (3 if extra else 2)
        assert audit["active"] is True and audit["version"] == 1
        assert [row.job_type for row in session.scalars(select(RecalculationJob))] == [
            "preventive_status"
        ]


def test_liquid_policy_seed_breaks_ties_independently_of_input_order(command_for_policy, db):
    command = command_for_policy("seed_liquid_analysis_policies")
    factory, _, _ = db
    with factory() as session:
        candidates = {("ACEITE MOTOR", "QA"): [("LTR", 2), ("GLN", 2)]}
        (proposal,) = command._liquid_proposals(session, candidates)
    assert (proposal["unit"], proposal["evidence_count"]) == ("GLN", 4)


def test_frequency_adaptation_reads_component_scope_without_full_preventive_rows(
    command_for_policy, db
):
    command = command_for_policy("adapt_component_frequencies")
    factory, _, batch = db
    now = datetime.now(UTC)
    with factory.begin() as session:
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            operations_cutoff_at=now,
            published_at=now,
            rules_version="test",
        )
        session.add(run)
        session.flush()
        run_id = run.id
        session.add(
            DerivedPreventiveStatus(
                calculation_run_id=run_id,
                batch_id=batch,
                padron="1",
                family="F2",
                operational_status="Operativo",
                current_odometer_km=0,
                last_maintenance_type="MP1",
                next_maintenance_type="MP2",
                base_state="Al día",
                display_state="Al día",
                issues=[],
                vehicle_component_sheet={
                    "components": [{"component": "FILTRO", "system": "MOTOR"}]
                },
            )
        )

    statements = []

    def record(_conn, _cursor, statement, _params, _context, _executemany):
        if "from derived_preventive_status" in statement.lower():
            statements.append(statement)

    catalog = {
        "A.N": SimpleNamespace(
            effective_component="FILTRO",
            effective_system="MOTOR",
            plan_usages=[SimpleNamespace(family="F1")],
        )
    }
    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", record)
    try:
        with factory() as session:
            assert command._published_scopes(session, None, catalog, {}) == {
                ("FILTRO", "MOTOR"): {"F1"}
            }
            assert command._published_scopes(
                session, SimpleNamespace(id=run_id), catalog, {"1": "F2"}
            ) == ({("FILTRO", "MOTOR"): {"F1", "F2"}})
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert len(statements) == 1
    assert "next_maintenance_package" not in statements[0]


@pytest.mark.parametrize("edited_default", [None, 18000])
def test_frequency_adaptation_keeps_effective_defaults_and_can_be_retried(
    command_for_policy, db, edited_default, monkeypatch
):
    command = command_for_policy("adapt_component_frequencies")
    factory, _, batch = db
    now = datetime.now(UTC)
    actor_id = uuid4()
    with factory.begin() as session:
        session.add(Actor(id=actor_id, display_name="Operador de prueba"))
        session.flush()
        session.add(
            IndependentComponentPolicy(
                component="ACEITE MOTOR",
                default_frequency_km=15000,
                reason="Frecuencia histórica",
                created_by=actor_id,
                updated_by=actor_id,
            )
        )
        if edited_default is not None:
            subject = CompatibilitySubject(component="ACEITE MOTOR", system="MOTOR", exclusions=[])
            session.add(subject)
            session.flush()
            session.add(
                ComponentWorkspaceSettings(
                    subject_id=subject.id,
                    default_frequency_km=edited_default,
                    updated_by=actor_id,
                )
            )
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            operations_cutoff_at=now,
            published_at=now,
            rules_version="test",
        )
        session.add(run)
        session.flush()
        session.add(
            DerivedPreventiveStatus(
                calculation_run_id=run.id,
                batch_id=batch,
                padron="1",
                family="MISMA FAMILIA",
                operational_status="Operativo",
                current_odometer_km=0,
                last_maintenance_type="MP1",
                next_maintenance_type="MP2",
                base_state="Al día",
                display_state="Al día",
                issues=[],
                vehicle_component_sheet={
                    "components": [{"component": "ACEITE MOTOR", "system": "MOTOR"}]
                },
            )
        )

    locks = []
    refresh = Session.refresh

    def observe_lock(session, instance, *args, **kwargs):
        if isinstance(instance, Actor):
            locks.append(kwargs.get("with_for_update"))
        return refresh(session, instance, *args, **kwargs)

    monkeypatch.setattr(Session, "refresh", observe_lock)
    for count in (1, 0):
        report = []
        with factory.begin() as session:
            session.info["actor_id"] = actor_id
            assert command.adapt(session, report) == {
                "components_adapted": count,
                "equal_frequencies": 21,
            }
        assert len(report) == count
    assert locks == [True, True]

    with factory() as session:
        settings = session.scalars(select(ComponentWorkspaceSettings)).one()
        assert settings.default_frequency_km == (edited_default or 15000)
        assert settings.version == 2
        assert settings.frequency_exceptions == {}
        assert session.scalars(select(AuditEvent)).one().action == "frequencies_adapted"
        job = session.scalars(select(RecalculationJob)).one()
        trigger = session.scalars(select(RecalculationTrigger)).one()
        assert job.job_type == "preventive_status" and trigger.job_id == job.id
        assert (trigger.entity_type, trigger.entity_id) == ("frequency_adaptation", str(batch))


def test_frequency_adaptation_uses_independent_default_without_published_scope(
    command_for_policy, db
):
    command = command_for_policy("adapt_component_frequencies")
    factory, _, batch = db
    actor = uuid4()
    with factory.begin() as session:
        session.add(Actor(id=actor, display_name="Fixture"))
        session.add(
            IndependentComponentPolicy(
                component="ACEITE MOTOR",
                default_frequency_km=16000,
                reason="Fixture",
                created_by=actor,
                updated_by=actor,
            )
        )
    with factory.begin() as session:
        session.info["actor_id"] = actor
        base, _ = command._legacy_frequencies(session, session.get(ImportBatch, batch))
        assert base("AUSENTE", "AUSENTE", "AUSENTE") is None
        assert command.adapt(session, []) == {"components_adapted": 1, "equal_frequencies": 0}
        settings = session.scalars(select(ComponentWorkspaceSettings)).one()
        assert settings.default_frequency_km == 16000
