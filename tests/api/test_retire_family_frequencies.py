import importlib.util
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from allin_persistence import (
    Actor,
    AuditEvent,
    CompatibilitySubject,
    ComponentWorkspaceSettings,
    ImportBatch,
    RecalculationJob,
)
from allin_persistence.alert_models import OperationalAlertSettings
from allin_persistence.compatibility import json_safe
from sqlalchemy import select
from test_compatibility_api import db as db

spec = importlib.util.spec_from_file_location(
    "retire_family_frequencies",
    Path(__file__).resolve().parents[2] / "scripts/retire_family_frequency_exceptions.py",
)
retirement = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retirement)


def seed(factory):
    with factory() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        session.add(
            OperationalAlertSettings(
                scope="global",
                thresholds={},
                activated_at=datetime.now(UTC),
                updated_by=actor.id,
            )
        )
        identities = []
        for index in range(3):
            subject = CompatibilitySubject(component=f"COMPONENT {index}", system="SYS")
            session.add(subject)
            session.flush()
            row = ComponentWorkspaceSettings(
                subject_id=subject.id,
                updated_by=actor.id,
                version=4,
                default_frequency_km=15000 if index == 0 else None,
                variant_frequencies={"variant": 20000},
                code_frequencies={"CODE": 25000},
                frequency_exceptions={"variant": [{"id": "rule", "frequency_km": 30000}]},
                consumption_policy={"mode": "pieces"},
                keywords=["OIL*"],
                default_alternatives=[[{"attribute": "engine_make", "values": ["FPT"]}]],
                dismissed_codes=["OTHER"],
                family_frequencies={"A": {"CODE": None}, "B": {"CODE": 10000}} if index < 2 else {},
            )
            session.add(row)
            identities.append(subject.id)
        session.commit()
        return actor.id, identities


def test_retirement_preserves_other_settings_audits_and_is_idempotent(db):
    factory, _, batch_id = db
    actor_id, identities = seed(factory)
    with factory() as session:
        expected = retirement.snapshot(session)
        untouched = session.get(ComponentWorkspaceSettings, identities[2])
        original = json_safe(
            {c.name: getattr(untouched, c.name) for c in untouched.__table__.columns}
        )
        result = retirement.retire(
            session, expected, session.get(Actor, actor_id), session.get(ImportBatch, batch_id)
        )
        session.commit()
        assert result["components_changed"] == 2
        assert result["exceptions_removed"] == 4
        assert set(result["jobs"]) == {"preventive_status", "component_compatibility"}
        assert retirement.snapshot(session) == []
        for value in expected:
            row = session.get(ComponentWorkspaceSettings, UUID(value["subject_id"]))
            after = json_safe({c.name: getattr(row, c.name) for c in row.__table__.columns})
            assert {k: v for k, v in after.items() if k not in retirement.ALLOWED_CHANGES} == {
                k: v for k, v in value["state"].items() if k not in retirement.ALLOWED_CHANGES
            }
            assert row.version == 5
        audits = list(session.scalars(select(AuditEvent)))
        assert len(audits) == 2
        assert all(a.action == "workspace_family_frequencies_retired" for a in audits)
        assert all(
            a.previous_values["family_frequencies"] and a.new_values["family_frequencies"] == {}
            for a in audits
        )
        jobs = list(session.scalars(select(RecalculationJob)))
        assert {job.job_type for job in jobs} == {
            "preventive_status",
            "component_compatibility",
            "operational_alerts",
        }
        same = retirement.retire(
            session, [], session.get(Actor, actor_id), session.get(ImportBatch, batch_id)
        )
        assert same == {"components_changed": 0, "exceptions_removed": 0, "jobs": {}}
        session.commit()
        after_untouched = json_safe(
            {c.name: getattr(untouched, c.name) for c in untouched.__table__.columns}
        )
        assert after_untouched == original
        assert len(list(session.scalars(select(AuditEvent)))) == 2
        assert len(list(session.scalars(select(RecalculationJob)))) == 3


def test_stale_archive_aborts_before_any_changes(db):
    factory, _, batch_id = db
    actor_id, identities = seed(factory)
    with factory() as session:
        expected = retirement.snapshot(session)
    with factory() as session:
        row = session.get(ComponentWorkspaceSettings, identities[1])
        row.default_frequency_km = 45000
        row.version += 1
        session.commit()
    with factory() as session:
        with pytest.raises(ValueError, match="cambiaron"):
            retirement.retire(
                session, expected, session.get(Actor, actor_id), session.get(ImportBatch, batch_id)
            )
        session.rollback()
        assert len(retirement.snapshot(session)) == 2
        assert not list(session.scalars(select(AuditEvent)))
        assert not list(session.scalars(select(RecalculationJob)))
        assert session.get(ComponentWorkspaceSettings, identities[0]).version == 4
        assert session.get(ComponentWorkspaceSettings, identities[1]).default_frequency_km == 45000


def test_retirement_refreshes_settings_already_loaded_before_the_lock(db):
    factory, _, batch_id = db
    actor, identities = seed(factory)
    identity = identities[0]
    with factory() as reader:
        expected = retirement.snapshot(reader)
        cached = reader.get(ComponentWorkspaceSettings, identity)
        assert cached.family_frequencies == {"A": {"CODE": None}, "B": {"CODE": 10000}}
        with factory.begin() as writer:
            row = writer.get(ComponentWorkspaceSettings, identity)
            row.family_frequencies = {"NUEVA": {"CODE": 12000}}
            row.version += 1

        with pytest.raises(ValueError, match="cambiaron"):
            retirement.retire(
                reader, expected, reader.get(Actor, actor), reader.get(ImportBatch, batch_id)
            )
        reader.rollback()

        assert reader.get(ComponentWorkspaceSettings, identity).family_frequencies == {
            "NUEVA": {"CODE": 12000}
        }
        assert not list(reader.scalars(select(AuditEvent)))
