from datetime import UTC, datetime, timedelta
from uuid import uuid4

from allin_persistence import (
    AuditEvent,
    ComponentMinimumQuantity,
    ImportBatch,
    ImportedSourceRow,
    RecalculationJob,
)
from allin_persistence.minimum_change import minimum_change_overrides
from sqlalchemy import func, select
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/preventivos/componentes/mesa/cantidades-minimas"
SCOPE = {"component": "ACEITE MOTOR", "system": "MOTOR"}


def test_minimum_change_audit_restore_import_precedence_and_concurrency(db):
    factory, _, batch = db
    with factory() as session:
        raw = session.scalar(
            select(ImportedSourceRow).where(
                ImportedSourceRow.batch_id == batch,
                ImportedSourceRow.source_alias == "Maestro",
                ImportedSourceRow.payload["Codigo Producto"].as_string() == "OIL15",
            )
        )
        raw.payload = {**raw.payload, "Cantidad Minima Cambio": 2}
        session.commit()
    response = request("GET", BASE, params=SCOPE)
    assert response.status_code == 200, response.text
    item = next(row for row in response.json()["items"] if row["code"] == "OIL15")
    assert item["quantity"] == 2
    assert item["version"] is None
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ComponentMinimumQuantity)) == 0
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 0
    payload = {
        **SCOPE,
        "code": "OIL15",
        "quantity": 1,
        "expected_version": None,
        "expected_batch_key": "QA",
    }
    response = request("PUT", BASE, json=payload)
    assert response.status_code == 200, response.text
    saved = next(row for row in response.json()["items"] if row["code"] == "OIL15")
    assert (saved["quantity"], saved["source"], saved["version"]) == (1, "override", 1)
    assert request("PUT", BASE, json=payload).status_code == 409
    with factory() as session:
        assert minimum_change_overrides(session)[0].quantity == 1
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 1
        assert session.scalar(select(RecalculationJob.job_type)) == "preventive_status"
        assert (
            session.scalar(
                select(ImportedSourceRow.payload["Cantidad Minima Cambio"]).where(
                    ImportedSourceRow.batch_id == batch,
                    ImportedSourceRow.source_alias == "Maestro",
                    ImportedSourceRow.payload["Codigo Producto"].as_string() == "OIL15",
                )
            )
            == 2
        )
        new_batch = ImportBatch(
            id=uuid4(),
            batch_key="NEXT",
            source_path="private",
            status="published",
            source_created_at=datetime.now(UTC),
            manifest={},
            published_at=datetime.now(UTC) + timedelta(seconds=1),
        )
        session.add(new_batch)
        session.flush()
        session.add(
            ImportedSourceRow(
                batch_id=new_batch.id,
                source_alias="Maestro",
                source_row_number=2,
                payload={**raw.payload, "Cantidad Minima Cambio": 3},
            )
        )
        session.commit()
    later = request("GET", BASE, params=SCOPE).json()["items"][0]
    assert (later["quantity"], later["imported_quantities"]) == (1, [3])
    assert request("PUT", BASE, json={**payload, "expected_version": 1}).status_code == 409
    response = request(
        "PUT",
        BASE,
        json={**payload, "quantity": None, "expected_version": 1, "expected_batch_key": "NEXT"},
    )
    assert response.status_code == 200, response.text
    restored = response.json()["items"][0]
    assert (restored["quantity"], restored["source"], restored["version"]) == (3, "excel", 2)
    with factory() as session:
        assert minimum_change_overrides(session) == []
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.entity_type == "component_minimum_quantity")
            )
            == 2
        )
    history = request("GET", "/preventivos/componentes/historial")
    assert history.status_code == 200
    assert history.json()[0]["entity_kind"] == "minimum_quantity"


def test_minimum_change_rejects_invalid_quantity_and_wrong_code(db):
    payload = {**SCOPE, "code": "OIL15", "quantity": 0, "expected_batch_key": "QA"}
    for value in [0, -1, "NaN", "Infinity", "0.0000001"]:
        assert request("PUT", BASE, json={**payload, "quantity": value}).status_code == 422
    assert (
        request("PUT", BASE, json={**payload, "quantity": 1, "code": "MISSING"}).status_code == 409
    )
    assert (
        request("PUT", BASE, json={**payload, "quantity": 1, "system": "OTHER"}).status_code == 409
    )


