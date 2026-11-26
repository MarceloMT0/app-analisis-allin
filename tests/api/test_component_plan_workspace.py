from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

from allin_api.routes import component_plan
from allin_api.routes.preventivos import _build_maintenance_catalog
from allin_persistence import (
    Actor,
    AuditEvent,
    CompatibilitySubject,
    ImportBatch,
    ImportedSourceRow,
    ImportedVehicle,
    RecalculationJob,
)
from allin_persistence.component_plan import ComponentPlanSetting
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from test_compatibility_api import db as db
from test_compatibility_api import request

PATH = "/preventivos/componentes/mesa/plan"
SCOPE = {"component": "ACEITE MOTOR", "system": "MOTOR", "family": "MISMA FAMILIA"}


def read_slot(mp):
    response = request("GET", PATH, params={**SCOPE, "maintenance_type": mp})
    assert response.status_code == 200, response.text
    return response.json()


def save_slot(mp, included, **changes):
    return request(
        "PUT",
        PATH,
        json={
            **SCOPE,
            "maintenance_type": mp,
            "included": included,
            "expected_batch_key": "QA",
            "expected_version": read_slot(mp)["version"],
            **changes,
        },
    )


def test_family_plan_lists_a_sequence_even_without_activities_or_vehicles(db):
    factory, _, batch = db
    path = "/preventivos/componentes/planes"
    empty = request("GET", path)
    assert empty.status_code == 200, empty.text
    assert empty.json()["family"] == ""
    assert empty.json()["vehicle_count"] == 0
    with factory.begin() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="PlanSecuencia",
                source_row_number=2,
                payload={
                    "FAMILIA": "SOLO SECUENCIA",
                    "MP_ACTUAL": "MP2",
                    "MP_SIGUIENTE_BASE": "MP3",
                    "INTERVALO_KM": 1000,
                },
            )
        )
    response = request("GET", path)
    assert response.status_code == 200, response.text
    plan = response.json()
    assert plan["family"] == "SOLO SECUENCIA"
    assert plan["families"] == ["SOLO SECUENCIA"]
    assert plan["maintenance_types"] == ["MP2", "MP3"]
    assert plan["activities"] == []
    assert plan["vehicle_count"] == 0
    assert plan["sequence_steps"][0]["interval_km"] == 1000


def test_family_plan_counts_only_vehicles_of_the_selected_family_and_batch(db):
    factory, _, batch = db
    path = "/preventivos/componentes/planes"
    with factory.begin() as session:
        current = session.get(ImportBatch, batch)
        older = uuid4()
        session.add(
            ImportBatch(
                id=older,
                batch_key="QA-OLDER",
                source_path="synthetic",
                status="published",
                source_created_at=current.source_created_at - timedelta(days=1),
                manifest={},
                published_at=current.published_at - timedelta(days=1),
            )
        )
        session.flush()
        for fleet_batch, family, padron in (
            (older, SCOPE["family"], "QA-OLD"),
            (batch, "OTRA FLOTA", "QA-OTHER"),
        ):
            session.add(
                ImportedVehicle(
                    batch_id=fleet_batch,
                    source_row_number=100,
                    padron=padron,
                    family=family,
                    fuel="GNV",
                )
            )
        for index, family in enumerate((SCOPE["family"], "ZETA"), 100):
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="PlanComponentes",
                    source_row_number=index,
                    payload={
                        "FAMILIA": family,
                        "MP_APLICA": "MP4",
                        "CODIGO_PRODUCTO": "OIL15",
                        "TIPOS_ACTIVIDAD": "CAMBIO",
                        "ACTIVIDADES": f"Plan {family}",
                        "ACTIVO_PLAN": "SI",
                        "UNIDAD": "LT",
                        "CANTIDAD": 2,
                    },
                )
            )
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="PlanSecuencia",
                source_row_number=2,
                payload={
                    "FAMILIA": "ALFA",
                    "MP_ACTUAL": "MP1",
                    "MP_SIGUIENTE_BASE": "MP2",
                    "INTERVALO_KM": 500,
                },
            )
        )

    response = request("GET", path)
    assert response.status_code == 200, response.text
    plan = response.json()
    assert plan["families"] == ["ALFA", SCOPE["family"], "ZETA"]
    assert plan["family"] == SCOPE["family"]
    assert plan["vehicle_count"] == 7
    assert plan["maintenance_types"] == ["MP4"]
    assert [entry["activity"] for entry in plan["activities"]] == [f"Plan {SCOPE['family']}"]
    previous = request("GET", path, params={"family": "  zeta  "})
    assert previous.status_code == 200, previous.text
    assert previous.json()["family"] == "ZETA"
    assert previous.json()["vehicle_count"] == 0
    assert [entry["activity"] for entry in previous.json()["activities"]] == ["Plan ZETA"]
    assert request("GET", path, params={"family": "INEXISTENTE"}).status_code == 404


