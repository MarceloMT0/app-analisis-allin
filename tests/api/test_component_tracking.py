import pytest
from allin_persistence import (
    AuditEvent,
    ComponentCodeState,
    ComponentWorkspaceSettings,
    ImportedSourceRow,
    RecalculationJob,
)
from fastapi import HTTPException
from sqlalchemy import func, select
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/preventivos/componentes/mesa/configuracion"
SCOPE = {"component": "ACEITE MOTOR", "system": "MOTOR"}


def read(**scope):
    response = request("GET", BASE, params={**SCOPE, **scope})
    assert response.status_code == 200, response.text
    return response.json()


def patch(value, version=None, **scope):
    return request(
        "PATCH",
        BASE,
        json={
            **SCOPE,
            **scope,
            "action": "tracking",
            "ficha_tracking": value,
            "expected_version": version,
        },
    )


def test_tracking_is_independent_audited_versioned_idempotent_and_restorable(db):
    factory, _, batch = db
    before = read()
    assert before["tracking"] == {"enabled": True, "imported_enabled": True, "source": "imported"}
    with factory() as session:
        originals = list(
            session.scalars(
                select(ImportedSourceRow.payload).where(ImportedSourceRow.batch_id == batch)
            )
        )
    first = patch(False)
    assert first.status_code == 200, first.text
    version = first.json()["version"]
    assert read()["tracking"]["enabled"] is False
    with factory() as session:
        jobs = list(session.scalars(select(RecalculationJob)))
        assert "preventive_status" in {job.job_type for job in jobs}
        assert {job.job_type for job in jobs} <= {"preventive_status", "operational_alerts"}
        events = list(
            session.scalars(select(AuditEvent).where(AuditEvent.action == "workspace_tracking"))
        )
        assert len(events) == 1 and events[0].new_values["ficha_tracking"] is False
        count = len(jobs)
        assert session.scalar(select(func.count()).select_from(ComponentCodeState)) == 0
    assert patch(False, version).json()["version"] == version
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == count
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.action == "workspace_tracking")
            )
            == 1
        )
        assert (
            list(
                session.scalars(
                    select(ImportedSourceRow.payload).where(ImportedSourceRow.batch_id == batch)
                )
            )
            == originals
        )
    assert patch(True).status_code == 409
    restored = patch(None, version)
    assert restored.status_code == 200, restored.text
    assert read()["tracking"] == before["tracking"]
    with factory() as session:
        row = session.scalar(select(ComponentWorkspaceSettings))
        assert row.ficha_tracking is None
    assert patch(False, version).status_code == 409


@pytest.mark.parametrize("value", ["No", 0, 1, "true", [], {}])
def test_tracking_requires_a_boolean_or_explicit_restore(db, value):
    assert patch(value).status_code == 422


def test_tracking_rejects_child_scopes_unknown_systems_and_viewer(db, monkeypatch):
    assert patch(False, scope="code", code="OIL15").status_code == 422
    assert patch(False, system="DESCONOCIDO").status_code == 422
    assert request("PATCH", BASE, json={**SCOPE, "action": "tracking"}).status_code == 422
    from allin_api.routes import component_workspace

    def deny(_session):
        raise HTTPException(403, "Solo administradores")

    monkeypatch.setattr(component_workspace, "_writer", deny)
    assert patch(False).status_code == 403


def test_empty_system_is_exact_and_does_not_change_the_motor_scope(db):
    factory, _, batch = db
    with factory() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Maestro",
                source_row_number=50,
                payload={
                    "Codigo Producto": "EMPTY.N",
                    "Componente Controlado": "ACEITE MOTOR",
                    "Sistema": "",
                    "Activo en Ficha": "NO",
                },
            )
        )
        session.commit()
    assert read(system="")["tracking"]["enabled"] is False
    assert read()["tracking"]["enabled"] is True
    saved = patch(True, system="")
    assert saved.status_code == 200, saved.text
    assert read(system="")["tracking"]["source"] == "configuration"
    assert read()["tracking"]["source"] == "imported"


def test_tracking_revision_does_not_invalidate_frequency_or_compatibility(db):
    from allin_persistence.revisions import revision_key

    factory, _, _ = db
    initial = request("PATCH", BASE, json={**SCOPE, "action": "frequency", "frequency_km": 15000})
    assert initial.status_code == 200
    with factory() as session:
        before = dict(
            revision_key(
                session, ("tracking", "catalog", "frequency", "compatibility", "consumption")
            )
        )
    assert patch(False, initial.json()["version"]).status_code == 200
    with factory() as session:
        after = dict(revision_key(session, tuple(before)))
    assert {key for key in before if before[key] != after[key]} == {"tracking"}
