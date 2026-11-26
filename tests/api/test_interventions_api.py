import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

from allin_api.routes import interventions
from allin_contracts.interventions import InterventionWrite
from allin_persistence import (
    CalculationRun,
    DerivedPreventiveStatus,
    ImportedOdometerReading,
    ImportedSourceRow,
    ImportedVehicle,
)
from allin_persistence.interventions import ComponentCampaign, ComponentIntervention
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/ficha/intervenciones"
ITEM = {"component": "ACEITE MOTOR", "system": "MOTOR", "condition": "repair"}


def test_options_label_active_products_and_revalidate_retired_selection(db):
    from allin_persistence import AuditEvent, RecalculationJob

    factory, _, batch = db
    setup(factory, batch)
    retired = request(
        "PATCH",
        "/preventivos/componentes/OIL15/estado",
        json={"active": False, "reason": "Producto retirado de prueba"},
    )
    assert retired.status_code == 200, retired.text
    with factory() as session:
        before = tuple(
            session.scalar(select(func.count()).select_from(model))
            for model in (ComponentIntervention, AuditEvent, RecalculationJob)
        )
    response = request("GET", BASE + "/opciones")
    assert response.status_code == 200, response.text
    with factory() as session:
        vehicles = session.scalars(
            select(ImportedVehicle)
            .where(ImportedVehicle.batch_id == batch)
            .order_by(ImportedVehicle.padron)
        ).all()
    assert vehicles
    assert response.json()["vehicles"] == [
        dict(padron=row.padron, family=row.family) for row in vehicles
    ]
    scope = next(
        row
        for row in response.json()["components"]
        if (row["component"], row["system"]) == ("ACEITE MOTOR", "MOTOR")
    )
    assert "OIL15" not in scope["codes"]
    assert {p["code"] for p in scope["products"]} == set(scope["codes"])
    assert (
        next(p for p in scope["products"] if p["code"] == "OIL10")["description"]
        == "ACEITE MOTOR 10W-40"
    )
    work = {**ITEM, "code": "OIL15", "life_km": 5000}
    for path, body in [
        (
            BASE,
            {
                "request_id": str(uuid4()),
                "items": [work],
                "vehicles": [{"padron": "1", "performed_on": "2026-10-01", "odometer_km": 10000}],
            },
        ),
        (BASE + "/campanas", {"name": "No guardar", "items": [work]}),
    ]:
        rejected = request("POST", path, json=body)
        assert rejected.status_code == 422, rejected.text
        assert "retirado" in rejected.json()["detail"]
    incorrect_code = request(
        "POST",
        BASE + "/campanas",
        json={"name": "Código ajeno", "items": [{**work, "code": "AJENO"}]},
    )
    assert incorrect_code.status_code == 422, incorrect_code.text
    assert "corresponde al catálogo" in incorrect_code.json()["detail"]
    with factory() as session:
        after = tuple(
            session.scalar(select(func.count()).select_from(model))
            for model in (ComponentIntervention, AuditEvent, RecalculationJob)
        )
        assert after == before


