from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event, Lock
from types import SimpleNamespace
from uuid import uuid4

from allin_api.component_configuration import _workspace_settings
from allin_api.routes import components
from allin_persistence import (
    Actor,
    AuditEvent,
    CompatibilitySubject,
    ComponentFrequencyOverride,
    ComponentWorkspaceSettings,
    ImportBatch,
    ImportedSourceRow,
    ImportedVehicle,
    IndependentComponentPolicy,
    RepeatedOutputQuotaPolicy,
)
from allin_persistence.compatibility import profiles
from allin_persistence.erp_summary import prepare_erp
from allin_persistence.performance_models import DomainRevision
from sqlalchemy import event, select
from sqlalchemy.orm import Session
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


def test_configuration_reads_each_independent_frequency_source(db):
    factory, _, _ = db
    exception = {
        "id": str(uuid4()),
        "conditions": [{"attribute": "padron", "values": ["1"]}],
        "frequency_km": 18000,
    }
    values = (
        {"default_frequency_km": 15000},
        {"variant_frequencies": {str(uuid4()): 16000}},
        {"code_frequencies": {"QA.N": 17000}},
        {"frequency_exceptions": {"component": [exception]}},
        {},
    )
    with factory.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA frecuencias")
        subjects = [
            CompatibilitySubject(component=f"QA {index}", system="MOTOR", exclusions=[])
            for index in range(len(values))
        ]
        session.add_all([actor, *subjects])
        session.flush()
        session.add_all(
            ComponentWorkspaceSettings(subject_id=subject.id, updated_by=actor.id, **fields)
            for subject, fields in zip(subjects, values, strict=True)
        )
        settings = _workspace_settings(session, ({}, {}))
    assert set(settings) == {(subject.component, subject.system) for subject in subjects[:-1]}
    for subject, fields in zip(subjects[:-1], values[:-1], strict=True):
        configuration = settings[(subject.component, subject.system)]
        assert {key: configuration[key] for key in fields} == fields


def test_a_concurrent_edit_cannot_cache_a_review_with_an_old_catalog(db, monkeypatch):
    import pytest
    from allin_api.component_configuration import _cache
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


def _grouped_catalog():
    response = request("GET", "/preventivos/componentes/agrupados")
    assert response.status_code == 200, response.text
    return response.json()


def test_grouped_catalog_orders_pages_and_preserves_empty_containers(db):
    factory, _, batch = db
    add_old_plan(factory, batch)
    with factory.begin() as session:
        other_id = uuid4()
        yesterday = datetime.now(UTC) - timedelta(days=1)
        session.add(
            ImportBatch(
                id=other_id,
                batch_key="OLDER",
                source_path="synthetic",
                status="published",
                source_created_at=yesterday,
                published_at=yesterday,
                manifest={},
            )
        )
        session.add(
            ImportedVehicle(
                batch_id=other_id,
                source_row_number=1,
                padron="OLD",
                family="MISMA FAMILIA",
            )
        )
        session.add_all(
            [
                CompatibilitySubject(component="ACEITE MOTOR", system="MOTOR"),
                CompatibilitySubject(component="ABRAZADERA", system="FRENOS"),
                CompatibilitySubject(component="", system="MOTOR"),
            ]
        )

    base = "/preventivos/componentes/agrupados"
    result = _grouped_catalog()
    assert result["batch_key"] == "QA"
    assert len(result["items"]) == result["total"] == 2
    bracket, oil = result["items"]
    assert result["limit"] == 50 and result["offset"] == 0
    assert bracket["component"] == "ABRAZADERA" and bracket["affected_vehicle_count"] == 0
    assert bracket["codes"] == []
    assert oil["component"] == "ACEITE MOTOR" and oil["affected_vehicle_count"] == 7
    assert result["systems"] == ["FRENOS", "MOTOR"]
    assert result["families"] == ["MISMA FAMILIA"]

    for order, first in (("component_desc", oil), ("codes_desc", oil), ("component_asc", bracket)):
        response = request("GET", base, params={"sort": order, "limit": 1})
        assert response.status_code == 200, response.text
        assert response.json()["items"] == [first]
        assert response.json()["total"] == 2
        assert response.json()["limit"] == 1
    for params, expected in (
        ({"system": "FRENOS", "family": "MISMA FAMILIA"}, []),
        ({"system": "MOTOR", "family": "MISMA FAMILIA", "query": "OIL*5"}, [oil]),
        ({"offset": 1, "limit": 1}, [oil]),
    ):
        response = request("GET", base, params=params)
        assert response.status_code == 200, response.text
        assert response.json()["items"] == expected
    assert request("GET", base, params={"limit": 0}).status_code == 422
    assert request("GET", base, params={"offset": -1}).status_code == 422
    assert request("GET", base + "/detalle", params={"component": ""}).status_code == 422


