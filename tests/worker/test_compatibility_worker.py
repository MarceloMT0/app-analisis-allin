import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from allin_persistence import (
    Actor,
    CalculationRun,
    CompatibilitySubject,
    ComponentWorkspaceSettings,
    DerivedCompatibility,
    DerivedTechnicalProfile,
    ImportBatch,
    ImportedSourceRow,
    RecalculationJob,
    TechnicalValue,
)
from allin_persistence import compatibility as stored
from allin_persistence.alert_models import OperationalAlertSettings
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CompatibilityPolicySnapshot,
)
from allin_worker import compatibility as worker
from sqlalchemy import event, select
from test_compatibility_api import db as db
from test_compatibility_api import request


def _published_pairs(session, run_id):
    return {
        (row.padron, row.code): row
        for row in session.scalars(
            select(DerivedCompatibility).where(DerivedCompatibility.calculation_run_id == run_id)
        )
    }


def _published_results(session, run_id):
    return {
        pair: (row.state, row.payload) for pair, row in _published_pairs(session, run_id).items()
    }


def test_seed_oils_shares_the_catalog_across_proposals_and_saved_policies(db, monkeypatch):
    _, url, batch = db
    loads = []
    effective_catalog = stored.effective_catalog

    def observe(session, batch_id):
        loads.append(batch_id)
        return effective_catalog(session, batch_id)

    monkeypatch.setattr(stored, "effective_catalog", observe)
    monkeypatch.setattr(worker, "effective_catalog", observe)
    preview = worker.seed_oils(url)
    assert loads == [batch]
    loads.clear()
    result = worker.seed_oils(url, apply=True)
    assert result["proposals"] == preview["proposals"]
    assert sorted(result["applied"]) == ["OIL10", "OIL15"]
    assert loads == [batch]


def test_oil_review_batches_variant_reads_and_compatibility_reuses_policy_metadata(db, monkeypatch):
    factory, url, batch = db
    worker.seed_oils(url, apply=True)
    engine = factory.kw["bind"]
    monkeypatch.setattr(worker, "build_engine", lambda _: engine)
    variant_reads = []

    def count_variants(conn, cursor, statement, parameters, context, many):
        if statement.startswith("SELECT") and "FROM operation_component_variants" in statement:
            variant_reads.append(statement)

    event.listen(engine, "before_cursor_execute", count_variants)
    try:
        previews = worker.organize_seeded_oils(url)["proposals"]
    finally:
        event.remove(engine, "before_cursor_execute", count_variants)
    assert previews == [
        {"name": "ACEITE 15W40", "codes": ["OIL15"]},
        {"name": "ACEITE 10W40", "codes": ["OIL10"]},
    ]
    assert len(variant_reads) == 1

    prepared = []
    evaluation_metadata = worker.evaluation_metadata

    def measured(policy):
        prepared.append(policy["code"])
        return evaluation_metadata(policy)

    monkeypatch.setattr(worker, "evaluation_metadata", measured)
    calculated = worker.calculate_compatibility(url, batch)
    assert calculated.result_count == 14
    assert sorted(prepared) == ["OIL10", "OIL15"]


@pytest.mark.parametrize("fingerprints", ["profile_evaluation", "policy_evaluation"])
@pytest.mark.parametrize("damaged", [False, True], ids=["missing", "invalid-map"])
def test_compatibility_rebuilds_when_previous_fingerprints_cannot_be_used(
    db, monkeypatch, fingerprints, damaged
):
    factory, url, batch = db
    worker.seed_oils(url, apply=True)
    previous = worker.calculate_compatibility(url, batch)

    with factory.begin() as session:
        expected = _published_results(session, previous.calculation_run_id)
        assert len(expected) == previous.result_count == 14
        snapshot = session.get(CalculationInputSnapshot, previous.calculation_run_id)
        payload = dict(snapshot.payload)
        if damaged:
            payload[fingerprints] = []
        else:
            del payload[fingerprints]
        snapshot.payload = payload

    evaluated = []
    evaluate = worker.evaluate

    def observe(profile, policy, *args):
        evaluated.append(policy["code"])
        return evaluate(profile, policy, *args)

    monkeypatch.setattr(worker, "evaluate", observe)
    current = worker.calculate_compatibility(url, batch)
    assert (
        current.status == "published" and current.calculation_run_id != previous.calculation_run_id
    )
    assert sorted(evaluated) == ["OIL10"] * 7 + ["OIL15"] * 7
    with factory() as session:
        assert _published_results(session, current.calculation_run_id) == expected


