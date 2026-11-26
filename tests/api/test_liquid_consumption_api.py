from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from allin_persistence import CalculationRun
from allin_persistence.liquid_consumption import liquid_id, publish_facts
from allin_persistence.liquid_models import (
    LiquidDailyDistance,
    LiquidDailyQuantity,
    LiquidOutputEvidence,
)
from allin_persistence.performance_models import CalculationProductReference, PublishedQueryData
from sqlalchemy import delete, event, select, update
from test_compatibility_api import db as db
from test_compatibility_api import request

PREFIX = "/ficha/consumo-liquidos"
KEY = "ACEITE MOTOR\0MOTOR"


def setup(factory, batch, *, first_day=date(2026, 1, 1), last_day=date(2026, 10, 28)):
    with factory() as session:
        now = datetime.now(UTC)
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="test",
            operations_cutoff_at=now,
            published_at=now,
        )
        session.add(run)
        session.flush()
        recent_days = min(7, (last_day - first_day).days + 1)
        facts = {
            "coverage_start": first_day,
            "coverage_end": last_day,
            "liquids": {
                KEY: {
                    "component": "ACEITE MOTOR",
                    "system": "MOTOR",
                    "vehicles": {
                        str(i): {
                            "padron": str(i),
                            "family": "A" if i < 3 else "B",
                            "minimum_peers": 2,
                            "units": ["GLN"],
                        }
                        for i in range(1, 5)
                    },
                }
            },
            "distances": [
                {
                    "padron": str(i),
                    "day": last_day - timedelta(days=offset),
                    "distance_km": 2500,
                    "invalid_count": 0,
                }
                for i in range(1, 5)
                for offset in range(recent_days - 1, -1, -1)
            ],
            "quantities": [
                {
                    "liquid_key": KEY,
                    "padron": "1",
                    "day": last_day,
                    "unit": "GLN",
                    "quantity": 7,
                    "issue": "",
                }
            ],
            "evidence": [
                {
                    "liquid_key": KEY,
                    "padron": "1",
                    "day": last_day,
                    "unit": "GLN",
                    "quantity": 7,
                    "source_row": 2,
                    "payload": {
                        "work_order": "OT1",
                        "code": "OIL",
                        "description": "ERP OIL",
                        "issue": "",
                    },
                }
            ],
        }
        publish_facts(session, run.id, facts)
        session.commit()
        return run.id


