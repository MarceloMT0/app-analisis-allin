import pytest
from allin_persistence import DerivedCompatibility
from allin_persistence import compatibility as stored
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CompatibilityPolicySnapshot,
)
from allin_worker import compatibility as worker
from sqlalchemy import event, select
from test_compatibility_api import db as db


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

    def published_results(session, run_id):
        return {
            (row.padron, row.code): (row.state, row.payload)
            for row in session.scalars(
                select(DerivedCompatibility).where(
                    DerivedCompatibility.calculation_run_id == run_id
                )
            )
        }

    with factory.begin() as session:
        expected = published_results(session, previous.calculation_run_id)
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
        assert published_results(session, current.calculation_run_id) == expected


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

    def rows(session, run):
        return {
            (row.padron, row.code): row
            for row in session.scalars(
                select(DerivedCompatibility).where(
                    DerivedCompatibility.calculation_run_id == run.calculation_run_id
                )
            )
        }

    with factory() as session:
        previous = rows(session, initial)
        published = rows(session, current)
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
