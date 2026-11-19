"""Revision correctness and a structural budget for large derived publications."""

from datetime import UTC, datetime
from uuid import uuid4

from allin_persistence import Actor, CalculationRun, ComponentClassificationOverride
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.published_queries import prepare_publication
from allin_persistence.revisions import revision_key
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
