from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from allin_persistence import CalculationRun, DerivedProjectionSnapshot
from sqlalchemy import select
from test_compatibility_api import db as db
from test_compatibility_api import request

DEMAND = "/proyeccion/preventiva/demanda"
VEHICLES = "/proyeccion/preventiva/vehiculos"


@pytest.fixture
def historical_demand(db):
    factory, _, batch = db

    def product(code, component, description=None):
        item = {
            "code": code,
            "component": component,
            "unit": "UND",
            "quantity": 1,
            "events": 1,
            "known_cost": 0,
            "missing_price_events": 1,
        }
        if description is not None:
            item["description"] = description
        return item

    products = [
        product("Q-01", "FILTRO *"),
        product("Q-02", "FILTRO", "Ácido hidráulico"),
        product("Q-03", "ÁCIDO MOTOR"),
        product("ÁC-04", "BOMBA"),
    ]
    products[1]["unresolved_code_events"] = 1
    cutoff = "2026-02-01"

    def vehicle(padron, family, within_horizon, issues, *codes):
        return {
            "padron": padron,
            "family": family,
            "maintenance_type": "MP1",
            "target_odometer_km": 40000,
            "remaining_km": 1000,
            "last_reading_date": cutoff,
            "daily_average_km": 100,
            "projected_date": "2026-02-11",
            "within_horizon": within_horizon,
            "issues": list(issues),
            "lines": [
                {
                    "padron": padron,
                    "family": family,
                    "maintenance_type": "MP1",
                    "projected_date": "2026-02-11",
                    "original_code": code,
                    "code": code,
                    "component": "FILTRO",
                    "system": "",
                    "description": code,
                    "quantity": 1,
                    "unit": "UND",
                    "reference_price": None,
                    "currency": "",
                    "estimated_cost": None,
                    "issues": [],
                }
                for code in codes
            ],
        }

    vehicles = [
        vehicle("800", "QA", True, [], "Q-01", "Q-02", "Q-03"),
        vehicle("801", "QA", True, ["Revisar fecha"]),
        vehicle("802", "OTRA", False, []),
        vehicle("813", "OTRA", True, []),
    ]
    published_at = datetime(2026, 2, 2, tzinfo=UTC)
    historical = uuid4()
    current = uuid4()
    with factory.begin() as session:
        for run_id, published in (
            (historical, published_at),
            (current, datetime(2026, 3, 2, tzinfo=UTC)),
        ):
            session.add(
                CalculationRun(
                    id=run_id,
                    batch_id=batch,
                    calculation_type="preventive_status",
                    status="published",
                    rules_version="qa",
                    started_at=datetime(2026, 2, 1, tzinfo=UTC),
                    operations_cutoff_at=published,
                    published_at=published,
                )
            )
        session.flush()
        for run_id, horizon, demand in (
            (historical, 90, products),
            (historical, 30, [product("ÁC-SHORT", "FILTRO")]),
            (current, 90, [product("ÁC-CURRENT", "BOMBA")]),
        ):
            session.add(
                DerivedProjectionSnapshot(
                    calculation_run_id=run_id,
                    batch_id=batch,
                    horizon_days=horizon,
                    payload={
                        "rules_version": "qa",
                        "cutoff_date": cutoff,
                        "horizon_days": horizon,
                        "demand": demand,
                        "vehicles": vehicles,
                    },
                )
            )
    return str(historical), published_at


def test_legacy_demand_pins_the_ninety_day_snapshot_of_the_requested_publication(
    historical_demand,
):
    run_id, published_at = historical_demand
    params = {"calculation_id": run_id, "offset": 1, "limit": 1}
    response = request("GET", DEMAND, params=params)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert [item["code"] for item in payload["items"]] == ["Q-02"]
    assert (payload["total"], payload["offset"], payload["limit"]) == (4, 1, 1)
    assert payload["calculation_id"] == run_id
    assert datetime.fromisoformat(payload["calculated_at"]).replace(tzinfo=UTC) == published_at

    response = request("GET", DEMAND, params={**params, "period_days": 30})
    assert response.status_code == 409, response.text


@pytest.mark.parametrize(
    ("query", "offset", "expected_codes", "total"),
    [
        ("  ác* ", 0, ["Q-02", "Q-03", "ÁC-04"], 3),
        ("ác*", 1, ["Q-03", "ÁC-04"], 3),
        ("~*", 0, ["Q-01"], 1),
        ("motor", 0, ["Q-03"], 1),
        ("nada", 0, [], 0),
    ],
)
def test_legacy_demand_applies_product_search_before_paging(
    historical_demand, query, offset, expected_codes, total
):
    run_id, _ = historical_demand
    response = request(
        "GET", DEMAND, params={"calculation_id": run_id, "query": query, "offset": offset}
    )
    assert response.status_code == 200, response.text
    assert [item["code"] for item in response.json()["items"]] == expected_codes
    assert response.json()["total"] == total


def test_legacy_summary_accepts_demand_rows_before_unresolved_counts_were_stored(historical_demand):
    run_id, _ = historical_demand
    result = request("GET", "/proyeccion/preventiva/resumen", params={"calculation_id": run_id})
    assert result.status_code == 200, result.text
    summary = result.json()
    assert summary["calculation_id"] == run_id
    assert summary["families"] == ["OTRA", "QA"]
    assert summary["upcoming_count"] == 2 and summary["review_count"] == 1
    assert summary["demand_count"] == 4 and summary["unresolved_code_events"] == 1


def test_legacy_vehicle_filters_and_detail_pages_share_the_pinned_snapshot(historical_demand):
    run_id, _ = historical_demand
    params = {"calculation_id": run_id}
    for filters, expected in (
        ({}, ["800", "813"]),
        ({"view": "review"}, ["801"]),
        ({"query": "8*3"}, ["813"]),
        ({"family": "QA"}, ["800"]),
        ({"offset": 1, "limit": 1}, ["813"]),
    ):
        result = request("GET", VEHICLES, params={**params, **filters})
        assert result.status_code == 200, result.text
        assert [row["padron"] for row in result.json()["items"]] == expected

    page = request("GET", VEHICLES + "/800", params={**params, "offset": 1, "limit": 1})
    assert page.status_code == 200, page.text
    assert page.json()["vehicle"]["padron"] == "800"
    assert page.json()["total"] == 3 and [row["code"] for row in page.json()["items"]] == ["Q-02"]
    assert request("GET", VEHICLES + "/899", params=params).status_code == 404


def test_legacy_publication_has_no_prepared_unresolved_detail(historical_demand, db):
    run_id, _ = historical_demand
    response = request("GET", DEMAND + "/por-resolver", params={"calculation_id": run_id})
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 0 and response.json()["items"] == []

    factory, _, _ = db
    with factory.begin() as session:
        snapshot = session.scalar(
            select(DerivedProjectionSnapshot).where(
                DerivedProjectionSnapshot.calculation_run_id == UUID(run_id),
                DerivedProjectionSnapshot.horizon_days == 90,
            )
        )
        snapshot.payload = {"demand": snapshot.payload["demand"]}
    needs = request(
        "GET",
        DEMAND + "/necesidades",
        params={"calculation_id": run_id, "code": "Q-01", "unit": "UND"},
    )
    assert needs.status_code == 200, needs.text
    assert needs.json()["items"] == [] and needs.json()["total"] == 0
