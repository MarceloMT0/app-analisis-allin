from allin_persistence import CompatibilitySubject, ComponentWorkspaceSettings, ImportedSourceRow
from allin_persistence.compatibility import profiles
from sqlalchemy import event, select
from test_compatibility_api import db as db
from test_compatibility_api import request
from test_component_workspace import change


def add_old_plan(factory, batch):
    with factory() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="PlanComponentes",
                source_row_number=2,
                payload={
                    "FAMILIA": "MISMA FAMILIA",
                    "ACTIVO_PLAN": "SI",
                    "CODIGO_PRODUCTO": "OIL15",
                    "DESCRIPCION_ERP": "ACEITE MOTOR 15W40",
                    "TIPOS_ACTIVIDAD": "CAMBIO",
                    "ACTIVIDADES": "CAMBIAR ACEITE MOTOR",
                    "MP_APLICA": "MP2",
                    "FRECUENCIA_KM": None,
                },
            )
        )
        session.commit()


def detail():
    response = request("GET", "/preventivos/componentes/OIL15")
    assert response.status_code == 200, response.text
    return response.json()


def test_current_configuration_and_list_ignore_old_plan_but_preserve_evidence(db):
    factory, _, batch = db
    add_old_plan(factory, batch)
    change(action="frequency", frequency_km=15000)
    result = detail()
    assert result["item"]["status"] == "correct"
    assert result["item"]["frequency_km"] == 15000
    assert result["item"]["plan_usages"][0]["frequency_km"] is None
    assert result["current_configuration"]["frequency_km"] == 15000
    assert result["current_configuration"]["compatibility_defined"] is False
    listing = request("GET", "/preventivos/componentes", params={"query": "OIL15"}).json()
    assert listing["items"][0]["issues"] == []
    assert listing["items"][0]["status"] == "correct"


def test_compatibility_edit_invalidates_catalog_without_waiting_for_worker(db):
    factory, _, batch = db
    add_old_plan(factory, batch)
    change(action="frequency", frequency_km=15000)
    assert detail()["item"]["status"] == "correct"
    with factory() as session:
        profiles(session, batch, initialize=True)
        from allin_persistence import TechnicalValue

        fpt = str(
            session.scalar(
                select(TechnicalValue.id).where(
                    TechnicalValue.attribute == "engine_make", TechnicalValue.label == "FPT"
                )
            )
        )
        session.commit()
    response = request(
        "POST",
        "/preventivos/componentes/compatibilidades",
        json={
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "code": "OIL15",
            "alternatives": [[{"attribute": "engine_make", "values": [fpt]}]],
        },
    )
    assert response.status_code == 201, response.text
    catalog_reads = []

    def track(connection, cursor, statement, parameters, context, executemany):
        if "FROM technical_values" in statement:
            catalog_reads.append(statement)

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", track)
    try:
        result = detail()
    finally:
        event.remove(engine, "before_cursor_execute", track)
    assert len(catalog_reads) == 1
    assert result["current_configuration"]["alternatives"] == ["Motor: FPT"]
    states = result["current_configuration"]["families"][0]["compatibility"]
    assert states == {"compatible": 2, "incompatible": 4, "missing_data": 1}
    assert result["item"]["status"] == "pending"
    assert "datos técnicos" in result["item"]["issues"][0]
    assert "plan" not in " ".join(result["item"]["issues"])
    corrected = request(
        "PATCH",
        "/ficha/padrones/5/datos-tecnicos",
        json={
            "changes": [{"attribute": "engine_make", "value_id": fpt}],
        },
    )
    assert corrected.status_code == 200, corrected.text
    result = detail()
    assert result["item"]["status"] == "correct"
    assert result["current_configuration"]["families"][0]["compatibility"] == {
        "compatible": 3,
        "incompatible": 4,
    }


def test_retired_family_json_is_ignored_in_current_configuration(db):
    factory, _, batch = db
    add_old_plan(factory, batch)
    change(action="frequency", frequency_km=15000)
    assert detail()["item"]["status"] == "correct"

    with factory() as session:
        subject = session.scalar(select(CompatibilitySubject))
        settings = session.get(ComponentWorkspaceSettings, subject.id)
        settings.family_frequencies = {"MISMA FAMILIA": {"OIL15": None}}
        settings.version += 1
        session.commit()
    result = detail()
    assert result["item"]["status"] == "correct"
    assert result["item"]["frequency_km"] == 15000
    assert result["current_configuration"]["frequency_state"] == "uniform"
    with factory() as session:
        settings = session.get(ComponentWorkspaceSettings, subject.id)
        settings.family_frequencies = {}
        settings.version += 1
        session.commit()
    assert detail()["item"]["status"] == "correct"


