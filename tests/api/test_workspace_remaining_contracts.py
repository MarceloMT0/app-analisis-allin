from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from allin_api.routes import component_workspace
from allin_persistence import (
    Actor,
    CompatibilityPolicy,
    CompatibilitySubject,
    ComponentClassificationOverride,
    ComponentVariant,
    ImportedSourceRow,
)
from sqlalchemy import event, select
from test_compatibility_api import db as db
from test_compatibility_api import request
from test_component_workspace import BASE, SCOPE, change, create_variant, read


def seed_master(factory, batch, rows):
    with factory.begin() as session:
        session.add_all(
            ImportedSourceRow(
                batch_id=batch, source_alias="Maestro", source_row_number=index, payload=payload
            )
            for index, payload in enumerate(rows, 200)
        )


def test_imported_minimum_follows_a_catalog_classification_override(db):
    factory, _, batch = db
    seed_master(
        factory,
        batch,
        [
            {
                "Codigo Producto": "RECLASS-QA",
                "Componente Controlado": "ORIGINAL",
                "Sistema": "CABINA",
                "Cantidad Minima Cambio": 9,
            }
        ],
    )
    with factory.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        session.add(
            ComponentClassificationOverride(
                code="RECLASS-QA",
                component=SCOPE["component"],
                system=SCOPE["system"],
                reason="Confirmado por QA",
                created_by=actor.id,
                updated_by=actor.id,
            )
        )
    response = request("GET", BASE + "/cantidades-minimas", params=SCOPE)
    assert response.status_code == 200, response.text
    assert response.json()["imported_quantities"] == [9]
    assert response.json()["general"]["quantity"] == 9


def test_inbox_uses_joined_search_counts_and_slices_the_matching_view(db):
    factory, _, batch = db
    seed_master(
        factory,
        batch,
        [
            {"Codigo Producto": "QA-10", "Descripcion ERP": "FILTRO QA"},
            {"Codigo Producto": "QA-20", "Descripcion ERP": "FILTRO QA"},
            {"Codigo Producto": "QA-30", "Descripcion ERP": "FILTRO QA"},
            {"Codigo Producto": "QA-40", "Descripcion ERP": "PERNOS QA"},
        ],
    )
    change(action="keywords", patterns=["FILTRO"])
    change(action="dismiss", code="QA-30")
    url = BASE + "/bandeja"

    def inbox(**params):
        response = request("GET", url, params={**SCOPE, **params})
        assert response.status_code == 200, response.text
        return response.json()

    page = inbox(view="suggested", offset=1, limit=1)
    assert page["counts"] == {"all": 4, "suggested": 2, "discarded": 1}
    assert page["total"] == 2
    assert [item["code"] for item in page["items"]] == ["QA-20"]
    assert [item["code"] for item in inbox(view="discarded")["items"]] == ["QA-30"]
    assert [item["code"] for item in inbox(view="all", query="QA-10 FILTRO")["items"]] == ["QA-10"]


def test_an_empty_suggestion_scope_does_not_read_variant_keywords(db):
    factory, _, _ = db
    create_variant()
    statements = []

    def track(_conn, _cursor, statement, *_args):
        if "operation_variant_keywords" in statement:
            statements.append(statement)

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", track)
    try:
        response = request("GET", BASE + "/bandeja", params={**SCOPE, "query": "no coincide"})
        assert response.status_code == 200, response.text
        assert response.json()["total"] == 0
    finally:
        event.remove(engine, "before_cursor_execute", track)
    assert statements == []


@pytest.mark.parametrize(
    ("in_plan", "conflicting", "by_family", "expected_default", "expected_code"),
    [
        (True, False, False, 15000, 24000),
        (True, True, False, None, 24000),
        (False, False, False, 12000, 24000),
        (False, False, True, 12000, 12000),
    ],
)
def test_workspace_frequency_distinguishes_imported_conflicts_and_code_rules(
    db, monkeypatch, in_plan, conflicting, by_family, expected_default, expected_code
):
    detail = SimpleNamespace(
        is_in_plan=in_plan,
        independent_policy=SimpleNamespace(
            default_frequency_km=12000,
            vary_by_code=True,
            vary_by_family=by_family,
            frequency_rules=[SimpleNamespace(code="OIL10", frequency_km=24000)],
        ),
        frequencies=[SimpleNamespace(frequency_km=15000, conflicting=conflicting)],
        codes=[SimpleNamespace(item=SimpleNamespace(code="OIL10", plan_usages=[]))],
    )
    monkeypatch.setattr(component_workspace, "_controlled_detail", lambda *_: detail)
    settings = request("GET", BASE + "/configuracion", params=SCOPE)
    assert settings.status_code == 200, settings.text
    data = settings.json()
    assert data["legacy_frequency_km"] == expected_default
    assert data["legacy_code_frequencies"] == {"OIL10": expected_code}