def test_general_variant_code_precedence_restore_delete_and_worker_inputs(db):
    from allin_persistence.minimum_change import ComponentMinimumSettings
    from test_component_workspace import create_variant

    factory, _, batch = db
    variant = create_variant()
    move = request(
        "POST",
        "/preventivos/componentes/mesa/mover",
        json={
            **SCOPE,
            "code": "OIL15",
            "variant_id": variant["id"],
            "variant_expected_version": variant["version"],
        },
    )
    assert move.status_code == 200, move.text

    def read():
        response = request("GET", BASE, params=SCOPE)
        assert response.status_code == 200, response.text
        return response.json()

    def save(scope, quantity, **kwargs):
        data = read()
        response = request(
            "PUT",
            BASE,
            json={
                **SCOPE,
                "scope": scope,
                "quantity": quantity,
                "expected_batch_key": "QA",
                "expected_version": data["settings_version"],
                **kwargs,
            },
        )
        assert response.status_code == 200, response.text
        return response.json()

    assert read()["general"]["quantity"] == 1
    assert not read()["general"]["own"]
    general = save("component", 2)
    assert all(i["quantity"] == 2 and i["source"] == "component" for i in general["items"])
    stale = request(
        "PUT",
        BASE,
        json={
            **SCOPE,
            "scope": "component",
            "quantity": 9,
            "expected_version": None,
            "expected_batch_key": "QA",
        },
    )
    assert stale.status_code == 409
    own_variant = save(
        "variant", 3, variant_id=variant["id"], variant_expected_version=variant["version"]
    )
    code = next(i for i in own_variant["items"] if i["code"] == "OIL15")
    assert (code["quantity"], code["source"], code["variant_id"]) == (3, "variant", variant["id"])
    own = request(
        "PUT",
        BASE,
        json={
            **SCOPE,
            "code": "OIL15",
            "quantity": 0.5,
            "expected_version": None,
            "expected_batch_key": "QA",
        },
    )
    assert own.status_code == 200, own.text
    save("component", 4)
    with factory() as session:
        values = {i.code: i.quantity for i in minimum_change_overrides(session, batch)}
        assert values == {"OIL15": 0.5, "OIL10": 4, "OTHER": 4}
    restored = request(
        "PUT",
        BASE,
        json={
            **SCOPE,
            "code": "OIL15",
            "quantity": None,
            "expected_version": 1,
            "expected_batch_key": "QA",
        },
    )
    assert restored.status_code == 200
    row = next(i for i in restored.json()["items"] if i["code"] == "OIL15")
    assert (row["quantity"], row["source"]) == (3, "variant")
    removed = request(
        "POST",
        "/preventivos/componentes/mesa/variantes/" + variant["id"] + "/eliminar",
        json={
            "expected_version": variant["version"],
            "policy_versions": {"OIL15": move.json()["version"]},
        },
    )
    assert removed.status_code == 200, removed.text
    assert read()["variants"] == []
    assert all(i["quantity"] == 4 for i in read()["items"])
    with factory() as session:
        assert not session.scalar(select(ComponentMinimumSettings)).variant_quantities
    save("component", None)
    assert all(i["quantity"] == 1 for i in read()["items"])
    assert (
        request(
            "PUT",
            BASE,
            json={
                **SCOPE,
                "scope": "variant",
                "variant_id": variant["id"],
                "variant_expected_version": variant["version"],
                "quantity": 2,
                "expected_version": read()["settings_version"],
                "expected_batch_key": "QA",
            },
        ).status_code
        == 409
    )


def test_moving_code_recalculates_only_when_inherited_minimum_changes(db):
    from allin_persistence.performance_models import RecalculationTrigger
    from test_component_workspace import create_variant

    factory, _, _ = db
    variant = create_variant()
    response = request(
        "PUT", BASE, json={**SCOPE, "scope": "component", "quantity": 2, "expected_batch_key": "QA"}
    )
    assert response.status_code == 200
    response = request(
        "PUT",
        BASE,
        json={
            **SCOPE,
            "scope": "variant",
            "quantity": 3,
            "variant_id": variant["id"],
            "variant_expected_version": variant["version"],
            "expected_version": response.json()["settings_version"],
            "expected_batch_key": "QA",
        },
    )
    assert response.status_code == 200, response.text

    def triggers():
        with factory() as session:
            return session.scalar(
                select(func.count())
                .select_from(RecalculationTrigger)
                .where(RecalculationTrigger.entity_type == "component_minimum_quantity")
            )

    count = triggers()
    moved = request(
        "POST",
        "/preventivos/componentes/mesa/mover",
        json={
            **SCOPE,
            "code": "OIL15",
            "variant_id": variant["id"],
            "variant_expected_version": variant["version"],
        },
    )
    assert moved.status_code == 200, moved.text
    assert triggers() == count + 1
    response = request(
        "PUT", BASE, json={**SCOPE, "code": "OIL15", "quantity": 0.5, "expected_batch_key": "QA"}
    )
    assert response.status_code == 200
    count = triggers()
    moved = request(
        "POST",
        "/preventivos/componentes/mesa/mover",
        json={**SCOPE, "code": "OIL15", "expected_version": moved.json()["version"]},
    )
    assert moved.status_code == 200, moved.text
    assert triggers() == count


def test_general_minimum_survives_import_and_covers_new_codes(db):
    factory, _, batch = db
    response = request(
        "PUT", BASE, json={**SCOPE, "scope": "component", "quantity": 2, "expected_batch_key": "QA"}
    )
    assert response.status_code == 200, response.text
    with factory() as session:
        raw = [
            dict(row.payload)
            for row in session.scalars(
                select(ImportedSourceRow).where(
                    ImportedSourceRow.batch_id == batch, ImportedSourceRow.source_alias == "Maestro"
                )
            )
        ]
        new_batch = ImportBatch(
            id=uuid4(),
            batch_key="NEXT",
            source_path="private",
            status="published",
            source_created_at=datetime.now(UTC),
            manifest={},
            published_at=datetime.now(UTC) + timedelta(seconds=1),
        )
        session.add(new_batch)
        session.flush()
        raw.append({**raw[0], "Codigo Producto": "FUTURE", "Cantidad Minima Cambio": 7})
        for i, row in enumerate(raw):
            session.add(
                ImportedSourceRow(
                    batch_id=new_batch.id,
                    source_alias="Maestro",
                    source_row_number=i + 2,
                    payload={**row, "Cantidad Minima Cambio": 7},
                )
            )
        session.commit()
    data = request("GET", BASE, params=SCOPE).json()
    assert data["batch_key"] == "NEXT"
    assert data["general"]["own"] and data["general"]["quantity"] == 2
    assert all(i["quantity"] == 2 and i["imported_quantities"] == [7] for i in data["items"])
    assert "FUTURE" in {i["code"] for i in data["items"]}
    with factory() as session:
        assert {i.code: i.quantity for i in minimum_change_overrides(session, new_batch.id)}[
            "FUTURE"
        ] == 2
