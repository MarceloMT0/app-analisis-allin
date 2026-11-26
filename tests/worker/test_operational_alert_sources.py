from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from allin_contracts.alerts import AlertThresholds
from allin_persistence import (
    Actor,
    CalculationRun,
    CompatibilitySubject,
    DerivedAnalysisMovement,
    DerivedPreventiveStatus,
    DerivedRepeatedOutputCase,
    DerivedTechnicalProfile,
    ImportBatch,
    ImportedSourceRow,
    TechnicalValue,
)
from allin_persistence.alert_models import OperationalAlertSettings
from allin_persistence.liquid_models import LiquidOutputEvidence
from allin_persistence.operational_alerts import configuration, enqueue_alerts
from allin_persistence.performance_models import CompatibilityPolicySnapshot, ErpDescriptionSummary
from allin_worker import operational_alerts
from sqlalchemy import select
from test_compatibility_api import db as db


def _published_source(session, batch_id):
    now = datetime.now(UTC)
    run = CalculationRun(
        batch_id=batch_id,
        calculation_type="preventive_status",
        status="published",
        rules_version="qa",
        published_at=now,
        operations_cutoff_at=now,
    )
    session.add(run)
    session.flush()
    return run.id


def test_alert_configuration_keeps_global_and_component_scopes_and_activation(db):
    factory, _, batch = db
    with factory() as session:
        defaults = AlertThresholds().model_dump()
        assert configuration(session) == (None, {"global": defaults, "components": {}})
        assert enqueue_alerts(session, batch, None, "test", "missing") is None
        actor = Actor(id=uuid4(), display_name="QA")
        subject = CompatibilitySubject(component="ACEITE", system="MOTOR")
        inherited = CompatibilitySubject(component="FILTRO", system="MOTOR")
        session.add_all([actor, subject, inherited])
        session.flush()
        thresholds = AlertThresholds(liquid_multiple=3).model_dump()
        general = OperationalAlertSettings(scope="global", updated_by=actor.id, thresholds=defaults)
        session.add_all(
            [
                general,
                OperationalAlertSettings(
                    scope=f"component:{subject.id}",
                    subject_id=subject.id,
                    updated_by=actor.id,
                    thresholds=thresholds,
                ),
                OperationalAlertSettings(
                    scope=f"component:{inherited.id}",
                    subject_id=inherited.id,
                    updated_by=actor.id,
                    thresholds={},
                ),
            ]
        )
        session.flush()
        assert configuration(session) == (
            general,
            {"global": defaults, "components": {str(subject.id): thresholds}},
        )
        assert enqueue_alerts(session, batch, None, "test", "inactive") is None
        general.activated_at = datetime.now(UTC)
        live = enqueue_alerts(session, batch, None, "test", "live")
        pinned = enqueue_alerts(session, batch, actor.id, "test", "pinned", pinned=True)
        assert live.id != pinned.id
        assert live.target_mode == "live" and pinned.target_mode == "pinned"
        assert live.requested_by == pinned.requested_by == actor.id
        assert live.batch_id == pinned.batch_id == batch


def test_alert_search_enriches_only_detected_evidence_in_its_exact_window_and_batch(db):
    factory, _, batch = db
    first, last = date(2026, 11, 1), date(2026, 11, 3)
    with factory.begin() as session:
        source = _published_source(session, batch)
        foreign_batch = ImportBatch(
            batch_key="foreign-alert-search",
            source_path="synthetic",
            status="staged",
            source_created_at=datetime.now(UTC),
            manifest={},
        )
        session.add(foreign_batch)
        session.flush()
        foreign = _published_source(session, foreign_batch.id)
        for i, (run, liquid, padron, day, code) in enumerate(
            (
                (source, "oil", "1", first, "START"),
                (source, "oil", "1", last, "END"),
                (source, "oil", "101", last, "LAST-CHUNK"),
                (source, "oil", "1", first - timedelta(days=1), "TOO-EARLY"),
                (source, "oil", "1", last + timedelta(days=1), "TOO-LATE"),
                (foreign, "oil", "1", first, "FOREIGN-RUN"),
                (source, "grease", "1", first, "FOREIGN-LIQUID"),
                (source, "oil", "0", first, "FOREIGN-VEHICLE"),
            ),
            1,
        ):
            session.add(
                LiquidOutputEvidence(
                    calculation_run_id=run,
                    liquid_id=liquid,
                    source_row=i,
                    padron=padron,
                    day=day,
                    unit="GLN",
                    quantity=1,
                    payload={"code": code, "work_order": f"OT-{i}"},
                )
            )
        session.add_all(
            ErpDescriptionSummary(
                batch_id=scope,
                code="START",
                description_key="synthetic",
                description=description,
                movement_count=1,
                first_source_row=1,
            )
            for scope, description in (
                (batch, "Descripción vigente"),
                (foreign_batch.id, "Descripción de otro lote"),
            )
        )
        observations = [
            {
                "condition_state": "detected",
                "codes": [],
                "evidence_reference": {
                    "source_run_id": str(source),
                    "liquid_id": "oil",
                    "padron": str(padron),
                    "start": first.isoformat(),
                    "end": last.isoformat(),
                },
            }
            for padron in range(1, 102)
        ]
        undetected = {"condition_state": "not_detected", "codes": ["START", "START"]}
        operational_alerts.enrich_search(session, batch, [None, undetected, *observations])

        assert observations[0]["codes"] == ["END", "START"]
        assert observations[0]["search_terms"] == ["Descripción vigente", "OT-1", "OT-2"]
        assert observations[-1]["codes"] == ["LAST-CHUNK"]
        assert observations[-1]["search_terms"] == ["OT-3"]
        assert all(not observation["codes"] for observation in observations[1:-1])
        assert undetected == {"condition_state": "not_detected", "codes": ["START", "START"]}


