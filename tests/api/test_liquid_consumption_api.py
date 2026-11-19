from datetime import UTC, date, datetime, timedelta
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
from sqlalchemy import event, update
from test_compatibility_api import db as db
from test_compatibility_api import request

PREFIX = "/ficha/consumo-liquidos"
KEY = "ACEITE MOTOR\0MOTOR"


def setup(factory, batch):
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
        facts = {
            "coverage_start": date(2026, 1, 1),
            "coverage_end": date(2026, 10, 28),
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
                    "day": date(2026, 10, 22) + timedelta(days=d),
                    "distance_km": 2500,
                    "invalid_count": 0,
                }
                for i in range(1, 5)
                for d in range(7)
            ],
            "quantities": [
                {
                    "liquid_key": KEY,
                    "padron": "1",
                    "day": date(2026, 10, 28),
                    "unit": "GLN",
                    "quantity": 7,
                    "issue": "",
                }
            ],
            "evidence": [
                {
                    "liquid_key": KEY,
                    "padron": "1",
                    "day": date(2026, 10, 28),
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


def test_options_support_fixed_publication_and_reject_invalid_pins(db):
    factory, _, batch = db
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