def test_default_plan_offers_only_active_typed_activities_of_its_family(db):
    factory, _, batch = db
    rows = [
        ("BETA", "MP4", "Actividad de otra familia", "CAMBIO", "SI"),
        ("ALFA", "MP2", "Inspeccionar sello", "INSPECCIÓN", "SI"),
        ("ALFA", "MP2", "Actividad inactiva", "CAMBIO", "NO"),
        ("ALFA", "MP2", "", "CAMBIO", "SI"),
        ("ALFA", "MP2", "Actividad sin tipo", "", "SI"),
        ("ALFA", "MP2", "Actividad genérica", "SIN TIPO", "SI"),
    ]
    with factory.begin() as session:
        session.add_all(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="PlanComponentes",
                source_row_number=i,
                payload={
                    "FAMILIA": family,
                    "MP_APLICA": mp,
                    "CODIGO_PRODUCTO": "FILTRO-1",
                    "ACTIVIDADES": activity,
                    "TIPOS_ACTIVIDAD": activity_type,
                    "ACTIVO_PLAN": active,
                },
            )
            for i, (family, mp, activity, activity_type, active) in enumerate(rows, 20)
        )

    response = request(
        "GET", PATH, params={"component": SCOPE["component"], "system": SCOPE["system"]}
    )
    assert response.status_code == 200, response.text
    plan = response.json()
    assert plan["families"] == {"ALFA": ["MP2"], "BETA": ["MP4"]}
    assert (plan["family"], plan["maintenance_type"]) == ("ALFA", "MP2")
    assert not plan["included"] and plan["items"] == []
    assert plan["activities"] == [{"activity": "Inspeccionar sello", "activity_type": "INSPECCIÓN"}]