def test_work_history_filters_before_paging_and_reads_detail_without_writes(db):
    factory, _, batch = db
    setup(factory, batch)
    saved = request(
        "POST",
        BASE,
        json={
            "request_id": str(uuid4()),
            "items": [ITEM],
            "vehicles": [{"padron": "1", "performed_on": "2026-10-01", "odometer_km": 10000}],
        },
    )
    assert saved.status_code == 201, saved.text
    original = saved.json()["items"][0]
    with factory() as session:
        for i in range(34):
            session.add(
                ComponentIntervention(
                    request_id=uuid4(),
                    request_signature="0" * 64,
                    padron="10" if i == 33 else "1",
                    component="ACEITE MOTOR",
                    system="" if i == 31 else "MOTOR",
                    code="OIL15",
                    condition="new" if i == 32 else "repair",
                    quantity=1,
                    performed_on=date(2026, 10, 1),
                    odometer_km=10000,
                    life_km=7500,
                    notes="REVISION QA",
                    is_active=i != 33,
                    updated_by=UUID(original["updated_by"]),
                )
            )
        session.commit()
        before = session.scalar(select(func.count()).select_from(ComponentIntervention))
    params = {
        "query": "*ACEITE*MOTOR*",
        "condition": "repair",
        "status": "active",
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "padron": "1*",
        "date_from": "2026-10-01",
        "date_to": "2026-10-01",
    }
    first = request("GET", BASE, params=params)
    assert first.status_code == 200, first.text
    assert first.json()["total"] == 32
    assert len(first.json()["items"]) == 25 and first.json()["has_more"]
    second = request("GET", BASE, params={**params, "offset": 25}).json()
    assert len(second["items"]) == 7 and not second["has_more"]
    assert not ({r["id"] for r in first.json()["items"]} & {r["id"] for r in second["items"]})
    assert request("GET", BASE, params={**params, "system": ""}).json()["total"] == 1
    exact = request("GET", BASE, params={**params, "system": "", "limit": 1}).json()
    assert len(exact["items"]) == 1 and not exact["has_more"]
    one_date = request("GET", BASE, params={"date_from": "2026-10-01", "status": "voided"})
    assert one_date.status_code == 200, one_date.text
    assert one_date.json()["total"] == 1 and not one_date.json()["items"][0]["is_active"]
    assert request("GET", BASE, params={"query": "*inexistente*"}).json()["total"] == 0
    assert request("GET", BASE, params={"padron": "1"}).json()["total"] == before - 1
    assert request("GET", BASE, params={"query": "*revision*QA*"}).json()["total"] == 34
    detail = request("GET", BASE + "/registros/" + original["id"])
    assert detail.status_code == 200 and detail.json()["version"] == 1
    assert request("GET", BASE + "/registros/" + str(uuid4())).status_code == 404
    for invalid in [
        {"status": "unknown"},
        {"condition": "unknown"},
        {"offset": -1},
        {"date_from": "2026-10-03", "date_to": "2026-10-01"},
    ]:
        assert request("GET", BASE, params=invalid).status_code == 422
    assert request("GET", BASE).json()["total"] == before
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ComponentIntervention)) == before


def test_odometer_reference_uses_only_readings_through_work_date(db):
    factory, _, batch = db
    with factory() as session:
        for index, (padron, day, km) in enumerate(
            [("1", 1, 1000), ("1", 2, 120), ("1", 2, 30), ("1", 5, 200), ("2", 1, 0)]
        ):
            session.add(
                ImportedOdometerReading(
                    batch_id=batch,
                    padron=padron,
                    reading_date=date(2026, 10, day),
                    distance_km=km,
                    source_row_number=index + 2,
                )
            )
        session.commit()

    def reading(padron, day):
        response = request(
            "GET", BASE + "/kilometraje", params={"padron": padron, "performed_on": day}
        )
        assert response.status_code == 200, response.text
        return response.json()

    exact = reading("1", "2026-10-02")
    assert exact["odometer_km"] == 1150
    assert exact["exact_date"]
    prior = reading("1", "2026-10-04")
    assert prior["odometer_km"] == 1150
    assert prior["reading_date"] == "2026-10-02"
    assert not prior["exact_date"]
    assert reading("1", "2026-10-05")["odometer_km"] == 1350
    assert reading("1", "2026-09-30")["odometer_km"] is None
    assert reading("3", "2026-10-02")["odometer_km"] is None
    assert reading("2", "2026-10-01")["odometer_km"] == 0
    assert (
        request(
            "GET", BASE + "/kilometraje", params={"padron": "UNKNOWN", "performed_on": "2026-10-02"}
        ).status_code
        == 404
    )
    assert (
        request(
            "GET", BASE + "/kilometraje", params={"padron": "1", "performed_on": "2099-01-01"}
        ).status_code
        == 422
    )
    response = request("GET", BASE + "/referencias/1")
    assert response.status_code == 200, response.text
    assert response.json() == {"calculation_id": None, "components": []}


