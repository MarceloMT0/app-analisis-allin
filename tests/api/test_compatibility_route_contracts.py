from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

from allin_api.routes import compatibility, components
from allin_persistence import (
    AuditEvent,
    CompatibilitySubject,
    ComponentVariant,
    DerivedCompatibility,
)
from allin_worker.compatibility import calculate_compatibility, seed_oils
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_compatibility_api import PREFIX, request
from test_compatibility_api import db as db

SCOPE = {"component": "ACEITE MOTOR", "system": "MOTOR"}
PROFILE = "/ficha/padrones/1/datos-tecnicos"


def value(attribute, label):
    created = request(
        "POST", "/ficha/catalogo-tecnico", json={"attribute": attribute, "label": label}
    )
    assert created.status_code == 201, created.text
    return created.json()["id"]


def variant(name, **extras):
    created = request("POST", PREFIX + "/variantes", json={**SCOPE, "name": name, **extras})
    assert created.status_code == 201, created.text
    return created.json()


def test_proposals_use_catalog_codes_and_keep_a_bounded_least_recently_used_cache(db, monkeypatch):
    batches = [SimpleNamespace(id=uuid4(), batch_key=f"BATCH-{index}") for index in range(17)]
    active = batches[0]
    builds = []
    monkeypatch.setattr(compatibility, "_latest_batch", lambda session: active)
    monkeypatch.setattr(
        components,
        "_cached_component_snapshot",
        lambda session, batch: (
            (SimpleNamespace(component="ACEITE MOTOR"),),
            (SimpleNamespace(code=batch.batch_key),),
        ),
    )

    def build(_session, identity, *, catalog):
        builds.append(identity)
        return [{"code": code} for code in catalog]

    monkeypatch.setattr(compatibility, "oil_proposals", build)

    def read(index):
        nonlocal active
        active = batches[index]
        reply = request("GET", PREFIX + "/propuestas")
        assert reply.status_code == 200, reply.text
        assert reply.json() == {
            "batch_key": active.batch_key,
            "items": [{"code": active.batch_key}],
        }

    for index in range(16):
        read(index)
    read(0)
    assert len(builds) == 16
    read(16)
    read(16)
    read(0)
    assert len(builds) == 17
    read(1)
    assert builds[-1] == batches[1].id
    assert len(builds) == 18