def test_workspace_limits_variants_and_frequency_inheritance_to_the_same_subject(db):
    factory, _, _ = db
    own = create_variant()
    move = request(
        "POST",
        BASE + "/mover",
        json={
            **SCOPE,
            "code": "OIL10",
            "variant_id": own["id"],
            "variant_expected_version": own["version"],
        },
    )
    assert move.status_code == 200, move.text
    assert move.json()["active"] is True
    assert move.json()["inherit_variant"] is True
    change(action="frequency", frequency_km=12000)
    change(
        action="frequency",
        scope="variant",
        variant_id=own["id"],
        variant_expected_version=own["version"],
        frequency_km=24000,
    )
    with factory.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        subject = CompatibilitySubject(component="OTRO COMPONENTE", system="MOTOR")
        session.add_all([actor, subject])
        session.flush()
        foreign = ComponentVariant(name="Otra variante", subject_id=subject.id, updated_by=actor.id)
        session.add(foreign)
        session.flush()
        foreign_id = str(foreign.id)
    data = read()
    assert foreign_id not in data["frequency_results"]
    assert data["frequency_results"]["OIL10"]["km"] == 24000
    for invalid in (foreign_id, str(uuid4())):
        modified = request(
            "PATCH",
            BASE + "/configuracion",
            json={
                **SCOPE,
                "action": "frequency",
                "scope": "variant",
                "variant_id": invalid,
                "frequency_km": 5000,
                "expected_version": data["settings"]["version"],
            },
        )
        assert modified.status_code == 422, modified.text
    preview_payload = {
        **SCOPE,
        "code": "OIL10",
        "scope": "variant",
        "variant_expected_version": 1,
        "expected_version": data["settings"]["version"],
    }
    for invalid in (foreign_id, str(uuid4())):
        preview = request(
            "POST", BASE + "/frecuencias/simular", json={**preview_payload, "variant_id": invalid}
        )
        assert preview.status_code == 409, preview.text
    with factory.begin() as session:
        session.get(ComponentVariant, UUID(own["id"])).is_active = False
    preview = request(
        "POST", BASE + "/frecuencias/simular", json={**preview_payload, "variant_id": own["id"]}
    )
    assert preview.status_code == 409, preview.text


def test_moving_an_existing_code_keeps_its_own_policy_and_active_state(db):
    factory, _, _ = db
    own = create_variant()
    other = create_variant("Segunda variante")
    alternative = [{"attribute": "padron", "values": ["1"]}]
    with factory.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        subject = session.get(ComponentVariant, UUID(own["id"])).subject_id
        session.add_all(
            CompatibilityPolicy(
                subject_id=subject,
                code=code,
                variant_id=UUID(own["id"]),
                alternatives=[alternative] if code == "OIL10" else [],
                inherit_variant=code != "OIL10",
                is_active=code != "OIL10",
                reason="Situación previa",
                updated_by=actor.id,
            )
            for code in ("OIL10", "OIL15")
        )
    payload = {
        **SCOPE,
        "code": "OIL10",
        "variant_id": other["id"],
        "variant_expected_version": other["version"],
        "expected_version": 1,
    }
    moved = request("POST", BASE + "/mover", json=payload)
    assert moved.status_code == 200, moved.text
    assert moved.json()["variant_id"] == other["id"]
    assert moved.json()["inherit_variant"] is False
    assert moved.json()["active"] is False
    with factory() as session:
        policy = session.scalar(
            select(CompatibilityPolicy).where(CompatibilityPolicy.code == "OIL10")
        )
        assert policy.alternatives == [alternative]