def test_odometer_preview_accepts_today_and_rejects_future_and_blank_input(db, monkeypatch):
    factory, _, batch = db
    today = date(2026, 11, 26)

    class FrozenDate(date):
        @classmethod
        def today(cls):
            return today

    monkeypatch.setattr(interventions, "date", FrozenDate)
    with factory.begin() as session:
        for row, (padron, day, distance) in enumerate(
            [
                ("1", today - timedelta(days=1), 100),
                ("1", today, 25),
                ("1", today + timedelta(days=1), 1000),
                ("2", today, 900),
            ],
            start=2,
        ):
            session.add(
                ImportedOdometerReading(
                    batch_id=batch,
                    padron=padron,
                    reading_date=day,
                    distance_km=distance,
                    source_row_number=row,
                )
            )
    path = BASE + "/kilometraje"
    response = request("GET", path, params={"padron": " 1 ", "performed_on": today})
    assert response.status_code == 200, response.text
    assert response.json()["padron"] == "1"
    assert response.json()["reading_date"] == today.isoformat()
    assert response.json()["odometer_km"] == 125
    assert response.json()["exact_date"] is True
    for padron, day, status in [
        ("1", today + timedelta(days=1), 422),
        ("", today, 422),
        ("UNKNOWN", today, 404),
    ]:
        response = request("GET", path, params={"padron": padron, "performed_on": day})
        assert response.status_code == status, response.text


def setup(factory, batch):
    with factory() as session:
        now = datetime.now(UTC)
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="QA",
            operations_cutoff_at=now,
            published_at=now,
        )
        session.add(run)
        session.flush()
        for padron, frequency in [("1", 15000), ("2", 30000)]:
            session.add(
                DerivedPreventiveStatus(
                    calculation_run_id=run.id,
                    batch_id=batch,
                    padron=padron,
                    family="QA",
                    operational_status="OPERATIVO",
                    current_odometer_km=20000,
                    last_maintenance_type="MP1",
                    next_maintenance_type="MP2",
                    base_state="QA",
                    display_state="QA",
                    issues=[],
                    vehicle_component_sheet={
                        "components": [
                            {
                                "component": "ACEITE MOTOR",
                                "system": "MOTOR",
                                "progress": {"frequency_km": frequency},
                            }
                        ]
                    },
                )
            )
        session.commit()