@pytest.mark.parametrize(
    ("missing_fingerprint", "evaluated_pairs"),
    [(None, 0), (("profile_evaluation", "1"), 2), (("policy_evaluation", "OIL15"), 7)],
)
def test_compatibility_reuses_valid_pairs_with_the_current_policy_snapshot(
    db, monkeypatch, missing_fingerprint, evaluated_pairs
):
    factory, url, batch = db
    worker.seed_oils(url, apply=True)
    initial = worker.calculate_compatibility(url, batch)
    assert worker.organize_seeded_oils(url, apply=True)["applied"] == ["OIL15", "OIL10"]

    if missing_fingerprint:
        scope, key = missing_fingerprint
        with factory.begin() as session:
            snapshot = session.get(CalculationInputSnapshot, initial.calculation_run_id)
            retained = {
                name: digest for name, digest in snapshot.payload[scope].items() if name != key
            }
            assert key in snapshot.payload[scope]
            snapshot.payload = {**snapshot.payload, scope: retained}

    evaluated = []
    evaluate = worker.evaluate

    def observe(profile, policy, *args):
        evaluated.append(policy["code"])
        return evaluate(profile, policy, *args)

    monkeypatch.setattr(worker, "evaluate", observe)
    current = worker.calculate_compatibility(url, batch)
    assert current.status == "published" and current.result_count == initial.result_count == 14
    assert len(evaluated) == evaluated_pairs
    if missing_fingerprint and missing_fingerprint[0] == "policy_evaluation":
        assert evaluated == ["OIL15"] * 7

    with factory() as session:
        previous = _published_pairs(session, initial.calculation_run_id)
        published = _published_pairs(session, current.calculation_run_id)
        assert published.keys() == previous.keys()
        for key, row in published.items():
            older = previous[key]
            policy = session.get(CompatibilityPolicySnapshot, row.policy_snapshot_id)
            assert policy.calculation_run_id == current.calculation_run_id
            assert policy.code == row.code and row.policy_snapshot_id != older.policy_snapshot_id
            assert row.state == older.state
            assert row.payload["attributes"] == older.payload["attributes"]
            assert row.payload["policy_version"] == policy.payload["version"] == 2
            assert row.payload["inherit_variant"] is True
            assert row.payload["variant_id"] == policy.payload["variant_id"]
            assert older.payload["inherit_variant"] is False


def test_compatibility_selects_reusable_pairs_only_from_its_latest_valid_publication(db):
    factory, url, batch = db
    worker.seed_oils(url, apply=True)
    current = worker.calculate_compatibility(url, batch)
    published_at = datetime(2026, 11, 1, tzinfo=UTC)
    with factory.begin() as session:
        snapshot = session.get(CalculationInputSnapshot, current.calculation_run_id)
        rules = snapshot.payload["evaluation_rules"]
        profiles = snapshot.payload["profile_evaluation"]
        policies = snapshot.payload["policy_evaluation"]
        published = session.get(CalculationRun, current.calculation_run_id)
        published.published_at = published_at
        foreign = ImportBatch(
            batch_key="foreign-compatibility",
            source_path="synthetic",
            status="published",
            source_created_at=published_at,
            published_at=published_at,
            manifest={},
        )
        session.add(foreign)
        session.flush()
        for number, scope, kind, status, cutoff in (
            (
                1,
                foreign.id,
                "component_compatibility",
                "published",
                published_at + timedelta(days=1),
            ),
            (2, batch, "preventive_status", "published", published_at + timedelta(days=1)),
            (3, batch, "component_compatibility", "failed", published_at + timedelta(days=1)),
            (4, batch, "component_compatibility", "published", None),
            (5, batch, "component_compatibility", "published", published_at - timedelta(days=1)),
            (0, batch, "component_compatibility", "published", published_at),
        ):
            # The higher ID in the tie must not displace the actual publication.
            run_id = UUID(int=(2**128 - 1) - number)
            session.add(
                CalculationRun(
                    id=run_id,
                    batch_id=scope,
                    calculation_type=kind,
                    status=status,
                    rules_version="synthetic",
                    published_at=cutoff,
                    operations_cutoff_at=published_at,
                )
            )
            session.flush()
            session.add(
                CalculationInputSnapshot(
                    calculation_run_id=run_id,
                    signature=snapshot.signature,
                    payload=snapshot.payload,
                )
            )
        assert (
            worker.prior_evaluations(session, foreign.id, "other-rules", profiles, policies) == {}
        )
        assert worker.prior_evaluations(session, batch, "other-rules", profiles, policies) == {}
        assert worker.prior_evaluations(session, UUID(int=0), rules, profiles, policies) == {}
        reusable = worker.prior_evaluations(
            session,
            batch,
            rules,
            {**profiles, "1": "changed-profile"},
            {**policies, "OIL15": "changed-policy"},
        )
        assert set(reusable) == {(padron, "OIL10") for padron in profiles if padron != "1"}
        assert reusable["3", "OIL10"]["state"] == "compatible"