@pytest.mark.parametrize(
    ("last_day", "first_recent"),
    [
        (date(1, 1, 3), "0001-01-01"),
        (date(2026, 10, 28), "2026-10-22"),
        (date.max, "9999-12-25"),
    ],
)
def test_recent_liquid_reader_respects_the_representable_calendar(db, last_day, first_recent):
    factory, _, batch = db
    run = setup(factory, batch, first_day=date(last_day.year, 1, 1), last_day=last_day)
    response = request(
        "GET",
        PREFIX + "/recientes/padrones/1",
        params={"calculation_id": str(run), "liquid_id": liquid_id(KEY), "days": "7"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["date_from"] == first_recent and result["date_to"] == last_day.isoformat()
    assert result["items"][0]["day"] == first_recent
    assert result["items"][-1]["day"] == last_day.isoformat()
    assert result["total"]["quantity"] == 7


@pytest.mark.parametrize(
    ("last_day", "starts"),
    [
        (date(1, 1, 3), ["0001-01-01"]),
        (date(2026, 10, 28), ["2026-08-01", "2026-09-01", "2026-10-01"]),
        (date.max, ["9999-10-01", "9999-11-01", "9999-12-01"]),
    ],
)
def test_monthly_liquid_reader_respects_the_representable_calendar(db, last_day, starts):
    factory, _, batch = db
    run = setup(factory, batch, first_day=date(last_day.year, 1, 1), last_day=last_day)
    response = request(
        "GET",
        PREFIX + "/padrones/1",
        params={
            "calculation_id": str(run),
            "liquid_id": liquid_id(KEY),
            "date_to": str(last_day),
            "months": 3,
        },
    )

    assert response.status_code == 200
    items = response.json()["items"]
    assert [item["date_from"] for item in items] == starts
    assert items[-1]["date_to"] == last_day.isoformat()
    assert items[-1]["consumption"]["quantity"] == 7


def test_liquid_distance_read_can_expand_into_the_first_calendar_month(db):
    factory, _, batch = db
    last_day = date(1, 7, 5)
    run = setup(factory, batch, first_day=date.min, last_day=last_day)
    with factory.begin() as session:
        session.execute(
            update(LiquidDailyDistance)
            .where(LiquidDailyDistance.calculation_run_id == run)
            .values(distance_km=1)
        )

    response = request(
        "GET",
        PREFIX + "/ranking",
        params={
            "calculation_id": str(run),
            "liquid_id": liquid_id(KEY),
            "date_to": str(last_day),
            "view": "review",
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["date_to"] == last_day.isoformat()
    assert result["review_count"] == 4
    assert {row["distance_km"] for row in result["items"]} == {7}
    assert all(row["issues"] == ["Historial inferior a 15.000 km"] for row in result["items"])


def test_period_queries_references_pagination_and_provenance(db):
    factory, _, batch = db
    run = setup(factory, batch)
    statements = []
    engine = factory.kw["bind"]

    def record(conn, cursor, statement, parameters, context, many):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        options = request("GET", PREFIX + "/opciones").json()
        assert options["available"]
        assert "vehicles" not in options["liquids"][0]
        p = {
            "calculation_id": str(run),
            "liquid_id": liquid_id(KEY),
            "unit": "GLN",
            "date_to": "2026-10-28",
        }
        response = request("GET", PREFIX + "/ranking", params={**p, "limit": 1})
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["date_from"] == "2026-10-23"
        assert body["total"] == 4
        row = body["items"][0]
        assert row["rate_per_15000_km"] == 7
        assert row["family_rate"]["value"] is None
        assert row["fleet_rate"]["value"] == 0
        filtered = request("GET", PREFIX + "/ranking", params={**p, "family": "A"}).json()
        assert filtered["total"] == 2
        assert filtered["items"][0] == row
        history = request("GET", PREFIX + "/padrones/1", params=p)
        assert history.status_code == 200, history.text
        assert len(history.json()["items"]) == 6
        assert history.json()["items"][-1]["partial"]
        for months in (3, 6, 12):
            response = request("GET", PREFIX + "/padrones/1", params={**p, "months": months})
            assert response.status_code == 200, response.text
            assert len(response.json()["items"]) == months
        assert request("GET", PREFIX + "/padrones/1", params={**p, "months": 4}).status_code == 422
        evidence = request(
            "GET", PREFIX + "/padrones/1/salidas", params={**p, "date_from": "2026-10-22"}
        )
        assert evidence.json()["items"][0]["description"] == "ERP OIL"
        assert body["reference_statistic"] == "mean"
        assert row["distance_km"] == 15000
        assert (
            request("GET", PREFIX + "/ranking", params={**p, "date_to": "2026-11-01"}).status_code
            == 422
        )
        assert request("GET", PREFIX + "/ranking", params={**p, "unit": "LTR"}).status_code == 422
        assert (
            request(
                "GET", PREFIX + "/ranking", params={**p, "calculation_id": str(uuid4())}
            ).status_code
            == 404
        )
        assert not any("import_source_rows" in s.lower() for s in statements)
    finally:
        event.remove(engine, "before_cursor_execute", record)


def test_month_without_distance_marks_history_without_overwriting_window(db):
    factory, _, batch = db
    run = setup(factory, batch)
    with factory.begin() as session:
        session.add_all(
            [
                LiquidDailyDistance(
                    calculation_run_id=run,
                    padron="1",
                    day=day,
                    distance_km=km,
                    invalid_count=invalid,
                )
                for day, km, invalid in [
                    (date(2026, 7, 26), 15000, 0),
                    (date(2026, 8, 15), 0, 0),
                    (date(2026, 9, 2), 0, 1),
                ]
            ]
        )
        session.add(
            LiquidDailyQuantity(
                calculation_run_id=run,
                liquid_id=liquid_id(KEY),
                padron="1",
                day=date(2026, 7, 27),
                unit="GLN",
                quantity=5,
                issue="",
            )
        )
    params = {"calculation_id": str(run), "liquid_id": liquid_id(KEY), "date_to": "2026-10-28"}
    response = request("GET", PREFIX + "/padrones/1", params=params)
    assert response.status_code == 200, response.text
    months = {item["date_from"]: item for item in response.json()["items"]}
    assert months["2026-06-01"]["no_distance_in_month"]
    assert not months["2026-07-01"]["no_distance_in_month"]
    august = months["2026-08-01"]
    assert august["no_distance_in_month"]
    assert august["consumption"]["rate_per_15000_km"] == 5
    september = months["2026-09-01"]
    assert not september["no_distance_in_month"]
    assert september["consumption"]["rate_per_15000_km"] is None
    assert not months["2026-10-01"]["no_distance_in_month"]


def test_ranking_requires_positive_distance_in_current_or_previous_month(db):
    factory, _, batch = db
    run = setup(factory, batch)
    with factory.begin() as session:
        session.execute(
            delete(LiquidDailyDistance).where(
                LiquidDailyDistance.calculation_run_id == run,
                LiquidDailyDistance.padron.in_(["1", "2"]),
            )
        )
        session.add_all(
            [
                LiquidDailyDistance(
                    calculation_run_id=run,
                    padron=padron,
                    day=day,
                    distance_km=15000,
                    invalid_count=0,
                )
                for padron, day in [("1", date(2026, 8, 31)), ("2", date(2026, 9, 1))]
            ]
        )
        session.execute(
            update(LiquidDailyQuantity)
            .where(LiquidDailyQuantity.calculation_run_id == run, LiquidDailyQuantity.padron == "1")
            .values(day=date(2026, 8, 31))
        )
        session.execute(
            update(LiquidDailyDistance)
            .where(
                LiquidDailyDistance.calculation_run_id == run,
                LiquidDailyDistance.padron == "4",
                LiquidDailyDistance.day == date(2026, 10, 28),
            )
            .values(distance_km=0, invalid_count=1)
        )

    params = {"calculation_id": str(run), "liquid_id": liquid_id(KEY), "date_to": "2026-10-28"}
    response = request("GET", PREFIX + "/ranking", params=params)
    assert response.status_code == 200, response.text
    ranking = response.json()
    assert ranking["activity_from"] == "2026-09-01"
    assert (ranking["comparable_count"], ranking["review_count"], ranking["total"]) == (2, 1, 2)
    assert [(row["padron"], row["rank"]) for row in ranking["items"]] == [("2", 1), ("3", 2)]
    assert ranking["items"][0]["fleet_rate"]["value"] == 3.5
    assert request("GET", PREFIX + "/ranking", params={**params, "query": "1"}).json()["total"] == 0
    review = request("GET", PREFIX + "/ranking", params={**params, "view": "review"}).json()
    assert [row["padron"] for row in review["items"]] == ["4"]

    historical = request(
        "GET", PREFIX + "/ranking", params={**params, "date_to": "2026-09-01"}
    ).json()
    assert historical["activity_from"] == "2026-08-01"
    assert historical["items"][0]["padron"] == "1"
    assert historical["items"][0]["rate_per_15000_km"] == 7


def test_search_filters_before_counts_and_pages_without_changing_peer_values(db):
    factory, _, batch = db
    run = setup(factory, batch)
    params = {"calculation_id": str(run), "liquid_id": liquid_id(KEY), "date_to": "2026-10-28"}
    original = request("GET", PREFIX + "/ranking", params=params).json()
    row = next(item for item in original["items"] if item["padron"] == "1")
    found = request(
        "GET", PREFIX + "/ranking", params={**params, "query": "*1*", "limit": 1}
    ).json()
    assert found["total"] == found["comparable_count"] == 1
    assert found["items"] == [row]
    joined = request("GET", PREFIX + "/ranking", params={**params, "query": "1 A"}).json()
    assert joined["items"] == [row]
    assert (
        request("GET", PREFIX + "/ranking", params={**params, "query": "*1*", "offset": 1}).json()[
            "items"
        ]
        == []
    )
    family = request("GET", PREFIX + "/ranking", params={**params, "query": "b", "limit": 1}).json()
    assert family["total"] == 2 and len(family["items"]) == 1
    assert family["items"][0] in original["items"]
    assert (
        request(
            "GET", PREFIX + "/ranking", params={**params, "query": "*1*", "family": "B"}
        ).json()["total"]
        == 0
    )
    assert (
        request("GET", PREFIX + "/ranking", params={**params, "query": "x" * 101}).status_code
        == 422
    )


@pytest.mark.parametrize("boundary", ["coverage_start", "coverage_end"])
def test_selected_liquid_requires_both_published_coverage_dates(db, boundary):
    factory, _, batch = db
    run = setup(factory, batch)
    with factory.begin() as session:
        marker = session.scalar(
            select(PublishedQueryData).where(
                PublishedQueryData.calculation_run_id == run,
                PublishedQueryData.kind == "liquid-consumption-ready",
            )
        )
        marker.payload = {**marker.payload, boundary: None}
    response = request(
        "GET",
        PREFIX + "/ranking",
        params={"calculation_id": str(run), "liquid_id": liquid_id(KEY), "date_to": "2026-10-28"},
    )
    assert response.status_code == 503, response.text
    assert "cobertura conjunta" in response.json()["detail"]


def test_liquid_month_and_evidence_use_inclusive_coverage_and_exact_padron(db):
    factory, _, batch = db
    run = setup(factory, batch, first_day=date(2026, 8, 1), last_day=date(2026, 10, 31))
    with factory.begin() as session:
        row = session.scalar(
            select(LiquidOutputEvidence).where(LiquidOutputEvidence.calculation_run_id == run)
        )
        row.payload = {**row.payload, "issue": "Cantidad indicada en el registro"}
    params = {"calculation_id": str(run), "liquid_id": liquid_id(KEY), "date_to": "2026-10-31"}
    result = request("GET", PREFIX + "/padrones/1", params={**params, "months": 3})
    assert result.status_code == 200, result.text
    months = result.json()["items"]
    assert months[0]["date_from"] == "2026-08-01"
    assert months[0]["no_distance_in_month"] is True
    assert months[-1]["partial"] is False
    assert request("GET", PREFIX + "/padrones/9", params=params).status_code == 404

    evidence_params = {**params, "date_from": "2026-10-31"}
    evidence = request("GET", PREFIX + "/padrones/1/salidas", params=evidence_params)
    assert evidence.status_code == 200, evidence.text
    assert [item["issue"] for item in evidence.json()["items"]] == [
        "Cantidad indicada en el registro"
    ]
    assert request("GET", PREFIX + "/padrones/9/salidas", params=evidence_params).status_code == 404


def test_recent_calendar_outputs_keep_zeros_and_exclude_uncertain_peers(db):
    factory, _, batch = db
    run = setup(factory, batch)
    liquid = liquid_id(KEY)
    last = date(2026, 10, 28)
    with factory.begin() as session:
        session.execute(
            update(LiquidDailyDistance)
            .where(
                LiquidDailyDistance.calculation_run_id == run,
                LiquidDailyDistance.day == last,
                LiquidDailyDistance.padron != "1",
            )
            .values(distance_km=1500)
        )
        metadata = session.scalar(
            select(PublishedQueryData).where(PublishedQueryData.calculation_run_id == run)
        )
        payload = deepcopy(metadata.payload)
        vehicles = payload["liquids"][0]["vehicles"]
        for vehicle in vehicles:
            vehicle["family"] = "A"
        vehicles.append({"padron": "5", "family": "B", "units": ["GLN"], "minimum_peers": 2})
        metadata.payload = payload
        session.add_all(
            LiquidDailyQuantity(
                calculation_run_id=run,
                liquid_id=liquid,
                padron=bus,
                day=day,
                unit=unit,
                quantity=amount,
                issue=issue,
            )
            for bus, day, unit, amount, issue in (
                ("2", last, "LTR", Decimal("3.785412"), ""),
                ("3", last, "GLN", 2, ""),
                ("4", last - timedelta(days=1), "UN", 3, "Unidad no convertible"),
            )
        )
    params = {"calculation_id": str(run), "liquid_id": liquid}
    path = PREFIX + "/recientes/padrones"
    assert request("GET", path, params=params).json()[-1] == {"padron": "5", "family": "B"}
    response = request("GET", path + "/1", params=params)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["date_from"] == "2026-10-15"
    assert len(body["items"]) == 14
    assert body["items"][0]["quantity"] == body["items"][0]["distance_km"] == 0
    previous, current = body["items"][-2:]
    assert current["day"] == "2026-10-28"
    assert current["quantity"] == 7
    assert current["distance_km"] == 2500
    assert current["family_quantity"]["sample_count"] == 3
    assert current["family_quantity"]["value"] == pytest.approx(1)
    assert current["fleet_quantity"]["value"] == pytest.approx(0.75)
    assert previous["family_quantity"]["value"] is None
    assert body["total"]["quantity"] == 7
    assert body["total"]["family_quantity"]["value"] is None
    assert body["total"]["fleet_quantity"]["value"] == pytest.approx(1)
    seven = request("GET", path + "/1", params={**params, "days": "7"}).json()
    assert seven["items"] == body["items"][-7:]
    assert request("GET", path + "/1", params={**params, "days": "30"}).status_code == 422
    assert request("GET", path + "/999", params=params).status_code == 404
    ranking_path = PREFIX + "/recientes/ranking"
    ranking = request("GET", ranking_path, params={**params, "limit": 3}).json()
    assert ranking["date_from"] == body["date_from"] and ranking["date_to"] == body["date_to"]
    assert ranking["total"] == 5
    assert [row["padron"] for row in ranking["items"]] == ["1", "3", "2"]
    assert ranking["items"][0]["quantity"] == body["total"]["quantity"]
    rest = request("GET", ranking_path, params={**params, "offset": 3}).json()["items"]
    assert [(r["padron"], r["quantity"], r["rank"]) for r in rest] == [
        ("5", 0, 4),
        ("4", None, None),
    ]
    filtered = request(
        "GET", ranking_path, params={**params, "query": "*2", "limit": 1, "days": "7"}
    ).json()
    assert filtered["date_from"] == seven["date_from"]
    assert filtered["total"] == 1
    assert filtered["items"] == ranking["items"][2:]


def test_lowest_consumption_is_sorted_before_pagination_without_changing_references(db):
    factory, _, batch = db
    run = setup(factory, batch)
    params = {
        "calculation_id": str(run),
        "liquid_id": liquid_id(KEY),
        "date_to": "2026-10-28",
    }
    default = request("GET", PREFIX + "/ranking", params=params).json()
    low = request("GET", PREFIX + "/ranking", params={**params, "sort": "asc", "limit": 2}).json()
    high = request(
        "GET", PREFIX + "/ranking", params={**params, "sort": "asc", "offset": 2, "limit": 2}
    ).json()
    assert [row["padron"] for row in low["items"]] == ["2", "3"]
    assert [row["padron"] for row in high["items"]] == ["4", "1"]
    assert low["items"] + high["items"] == default["items"][1:] + default["items"][:1]


def test_ranking_and_history_count_missing_day_as_zero_without_losing_outputs(db):
    factory, _, batch = db
    run = setup(factory, batch)
    with factory.begin() as session:
        session.execute(
            delete(LiquidDailyDistance).where(
                LiquidDailyDistance.calculation_run_id == run,
                LiquidDailyDistance.padron == "1",
                LiquidDailyDistance.day == date(2026, 10, 28),
            )
        )
    params = {"calculation_id": str(run), "liquid_id": liquid_id(KEY), "date_to": "2026-10-28"}
    ranking = request("GET", PREFIX + "/ranking", params=params)
    history = request("GET", PREFIX + "/padrones/1", params=params)
    options = request("GET", PREFIX + "/opciones")
    assert all(response.status_code == 200 for response in (ranking, history, options))
    assert {response.json()["window_version"] for response in (ranking, history, options)} == {
        "liquid-last-15000-km-mean-v3"
    }
    row = next(item for item in ranking.json()["items"] if item["padron"] == "1")
    assert row == history.json()["items"][-1]["consumption"]
    assert row["window_start"] == "2026-10-22"
    assert row["window_end"] == "2026-10-28"
    assert row["distance_km"] == 15000
    assert row["rate_per_15000_km"] == 7
    assert row["issues"] == []


def test_options_support_fixed_publication_and_reject_invalid_pins(db):
    factory, _, batch = db
    path = PREFIX + "/opciones"
    initial = request("GET", path).json()
    assert initial["calculation_id"] is None and initial["available"] is False
    original = setup(factory, batch)
    newer = setup(factory, batch)
    response = request("GET", PREFIX + "/opciones", params={"calculation_id": str(original)})
    assert response.status_code == 200 and response.json()["available"]
    assert response.json()["calculation_id"] == str(original)
    assert request("GET", PREFIX + "/opciones").json()["calculation_id"] == str(newer)
    assert (
        request("GET", PREFIX + "/opciones", params={"calculation_id": str(uuid4())}).status_code
        == 404
    )
    assert request("GET", PREFIX + "/opciones", params={"calculation_id": "bad"}).status_code == 422
    with factory.begin() as session:
        marker = session.get(PublishedQueryData, (newer, "liquid-consumption-ready", ""))
        session.delete(marker)
    unavailable = request("GET", path, params={"calculation_id": str(newer)}).json()
    assert unavailable["calculation_id"] == str(newer) and unavailable["available"] is False
    with factory() as session:
        run = session.get(CalculationRun, newer)
        run.calculation_type = "component_compatibility"
        session.commit()
    assert (
        request("GET", PREFIX + "/opciones", params={"calculation_id": str(newer)}).status_code
        == 404
    )


def test_reused_product_old_publication_and_rollback(db):
    factory, _, batch = db
    source = setup(factory, batch)
    with factory() as session:
        original = session.get(CalculationRun, source)
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="test",
            operations_cutoff_at=original.operations_cutoff_at,
            published_at=original.published_at + timedelta(seconds=1),
        )
        session.add(run)
        session.flush()
        session.add(
            CalculationProductReference(
                calculation_run_id=run.id,
                product="liquid_consumption",
                source_run_id=source,
                signature="a" * 64,
            )
        )
        session.commit()
        current = run.id
    p = {
        "calculation_id": str(current),
        "liquid_id": liquid_id(KEY),
        "unit": "GLN",
        "date_to": "2026-10-28",
    }
    assert request("GET", PREFIX + "/ranking", params=p).json()["items"][0]["quantity"] == 7
    p["calculation_id"] = str(source)
    assert request("GET", PREFIX + "/ranking", params=p).status_code == 200
    with factory() as session:
        session.delete(session.get(CalculationProductReference, (current, "liquid_consumption")))
        session.flush()
        session.rollback()
    assert request("GET", PREFIX + "/opciones").json()["available"]


def test_uncertain_daily_bucket_preserves_confirmed_subtotal(db):
    factory, _, batch = db
    run = setup(factory, batch)
    with factory() as session:
        day = session.get(
            LiquidDailyQuantity, (run, liquid_id(KEY), "1", date(2026, 10, 28), "GLN")
        )
        day.quantity = 10
        day.issue = "Cantidad no confirmada"
        session.add(
            LiquidOutputEvidence(
                calculation_run_id=run,
                liquid_id=liquid_id(KEY),
                source_row=3,
                padron="1",
                day=date(2026, 10, 28),
                unit="GLN",
                quantity=3,
                payload={
                    "work_order": "OT2",
                    "code": "OTHER",
                    "description": "Incierto",
                    "issue": "Cantidad no confirmada",
                },
            )
        )
        session.commit()
    p = {
        "calculation_id": str(run),
        "liquid_id": liquid_id(KEY),
        "unit": "GLN",
        "date_to": "2026-10-28",
        "view": "review",
    }
    response = request("GET", PREFIX + "/ranking", params=p)
    assert response.status_code == 200, response.text
    row = response.json()["items"][0]
    assert row["quantity"] == 7
    assert row["rate_per_15000_km"] is None
    assert row["rank"] is None


def test_liters_join_gallons_in_ranking_history_and_evidence(db):
    factory, _, batch = db
    run = setup(factory, batch)
    with factory() as s:
        s.add(
            LiquidDailyQuantity(
                calculation_run_id=run,
                liquid_id=liquid_id(KEY),
                padron="1",
                day=date(2026, 10, 28),
                unit="LTR",
                quantity=3.785412,
                issue="",
            )
        )
        s.add(
            LiquidOutputEvidence(
                calculation_run_id=run,
                liquid_id=liquid_id(KEY),
                source_row=3,
                padron="1",
                day=date(2026, 10, 28),
                unit="LTR",
                quantity=3.785412,
                payload={
                    "work_order": "OT2",
                    "code": "LITERS",
                    "description": "ERP litros",
                    "issue": "",
                },
            )
        )
        s.commit()
    p = {"calculation_id": str(run), "liquid_id": liquid_id(KEY), "date_to": "2026-10-28"}
    r = request("GET", PREFIX + "/ranking", params=p)
    assert r.status_code == 200, r.text
    row = r.json()["items"][0]
    assert row["quantity"] == pytest.approx(8, abs=1e-6)
    assert row["distance_km"] == 15000
    assert row["rate_per_15000_km"] == pytest.approx(8, abs=1e-5)
    e = request(
        "GET", PREFIX + "/padrones/1/salidas", params={**p, "date_from": "2026-10-22"}
    ).json()
    assert e["total"] == 2
    converted = next(x for x in e["items"] if x["original_unit"] == "LTR")
    assert converted["quantity"] == pytest.approx(1, abs=1e-6)
    assert converted["unit"] == "GLN"
    assert converted["original_quantity"] == pytest.approx(3.785412)
    options = request("GET", PREFIX + "/opciones").json()
    assert options["liquids"][0]["units"] == ["GLN"]
    assert options["conversion_version"] == "liquid-volume-us-gallon-v1"


def test_distance_window_can_span_more_than_one_calendar_year(db):
    factory, _, batch = db
    run = setup(factory, batch)
    end = date(2026, 10, 28)
    with factory() as s:
        marker = s.get(PublishedQueryData, (run, "liquid-consumption-ready", ""))
        marker.payload = {
            **marker.payload,
            "coverage_start": (end - timedelta(days=900)).isoformat(),
        }
        s.execute(
            update(LiquidDailyDistance)
            .where(LiquidDailyDistance.calculation_run_id == run, LiquidDailyDistance.padron == "1")
            .values(distance_km=20)
        )
        s.add_all(
            [
                LiquidDailyDistance(
                    calculation_run_id=run,
                    padron="1",
                    day=end - timedelta(days=i),
                    distance_km=20,
                    invalid_count=0,
                )
                for i in range(7, 901)
            ]
        )
        s.commit()
    p = {"calculation_id": str(run), "liquid_id": liquid_id(KEY), "date_to": end.isoformat()}
    response = request("GET", PREFIX + "/ranking", params=p)
    assert response.status_code == 200, response.text
    row = next(r for r in response.json()["items"] if r["padron"] == "1")
    assert row["distance_km"] == 15000
    assert row["window_start"] == (end - timedelta(days=749)).isoformat()
    assert row["quantity"] == 7


def test_shared_distance_index_does_not_read_kilometers_again_for_another_liquid(db):
    factory, _, batch = db
    run = setup(factory, batch)
    with factory() as s:
        marker = s.get(PublishedQueryData, (run, "liquid-consumption-ready", ""))
        other = {**marker.payload["liquids"][0], "id": "other", "component": "OTRO LIQUIDO"}
        marker.payload = {**marker.payload, "liquids": [*marker.payload["liquids"], other]}
        s.commit()
    p = {"calculation_id": str(run), "liquid_id": liquid_id(KEY), "date_to": "2026-10-28"}
    assert request("GET", PREFIX + "/ranking", params=p).status_code == 200
    statements = []

    def record(conn, cursor, statement, parameters, context, many):
        statements.append(statement)

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", record)
    try:
        response = request("GET", PREFIX + "/ranking", params={**p, "liquid_id": "other"})
        assert response.status_code == 200, response.text
        assert response.json()["total"] == 4
        assert not any("derived_liquid_daily_distances" in sql for sql in statements)
    finally:
        event.remove(engine, "before_cursor_execute", record)


def test_failed_partial_index_is_discarded_and_next_read_recovers(db, monkeypatch):
    from allin_api.liquid_distance_cache import DistanceReadCache
    from allin_core.liquid_consumption import DailyDistanceIndex

    factory, _, batch = db
    run = setup(factory, batch)
    cache = DistanceReadCache()
    vehicles = [{"padron": str(i)} for i in range(1, 5)]
    original = DailyDistanceIndex.extend
    calls = 0

    def fail_after_append(index, records):
        nonlocal calls
        original(index, records)
        calls += 1
        if calls == 2:
            raise RuntimeError("Injected interrupted read")

    with monkeypatch.context() as patch:
        patch.setattr(DailyDistanceIndex, "extend", fail_after_append)
        with factory() as s, pytest.raises(RuntimeError, match="interrupted"):
            cache.windows(s, run, vehicles, date(2026, 10, 28), date(2026, 1, 1))
    assert not cache.sources[run].buses
    with factory() as s:
        windows = cache.windows(s, run, vehicles, date(2026, 10, 28), date(2026, 1, 1))
        assert all(w["distance_km"] == 15000 and not w["issues"] for w in windows.values())


def test_simultaneous_cold_reads_share_one_source_load(db):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from allin_api.liquid_distance_cache import DistanceReadCache

    factory, _, batch = db
    run = setup(factory, batch)
    cache = DistanceReadCache()
    vehicles = [{"padron": str(i)} for i in range(1, 5)]
    barrier = Barrier(2)
    statements = []

    def record(conn, cursor, statement, parameters, context, many):
        if "derived_liquid_daily_distances" in statement:
            statements.append(statement)

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", record)

    def read():
        with factory() as s:
            barrier.wait(timeout=10)
            return cache.windows(s, run, vehicles, date(2026, 10, 28), date(2026, 1, 1))

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(read) for _ in range(2)]
            result = [f.result(timeout=15) for f in futures]
        assert result[0] == result[1]
        assert len(statements) == 1
    finally:
        event.remove(engine, "before_cursor_execute", record)


def test_distance_read_evaluates_each_complete_bus_once_per_request(db, monkeypatch):
    from allin_core.liquid_consumption import DailyDistanceIndex
    from allin_persistence.liquid_distance_cache import DistanceReadCache

    factory, _, batch = db
    run = setup(factory, batch)
    cache = DistanceReadCache()
    vehicles = [{"padron": str(i)} for i in range(1, 5)]
    end, coverage_start = date(2026, 10, 28), date(2026, 1, 1)
    original = DailyDistanceIndex.window
    evaluated = []

    def count(index, end, coverage_start):
        evaluated.append(len(index.days))
        return original(index, end, coverage_start)

    monkeypatch.setattr(DailyDistanceIndex, "window", count)
    with factory() as session:
        cold = cache.windows(session, run, vehicles, end, coverage_start)
        cold_count = len(evaluated)
        evaluated.clear()
        warm = cache.windows(session, run, vehicles, end, coverage_start)

    assert cold == warm
    assert all(window["distance_km"] == 15000 for window in warm.values())
    assert (cold_count, len(evaluated)) == (len(vehicles), len(vehicles))