def test_scope_reversible_and_activity_can_be_associated_to_multiple_mps(db):
    factory, _, batch = db
    original = {
        "FAMILIA": "MISMA FAMILIA",
        "MP_APLICA": "MP1 | MP2",
        "CODIGO_PRODUCTO": "OIL15",
        "TIPOS_ACTIVIDAD": "CAMBIO",
        "ACTIVIDADES": "Cambiar aceite",
        "CANTIDAD": 4,
        "CANTIDAD_POR_MP": "MP2: 6",
        "UNIDAD": "LT",
    }
    with factory.begin() as session:
        session.add_all(
            ImportedSourceRow(
                batch_id=batch, source_alias=alias, source_row_number=row, payload=values
            )
            for alias, row, values in (
                ("PlanComponentes", 20, original),
                ("PlanComponentes", 21, {**original, "FAMILIA": "OTRA FAMILIA"}),
                (
                    "PlanSecuencia",
                    2,
                    {
                        "FAMILIA": "MISMA FAMILIA",
                        "MP_ACTUAL": "MP2",
                        "MP_SIGUIENTE_BASE": "MP3",
                        "INTERVALO_KM": 1000,
                    },
                ),
            )
        )

    initial = read_slot("MP1")
    assert initial["included"] and initial["items"][0]["quantity"] == 4
    assert initial["families"][SCOPE["family"]] == ["MP1", "MP2", "MP3"]
    defaults = request(
        "GET", PATH, params={key: value for key, value in SCOPE.items() if key != "family"}
    )
    assert defaults.status_code == 200, defaults.text
    assert defaults.json() == initial
    assert save_slot("MP1", True).json() == initial
    assert save_slot("MP1", True, expected_batch_key="otro lote").status_code == 409
    assert save_slot("MP1", True, additional_mp_versions={"MP1": None}).status_code == 422
    assert save_slot("MP1", True, additional_mp_versions={"MP2": None}).status_code == 422
    excluded = save_slot("MP1", False)
    assert excluded.status_code == 200, excluded.text
    assert excluded.json()["excluded"] and not excluded.json()["included"]
    assert excluded.json()["items"] == initial["items"]
    with factory() as session:
        catalog = _build_maintenance_catalog(session, batch)
        assert (SCOPE["family"], "MP1") not in catalog
        assert catalog[(SCOPE["family"], "MP2")][0].quantity == 6
        assert catalog[("OTRA FAMILIA", "MP1")][0].quantity == 4
    assert save_slot("MP1", True, expected_version=None).status_code == 409
    restored = save_slot("MP1", True)
    assert restored.status_code == 200, restored.text
    assert restored.json()["items"] == initial["items"]
    assert restored.json()["version"] == excluded.json()["version"] + 1

    activity = {
        **initial["activities"][0],
        "code": "OIL10",
        "quantity": 3,
        "unit": "LT",
        "activity_source": "existing",
    }
    invalid = save_slot("MP3", True, items=[{**activity, "activity": "Inexistente"}])
    assert invalid.status_code == 422
    invalid_mp = save_slot("MP3", True, items=[activity], additional_mp_versions={"MP4": None})
    assert invalid_mp.status_code == 422 and "MP definidos" in invalid_mp.json()["detail"]
    stale = save_slot("MP3", True, items=[activity], additional_mp_versions={"MP1": None})
    assert stale.status_code == 409
    assert not read_slot("MP3")["included"]
    added = save_slot(
        "MP3", True, items=[activity], additional_mp_versions={"MP1": restored.json()["version"]}
    )
    assert added.status_code == 200, added.text
    assert [(i["code"], i["quantity"], i["source"]) for i in read_slot("MP1")["items"]] == [
        ("OIL15", 4, "imported"),
        ("OIL10", 3, "manual"),
    ]
    mp3 = read_slot("MP3")
    assert mp3["items"][0]["activity"] == "Cambiar aceite"
    assert save_slot("MP3", False).json()["excluded"]
    assert save_slot("MP3", True).json()["items"] == mp3["items"]
    assert (
        save_slot(
            "MP2", True, items=[{**activity, "activity_type": "CAMBIO", "quantity": None}]
        ).status_code
        == 422
    )
    created = save_slot(
        "MP2",
        True,
        items=[{"code": "OIL10", "activity": "Inspeccionar sello", "activity_type": "INSPECCIÓN"}],
    )
    assert created.status_code == 200, created.text
    assert created.json()["items"][-1]["activity"] == "Inspeccionar sello"
    panel = request("GET", "/preventivos/componentes/planes", params={"family": SCOPE["family"]})
    assert panel.status_code == 200, panel.text
    assert any(
        row["activity"] == "Inspeccionar sello" and row["activity_role"] == "review"
        for row in panel.json()["activities"]
    )
    assert (
        save_slot(
            "MP2",
            True,
            items=[
                {"code": "OIL10", "activity": "Inspeccionar sello", "activity_type": "INSPECCIÓN"}
            ],
        ).status_code
        == 422
    )
    with factory() as session:
        catalog = _build_maintenance_catalog(session, batch)
        assert {item.code for item in catalog[(SCOPE["family"], "MP1")]} == {"OIL15", "OIL10"}
        assert catalog[(SCOPE["family"], "MP2")][1].kind == "task"
        assert [item.code for item in catalog[(SCOPE["family"], "MP3")]] == ["OIL10"]
        assert len(session.scalars(select(ComponentPlanSetting)).all()) == 3
        assert (
            len(
                session.scalars(
                    select(AuditEvent).where(AuditEvent.entity_type == "component_plan")
                ).all()
            )
            == 7
        )
        assert (
            session.scalar(
                select(RecalculationJob).where(RecalculationJob.job_type == "preventive_status")
            ).status
            == "pending"
        )
        assert (
            session.scalar(
                select(ImportedSourceRow.payload).where(
                    ImportedSourceRow.source_alias == "PlanComponentes",
                    ImportedSourceRow.source_row_number == 20,
                )
            )
            == original
        )
    registration = request(
        "POST",
        "/preventivos/mantenimientos",
        json={
            "padron": "1",
            "maintenance_type": "MP3",
            "performed_on": "2026-09-03",
            "work_order": "QA-1",
            "execution_items": [{"source_row": mp3["items"][0]["source_row"], "completed": True}],
        },
    )
    assert registration.status_code == 201, registration.text
    assert registration.json()["execution_items"][0]["code"] == "OIL10"
    history = request("GET", "/preventivos/componentes/historial")
    assert history.status_code == 200, history.text
    assert any(
        row["entity_kind"] == "component_plan"
        and row["action"] == "activity_added"
        and row["new_values"]["maintenance_type"] == "MP3"
        for row in history.json()
    )


