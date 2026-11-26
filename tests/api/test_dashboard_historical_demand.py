from uuid import uuid4

from allin_contracts.dashboard import CATALOG
from allin_persistence.historical_demand import prepare_historical_demand
from allin_persistence.performance_models import CalculationProductReference
from sqlalchemy import event
from test_analysis_outputs import seed
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/analisis/panel/elemento"


def publish(
    factory,
    identity,
    *,
    count=65,
    quantity="0.2",
    backing_unit="UN",
    partial=False,
    alternate=False,
):
    support = dict(
        kind="support",
        support_id="A",
        family="F",
        component="FILTRO",
        system="",
        unit="UN",
        events=6,
        event_buses=3,
        buses=count,
        observed_buses=[str(i) for i in range(count)],
        months=12,
        start="2025-11-01",
        date="2026-10-31",
        distance="10000",
        quantity="10",
        rate="100",
        median_quantity="1",
        latest="2026-10-30",
        state="Respaldo suficiente",
        origin="Familia · 12 meses",
    )
    needs = [
        dict(
            kind="need",
            support_id="A",
            padron=str(i),
            family="F",
            component="FILTRO",
            system="",
            horizon=h,
            unit="UN",
            code="A.N",
            description="Filtro nuevo",
            expected_quantity=quantity,
            preventive_quantity="0",
            additional_quantity=quantity,
            total_quantity=quantity,
            unit_price="10" if i % 2 else None,
            origin="padron" if i % 2 else "flota",
            future_km="1000",
            months=12,
            preventive_needs=[],
            maintenance="",
            state="Resuelta",
            reason="",
            selection_evidence=dict(
                date="2026-10-30",
                padron="1",
                code="A.N",
                description="Filtro nuevo",
                unit="UN",
                work_order="OT-1",
            ),
            conversion=None,
            date="2026-10-31",
        )
        for i in range(count)
        for h in (30, 60, 90)
    ]
    if partial:
        for need in needs:
            need.update(
                preventive_quantity="4",
                additional_quantity=None,
                total_quantity="4",
                state="Respaldo insuficiente",
                reason="Histórico adicional desconocido",
            )
    exposures = [
        dict(
            kind="exposure",
            support_id="A",
            family="F",
            component="FILTRO",
            system="",
            padron=str(i),
            unit="UN",
            distance="1000",
            events=int(i < 3),
        )
        for i in range(count)
    ]
    product = dict(
        rules_version="historical-demand-v1",
        cutoff="2026-10-31",
        policy={},
        rows=[support, *exposures, *needs],
        events=[
            dict(
                kind="event",
                support_id="A",
                padron=str(i % 3),
                family="F",
                component="FILTRO",
                system="",
                unit="UN",
                date="2026-10-30",
                work_order=str(i),
                quantity="1",
                codes=["A.R" if i % 2 else "A.N"],
                description="Filtro",
                rows=[dict(code="A.N", description="Filtro", quantity="1", unit="UN")],
            )
            for i in range(6)
        ],
    )
    if alternate:
        other = {"support_id": "B", "component": "OTRO FILTRO", "system": "MOTOR"}
        product["rows"].extend(
            (
                {**support, **other},
                {**exposures[0], **other},
                {**needs[0], **other, "padron": "1"},
            )
        )
        product["events"].append({**product["events"][0], **other, "work_order": "AJENA"})
    for row in product["rows"]:
        if row["kind"] in ("support", "exposure"):
            row["unit"] = backing_unit
        elif row["kind"] == "need":
            row["source_unit"] = backing_unit
            row["unit"] = "GLN" if backing_unit == "L" else backing_unit
    with factory() as session:
        prepare_historical_demand(session, identity, product)
        session.commit()


def test_all_24_cards_have_real_readers_with_exact_scope_and_bounded_pages(db):
    factory, _, batch = db
    identity = seed(factory, batch, 1)
    publish(factory, identity)
    cards = [c for c in CATALOG.values() if c["domain"] == "historical_demand"]
    assert len(cards) == 24
    statements = []

    def record(conn, cursor, sql, params, context, many):
        statements.append(sql)

    event.listen(factory.kw["bind"], "before_cursor_execute", record)
    try:
        for card in cards:
            response = request(
                "GET",
                BASE,
                params=dict(
                    calculation_id=str(identity),
                    card=card["id"],
                    family="F",
                    component_scope='["FILTRO",""]',
                ),
            )
            assert response.status_code == 200, response.text
            data = response.json()
            assert data["available"], (card["id"], data)
            assert len(data["rows"]) <= 500
        assert not any(
            s.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")) for s in statements
        )
        assert not any("imported_source_rows" in s.lower() for s in statements)
    finally:
        event.remove(factory.kw["bind"], "before_cursor_execute", record)
    result = request(
        "GET", BASE, params=dict(calculation_id=str(identity), card="doc_12_total")
    ).json()
    assert result["rows"][0]["prepare"] == 13
    assert result["rows"][0]["price_status"] == "Parcial"
    second = request(
        "GET", BASE, params=dict(calculation_id=str(identity), card="doc_13_product", offset=25)
    ).json()
    assert second["total"] == 65 and second["offset"] == 25 and len(second["rows"]) == 25