def test_campaign_execution_defaults_idempotence_and_audited_cancellation(db, monkeypatch):
    factory, _, batch = db
    setup(factory, batch)
    with factory() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Maestro",
                source_row_number=900,
                payload={
                    "Codigo Producto": "RAD",
                    "Componente Controlado": "RADIADOR",
                    "Sistema": "REFRIGERACION",
                    "Activo en Ficha": "SI",
                },
            )
        )
        session.commit()
    preview = request(
        "GET",
        BASE + "/frecuencias",
        params={"component": "ACEITE MOTOR", "system": "MOTOR", "padron": ["1", "2"]},
    )
    assert preview.status_code == 200, preview.text
    assert [r["repair_km"] for r in preview.json()["items"]] == [7500, 15000]
    assert [r["new_km"] for r in preview.json()["items"]] == [15000, 30000]
    reference = request("GET", BASE + "/referencias/1")
    assert reference.status_code == 200, reference.text
    assert reference.json()["calculation_id"] == preview.json()["calculation_id"]
    assert reference.json()["components"][0]["progress"]["frequency_km"] == 15000
    missing = request("GET", BASE + "/referencias/3")
    assert missing.status_code == 200, missing.text
    assert missing.json()["components"] == []
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ComponentIntervention)) == 0
    campaign = request(
        "POST",
        BASE + "/campanas",
        json={
            "name": "Campaña QA",
            "items": [
                {**ITEM, "quantity": 6},
                {
                    "component": "RADIADOR",
                    "system": "REFRIGERACION",
                    "condition": "new",
                    "life_km": 10000,
                },
            ],
        },
    )
    assert campaign.status_code == 201, campaign.text
    path = f"{BASE}/campanas/{campaign.json()['id']}"
    assert campaign.json()["items"][0]["quantity"] == 6
    assert campaign.json()["items"][1]["quantity"] == 1
    empty = request("GET", BASE + "/campanas/lista").json()["items"][0]
    assert (empty["bus_total"], empty["active_records"], empty["last_performed_on"]) == (0, 0, None)
    assert (
        request("GET", BASE + "/campanas/lista", params={"query": "*inexistente*"}).json()["total"]
        == 0
    )
    assert request("GET", path + "/buses").json()["total"] == 0
    body = {
        "request_id": str(uuid4()),
        "campaign_id": campaign.json()["id"],
        "campaign_version": 1,
        "vehicles": [
            {"padron": p, "performed_on": "2026-10-01", "odometer_km": 10000} for p in ["1", "2"]
        ],
    }
    for invalid in ({"campaign_id": str(uuid4())}, {"campaign_version": 2}):
        assert request("POST", BASE, json={**body, **invalid}).status_code == 409
    publication_queries = []

    def record_query(connection, cursor, statement, parameters, context, executemany):
        if "ORDER BY calculation_runs.published_at DESC" in statement:
            publication_queries.append(statement)

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", record_query)
    try:
        saved = request("POST", BASE, json=body)
    finally:
        event.remove(engine, "before_cursor_execute", record_query)
    assert saved.status_code == 201, saved.text
    assert len(publication_queries) == 1
    rows = saved.json()["items"]
    assert saved.json()["already_saved"] is False
    assert [r["life_km"] for r in rows] == [7500, 10000, 15000, 10000]
    assert [r["quantity"] for r in rows] == [6, 1, 6, 1]
    assert sorted(r["quantity"] for r in request("GET", BASE).json()["items"]) == [1, 1, 6, 6]
    repeated = request("POST", BASE, json=body)
    assert repeated.json()["already_saved"]
    assert request("POST", BASE, json={**body, "notes": "changed"}).status_code == 409
    identity = rows[0]["id"]
    locked = []
    original_get = Session.get

    def get(session, model, key, **kwargs):
        if model in (ComponentIntervention, ComponentCampaign) and kwargs.get("with_for_update"):
            locked.append(model)
        return original_get(session, model, key, **kwargs)

    monkeypatch.setattr(Session, "get", get)
    assert (
        request(
            "POST",
            BASE + f"/{identity}/anular",
            json={"expected_version": 2, "reason": "QA cancellation"},
        ).status_code
        == 409
    )
    cancelled = request(
        "POST",
        BASE + f"/{identity}/anular",
        json={"expected_version": 1, "reason": "QA cancellation"},
    )
    assert cancelled.status_code == 200, cancelled.text
    assert not cancelled.json()["is_active"]
    assert cancelled.json()["version"] == 2
    assert ComponentIntervention in locked
    buses = request("GET", path + "/buses", params={"limit": 1}).json()
    assert buses["total"] == 2 and len(buses["items"]) == 1
    assert buses["items"][0]["padron"] == "1"
    assert buses["items"][0]["active_records"] == 1
    assert buses["items"][0]["components_with_record"] == 1
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ComponentIntervention)) == 4
        assert (
            session.scalar(
                select(func.count())
                .select_from(ImportedSourceRow)
                .where(ImportedSourceRow.source_alias == "Salidas")
            )
            == 0
        )
    assert (
        request(
            "PUT",
            path,
            json={"name": "QA", "expected_version": 2, "items": [ITEM]},
        ).status_code
        == 409
    )
    updated = request(
        "PUT", path, json={"name": "QA corregida", "expected_version": 1, "items": [ITEM]}
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["version"] == 2 and ComponentCampaign in locked


def test_execution_is_atomic_and_requires_known_life(db):
    factory, _, batch = db
    body = {
        "request_id": str(uuid4()),
        "items": [ITEM],
        "vehicles": [{"padron": "1", "performed_on": "2026-10-01", "odometer_km": 10000}],
    }
    assert request("POST", BASE, json=body).status_code == 422
    setup(factory, batch)
    body["vehicles"].append(
        {"padron": "UNKNOWN", "performed_on": "2026-10-01", "odometer_km": 10000}
    )
    assert request("POST", BASE, json=body).status_code == 422
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ComponentIntervention)) == 0
    body["vehicles"] = body["vehicles"][:1]
    body["items"] = [{**ITEM, "condition": "new", "life_km": 22000, "notes": "Proveedor externo"}]
    saved = request("POST", BASE, json=body)
    assert saved.status_code == 201, saved.text
    assert saved.json()["items"][0]["life_km"] == 22000
    assert saved.json()["items"][0]["quantity"] == 1
    # Replays of requests signed before quantity existed remain idempotent.
    old_body = InterventionWrite(**body).model_dump(mode="json")
    for item in old_body["items"]:
        item.pop("quantity")
    with factory() as session:
        row = session.get(ComponentIntervention, UUID(saved.json()["items"][0]["id"]))
        row.request_signature = hashlib.sha256(
            json.dumps(old_body, sort_keys=True).encode()
        ).hexdigest()
        session.commit()
    assert request("POST", BASE, json=body).json()["already_saved"]
    body["items"][0]["quantity"] = 6
    assert request("POST", BASE, json=body).status_code == 409