def test_technical_writes_keep_row_lock_versions_and_audit_each_state(db, monkeypatch):
    factory, _, _ = db
    refresh = Session.refresh
    locks = []

    def capture(session, instance, **kwargs):
        locks.append(kwargs.get("with_for_update"))
        return refresh(session, instance, **kwargs)

    monkeypatch.setattr(Session, "refresh", capture)
    engine = value("engine_make", "MOTOR QA")
    foreign = value("fuel", "FUENTE QA")

    def change(**updates):
        return request(
            "PATCH",
            PROFILE,
            json={"changes": [{"attribute": "engine_make", "value_id": engine, **updates}]},
        )

    for invalid in ({"value_id": str(uuid4())}, {"value_id": foreign}):
        response = change(**invalid)
        assert response.status_code == 422, response.text
    for invalid in (
        "2026-09-01T12:00:00",
        (datetime.now(UTC) + timedelta(days=1)).isoformat(),
    ):
        response = change(known_since=invalid)
        assert response.status_code == 422, response.text
    saved = change(known_since="2026-09-01T12:00:00-05:00")
    assert saved.status_code == 200, saved.text
    second = change(expected_version=1)
    assert second.status_code == 200, second.text
    assert change(expected_version=1).status_code == 409
    restored = request(
        "POST", PROFILE + "/restaurar", json={"attribute": "engine_make", "expected_version": 2}
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["fields"]["engine_make"]["value"] == "FPT"
    assert locks and all(lock is True for lock in locks)
    with factory() as session:
        history = session.scalars(
            select(AuditEvent).where(AuditEvent.entity_type == "vehicle_technical")
        ).all()
    assert {
        (row.action, row.new_values["version"], row.new_values["active"]) for row in history
    } == {
        ("technical_corrected", 1, True),
        ("technical_corrected", 2, True),
        ("technical_restored", 3, False),
    }


def test_results_keep_published_component_identity_alongside_current_catalog_association(db):
    factory, url, batch = db
    seed_oils(url, apply=True)
    run = calculate_compatibility(url, batch).calculation_run_id
    with factory.begin() as session:
        example = session.get(DerivedCompatibility, (run, "1", "OIL15"))
        for code, name in (("OLD-CATALOG", SCOPE["component"]), ("UNRELATED", "OTRO")):
            session.add(
                DerivedCompatibility(
                    calculation_run_id=run,
                    padron="1",
                    code=code,
                    batch_id=batch,
                    subject_id=example.subject_id,
                    component=name,
                    system=SCOPE["system"],
                    state=example.state,
                    payload=example.payload,
                    policy_snapshot_id=example.policy_snapshot_id,
                )
            )
    result = request(
        "GET", PREFIX + "/resultados", params={"component": SCOPE["component"], "padron": "1"}
    )
    assert result.status_code == 200, result.text
    assert {row["code"] for row in result.json()["items"]} == {"OLD-CATALOG", "OIL10", "OIL15"}


def test_configuration_keeps_the_declared_and_current_classifications_distinct(db):
    _, url, _ = db
    seed_oils(url, apply=True)
    path = PREFIX + "/configuracion"
    existing = request("GET", path, params={"component": SCOPE["component"]})
    assert existing.status_code == 200, existing.text
    assert existing.json()["offset"] == 0
    assert {row["code"] for row in existing.json()["policies"]} == {"OIL10", "OIL15"}
    assert all(not row["association_conflict"] for row in existing.json()["policies"])
    moved = request(
        "POST",
        "/preventivos/componentes/OIL15/correccion",
        json={
            "component": "OTRO ACEITE",
            "system": "MOTOR",
            "equivalent_codes": [],
            "reason": "QA",
        },
    )
    assert moved.status_code == 200, moved.text
    config = request("GET", path, params={"component": "OTRO ACEITE"})
    assert config.status_code == 200, config.text
    assert [row["code"] for row in config.json()["policies"]] == ["OIL15"]
    assert config.json()["policies"][0]["association_conflict"] is True


def test_keyword_edits_keep_independent_versions_for_each_variant(db):
    first, second = variant("UNO"), variant("DOS")
    keyword_path = PREFIX + f"/variantes/{first['id']}/palabras-clave"
    initial = request("PUT", keyword_path, json={"patterns": ["ACEITE"]})
    assert initial.status_code == 200, initial.text
    updated = request("PUT", keyword_path, json={"patterns": ["FILTRO"], "expected_version": 1})
    assert updated.status_code == 200, updated.text
    assert updated.json()["version"] == 2
    response = request("GET", PREFIX + "/configuracion", params=SCOPE)
    assert response.status_code == 200, response.text
    settings = {
        row["id"]: (row["keywords"], row["keyword_version"]) for row in response.json()["variants"]
    }
    assert settings == {first["id"]: (["FILTRO"], 2), second["id"]: ([], None)}


def test_simulation_rejects_invalid_inheritance_and_never_reactivates_inactive_rules(db):
    factory, _, _ = db
    engine = value("engine_make", "FPT")
    conditions = [[{"attribute": "engine_make", "values": [engine]}]]
    active = variant("ACTIVA", alternatives=conditions)
    inactive = variant("INACTIVA", alternatives=conditions, active=False)
    with factory.begin() as session:
        owner = session.get(ComponentVariant, UUID(active["id"])).updated_by
        other = CompatibilitySubject(component="FILTRO", system="MOTOR")
        session.add(other)
        session.flush()
        foreign = ComponentVariant(
            name="AJENA", subject_id=other.id, updated_by=owner, alternatives=conditions
        )
        session.add(foreign)
        session.flush()
        foreign_id = str(foreign.id)
    path = PREFIX + "/simular"
    base = {**SCOPE, "code": "OIL15", "inherit_variant": True, "variant_expected_version": 1}
    for override in (
        {"variant_id": str(uuid4())},
        {"variant_id": foreign_id},
        {"variant_id": active["id"], "code": "NO-EXISTE"},
    ):
        response = request("POST", path, json={**base, **override})
        assert response.status_code == 422, response.text
    for enabled, chosen in ((True, inactive), (False, active)):
        response = request(
            "POST", path, json={**base, "variant_id": chosen["id"], "active": enabled}
        )
        assert response.status_code == 200, response.text
        assert response.json()["preview"] is True
        assert response.json()["counts"] == {"undefined": 7}
    successful = request("POST", path, json={**base, "variant_id": active["id"]})
    assert successful.status_code == 200, successful.text
    assert successful.json()["counts"]["compatible"] == 2