def test_plan_keeps_other_component_activities_as_choices_only(db, monkeypatch):
    factory, _, batch = db
    with factory.begin() as session:
        writer = Actor(id=uuid4(), display_name="QA plan")
        peer = CompatibilitySubject(component="OTRO COMPONENTE", system="CARROCERÍA")
        session.add_all([writer, peer])
        session.flush()
        session.add(
            ComponentPlanSetting(
                subject_id=peer.id,
                family=SCOPE["family"],
                maintenance_type="MP1",
                mode="manual",
                items=[
                    {
                        "code": "EXTERNO",
                        "activity": "Verificar sello",
                        "activity_type": "INSPECCIÓN",
                    }
                ],
                updated_by=writer.id,
            )
        )
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="PlanComponentes",
                source_row_number=0,
                payload={
                    "FAMILIA": SCOPE["family"],
                    "MP_APLICA": "MP1",
                    "CODIGO_PRODUCTO": "OIL15",
                    "ACTIVIDADES": "Inspección del plan",
                    "TIPOS_ACTIVIDAD": "INSPECCIÓN",
                    "ACTIVO_PLAN": "SI",
                },
            )
        )

    selected = read_slot("MP1")
    assert selected["version"] is None
    assert [(item["source_row"], item["source"]) for item in selected["items"]] == [(0, "imported")]
    assert {row["activity"] for row in selected["activities"]} == {
        "Inspección del plan",
        "Verificar sello",
    }
    for invalid in ({"family": "NO DEFINIDA"}, {"maintenance_type": "MP4"}):
        assert request("GET", PATH, params={**SCOPE, **invalid}).status_code == 422

    monkeypatch.setattr(component_plan, "MAX_PLAN_ITEMS", 2)
    item = {"code": "OIL15", "activity": "Nueva revisión", "activity_type": "INSPECCIÓN"}
    invalid_type = save_slot("MP1", True, items=[{**item, "activity_type": "INSPECCIÓN |"}])
    assert invalid_type.status_code == 422
    assert "tipo de actividad" in invalid_type.json()["detail"]
    for name in ("Primera revisión", "Segunda revisión"):
        stored = save_slot("MP1", True, items=[{**item, "activity": name}])
        assert stored.status_code == 200, stored.text
    excess = save_slot("MP1", True, items=[item])
    assert excess.status_code == 422
    assert "hasta 2 actividades" in excess.json()["detail"]

    original = component_plan._subject

    def concurrent(session, component, system, create=False):
        if create:
            raise IntegrityError("INSERT", {}, SimpleNamespace(sqlstate="23505"))
        return original(session, component, system, create=create)

    monkeypatch.setattr(component_plan, "_subject", concurrent)
    conflict = save_slot("MP1", False)
    assert conflict.status_code == 409 and "componente cambió" in conflict.json()["detail"].lower()