def test_execution_accepts_today_and_exactly_two_thousand_note_characters(db):
    factory, _, batch = db
    setup(factory, batch)
    today = date.today()
    item = {**ITEM, "notes": "x" * 999}
    body = {
        "request_id": str(uuid4()),
        "notes": "y" * 1000,
        "items": [item],
        "vehicles": [{"padron": "1", "performed_on": today.isoformat(), "odometer_km": 10000}],
    }
    for changes in (
        {
            "vehicles": [
                {**body["vehicles"][0], "performed_on": (today + timedelta(days=1)).isoformat()}
            ]
        },
        {"items": [{**item, "notes": "x" * 1000}]},
    ):
        assert request("POST", BASE, json={**body, **changes}).status_code == 422
    saved = request("POST", BASE, json=body)
    assert saved.status_code == 201, saved.text
    assert saved.json()["already_saved"] is False
    row = saved.json()["items"][0]
    assert (row["component"], row["system"]) == (ITEM["component"], ITEM["system"])
    assert row["notes"] == body["notes"] + "\n" + item["notes"]


def test_frequency_preview_prefers_exact_operational_or_plan_evidence(db, monkeypatch):
    selected = ("ACEITE MOTOR", "MOTOR")
    plan = SimpleNamespace(
        effective_component=selected[0],
        effective_system=selected[1],
        plan_usages=[
            SimpleNamespace(family="QA", frequency_km=15000, activity_types=("CAMBIO",)),
            SimpleNamespace(family="QA", frequency_km=8000, activity_types=("INSPECCIÓN",)),
            SimpleNamespace(family="OTRA", frequency_km=12000, activity_types=("CAMBIO",)),
        ],
    )
    catalog = {
        "OIL15": plan,
        "OIL10": SimpleNamespace(
            **{
                **vars(plan),
                "plan_usages": [
                    SimpleNamespace(family="QA", frequency_km=10000, activity_types=("CAMBIO",))
                ],
            }
        ),
        "OTHER": SimpleNamespace(**{**vars(plan), "effective_component": "AJENO"}),
    }
    technical = {"1": {"fields": {"family": {"value": "QA"}}}}
    current = {("1", "OIL15"): (24000, "Excepción técnica")}
    sheet = {
        "components": [
            {
                "component": selected[0],
                "system": selected[1],
                "progress": {
                    "frequency_km": 20000,
                    "evidence": {"codes": ["OIL15", "OTHER", "ARCHIVADO"]},
                },
            }
        ]
    }
    monkeypatch.setattr(
        interventions,
        "_frequency_context",
        lambda *args: (None, catalog, technical, current, {"1": sheet}),
    )
    path = BASE + "/frecuencias"
    params = {"component": selected[0], "system": selected[1], "padron": "1"}
    without_code = request("GET", path, params=params)
    assert without_code.status_code == 200, without_code.text
    assert without_code.json()["items"][0]["new_km"] == 24000
    current.clear()
    assert request("GET", path, params=params).json()["items"][0]["new_km"] == 20000
    explicit = request("GET", path, params={**params, "code": "OIL15"})
    assert explicit.status_code == 200, explicit.text
    assert explicit.json()["items"][0]["new_km"] == 15000
    empty = request("GET", path, params={**params, "component": ""})
    assert empty.status_code == 422, empty.text
    assert empty.json()["detail"][0]["loc"] == ["query", "component"]


