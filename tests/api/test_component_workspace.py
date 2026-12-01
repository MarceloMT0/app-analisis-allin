import pytest
from allin_persistence import (
    CompatibilityPolicy,
    CompatibilitySubject,
    ComponentWorkspaceSettings,
    ImportedSourceRow,
    RecalculationJob,
    RepeatedOutputQuotaPolicy,
)
from allin_persistence.component_workspace import operational_frequencies
from allin_persistence.performance_models import RecalculationTrigger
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
            (
                ("AMBIGUO QA", "CABINA"),
                ("AMBIGUO QA", "MOTOR"),
                ("SIN SISTEMA QA", ""),
                ("SIN CONFIGURAR QA", ""),
            ),
            20,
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
        fresh = request("GET", path, params={"component": "SIN CONFIGURAR QA"})
        assert fresh.status_code == 200, fresh.text
        data = fresh.json()
        assert data["subject_id"] is None and data["offset"] == 0
        assert data["counts"] == {"all": 0, "suggested": 0, "discarded": 0}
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
    factory, _, batch = db
    with factory.begin() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Maestro",
                source_row_number=200,
                payload={
                    "Codigo Producto": "SIN-CLASIFICAR.N",
                    "Descripcion ERP": "Aceite para prueba de sugerencias",
                    "Activo en Ficha": "SI",
                },
            )
        )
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
        assert len(statements) == 1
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
    factory, _, _ = db
    variant = create_variant()
    other = create_variant("OTRA VARIANTE")
    other_policy = request(
        "POST",
        BASE + "/mover",
        json={
            **SCOPE,
            "code": "OIL10",
            "variant_id": other["id"],
            "variant_expected_version": other["version"],
        },
    )
    assert other_policy.status_code == 200, other_policy.text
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
    previous_version = read()["settings"]["version"]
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
    workspace = read()
    assert workspace["frequency_results"]["OIL15"]["km"] == 25000
    assert not workspace["settings"]["variant_frequencies"]
    assert workspace["settings"]["version"] == previous_version + 1
    with factory() as session:
        policies = {p.code: p for p in session.scalars(select(CompatibilityPolicy))}
        assert policies["OIL15"].variant_id is None
        assert policies["OIL15"].version == moved["version"] + 1
        assert str(policies["OIL10"].variant_id) == other["id"]
        assert policies["OIL10"].version == other_policy.json()["version"]
    stale_write = request(
        "PATCH",
        BASE + "/configuracion",
        json={
            **SCOPE,
            "action": "keywords",
            "patterns": ["ACEITE"],
            "expected_version": previous_version,
        },
    )
    assert stale_write.status_code == 409
    detail = request("GET", "/preventivos/componentes/OIL15").json()
    assert detail["item"]["is_active"] is False
    assert detail["item"]["effective_component"] == "ACEITE MOTOR"


