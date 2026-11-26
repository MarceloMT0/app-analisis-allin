import pytest
from allin_persistence import (
    CompatibilitySubject,
    ComponentWorkspaceSettings,
    ImportedSourceRow,
    RecalculationJob,
)
from allin_persistence.component_workspace import operational_frequencies
from sqlalchemy import event, select
from test_compatibility_api import db as db
from test_compatibility_api import request
from test_fleet_parts import recent_outputs_seed

BASE = "/preventivos/componentes/mesa"
SCOPE = {"component": "ACEITE MOTOR", "system": "MOTOR"}


def test_workspace_recent_outputs_follow_the_requested_publication(db):
    factory, _, batch = db
    path = BASE + "/salidas"
    assert request("GET", path, params={"component": "FILTRO"}).status_code == 503
    selected, _, latest, _ = recent_outputs_seed(factory, batch)
    fixed = request("GET", path, params={"component": "filtro", "calculation_id": str(selected)})
    assert fixed.status_code == 200, fixed.text
    body = fixed.json()
    assert body["calculation_id"] == str(selected)
    assert [row["code"] for row in body["items"]][:3] == [
        "OTHER-SYSTEM.N",
        "OTHER-BUS.N",
        "ALT-7.N",
    ]
    newest = request("GET", path, params={"component": "FILTRO"})
    assert newest.status_code == 200, newest.text
    assert newest.json()["calculation_id"] == str(latest)
    assert [row["code"] for row in newest.json()["items"]] == ["LATEST.N"]