def test_quantity_rejects_invalid_counts_without_saving(db):
    body = {
        "name": "Cantidad QA",
        "items": [{**ITEM, "quantity": 0}],
    }
    for invalid in [0, -1, 1.5, 1_000_001]:
        body["items"][0]["quantity"] = invalid
        assert request("POST", BASE + "/campanas", json=body).status_code == 422
    assert request("GET", BASE + "/campanas").json() == []


def test_unassigned_system_previews_missing_frequency_and_accepts_explicit_life(db):
    factory, _, batch = db
    with factory() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Maestro",
                source_row_number=901,
                payload={
                    "Codigo Producto": "CLAMP",
                    "Componente Controlado": "ABRAZADERA DE MUELLE",
                    "Sistema": "",
                    "Activo en Ficha": "SI",
                },
            )
        )
        session.commit()
    scope = {"component": "ABRAZADERA DE MUELLE", "system": ""}
    preview = request("GET", BASE + "/frecuencias", params={**scope, "padron": ["1"]})
    assert preview.status_code == 200, preview.text
    assert preview.json()["items"] == [
        {"padron": "1", "base_frequency_km": None, "new_km": None, "repair_km": None}
    ]
    assert (
        request(
            "GET", BASE + "/frecuencias", params={**scope, "system": "MOTOR", "padron": ["1"]}
        ).status_code
        == 422
    )
    body = {
        "request_id": str(uuid4()),
        "items": [{**scope, "condition": "new", "life_km": 25000}],
        "vehicles": [{"padron": "1", "performed_on": "2026-10-01", "odometer_km": 10000}],
    }
    saved = request("POST", BASE, json=body)
    assert saved.status_code == 201, saved.text
    assert saved.json()["items"][0]["life_km"] == 25000
    assert saved.json()["items"][0]["system"] == ""


def test_retired_family_frequency_writes_are_rejected_without_mutation(db):
    from allin_persistence import ComponentWorkspaceSettings

    factory, _, _ = db
    path = "/preventivos/componentes/mesa/configuracion"
    scope = {"component": "ACEITE MOTOR", "system": "MOTOR"}
    created = request("PATCH", path, json={**scope, "action": "frequency", "frequency_km": 15000})
    assert created.status_code == 200, created.text
    with factory() as session:
        row = session.scalar(select(ComponentWorkspaceSettings))
        row.family_frequencies = {"MISMA FAMILIA": {"OIL15": 12000, "OIL10": 12000, "OTHER": None}}
        row.version += 1
        version = row.version
        session.commit()
    body = {
        **scope,
        "action": "family_frequency",
        "family": "MISMA FAMILIA",
        "codes": ["OIL15", "OIL10"],
        "frequency_km": 9000,
        "expected_version": version,
    }
    rejected = request("PATCH", path, json=body)
    assert rejected.status_code == 422
    assert request("PATCH", path, json={**body, "inherit": True}).status_code == 422
    with factory() as session:
        row = session.scalar(select(ComponentWorkspaceSettings))
        assert row.version == version
        assert row.family_frequencies["MISMA FAMILIA"]["OIL15"] == 12000
        assert row.default_frequency_km == 15000
    current = request("GET", path, params=scope)
    assert current.status_code == 200
    assert current.json()["settings"]["family_frequencies"] == {}