def test_a_concurrent_edit_cannot_cache_a_review_with_an_old_catalog(db, monkeypatch):
    import pytest
    from allin_api.component_configuration import _cache
    from allin_api.routes import components
    from fastapi import HTTPException

    factory, _, batch = db
    add_old_plan(factory, batch)
    change(action="frequency", frequency_km=15000)
    original = components._active_rules

    def changed(session):
        rules = original(session)
        settings = session.scalar(select(ComponentWorkspaceSettings))
        settings.default_frequency_km = 25000
        settings.version += 1
        session.flush()
        return rules

    monkeypatch.setattr(components, "_active_rules", changed)
    previous_keys = set(_cache.values)
    with factory() as session:
        with pytest.raises(HTTPException) as error:
            components._catalog(session, components._latest_batch(session))
        assert error.value.status_code == 409
    assert set(_cache.values) == previous_keys


def test_mp_activity_cannot_create_catalog_observations_or_change_classification(db):
    from allin_persistence import AuditEvent, RecalculationJob
    from allin_persistence.models import ComponentClassificationOverride

    factory, _, batch = db
    payload = {
        "FAMILIA": "MISMA FAMILIA",
        "ACTIVO_PLAN": "SI",
        "CODIGO_PRODUCTO": "OIL15",
        "DESCRIPCION_ERP": "ACEITE MOTOR 15W40",
        "TIPOS_ACTIVIDAD": "CAMBIO",
        "ACTIVIDADES": "CAMBIAR ACEITE DE CAJA",
        "MP_APLICA": "MP5",
        "FRECUENCIA_KM": 80000,
    }
    with factory() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="PlanComponentes",
                source_row_number=200,
                payload=payload,
            )
        )
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Maestro",
                source_row_number=200,
                payload={
                    "Codigo Producto": "OIL10",
                    "Componente Controlado": "OTRO COMPONENTE",
                    "Sistema": "OTRO SISTEMA",
                    "Activo en Ficha": "SI",
                },
            )
        )
        session.commit()
    change(action="frequency", frequency_km=15000)
    with factory() as session:
        before = {
            model: len(list(session.scalars(select(model))))
            for model in (AuditEvent, RecalculationJob, ComponentClassificationOverride)
        }
    result = detail()
    assert result["item"]["status"] == "correct"
    assert result["item"]["issues"] == result["item"]["observations"] == []
    assert result["item"]["effective_component"] == "ACEITE MOTOR"
    assert result["item"]["effective_system"] == "MOTOR"
    assert result["item"]["frequency_km"] == 15000
    assert result["item"]["plan_usages"][0]["activity"] == payload["ACTIVIDADES"]
    assert result["item"]["plan_usages"][0]["maintenance_types"] == ["MP5"]
    listing = request("GET", "/preventivos/componentes", params={"query": "OIL15"}).json()
    assert listing["items"][0]["status"] == "correct"
    reviewed = request(
        "GET", "/preventivos/componentes", params={"observations_only": True, "limit": 1}
    ).json()
    assert reviewed["total"] == reviewed["observation_total"] == 1
    assert reviewed["items"][0]["code"] == "OIL10"
    assert reviewed["items"][0]["observations"][0]["kind"] == "classification_conflict"
    with factory() as session:
        after = {model: len(list(session.scalars(select(model)))) for model in before}
        assert before == after
        source = session.scalar(
            select(ImportedSourceRow).where(
                ImportedSourceRow.batch_id == batch,
                ImportedSourceRow.source_alias == "PlanComponentes",
            )
        )
        assert source.payload == payload


def test_missing_frequency_is_neutral_even_when_the_code_belongs_to_an_mp(db):
    from allin_persistence import AuditEvent, RecalculationJob
    from allin_persistence.models import ComponentClassificationOverride

    factory, _, batch = db
    add_old_plan(factory, batch)
    with factory() as session:
        before = {
            model: len(list(session.scalars(select(model))))
            for model in (AuditEvent, RecalculationJob, ComponentClassificationOverride)
        }
    result = detail()
    assert result["item"]["status"] == "correct"
    assert result["item"]["frequency_km"] is None
    assert result["item"]["frequency_state"] == "undefined"
    assert result["item"]["issues"] == result["item"]["observations"] == []
    assert result["item"]["plan_usages"][0]["maintenance_types"] == ["MP2"]
    assert result["current_configuration"]["frequency_source"] == "Sin frecuencia definida"
    for params in ({"observations_only": True}, {"status": "pending"}):
        listing = request(
            "GET", "/preventivos/componentes", params={**params, "query": "OIL15"}
        ).json()
        assert listing["total"] == 0 and listing["items"] == []
        assert listing["observation_total"] == 0
    listing = request(
        "GET", "/preventivos/componentes", params={"query": "OIL*", "limit": 1, "offset": 1}
    ).json()
    assert listing["total"] == 2 and listing["items"][0]["code"] == "OIL15"
    with factory() as session:
        assert {model: len(list(session.scalars(select(model)))) for model in before} == before
        source = session.scalar(
            select(ImportedSourceRow).where(
                ImportedSourceRow.batch_id == batch,
                ImportedSourceRow.source_alias == "PlanComponentes",
            )
        )
        assert source.payload["FRECUENCIA_KM"] is None