def test_workspace_configuration_resolves_the_system_without_writing(db):
    factory, _, batch = db
    default_scopes = {
        "AMBIGUO QA": "",
        "ACEITE MOTOR": "MOTOR",
        "SIN SISTEMA QA": "",
        "SIN CODIGO QA": "",
    }
    with factory.begin() as session:
        for i, (component, system) in enumerate(
            (("AMBIGUO QA", "CABINA"), ("AMBIGUO QA", "MOTOR"), ("SIN SISTEMA QA", "")), 20
        ):
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Maestro",
                    source_row_number=i,
                    payload={
                        "Codigo Producto": f"QA-{i}",
                        "Componente Controlado": component,
                        "Sistema": system,
                    },
                )
            )
        subjects = {
            (component, system): CompatibilitySubject(component=component, system=system)
            for component, system in (*default_scopes.items(), ("AMBIGUO QA", "CABINA"))
        }
        session.add_all(subjects.values())
        session.flush()
        identities = {scope: str(subject.id) for scope, subject in subjects.items()}

    writes = []

    def record(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")):
            writes.append(statement)

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", record)
    try:
        path = BASE + "/configuracion"
        for component, system in default_scopes.items():
            response = request("GET", path, params={"component": component})
            assert response.status_code == 200, response.text
            assert response.json()["subject_id"] == identities[component, system]
        explicit = request("GET", path, params={"component": "AMBIGUO QA", "system": "CABINA"})
        assert explicit.status_code == 200, explicit.text
        assert explicit.json()["subject_id"] == identities["AMBIGUO QA", "CABINA"]
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert not writes


def read():
    response = request("GET", BASE, params=SCOPE)
    assert response.status_code == 200, response.text
    return response.json()


def change(**kwargs):
    response = request(
        "PATCH",
        BASE + "/configuracion",
        json={**SCOPE, "expected_version": read()["settings"]["version"], **kwargs},
    )
    assert response.status_code == 200, response.text
    return response.json()


def create_variant(name="ACEITE 15W40"):
    response = request(
        "POST",
        "/preventivos/componentes/compatibilidades/variantes",
        json={**SCOPE, "name": name, "alternatives": []},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_workspace_reads_variant_keywords_only_for_suggestions(db):
    factory, _, _ = db
    variants = [create_variant(name)["id"] for name in ("ACEITE 15W40", "ACEITE 5W30")]
    statements = []

    def track(connection, cursor, statement, parameters, context, executemany):
        if "operation_variant_keywords" in statement:
            statements.append(statement)

    with factory() as session:
        engine = session.get_bind()
    event.listen(engine, "before_cursor_execute", track)
    try:
        response = request("GET", BASE + "/configuracion", params=SCOPE)
        assert response.status_code == 200, response.text
        assert set(variants).issubset(response.json()["frequency_results"])
        assert not statements
        response = request("GET", BASE + "/bandeja", params=SCOPE)
        assert response.status_code == 200, response.text
        assert len(statements) <= 1
    finally:
        event.remove(engine, "before_cursor_execute", track)


def test_current_frequency_hierarchy_restore_concurrency_and_worker_input(db):
    factory, _, batch = db
    assert read()["settings"]["version"] is None
    first = change(action="frequency", frequency_km=15000)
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
    assert moved.status_code == 200, moved.text
    change(
        action="frequency",
        scope="variant",
        variant_id=variant["id"],
        variant_expected_version=variant["version"],
        frequency_km=20000,
    )
    change(action="frequency", scope="code", code="OIL15", frequency_km=25000)
    assert read()["frequency_results"]["OIL15"]["km"] == 25000
    change(action="frequency", scope="code", code="OIL15", frequency_km=None)
    assert read()["frequency_results"]["OIL15"]["km"] == 20000
    stale = request(
        "PATCH",
        BASE + "/configuracion",
        json={
            **SCOPE,
            "action": "frequency",
            "expected_version": first["version"],
            "frequency_km": 999,
        },
    )
    assert stale.status_code == 409
    with factory() as session:
        assert operational_frequencies(session, batch)["OIL15"][0] == 20000
        assert operational_frequencies(session, batch)["OIL10"][0] == 15000


def test_general_frequency_exception_previews_and_publishes_only_for_inherited_codes(
    db, monkeypatch
):
    from allin_api.routes import component_workspace

    factory, _, batch = db
    base = change(action="frequency", frequency_km=15000)
    rule = {
        "id": "09bf68e6-ffae-46f1-9bee-d10491873cf2",
        "conditions": [{"attribute": "padron", "values": ["1"]}],
        "frequency_km": 12000,
    }
    inputs = {
        **SCOPE,
        "scope": "component",
        "code": "OIL10",
        "expected_version": base["version"],
        "frequency_exceptions": [rule],
    }
    preview = request("POST", BASE + "/frecuencias/simular", json=inputs)
    assert preview.status_code == 200, preview.text
    assert [(row["padron"], row["km"], row["origin"]) for row in preview.json()["items"][:2]] == [
        ("1", 12000, "exception"),
        ("2", 15000, "component"),
    ]
    evaluations = []
    resolve = component_workspace.resolve_vehicle_frequency

    def count_evaluations(*args, **kwargs):
        evaluations.append(1)
        return resolve(*args, **kwargs)

    monkeypatch.setattr(component_workspace, "resolve_vehicle_frequency", count_evaluations)
    second = request(
        "POST", BASE + "/frecuencias/simular", json={**inputs, "offset": 1, "limit": 1}
    )
    assert second.status_code == 200, second.text
    assert second.json()["items"] == preview.json()["items"][1:2]
    assert second.json()["total"] == preview.json()["total"]
    assert len(evaluations) == 1
    assert change(action="frequency_exceptions", scope="component", frequency_exceptions=[rule])[
        "frequency_exceptions"
    ] == {"component": [rule]}
    change(action="frequency", scope="code", code="OIL15", frequency_km=20000)
    with factory() as session:
        values = operational_frequencies(session, batch)
        assert values[("1", "OIL10")][0] == 12000
        assert ("2", "OIL10") not in values
        assert values["OIL15"][0] == 20000 and ("1", "OIL15") not in values
    change(action="frequency_exceptions", scope="component", frequency_exceptions=[])
    with factory() as session:
        assert ("1", "OIL10") not in operational_frequencies(session, batch)


def test_keywords_discard_and_inactive_suggestions_remain_visible(db):
    factory, _, batch = db
    with factory() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Salidas",
                source_row_number=99,
                payload={"Codigo Producto": "NEW", "Descripcion": "Aceite motor 15W-40"},
            )
        )
        session.commit()
    change(action="keywords", patterns=["*aceite*motor*"])
    assert read()["items"][0]["destinations"] == ["component"]
    state = request("PATCH", "/preventivos/componentes/NEW/estado", json={"active": False})
    assert state.status_code == 200, state.text
    assert read()["items"][0]["is_active"] is False
    change(action="dismiss", code="NEW", dismissed=True)
    assert read()["total"] == 0
    discarded = request("GET", BASE, params={**SCOPE, "view": "discarded"}).json()
    assert discarded["items"][0]["code"] == "NEW"
    change(action="dismiss", code="NEW", dismissed=False)
    assert read()["total"] == 1