def test_unknown_additional_quantity_preserves_known_mp_and_partial_coverage(db):
    factory, _, batch = db
    identity = seed(factory, batch, 1)
    publish(factory, identity, count=2, partial=True)
    for card in ("doc_12_historical", "doc_12_total", "doc_12_cost", "doc_12_waterfall"):
        response = request("GET", BASE, params=dict(calculation_id=str(identity), card=card))
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["available"] and data["warnings"]
        if card == "doc_12_total":
            row = data["rows"][0]
            assert row["quantity"] == row["preventive"] == 8
            assert row["additional"] is None and row["price_status"] == "Parcial"
        if card == "doc_12_historical":
            assert data["value"] is None
        if card == "doc_12_cost":
            assert data["rows"][0]["series"][1]["value"] is None


def test_pinned_product_reuse_filters_and_old_publication_remain_distinct(db):
    factory, _, batch = db
    a, old = seed(factory, batch, 1), seed(factory, batch, 1)
    publish(factory, a)
    b = seed(factory, batch, 1)
    with factory() as session:
        session.add(
            CalculationProductReference(
                calculation_run_id=b, product="historical_demand", source_run_id=a, signature="same"
            )
        )
        session.commit()
    common = dict(card="doc_12_total")
    for identity in (a, b):
        data = request("GET", BASE, params=dict(**common, calculation_id=str(identity))).json()
        assert data["available"] and data["rows"][0]["prepare"] == 13
    assert not request("GET", BASE, params=dict(**common, calculation_id=str(old))).json()[
        "available"
    ]
    scope = dict(**common, calculation_id=str(a))
    exact = request("GET", BASE, params={**scope, "component_scope": '["FILTRO","MOTOR"]'}).json()
    assert exact["available"] and exact["rows"] == []
    narrowed = request(
        "GET", BASE, params={**scope, "padron": "0", "query": "*filtro*nuevo*"}
    ).json()
    assert narrowed["rows"][0]["prepare"] == 1  # round AFTER selecting the single bus
    for patch, status in (
        ({"calculation_id": "bad"}, 422),
        ({"calculation_id": str(uuid4())}, 404),
        ({"horizon": 180}, 422),
    ):
        assert request("GET", BASE, params={**scope, **patch}).status_code == status


def test_evidence_reads_only_effective_window_events_and_preserves_repaired_codes(db):
    factory, _, batch = db
    identity = seed(factory, batch, 1)
    publish(factory, identity)
    params = dict(calculation_id=str(identity), card="doc_13_table", evidence=True)
    data = request("GET", BASE, params=params).json()
    assert data["sample"] == 6 and data["total"] == 6
    assert any(r["code"] == "A.R" for r in data["rows"])
    assert all(r["source_count"] == 1 for r in data["rows"])
    assert request("GET", BASE, params={**params, "work_order": "*5*"}).json()["total"] == 1
    assert request("GET", BASE, params={**params, "card": "doc_01_movements"}).status_code == 422


def test_target_bus_filter_keeps_whole_family_backing_including_zero_event_buses(db):
    factory, _, batch = db
    identity = seed(factory, batch, 1)
    publish(factory, identity, alternate=True)
    common = dict(calculation_id=str(identity), padron="0")
    events = request("GET", BASE, params={**common, "card": "doc_13_events"}).json()
    assert events["value"] == 6
    km = request("GET", BASE, params={**common, "card": "doc_13_km"}).json()
    assert km["value"] == 65000
    evidence = request(
        "GET", BASE, params={**common, "card": "doc_13_table", "evidence": True}
    ).json()
    assert evidence["total"] == 6
    assert all(row["work_order"] != "AJENA" for row in evidence["rows"])
    targets = request("GET", BASE, params={**common, "card": "doc_13_associations"}).json()
    assert targets["total"] == 1 and targets["rows"][0]["padron"] == "0"


def test_backing_unit_and_selected_product_unit_remain_explicitly_different(db):
    factory, _, batch = db
    identity = seed(factory, batch, 1)
    publish(factory, identity, backing_unit="L")
    common = dict(calculation_id=str(identity), family="F", component_scope='["FILTRO",""]')
    rate = request("GET", BASE, params={**common, "card": "doc_13_rate", "unit": "L"}).json()
    assert rate["available"] and rate["value"] == 100 and rate["unit"] == "L / 100.000 km"
    target = request("GET", BASE, params={**common, "card": "doc_12_total", "unit": "GLN"}).json()
    assert target["rows"][0]["unit"] == "GLN"
    wrong = request("GET", BASE, params={**common, "card": "doc_12_total", "unit": "L"}).json()
    assert not wrong["rows"]
    explicit_empty = request(
        "GET", BASE, params={**common, "card": "doc_12_total", "unit": "GLN", "system": ""}
    ).json()
    assert explicit_empty["rows"] == target["rows"]
    wrong_system = request(
        "GET",
        BASE,
        params={
            "calculation_id": str(identity),
            "family": "F",
            "card": "doc_12_total",
            "unit": "GLN",
            "system": "MOTOR",
        },
    ).json()
    assert wrong_system["rows"] == []
