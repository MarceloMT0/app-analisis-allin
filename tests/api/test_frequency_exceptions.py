from uuid import uuid4

from allin_persistence import (
    AuditEvent,
    ComponentWorkspaceSettings,
    ImportBatch,
    RecalculationJob,
    TechnicalValue,
)
from allin_persistence.compatibility import profiles
from allin_persistence.component_workspace import operational_frequencies
from sqlalchemy import select
from test_compatibility_api import db as db
from test_compatibility_api import request
from test_component_workspace import BASE, SCOPE, change, create_variant, read


def setup_rules(factory):
    variant = create_variant()
    moved = request(
        "POST",
        BASE + "/mover",
        json={
            **SCOPE,
            "code": "OIL15",
            "variant_id": variant["id"],
            "variant_expected_version": variant["version"],
        },
    )
    assert moved.status_code == 200
    change(action="frequency", frequency_km=20000)
    change(
        action="frequency",
        scope="variant",
        variant_id=variant["id"],
        variant_expected_version=variant["version"],
        frequency_km=10000,
    )
    with factory() as session:
        profiles(session, session.scalar(select(ImportBatch.id)), initialize=True)
        fast = str(
            session.scalar(
                select(TechnicalValue.id).where(
                    TechnicalValue.attribute == "gearbox_make", TechnicalValue.label == "FAST GEAR"
                )
            )
        )
        session.commit()
    rule = {
        "id": str(uuid4()),
        "conditions": [{"attribute": "gearbox_make", "values": [fast]}],
        "frequency_km": 15000,
    }
    payload = {
        "action": "frequency_exceptions",
        "scope": "variant",
        "variant_id": variant["id"],
        "variant_expected_version": variant["version"],
        "frequency_exceptions": [rule],
    }
    return variant, rule, payload


def test_exception_write_simulate_worker_restore_and_concurrency(db):
    factory, _, batch = db
    variant, rule, payload = setup_rules(factory)
    before = read()["settings"]["version"]
    preview = request(
        "POST",
        BASE + "/frecuencias/simular",
        json={**SCOPE, **payload, "expected_version": before, "code": "OIL15", "limit": 2},
    )
    assert preview.status_code == 200, preview.text
    assert [r["km"] for r in preview.json()["items"]] == [15000, 10000]
    assert preview.json()["total"] == 7
    assert read()["settings"]["version"] == before
    saved = change(**payload)
    assert saved["frequency_exceptions"][variant["id"]][0] == rule
    with factory() as session:
        frequencies = operational_frequencies(session, batch)
        assert frequencies["OIL15"][0] == 10000
        assert frequencies[("1", "OIL15")][0] == 15000
        assert ("2", "OIL15") not in frequencies
        assert session.scalar(
            select(AuditEvent).where(AuditEvent.action == "workspace_frequency_exceptions")
        )
    stale = request(
        "PATCH", BASE + "/configuracion", json={**SCOPE, **payload, "expected_version": before}
    )
    assert stale.status_code == 409
    change(
        action="frequency",
        scope="variant",
        variant_id=variant["id"],
        variant_expected_version=variant["version"],
        frequency_km=None,
    )
    with factory() as session:
        frequencies = operational_frequencies(session, batch)
        assert frequencies["OIL15"][0] == 20000
        assert frequencies[("1", "OIL15")][0] == 15000
    change(**{**payload, "frequency_exceptions": []})
    with factory() as session:
        assert ("1", "OIL15") not in operational_frequencies(session, batch)
        assert session.scalar(
            select(RecalculationJob).where(RecalculationJob.job_type == "preventive_status")
        )


def test_exception_validation_and_missing_technical_data(db):
    factory, _, batch = db
    variant, rule, payload = setup_rules(factory)
    before = read()["settings"]["version"]
    invalid = request(
        "PATCH",
        BASE + "/configuracion",
        json={
            **SCOPE,
            **payload,
            "expected_version": before,
            "frequency_exceptions": [rule, {**rule, "id": str(uuid4())}],
        },
    )
    assert invalid.status_code == 422
    assert read()["settings"]["version"] == before
    invalid = request(
        "PATCH",
        BASE + "/configuracion",
        json={
            **SCOPE,
            **payload,
            "expected_version": before,
            "frequency_exceptions": [
                {**rule, "conditions": [{"attribute": "gearbox_make", "values": [str(uuid4())]}]}
            ],
        },
    )
    assert invalid.status_code == 422
    change(**payload)
    # Technical corrections must also request a preventive refresh when exceptions depend on them.
    corrected = request(
        "PATCH",
        "/ficha/padrones/1/datos-tecnicos",
        json={
            "changes": [{"attribute": "gearbox_make", "state": "unknown", "expected_version": None}]
        },
    )
    assert corrected.status_code == 200, corrected.text
    with factory() as session:
        assert operational_frequencies(session, batch)[("1", "OIL15")][0] is None
        assert session.scalar(
            select(RecalculationJob).where(RecalculationJob.job_type == "preventive_status")
        )
        assert session.scalar(select(ComponentWorkspaceSettings)).frequency_exceptions


def test_family_condition_is_rejected_without_changing_current_rules(db):
    factory, _, _ = db
    variant, rule, payload = setup_rules(factory)
    before = read()["settings"]
    with factory() as session:
        family = str(
            session.scalar(select(TechnicalValue.id).where(TechnicalValue.attribute == "family"))
        )
        audit_count = len(list(session.scalars(select(AuditEvent))))
    response = request(
        "PATCH",
        BASE + "/configuracion",
        json={
            **SCOPE,
            **payload,
            "expected_version": before["version"],
            "frequency_exceptions": [
                {**rule, "conditions": [{"attribute": "family", "values": [family]}]}
            ],
        },
    )
    assert response.status_code == 422, response.text
    assert "familia" in response.json()["detail"]
    assert read()["settings"] == before
    with factory() as session:
        assert len(list(session.scalars(select(AuditEvent)))) == audit_count
