from datetime import UTC, datetime
from uuid import uuid4

import pytest
from allin_persistence import CalculationRun, DerivedProjectionSnapshot
from test_compatibility_api import db as db
from test_compatibility_api import request

DEMAND = "/proyeccion/preventiva/demanda"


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
                    payload={"demand": demand},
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