def test_grouped_catalog_detail_uses_current_frequencies_and_active_policy_scope(db):
    factory, _, batch = db
    actor = uuid4()
    component = "ACEITE MOTOR"
    with factory.begin() as session:
        session.add(Actor(id=actor, display_name="Fixture"))
        for index, (family, code, kind, frequency) in enumerate(
            (
                ("MISMA FAMILIA", "OIL15", "CAMBIO", 15000),
                ("MISMA FAMILIA", "OIL10", "INSPECCION", 17000),
                ("CONFLICTO", "OIL15", "CAMBIO", 15000),
                ("CONFLICTO", "OIL10", "CAMBIO", 17000),
                ("VIGENTE", "OIL15", "CAMBIO", 14000),
            ),
            100,
        ):
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="PlanComponentes",
                    source_row_number=index,
                    payload={
                        "FAMILIA": family,
                        "ACTIVO_PLAN": "SI",
                        "CODIGO_PRODUCTO": code,
                        "DESCRIPCION_ERP": "ACEITE",
                        "TIPOS_ACTIVIDAD": kind,
                        "ACTIVIDADES": kind + " ACEITE",
                        "COMPONENTE_CONTROLADO": component,
                        "MP_APLICA": "MP2",
                        "FRECUENCIA_KM": frequency,
                    },
                )
            )
        metadata = {"created_by": actor, "updated_by": actor, "reason": "Fixture"}
        for source, family, active in (
            (component, "VIGENTE", True),
            (component, "RETIRADA", False),
            ("FRENOS", "OTRO", True),
        ):
            session.add(
                ComponentFrequencyOverride(
                    component=source,
                    family=family,
                    frequency_km=22000,
                    is_active=active,
                    **metadata,
                )
            )
            session.add(
                RepeatedOutputQuotaPolicy(
                    component=source,
                    family=family,
                    policy_type="liquid",
                    unit="GLN",
                    window_km=15000,
                    is_active=active,
                    **metadata,
                )
            )
        session.add_all(
            [
                IndependentComponentPolicy(
                    component=component, default_frequency_km=12000, is_active=False, **metadata
                ),
                IndependentComponentPolicy(
                    component="FRENOS", default_frequency_km=18000, is_active=True, **metadata
                ),
            ]
        )

    response = request(
        "GET", "/preventivos/componentes/agrupados/detalle", params={"component": component}
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert [row["item"]["code"] for row in result["codes"]] == ["OIL10", "OIL15", "OTHER"]
    assert result["group"]["affected_vehicle_count"] == 7
    assert result["available_families"] == ["MISMA FAMILIA"]
    assert result["independent_policy"] is None
    assert [row["family"] for row in result["output_quota_policies"]] == ["VIGENTE"]
    rows = {row["family"]: row for row in result["frequencies"]}
    assert set(rows) == {"CONFLICTO", "MISMA FAMILIA", "VIGENTE"}
    assert rows["CONFLICTO"]["conflicting"] is False
    assert rows["CONFLICTO"]["frequency_km"] is None
    assert rows["MISMA FAMILIA"]["conflicting"] is False
    assert rows["VIGENTE"]["conflicting"] is False
    assert rows["VIGENTE"]["frequency_km"] == 22000
    assert rows["VIGENTE"]["override_version"] == 1


def test_grouped_catalog_frequency_comparison_uses_present_change_values_only(db):
    factory, _, _ = db
    family = "MISMA FAMILIA"
    group = SimpleNamespace(families=[family])
    usages = [
        SimpleNamespace(family=family, activity_types=[kind], frequency_km=frequency)
        for kind, frequency in [("CAMBIO", 15000), ("CAMBIO", None), ("INSPECCION", 18000)]
    ]
    items = [SimpleNamespace(plan_usages=usages)]
    with factory() as session:
        rows = components._controlled_frequency_rows(session, "ACEITE MOTOR", group, items)
        assert rows[0].conflicting is False
        usages.append(SimpleNamespace(family=family, activity_types=["CAMBIO"], frequency_km=16000))
        rows = components._controlled_frequency_rows(session, "ACEITE MOTOR", group, items)
        assert rows[0].conflicting is True


def test_grouped_catalog_shares_one_build_with_a_waiting_reader(db, monkeypatch):
    monkeypatch.setattr(components, "_group_list_cache", None)
    monkeypatch.setattr(components, "_group_build_locks", {})
    builder_started, reader_waiting, resume_builder = Event(), Event(), Event()
    builds = []
    lock_entries = []
    build_rows = components._controlled_group_rows

    class ObservedLock:
        def __init__(self):
            self.lock = Lock()

        def __enter__(self):
            lock_entries.append(self)
            if self.lock.locked():
                reader_waiting.set()
            self.lock.acquire()

        def __exit__(self, *_):
            self.lock.release()

        def locked(self):
            return self.lock.locked()

    def pause_first_reader(session, batch):
        builds.append(batch.id)
        if len(builds) == 1:
            builder_started.set()
            assert resume_builder.wait(10)
        return build_rows(session, batch)

    monkeypatch.setattr(components, "Lock", ObservedLock)
    monkeypatch.setattr(components, "_controlled_group_rows", pause_first_reader)
    with ThreadPoolExecutor(max_workers=2) as readers:
        first = readers.submit(_grouped_catalog)
        try:
            assert builder_started.wait(10)
            second = readers.submit(_grouped_catalog)
            assert reader_waiting.wait(10)
        finally:
            resume_builder.set()
        assert first.result(timeout=10) == second.result(timeout=10)

    expected = first.result()
    assert {item["component"] for item in expected["items"]} == {"ACEITE MOTOR"}
    assert _grouped_catalog() == expected
    flat = request("GET", "/preventivos/componentes").json()
    assert {item["code"] for item in flat["items"]} == {"OIL15", "OIL10", "OTHER"}
    assert builds == [db[2]]
    assert len(lock_entries) == 2
    assert lock_entries[0] is lock_entries[1]


def test_grouped_catalog_retains_running_builds_and_releases_old_locks(db, monkeypatch):
    factory, _, batch_id = db
    engine = factory.kw["bind"]
    old = (uuid4(), (("catalog", 1),), engine)
    active = (uuid4(), (("catalog", 2),), engine)
    ongoing = Lock()
    registry = {old: Lock(), active: ongoing}
    monkeypatch.setattr(components, "_group_list_cache", None)
    monkeypatch.setattr(components, "_group_build_locks", registry)

    with ongoing:
        assert _grouped_catalog()["batch_key"] == "QA"
        assert old not in registry
        assert registry[active] is ongoing
        assert any(key[0] == batch_id for key in registry)


def test_grouped_catalog_rejects_a_build_if_the_revision_changes_mid_read(db, monkeypatch):
    monkeypatch.setattr(components, "_group_list_cache", None)
    monkeypatch.setattr(components, "_group_build_locks", {})
    build_rows = components._controlled_group_rows

    def bump_revision_after_build(session, batch):
        snapshot = build_rows(session, batch)
        revision = session.get(DomainRevision, "catalog")
        if revision is None:
            session.add(DomainRevision(domain="catalog", version=1))
        else:
            revision.version += 1
        session.flush()
        return snapshot

    with monkeypatch.context() as context:
        context.setattr(components, "_controlled_group_rows", bump_revision_after_build)
        rejected = request("GET", "/preventivos/componentes/agrupados")
    assert rejected.status_code == 409
    assert "cambió durante la lectura" in rejected.json()["detail"]
    assert components._group_list_cache is None
    assert _grouped_catalog()["batch_key"] == "QA"


def test_catalog_combines_exact_dimensions_and_erp_search_before_paging(db, monkeypatch):
    factory, _, batch = db
    entries = [
        ("QA-101.N", "FILTRO QA", "MOTOR", "FAMILIA A"),
        ("QA-102.N", "FILTRO QA", "FRENO", "FAMILIA A"),
        ("QA-103.N", "BOMBA QA", "MOTOR", "FAMILIA A"),
        ("QA-104.N", "FILTRO QA", "MOTOR", "FAMILIA B"),
        ("QA-105.N", "FILTRO QA", "MOTOR", "FAMILIA A"),
    ]
    with factory.begin() as session:
        for row_number, (code, component, system, family) in enumerate(entries, 100):
            for alias, payload in (
                (
                    "Maestro",
                    {
                        "Codigo Producto": code,
                        "Descripcion ERP": "Referencia de catálogo",
                        "Componente Controlado": component,
                        "Sistema": system,
                        "Activo en Ficha": "SI",
                        "Frecuencia Km": 1000,
                    },
                ),
                (
                    "PlanComponentes",
                    {
                        "CODIGO_PRODUCTO": code,
                        "FAMILIA": family,
                        "ACTIVO_PLAN": "SI",
                        "MP_APLICA": "MP2",
                        "TIPOS_ACTIVIDAD": "CAMBIO",
                        "ACTIVIDADES": "Cambio programado",
                        "FRECUENCIA_KM": 1000,
                    },
                ),
            ):
                session.add(
                    ImportedSourceRow(
                        batch_id=batch,
                        source_alias=alias,
                        source_row_number=row_number,
                        payload=payload,
                    )
                )
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Salidas",
                source_row_number=200,
                payload={
                    "Codigo Producto": " qa-101.n ",
                    "Descripcion": "Consumible azul profundo",
                    "Fecha Movimiento": "2026-11-01",
                    "Orden Mantenimiento": "OT-QA",
                    "Padron": "1",
                    "Cantidad": 1,
                },
            )
        )
        for index, (code, component) in enumerate(
            [("QA-106.N", ""), ("QA-107.N", "FILTRO QA"), ("QA-107.N", "BOMBA QA")], 300
        ):
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Maestro",
                    source_row_number=index,
                    payload={
                        "Codigo Producto": code,
                        "Descripcion ERP": "Referencia por clasificar",
                        "Componente Controlado": component,
                        "Sistema": "MOTOR" if component else "",
                        "Activo en Ficha": "SI",
                    },
                )
            )

    def listing(**params):
        response = request("GET", "/preventivos/componentes", params=params)
        assert response.status_code == 200, response.text
        return response.json()

    filters = dict(
        query="QA-*",
        component=[" filtro qa "],
        system=[" motor "],
        family=[" familia a "],
        status=["correct"],
        sort="code_desc",
        limit=1,
    )
    first = listing(**filters)
    assert first["total"] == 2
    assert [item["code"] for item in first["items"]] == ["QA-105.N"]
    assert [item["code"] for item in listing(**filters, offset=1)["items"]] == ["QA-101.N"]
    assert listing(**{**filters, "status": ["unclassified"]})["total"] == 0
    assert listing(**{**filters, "component": ["FILTRO*"]})["total"] == 0
    assert listing(**{**filters, "component": [""]})["total"] == 3
    assert listing(**{**filters, "component": ["FILTRO QA", "BOMBA QA"]})["total"] == 3
    by_evidence = listing(**{**filters, "query": "*azul*profundo*"})
    assert [item["code"] for item in by_evidence["items"]] == ["QA-101.N"]
    assert by_evidence["items"][0]["erp_description"] == "Consumible azul profundo"
    assert set(first["component_systems"]["FILTRO QA"]) == {"FRENO", "MOTOR"}
    with factory.begin() as session:
        assert prepare_erp(session, batch)
    assert listing(**{**filters, "query": "*azul*profundo*"})["items"] == by_evidence["items"]
    catalog = listing(activity="all")
    observable = {"pending", "conflict", "unclassified"}
    assert catalog["review_total"] == sum(item["status"] in observable for item in catalog["items"])
    assert catalog["conflict_total"] >= 1
    assert catalog["unclassified_total"] >= 1
    invalid_limit = request("GET", "/preventivos/componentes", params={"limit": 0})
    assert invalid_limit.status_code == 422

    refresh = Session.refresh
    actor_locks = []

    def observe_actor_lock(session, instance, *args, **kwargs):
        if isinstance(instance, Actor) and "with_for_update" in kwargs:
            actor_locks.append(kwargs["with_for_update"])
        return refresh(session, instance, *args, **kwargs)

    monkeypatch.setattr(Session, "refresh", observe_actor_lock)
    state_path = "/preventivos/componentes/QA-104.N/estado"
    current = request("PATCH", state_path, json={"active": True})
    assert current.status_code == 200
    outdated = request("PATCH", state_path, json={"active": False, "expected_version": 1})
    assert outdated.status_code == 409
    disabled = request("PATCH", state_path, json={"active": False, "reason": " Captura QA "})
    assert disabled.status_code == 200, disabled.text
    assert listing(query="QA-104.N")["total"] == 0
    assert listing(query="QA-104.N", activity="inactive")["total"] == 1
    assert listing(query="QA-104.N", activity="all")["total"] == 1
    duplicate = request("PATCH", state_path, json={"active": False, "expected_version": 1})
    assert duplicate.status_code == 200
    enabled = request("PATCH", state_path, json={"active": True, "expected_version": 1})
    assert enabled.status_code == 200
    assert listing(query="QA-104.N")["total"] == 1
    assert actor_locks and all(actor_locks)
    with factory() as session:
        audit = {
            event.action: event
            for event in session.scalars(
                select(AuditEvent).where(
                    AuditEvent.entity_type == "component_code_state",
                    AuditEvent.entity_id == "QA-104.N",
                )
            )
        }
    assert set(audit) == {"code_deactivated", "code_reactivated"}
    assert audit["code_deactivated"].previous_values["active"] is True
    assert audit["code_deactivated"].new_values["reason"] == "Captura QA"
    assert audit["code_reactivated"].new_values["version"] == 2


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