def test_alert_sources_apply_the_requested_run_and_include_both_window_boundaries(db, monkeypatch):
    factory, _, batch = db
    first, last = date(2026, 11, 1), date(2026, 11, 3)
    subjects = {("FILTRO", "MOTOR"): "scope"}
    monkeypatch.setattr(
        operational_alerts,
        "incompatibility_observation",
        lambda row, _timeline, subject, _config: (row["work_order"], subject),
    )
    monkeypatch.setattr(
        operational_alerts,
        "repeated_observation",
        lambda row, subject, _config: (row["case_key"], subject),
    )
    with factory.begin() as session:
        source = _published_source(session, batch)
        foreign = _published_source(session, batch)
        for run, end, order, padron, component, quantity, kind in (
            (source, first, "start", "1", "FILTRO", 1, "REPEATED"),
            (source, last, "end", "1", "FILTRO", 2, "QUOTA_EXCEEDED"),
            (source, first - timedelta(days=1), "before", "1", "FILTRO", 1, "REPEATED"),
            (source, last + timedelta(days=1), "after", "1", "FILTRO", 1, "REPEATED"),
            (foreign, first, "foreign", "1", "FILTRO", 1, "REPEATED"),
            (source, first, "inactive", "2", "FILTRO", 1, "REPEATED"),
            (source, first, "unknown", "1", "BOMBA", 1, "REPEATED"),
            (source, first, "zero", "1", "FILTRO", 0, "DATA_ISSUE"),
        ):
            common = {
                "calculation_run_id": run,
                "batch_id": batch,
                "padron": padron,
                "component": component,
                "system": "MOTOR",
                "family": "QA",
                "unit": "UN",
            }
            session.add(
                DerivedAnalysisMovement(
                    **common,
                    movement_date=end,
                    movement_month="2026-11",
                    work_order=order,
                    code="QA.N",
                    description="Sintético",
                    quantity=quantity,
                    movement_count=1,
                    currency="PEN",
                )
            )
            session.add(
                DerivedRepeatedOutputCase(
                    **common,
                    case_key=order,
                    case_type=kind,
                    reason_code="QA",
                    severity="high",
                    start_date=end,
                    end_date=end,
                    event_count=2,
                    codes=["QA.N"],
                    median_scope="family",
                    median_sample_count=2,
                    incomplete=False,
                    issues=[],
                    events=[],
                )
            )

        inaugural = operational_alerts._incompatibility_alerts(
            session, source, {"1"}, subjects, {}, last, first, {}
        )
        repeats = operational_alerts._repeated_alerts(
            session, source, {"1"}, subjects, {}, last, first
        )
        assert set(inaugural) == set(repeats) == {("start", "scope"), ("end", "scope")}
        assert operational_alerts._incompatibility_alerts(
            session, source, {"1"}, subjects, {}, first, first, {}
        ) == [("start", "scope")]
        assert (
            operational_alerts._incompatibility_alerts(
                session, source, {"1"}, subjects, {}, first, last, {}
            )
            == []
        )


