import importlib.util
from pathlib import Path

import pytest
from allin_persistence import AuditEvent, RecalculationJob
from sqlalchemy import func, select
from test_compatibility_api import db as db

spec = importlib.util.spec_from_file_location(
    "prepare_version", Path("scripts/office/prepare_version.py")
)
office = importlib.util.module_from_spec(spec)
spec.loader.exec_module(office)


def test_release_preparation_is_audited_and_idempotent(db):
    factory, _, _ = db
    calls = []

    def adapt(session, changes):
        calls.append(session.info["actor_id"])
        changes.append({"component": "QA"})
        return {"components_adapted": 1, "equal_frequencies": 2}

    with factory() as session:
        result = office.prepare(session, adapt, "1.1.0")
        session.commit()
    with factory() as session:
        repeated = office.prepare(session, adapt, "1.1.0")
        assert repeated["status"] == "already_prepared"
        assert repeated["job_id"] == result["job_id"]
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 1
        event = session.scalar(select(AuditEvent))
        assert event.actor_id == office.SYSTEM_ACTOR
    assert calls == [office.SYSTEM_ACTOR]


def test_failed_parity_rolls_back_preparation(db):
    factory, _, _ = db

    def fail(session, changes):
        raise ValueError("frecuencia distinta")

    with factory() as session, pytest.raises(ValueError, match="frecuencia distinta"):
        office.prepare(session, fail, "1.1.0")
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 0
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 0


def test_snapshot_release_does_not_adapt_business_configuration(db):
    factory, _, _ = db

    def forbidden(*args):
        raise AssertionError("Una copia actual no debe readaptar sus frecuencias.")

    with factory() as session:
        result = office.prepare(session, forbidden, "1.2.0", preserve_data=True)
        session.commit()
        assert result["business_configuration"] == "preserved"
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 1


def test_real_adaptation_preserves_an_existing_operational_frequency_and_is_idempotent(db):
    from decimal import Decimal
    from uuid import uuid4

    from allin_persistence import Actor, CompatibilitySubject, ComponentWorkspaceSettings

    spec = importlib.util.spec_from_file_location(
        "frequency_adaptation", Path("scripts/adapt_component_frequencies.py")
    )
    adaptation = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adaptation)
    factory, _, _ = db
    with factory.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        subject = CompatibilitySubject(component="ACEITE MOTOR", system="MOTOR", exclusions=[])
        session.add_all([actor, subject])
        session.flush()
        session.add(
            ComponentWorkspaceSettings(
                subject_id=subject.id, updated_by=actor.id, default_frequency_km=Decimal("6500")
            )
        )
        subject_id = subject.id
    for expected in (1, 0):
        report = []
        with factory.begin() as session:
            result = adaptation.adapt(session, report)
            assert result["components_adapted"] == len(report) == expected
            assert session.get(ComponentWorkspaceSettings, subject_id).default_frequency_km == 6500
    with factory() as session:
        assert (
            len(
                list(
                    session.scalars(
                        select(AuditEvent).where(AuditEvent.action == "frequencies_adapted")
                    )
                )
            )
            == 1
        )