def test_consumption_save_and_clear_uses_existing_rules(db):
    factory, _, _ = db
    before = read()["frequency_results"]
    path = BASE + "/consumo"
    for invalid in (
        {"policy_type": "liquid", "unit": "  "},
        {"policy_type": "installed_units", "unit": "UND"},
    ):
        response = request("PUT", path, json={"component": SCOPE["component"], **invalid})
        assert response.status_code == 422, response.text
        assert response.json()["detail"] == "Completa la unidad y la cantidad instalada."
    with factory() as session:
        assert session.scalar(select(ComponentWorkspaceSettings)) is None
        assert session.scalar(select(RepeatedOutputQuotaPolicy)) is None
    response = request(
        "PUT",
        path,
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
    assert policies[0]["tolerance_percent"] == 0
    workspace = read()
    initial_version = workspace["settings"]["version"]
    assert workspace["frequency_results"] == before
    with factory.begin() as session:
        quota = session.scalar(select(RepeatedOutputQuotaPolicy))
        session.add(
            RepeatedOutputQuotaPolicy(
                component="FILTRO QA",
                family=quota.family,
                policy_type="liquid",
                unit="LT",
                window_km=1000,
                tolerance_percent=10,
                reason="Regla de otro componente",
                created_by=quota.created_by,
                updated_by=quota.updated_by,
            )
        )
    versions = {row["family"]: row["version"] for row in policies}
    stale = request(
        "PUT",
        path,
        json={"component": "ACEITE MOTOR", "policy_type": "pieces", "expected_versions": {}},
    )
    assert stale.status_code == 409
    liquid = request(
        "PUT",
        path,
        json={
            "component": "ACEITE MOTOR",
            "policy_type": "liquid",
            "unit": "GLN",
            "tolerance_percent": 35,
            "expected_versions": versions,
        },
    )
    assert liquid.status_code == 200, liquid.text
    policies = liquid.json()["output_quota_policies"]
    assert policies[0]["quota_quantity"] is None
    assert policies[0]["tolerance_percent"] == 35
    versions = {row["family"]: row["version"] for row in policies}
    clear = request(
        "PUT",
        path,
        json={"component": "ACEITE MOTOR", "policy_type": "pieces", "expected_versions": versions},
    )
    assert clear.status_code == 200, clear.text
    assert clear.json()["output_quota_policies"] == []
    with factory() as session:
        assert session.scalar(select(RecalculationJob.id))
        settings = session.scalar(select(ComponentWorkspaceSettings))
        quotas = {q.component: q for q in session.scalars(select(RepeatedOutputQuotaPolicy))}
        quota, other = quotas["ACEITE MOTOR"], quotas["FILTRO QA"]
        assert settings.consumption_policy["policy_type"] == "pieces"
        assert settings.version == initial_version + 2
        assert quota.tolerance_percent == 35 and not quota.is_active
        assert quota.version == policies[0]["version"] + 1
        assert other.is_active and other.version == 1 and other.tolerance_percent == 10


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
    with factory() as session:
        subject = session.scalar(select(CompatibilitySubject))
        assert (subject.component, subject.system, subject.version) == ("ACEITE MOTOR", "MOTOR", 2)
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


def test_detach_all_codes_validates_the_selection_and_preserves_configuration(db):
    path = "/preventivos/componentes/agrupados/desasociar-codigos"
    change(action="frequency", frequency_km=15000)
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
    inactive = request("PATCH", "/preventivos/componentes/OIL10/estado", json={"active": False})
    assert inactive.status_code == 200, inactive.text
    detail_path = "/preventivos/componentes/agrupados/detalle"
    detail_params = {"component": SCOPE["component"]}
    before = request("GET", detail_path, params=detail_params).json()
    selection = {
        **SCOPE,
        "expected_batch_key": "QA",
        "expected_codes": before["group"]["codes"],
        "classification_versions": before["classification_versions"],
    }
    for stale in (
        {"expected_batch_key": "OLD"},
        {"system": "CABINA"},
        {"expected_codes": ["OIL15"]},
        {"classification_versions": {"OIL15": 99}},
    ):
        assert request("POST", path, json={**selection, **stale}).status_code == 409
    assert request("GET", detail_path, params=detail_params).json() == before

    response = request("POST", path, json=selection)
    assert response.status_code == 200, response.text
    assert response.json() == {"detached": 3}
    assert request("POST", path, json=selection).status_code == 409
    after = request("GET", detail_path, params=detail_params).json()
    assert after["group"]["codes"] == []
    assert after["group"]["system"] == SCOPE["system"]
    assert read()["settings"]["default_frequency_km"] == 15000

    factory, _, _ = db
    with factory() as session:
        saved_policy = session.scalar(
            select(CompatibilityPolicy).where(CompatibilityPolicy.code == "OIL15")
        )
        assert str(saved_policy.variant_id) == variant["id"]
        triggers = list(
            session.scalars(
                select(RecalculationTrigger)
                .join(RecalculationJob, RecalculationJob.id == RecalculationTrigger.job_id)
                .where(
                    RecalculationJob.job_type == "preventive_status",
                    RecalculationTrigger.entity_id == f"controlled:{saved_policy.subject_id}",
                )
            )
        )
        assert len(triggers) == 1
    for code in selection["expected_codes"]:
        item = request("GET", f"/preventivos/componentes/{code}").json()["item"]
        assert item["status"] == "unclassified"
        assert item["effective_component"] == item["effective_system"] == ""
        assert item["is_active"] == (code != "OIL10")


def test_detach_all_codes_handles_a_large_component_without_a_system(db):
    factory, _, batch = db
    component = "SIN SISTEMA QA"
    codes = [f"QA-{index:04d}" for index in range(501)]
    with factory.begin() as session:
        session.add_all(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Maestro",
                source_row_number=20 + index,
                payload={"Codigo Producto": code, "Componente Controlado": component},
            )
            for index, code in enumerate(codes)
        )
    response = request(
        "POST",
        "/preventivos/componentes/agrupados/desasociar-codigos",
        json={
            "component": component,
            "system": "",
            "expected_batch_key": "QA",
            "expected_codes": codes,
            "classification_versions": dict.fromkeys(codes),
        },
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"detached": len(codes)}
    after = request(
        "GET", "/preventivos/componentes/agrupados/detalle", params={"component": component}
    ).json()
    assert after["group"]["codes"] == after["group"]["systems"] == []