def test_compatibility_publishes_initialized_profiles_and_pins_its_alert_followup(db):
    factory, url, batch = db
    actor_id = UUID(int=123)
    with factory.begin() as session:
        session.add(Actor(id=actor_id, display_name="QA"))
        subject = CompatibilitySubject(component="ACEITE MOTOR", system="MOTOR")
        session.add(subject)
        session.flush()
        session.add(
            ComponentWorkspaceSettings(
                subject_id=subject.id,
                updated_by=actor_id,
                default_alternatives=[[{"attribute": "padron", "values": ["1"]}]],
            )
        )
        session.add(
            OperationalAlertSettings(
                scope="global", updated_by=actor_id, activated_at=datetime.now(UTC), thresholds={}
            )
        )

    publication = worker.calculate_compatibility(url, batch)
    assert publication.status == "published" and publication.vehicle_count == 7
    with factory() as session:
        profile = session.get(DerivedTechnicalProfile, (publication.calculation_run_id, "1"))
        engine = profile.payload["fields"]["engine_make"]
        assert engine["state"] == "known" and engine["value"] == "FPT"
        value = session.get(TechnicalValue, UUID(engine["value_id"]))
        assert (value.attribute, value.label) == ("engine_make", "FPT")
        result = session.get(DerivedCompatibility, (publication.calculation_run_id, "1", "OTHER"))
        policy = session.get(CompatibilityPolicySnapshot, result.policy_snapshot_id)
        assert result.state == "compatible" and policy.payload["inherited_component"] is True
        assert result.payload["inherit_variant"] is False and result.payload["variant_id"] is None
        job = session.scalars(
            select(RecalculationJob).where(RecalculationJob.job_type == "operational_alerts")
        ).one()
        assert job.target_mode == "pinned" and job.batch_id == batch


def test_compatibility_does_not_reuse_a_changed_or_missing_catalog_assignment(db):
    factory, url, batch = db
    worker.seed_oils(url, apply=True)
    original = worker.calculate_compatibility(url, batch)
    with factory.begin() as session:
        master_rows = {
            row.payload["Codigo Producto"]: row
            for row in session.scalars(
                select(ImportedSourceRow).where(
                    ImportedSourceRow.batch_id == batch, ImportedSourceRow.source_alias == "Maestro"
                )
            )
        }
        existing = master_rows["OIL10"]
        existing.payload = {**existing.payload, "Componente Controlado": "FILTRO"}
        session.delete(master_rows["OIL15"])

    revised = worker.calculate_compatibility(url, batch)
    assert revised.result_count == original.result_count == 14
    with factory() as session:
        conflicts = list(
            session.scalars(
                select(DerivedCompatibility).where(
                    DerivedCompatibility.calculation_run_id == revised.calculation_run_id
                )
            )
        )
        assert len(conflicts) == 14
        assert {row.state for row in conflicts} == {"conflict"}
        assert all("cambió de clasificación" in row.payload["reason"] for row in conflicts)


def test_compatibility_reports_phase_time_and_reused_pair_counts(db, monkeypatch, caplog):
    _, url, batch = db
    worker.seed_oils(url, apply=True)
    worker.calculate_compatibility(url, batch)
    clock = iter((1.0, 1.125, 2.0, 2.250, 3.0, 3.375))
    monkeypatch.setattr(worker, "perf_counter", lambda: next(clock))
    with caplog.at_level(logging.INFO, logger="allin.worker.performance"):
        result = worker.calculate_compatibility(url, batch)
    assert result.result_count == 14
    assert (
        "inputs_ms=125.00 evaluation_ms=250.00 insert_publish_ms=375.00 "
        "reused_pairs=14 evaluated_pairs=0"
    ) in caplog.text


def test_technical_correction_recalculates_its_vehicle_and_matches_full_compatibility(
    db, monkeypatch
):
    factory, url, batch = db
    worker.seed_oils(url, apply=True)
    before = worker.calculate_compatibility(url, batch)
    with factory() as session:
        cummins = session.scalar(
            select(TechnicalValue).where(
                TechnicalValue.attribute == "engine_make", TechnicalValue.label == "CUMMINS"
            )
        ).id
    response = request(
        "PATCH",
        "/ficha/padrones/1/datos-tecnicos",
        json={"changes": [{"attribute": "engine_make", "value_id": str(cummins)}]},
    )
    assert response.status_code == 200, response.text

    evaluated = []
    evaluate = worker.evaluate

    def observe(profile, policy, *args):
        evaluated.append((profile["padron"]["value"], policy["code"]))
        return evaluate(profile, policy, *args)

    monkeypatch.setattr(worker, "evaluate", observe)
    partial = worker.calculate_compatibility(url, batch)
    assert set(evaluated) == {("1", "OIL10"), ("1", "OIL15")} and len(evaluated) == 2
    evaluated.clear()
    full = worker.calculate_compatibility(url, batch, force_full=True)
    assert len(evaluated) == full.result_count == 14

    with factory() as session:
        before_results = _published_results(session, before.calculation_run_id)
        partial_results = _published_results(session, partial.calculation_run_id)
        assert partial_results == _published_results(session, full.calculation_run_id)
        assert before_results["1", "OIL15"][0] == "compatible"
        assert partial_results["1", "OIL15"][0] == "incompatible"
        assert before_results["1", "OIL10"][0] == "incompatible"
        assert partial_results["1", "OIL10"][0] == "compatible"
        assert all(
            partial_results[pair] == value
            for pair, value in before_results.items()
            if pair[0] != "1"
        )
        before_snapshot = session.get(CalculationInputSnapshot, before.calculation_run_id)
        partial_snapshot = session.get(CalculationInputSnapshot, partial.calculation_run_id)
        assert dict(partial_snapshot.payload["revisions"])["technical"] == (
            dict(before_snapshot.payload["revisions"])["technical"] + 1
        )