def test_delete_nonempty_variant_preserves_inactive_code_and_own_frequency(db):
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
    ).json()
    change(
        action="frequency",
        scope="variant",
        variant_id=variant["id"],
        variant_expected_version=variant["version"],
        frequency_km=20000,
    )
    change(action="frequency", scope="code", code="OIL15", frequency_km=25000)
    request("PATCH", "/preventivos/componentes/OIL15/estado", json={"active": False})
    stale = request(
        "POST",
        BASE + "/variantes/" + variant["id"] + "/eliminar",
        json={"expected_version": variant["version"], "policy_versions": {}},
    )
    assert stale.status_code == 409
    response = request(
        "POST",
        BASE + "/variantes/" + variant["id"] + "/eliminar",
        json={
            "expected_version": variant["version"],
            "policy_versions": {"OIL15": moved["version"]},
        },
    )
    assert response.status_code == 200, response.text
    assert read()["frequency_results"]["OIL15"]["km"] == 25000
    assert not read()["settings"]["variant_frequencies"]
    detail = request("GET", "/preventivos/componentes/OIL15").json()
    assert detail["item"]["is_active"] is False
    assert detail["item"]["effective_component"] == "ACEITE MOTOR"


def test_consumption_save_and_clear_uses_existing_rules(db):
    factory, _, _ = db
    before = read()["frequency_results"]
    response = request(
        "PUT",
        BASE + "/consumo",
        json={
            "component": "ACEITE MOTOR",
            "policy_type": "installed_units",
            "unit": "UND",
            "quota_quantity": 2,
            "expected_versions": {},
        },
    )
    assert response.status_code == 200, response.text
    policies = response.json()["output_quota_policies"]
    assert policies[0]["quota_quantity"] == 2
    assert read()["frequency_results"] == before
    versions = {row["family"]: row["version"] for row in policies}
    stale = request(
        "PUT",
        BASE + "/consumo",
        json={"component": "ACEITE MOTOR", "policy_type": "pieces", "expected_versions": {}},
    )
    assert stale.status_code == 409
    clear = request(
        "PUT",
        BASE + "/consumo",
        json={"component": "ACEITE MOTOR", "policy_type": "pieces", "expected_versions": versions},
    )
    assert clear.status_code == 200, clear.text
    assert clear.json()["output_quota_policies"] == []
    with factory() as session:
        assert session.scalar(select(RecalculationJob.id))
        settings = session.scalar(select(ComponentWorkspaceSettings))
        assert settings.consumption_policy["policy_type"] == "pieces"


def test_component_default_applies_without_synthetic_policy_writes_and_can_be_overridden(db):
    from allin_worker.compatibility import calculate_compatibility

    factory, url, batch = db
    from allin_persistence.compatibility import profiles

    with factory() as session:
        profiles(session, batch, initialize=True)
        session.commit()
    values = request("GET", "/ficha/catalogo-tecnico").json()["values"]
    fpt = next(v["id"] for v in values if v["attribute"] == "engine_make" and v["label"] == "FPT")
    change(action="compatibility", alternatives=[[{"attribute": "engine_make", "values": [fpt]}]])
    result = calculate_compatibility(url, batch)
    assert result.result_count == 21
    with factory() as session:
        from allin_persistence import CompatibilityPolicy, DerivedCompatibility

        assert list(session.scalars(select(CompatibilityPolicy))) == []
        states = {
            (row.padron, row.code): row.state
            for row in session.scalars(select(DerivedCompatibility))
        }
        assert states["1", "OIL15"] == "compatible"
        assert states["3", "OIL15"] == "incompatible"
    response = request(
        "POST",
        "/preventivos/componentes/compatibilidades/simular",
        json={**SCOPE, "code": "OIL15", "alternatives": [], "inherit_component": True},
    )
    assert response.status_code == 200, response.text
    assert response.json()["counts"]["compatible"] == 2
    # Clearing a component default must simulate undefined, not the old default.
    response = request(
        "POST",
        "/preventivos/componentes/compatibilidades/simular",
        json={**SCOPE, "code": "OIL15", "alternatives": []},
    )
    assert response.json()["counts"]["undefined"] == 7
    bad = request(
        "PATCH",
        BASE + "/configuracion",
        json={
            **SCOPE,
            "action": "compatibility",
            "alternatives": [[]],
            "expected_version": read()["settings"]["version"],
        },
    )
    assert bad.status_code == 422


@pytest.mark.parametrize("configured", [False, True])
def test_last_code_can_be_detached_without_losing_the_component_container(db, configured):
    if configured:
        change(action="frequency", frequency_km=15000)
    response = request(
        "POST",
        "/preventivos/componentes/agrupados/correccion",
        json={
            "current_component": "ACEITE MOTOR",
            **SCOPE,
            "codes": [],
            "expected_codes": ["OIL10", "OIL15", "OTHER"],
            "classification_versions": {"OIL10": None, "OIL15": None, "OTHER": None},
            "frequencies": [],
            "output_quota_policies": [],
            "recalculate": False,
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["group"]["codes"] == []
    assert read()["settings"]["default_frequency_km"] == (15000 if configured else None)