def test_special_maintenance_alerts_use_interval_or_milestone_from_the_requested_plan(db):
    factory, _, batch = db
    with factory.begin() as session:
        other = ImportBatch(
            batch_key="other-special-plan",
            source_path="synthetic",
            status="staged",
            source_created_at=datetime.now(UTC),
            manifest={},
        )
        session.add(other)
        session.flush()
        for reference, alias, special, milestone, repetition in (
            (batch, "PlanEspeciales", "MP3", 30000, 29000),
            (batch, "PlanEspeciales", "MP4", 78000, 0),
            (batch, "Parametros", "MP5", 50000, 0),
            (other.id, "PlanEspeciales", "MP6", 60000, 0),
        ):
            session.add(
                ImportedSourceRow(
                    batch_id=reference,
                    source_alias=alias,
                    source_row_number=int(special[-1]),
                    payload={
                        "ACTIVO": "SI",
                        "FAMILIA": "QA",
                        "MP_BASE": "MP1",
                        "MP_ESPECIAL": special,
                        "KM_HITO_ESPECIAL": milestone,
                        "MULTIPLO_REPETICION_KM": repetition,
                    },
                )
            )
        assert operational_alerts._special_maintenance_intervals(session, batch) == {
            ("QA", "MP3"): 29000,
            ("QA", "MP4"): 78000,
        }


def test_alert_evidence_uses_profiles_and_rules_from_the_requested_compatibility_run(db):
    factory, _, batch = db
    with factory.begin() as session:
        current = _published_source(session, batch)
        other = _published_source(session, batch)
        named = TechnicalValue(id=uuid4(), attribute="motor", label="QA MOTOR")
        session.add(named)
        without_label = str(uuid4())
        for run, padron, code in ((current, "1", "QA.N"), (other, "2", "OLD.N")):
            session.add(
                DerivedTechnicalProfile(
                    calculation_run_id=run,
                    batch_id=batch,
                    padron=padron,
                    payload={"padron": padron},
                )
            )
            session.add(
                CompatibilityPolicySnapshot(
                    id=uuid4(),
                    calculation_run_id=run,
                    code=code,
                    payload={
                        "code": code,
                        "alternatives": [[{"values": [str(named.id)]}]],
                        "exclusions": [[{"values": [without_label]}]],
                    },
                )
            )

        profiles, policies = operational_alerts._compatibility_evidence(session, current)
        assert profiles == {"1": {"padron": "1"}}
        assert len(policies) == 1 and policies[0]["code"] == "QA.N"
        assert policies[0]["value_labels"] == {
            str(named.id): "QA MOTOR",
            without_label: without_label,
        }


def test_alert_subject_preparation_reads_the_current_ficha_and_ignores_missing_sheets(db):
    factory, _, batch = db
    with factory.begin() as session:
        old = _published_source(session, batch)
        fresh = _published_source(session, batch)
        for run, padron, components in (
            (old, "1", [{"component": "OLD", "system": "MOTOR"}]),
            (fresh, "1", [{"component": "FILTRO", "system": "MOTOR"}] * 2),
            (fresh, "2", None),
        ):
            session.add(
                DerivedPreventiveStatus(
                    batch_id=batch,
                    calculation_run_id=run,
                    padron=padron,
                    family="QA",
                    operational_status="OPERATIVO",
                    current_odometer_km=40000,
                    last_maintenance_type="MP1",
                    next_maintenance_type="MP2",
                    base_state="Al dia",
                    display_state="Al dia",
                    issues=[],
                    vehicle_component_sheet={"components": components}
                    if components is not None
                    else None,
                )
            )

        for _ in range(2):
            operational_alerts._prepare_alert_subjects(session, batch)
        subjects = [
            (row.component, row.system) for row in session.scalars(select(CompatibilitySubject))
        ]
        assert subjects.count(("FILTRO", "MOTOR")) == 1
        assert ("OLD", "MOTOR") not in subjects


@pytest.mark.parametrize("changed", ["settings", "publication"])
def test_alert_simulation_rejects_a_changed_snapshot(changed, monkeypatch):
    source = SimpleNamespace(id=uuid4(), batch_id=uuid4())
    simulation = SimpleNamespace(request={}, revisions={"classification": 1})
    monkeypatch.setattr(
        operational_alerts,
        "source_revisions",
        lambda _: {"classification": 2} if changed == "settings" else simulation.revisions,
    )

    def capture(*_args):
        assert changed == "publication"
        return {}, {"preventive_run_id": str(uuid4())}, None

    monkeypatch.setattr(operational_alerts, "capture", capture)
    with pytest.raises(
        ValueError, match="configuración cambió" if changed == "settings" else "publicación cambió"
    ):
        operational_alerts._compare_alert_simulation(object(), simulation, source)
