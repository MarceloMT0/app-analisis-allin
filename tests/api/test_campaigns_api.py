from datetime import date
from uuid import UUID, uuid4

from allin_persistence import AuditEvent, ImportedSourceRow, RecalculationJob
from allin_persistence.interventions import ComponentCampaign, ComponentIntervention
from sqlalchemy import func, select
from test_compatibility_api import db as db
from test_compatibility_api import request
from test_interventions_api import BASE, ITEM, setup


def test_campaign_readers_page_filter_and_preserve_exact_history_without_writes(db):
    factory, _, batch = db
    setup(factory, batch)
    created = request("POST", BASE + "/campanas", json={"name": "Campaña 00", "items": [ITEM]})
    assert created.status_code == 201, created.text
    campaign = created.json()
    actor, identity = UUID(campaign["updated_by"]), UUID(campaign["id"])
    other = uuid4()
    with factory() as session:
        # More than one page of campaigns and buses, without an inferred fleet roster.
        for i in range(1, 30):
            session.add(
                ComponentCampaign(
                    id=other if i == 1 else uuid4(),
                    name=f"Campaña {i:02}",
                    notes="FILTRO QA",
                    items=[ITEM],
                    updated_by=actor,
                )
            )

        def work(padron, **changes):
            return ComponentIntervention(
                **{
                    "request_id": uuid4(),
                    "request_signature": "0" * 64,
                    "campaign_id": identity,
                    "campaign_name": campaign["name"],
                    "padron": padron,
                    **ITEM,
                    "code": "OIL15",
                    "quantity": 1,
                    "performed_on": date(2026, 10, 1),
                    "odometer_km": 10000,
                    "life_km": 7500,
                    "is_active": True,
                    "updated_by": actor,
                    **changes,
                }
            )

        for i in range(30):
            session.add(work(f"{i:03}", is_active=i != 29))
        session.add(work("000", condition="new"))  # Wrong work type cannot cover repair.
        session.add(work("000", system=""))  # Empty system is exact, not wildcard.
        session.add(work("000", performed_on=date(2026, 10, 2)))
        session.add(work("000", performed_on=date(2026, 10, 3), is_active=False))
        session.add(work("000", campaign_id=other, campaign_name="Otra"))
        session.add(work("000", campaign_id=None, campaign_name=""))
        session.commit()
        models = (
            ComponentCampaign,
            ComponentIntervention,
            AuditEvent,
            RecalculationJob,
            ImportedSourceRow,
        )
        before = [session.scalar(select(func.count()).select_from(model)) for model in models]
    listing = request("GET", BASE + "/campanas/lista").json()
    assert listing["total"] == 30 and len(listing["items"]) == 25
    first = listing["items"][0]
    assert first["bus_total"] == 30 and first["active_records"] == 32
    second = request("GET", BASE + "/campanas/lista", params={"offset": 25}).json()
    assert len(second["items"]) == 5
    assert not ({r["id"] for r in listing["items"]} & {r["id"] for r in second["items"]})
    assert (
        request("GET", BASE + "/campanas/lista", params={"query": "*filtro*QA*"}).json()["total"]
        == 29
    )
    detail = request("GET", BASE + "/campanas/" + str(identity)).json()
    assert detail["bus_total"] == 30 and detail["active_records"] == 32
    buses_path = BASE + "/campanas/" + str(identity) + "/buses"
    buses = request("GET", buses_path).json()
    assert buses["total"] == 30 and len(buses["items"]) == 25
    bus = request("GET", buses_path + "/000").json()
    assert bus["components_with_record"] == 1 and bus["active_records"] == 4
    assert bus["coverage"][0]["record"]["performed_on"] == "2026-10-02"
    assert bus["coverage"][0]["record"]["quantity"] == 1
    last = request("GET", buses_path, params={"offset": 25}).json()
    assert len(last["items"]) == 5 and last["items"][-1]["components_without_record"] == 1
    assert request("GET", buses_path, params={"query": "*29"}).json()["total"] == 1
    assert request("GET", buses_path + "/UNKNOWN").status_code == 404
    history = request("GET", BASE, params={"campaign_id": str(identity), "padron": "000"}).json()
    assert history["total"] == 5
    assert all(row["campaign_id"] == str(identity) for row in history["items"])
    assert (
        request("GET", BASE, params={"campaign_id": str(identity), "status": "voided"}).json()[
            "total"
        ]
        == 2
    )
    # Compatibility: classic reader still returns the original array contract.
    assert len(request("GET", BASE + "/campanas").json()) == 30
    with factory() as session:
        assert [
            session.scalar(select(func.count()).select_from(model)) for model in models
        ] == before


def test_campaign_empty_validation_and_definition_changes_leave_history_unchanged(db):
    factory, _, batch = db
    setup(factory, batch)
    created = request("POST", BASE + "/campanas", json={"name": "QA", "items": [ITEM]}).json()
    path = BASE + "/campanas/" + created["id"]
    assert request("GET", path).json()["active_records"] == 0
    assert request("GET", path + "/buses").json()["items"] == []
    saved = request(
        "POST",
        BASE,
        json={
            "request_id": str(uuid4()),
            "campaign_id": created["id"],
            "campaign_version": 1,
            "vehicles": [{"padron": "1", "performed_on": "2026-10-01", "odometer_km": 10000}],
        },
    )
    assert saved.status_code == 201, saved.text
    old_record = saved.json()["items"][0]
    changed = request(
        "PUT",
        path,
        json={
            "name": "Nueva definición",
            "expected_version": 1,
            "items": [{**ITEM, "condition": "new", "quantity": 2}],
        },
    )
    assert changed.status_code == 200, changed.text
    current = request("GET", path + "/buses/1").json()
    assert current["components_without_record"] == 1
    assert current["active_records"] == 1
    history = request("GET", BASE, params={"campaign_id": created["id"]}).json()
    assert history["items"][0] == old_record
    assert request("GET", BASE + "/campanas/" + str(uuid4())).status_code == 404
    assert request("GET", BASE + "/campanas/not-a-uuid").status_code == 422
    assert request("GET", path + "/buses", params={"offset": -1}).status_code == 422
    assert request("GET", BASE, params={"campaign_id": "broken"}).status_code == 422
    assert request("GET", BASE, params={"campaign_id": str(uuid4())}).status_code == 404
