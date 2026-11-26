"""Revision correctness and a structural budget for large derived publications."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from allin_persistence import (
    Actor,
    CalculationRun,
    CompatibilitySubject,
    ComponentClassificationOverride,
    ComponentWorkspaceSettings,
)
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.published_queries import prepare_publication
from allin_persistence.revisions import _bump_domain_versions, revision_key
from sqlalchemy import event
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session
from test_compatibility_api import db as db


def test_derived_publication_does_not_rebuild_pending_sets_for_each_row(db, monkeypatch):
    factory, _, batch = db
    with factory() as session:
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="calculating",
            rules_version="QA",
            operations_cutoff_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        before = revision_key(session)
        session.add_all(
            [
                PublishedQueryData(
                    calculation_run_id=run.id,
                    kind="site-evidence",
                    identity=str(i),
                    payload={},
                )
                for i in range(2000)
            ]
        )
        original = Session.new.fget
        snapshots = 0

        def pending_snapshot(current):
            nonlocal snapshots
            snapshots += 1
            return original(current)

        with monkeypatch.context() as patch:
            patch.setattr(Session, "new", property(pending_snapshot))
            session.flush()
        assert snapshots < 10
        assert revision_key(session) == before


def test_revision_changes_once_per_domain_and_rolls_back_with_operations(db):
    factory, _, _ = db
    domains = ("catalog", "classification")
    with factory() as session:
        actor = uuid4()
        session.add(Actor(id=actor, display_name="QA"))
        session.flush()
        before = dict(revision_key(session, domains))
        rows = [
            ComponentClassificationOverride(
                code=code,
                component="FILTRO",
                system="MOTOR",
                reason="QA",
                created_by=actor,
                updated_by=actor,
            )
            for code in ("QA1.N", "QA2.N")
        ]
        session.add_all(rows)
        session.commit()
        expected = {key: value + 1 for key, value in before.items()}
        assert dict(revision_key(session, domains)) == expected
        rows[0].reason = rows[0].reason
        session.flush()
        assert dict(revision_key(session, domains)) == expected
        rows[0].component = "ACEITE"
        session.flush()
        assert dict(revision_key(session, domains)) == {k: v + 1 for k, v in expected.items()}
        session.rollback()
        assert dict(revision_key(session, domains)) == expected
        session.delete(rows[0])
        session.commit()
        assert dict(revision_key(session, domains)) == {k: v + 1 for k, v in expected.items()}


def test_multi_domain_flush_uses_one_upsert_and_keeps_rollback(db):
    factory, _, _ = db
    with factory() as session:
        _verify_revision_flush(session, 1)


def test_new_subject_and_tracking_only_settings_bump_their_own_domains(db):
    factory, _, _ = db
    domains = ("tracking", "frequency", "classification", "compatibility", "catalog")
    with factory.begin() as session:
        assert revision_key(session, ("unseen-domain",)) == (("unseen-domain", 0),)
        before = dict(revision_key(session, domains))
        actor = Actor(id=uuid4(), display_name="QA")
        subject = CompatibilitySubject(component="FILTRO-REVISION", system="MOTOR")
        session.add_all([actor, subject])
        session.flush()
        expected = dict(before)
        expected["catalog"] += 1
        expected["compatibility"] += 1
        assert dict(revision_key(session, domains)) == expected

        session.add(
            ComponentWorkspaceSettings(
                subject_id=subject.id, ficha_tracking=False, updated_by=actor.id
            )
        )
        session.flush()
        expected["tracking"] += 1
        assert dict(revision_key(session, domains)) == expected


@pytest.mark.parametrize(
    "dialect, insert_type",
    [
        (postgresql.dialect(), postgresql.Insert),
        (sqlite.dialect(), sqlite.Insert),
    ],
)
def test_revision_upsert_uses_the_connection_native_dialect(dialect, insert_type):
    statements = []
    connection = SimpleNamespace(dialect=dialect, execute=statements.append)
    _bump_domain_versions(connection, ("classification", "frequency"))
    (statement,) = statements
    assert isinstance(statement, insert_type)
    compiled = statement.compile(dialect=dialect)
    assert compiled.params["domain_m0"] == "classification"
    assert compiled.params["domain_m1"] == "frequency"
    assert [compiled.params[key] for key in ("version_m0", "version_m1", "version_1")] == [1, 1, 1]


def _verify_revision_flush(session, expected_writes):
    actor = Actor(id=uuid4(), display_name="QA")
    subject = CompatibilitySubject(component="FILTRO", system="MOTOR")
    session.add_all([actor, subject])
    session.flush()
    settings = ComponentWorkspaceSettings(
        subject_id=subject.id,
        default_frequency_km=10000,
        updated_by=actor.id,
    )
    session.add(settings)
    session.commit()
    domains = ("catalog", "classification", "compatibility", "frequency", "tracking", "alerts")
    before = dict(revision_key(session, domains))
    expected = {domain: version + (domain != "alerts") for domain, version in before.items()}
    writes = []

    def record(conn, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT") and "operation_domain_revisions" in statement:
            writes.append(statement)

    def edit():
        subject.system = "CAJA"
        settings.default_frequency_km = 20000
        settings.ficha_tracking = True
        settings.default_alternatives = [[{"attribute": "padron", "values": ["QA-1"]}]]
        session.flush()

    engine = session.get_bind()
    event.listen(engine, "before_cursor_execute", record)
    try:
        edit()
        assert dict(revision_key(session, domains)) == expected
        first_flush = len(writes)
        session.rollback()
        assert dict(revision_key(session, domains)) == before
        assert subject.system == "MOTOR" and settings.default_frequency_km == 10000
        edit()
        session.commit()
        assert dict(revision_key(session, domains)) == expected
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert (first_flush, len(writes) - first_flush) == (expected_writes, expected_writes)


def test_general_publication_preparation_preserves_site_readiness_and_evidence(db):
    factory, _, batch = db
    with factory() as session:
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="calculating",
            rules_version="QA",
            operations_cutoff_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        payloads = {
            ("sites-ready", ""): {
                "sites_available": True,
                "sites": [{"value": "COGORNO", "label": "COGORNO"}],
            },
            ("site-evidence", "repeated|1"): {"sites": ["COGORNO"], "events": []},
        }
        for (kind, identity), payload in payloads.items():
            session.add(
                PublishedQueryData(
                    calculation_run_id=run.id,
                    kind=kind,
                    identity=identity,
                    payload=payload,
                )
            )
        assert prepare_publication(session, run)
        session.commit()
        for (kind, identity), payload in payloads.items():
            assert session.get(PublishedQueryData, (run.id, kind, identity)).payload == payload
        assert not prepare_publication(session, run)
