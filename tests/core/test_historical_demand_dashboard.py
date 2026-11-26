import pytest
from allin_contracts.dashboard import CATALOG
from allin_core.dashboard import MissingDashboardFacts
from allin_core.historical_demand_dashboard import describe_historical_demand


def test_backing_kilometres_count_each_bus_once_and_respect_backing_unit():
    card = CATALOG["doc_13_km"]
    cohort = {"kind": "support", "months": 12, "unit": "L", "state": "Respaldo suficiente"}
    outputs = [
        {**cohort, "support_id": "FILTER-L"},
        {**cohort, "support_id": "OIL-L"},
        {**cohort, "support_id": "PARTS", "months": 24, "unit": "UN"},
    ]
    exposures = [
        dict(kind="exposure", support_id=key, padron=padron, distance=km)
        for key, padron, km in (
            ("FILTER-L", "1", "100"),
            ("OIL-L", "1", "100"),
            ("OIL-L", "2", "50"),
            ("PARTS", "3", "400"),
        )
    ]

    shown = describe_historical_demand(card, outputs + exposures, {"unit": "L"})

    assert shown["value"] == 150
    assert shown["unit"] == "km válidos"
    assert shown["sample"] == 2
    with pytest.raises(MissingDashboardFacts, match="ventanas de 12 y 24 meses"):
        describe_historical_demand(card, outputs + exposures, {})


@pytest.fixture
def demand_records():
    support = {
        "kind": "support",
        "support_id": "A",
        "family": "F1",
        "component": "FILTRO",
        "system": "",
        "unit": "UN",
        "events": 6,
        "event_buses": 3,
        "buses": 3,
        "observed_buses": ["1", "2", "3"],
        "months": 12,
        "start": "2025-11-01",
        "date": "2026-10-31",
        "distance": "300",
        "quantity": "10",
        "rate": "2000",
        "median_quantity": "1.5",
        "latest": "2026-10-30",
        "state": "Respaldo suficiente",
        "origin": "Familia · 12 meses",
    }
    need = {
        "kind": "need",
        "support_id": "A",
        "padron": "1",
        "family": "F1",
        "component": "FILTRO",
        "system": "",
        "unit": "UN",
        "horizon": 90,
        "code": "A.N",
        "description": "Filtro motor",
        "state": "Resuelta",
        "reason": "",
        "expected_quantity": "1.5",
        "preventive_quantity": "1",
        "additional_quantity": "0.5",
        "total_quantity": "1.5",
        "unit_price": "12",
        "origin": "padron",
        "future_km": "150",
        "preventive_needs": ["MP1"],
        "maintenance": "MP1",
        "conversion": None,
        "selection_evidence": {
            "date": "2026-10-30",
            "padron": "1",
            "unit": "UN",
            "work_order": "OT-A",
        },
    }
    return [
        support,
        {
            **support,
            "support_id": "B",
            "family": "F2",
            "events": 2,
            "distance": "100",
            "rate": None,
            "latest": None,
            "months": 24,
            "start": "2024-11-01",
            "observed_buses": ["2", "4"],
            "state": "Respaldo insuficiente",
            "origin": "Flota",
        },
        need,
        {
            **need,
            "support_id": "B",
            "padron": "2",
            "family": "F2",
            "code": "B.N",
            "additional_quantity": "0",
            "state": "Respaldo insuficiente",
            "origin": "flota",
            "preventive_needs": [],
            "future_km": "200",
            "unit_price": None,
        },
        {
            **need,
            "support_id": "missing",
            "padron": "3",
            "code": "C.N",
            "additional_quantity": None,
            "preventive_needs": [],
            "origin": "unresolved",
        },
        {
            **need,
            "padron": "4",
            "code": "D.N",
            "additional_quantity": None,
            "preventive_needs": [],
            "future_km": None,
        },
        {**need, "horizon": 30, "additional_quantity": "1.25"},
        {**need, "horizon": 60, "additional_quantity": None},
        {
            "kind": "exposure",
            "support_id": "A",
            "padron": "1",
            "distance": "150",
            "events": 3,
            "component": "FILTRO",
            "unit": "UN",
        },
        {
            "kind": "exposure",
            "support_id": "B",
            "padron": "2",
            "distance": None,
            "events": 0,
            "component": "FILTRO",
            "unit": "UN",
        },
        {"kind": "quality", "padron": "2", "distance": "5", "reason": "KM sin respaldo"},
    ]


def test_demand_counts_positive_additional_needs_and_estimates_only_supported_events(
    demand_records,
):
    count = describe_historical_demand(CATALOG["doc_12_historical"], demand_records, {})
    assert count["value"] == 1
    assert count["unit"] == "necesidades adicionales"
    events = describe_historical_demand(CATALOG["doc_12_events"], demand_records, {})
    assert events["warnings"][0].startswith("Comparación, no suma")
    assert events["rows"] == [
        {
            "label": "FILTRO · Sin sistema",
            "value": 4,
            "series": [
                {"label": "MP con necesidad", "value": 1},
                {"label": "Eventos históricos estimados", "value": 3.0},
            ],
        }
    ]
    horizons = describe_historical_demand(CATALOG["doc_12_horizons"], demand_records, {})
    assert [(row["label"], row["value"]) for row in horizons["rows"]] == [
        ("30 días", 1.25),
        ("60 días", None),
        ("90 días", 0.5),
    ]


@pytest.mark.parametrize(
    ("key", "value", "unit"),
    [
        ("events", 8, "eventos válidos"),
        ("buses", 4, "buses observados"),
        ("window", "12 / 24", "meses"),
        ("latest", "2026-10-30", ""),
    ],
)
def test_support_indicators_keep_their_published_units(demand_records, key, value, unit):
    data = describe_historical_demand(CATALOG[f"doc_13_{key}"], demand_records, {})
    assert (data["value"], data["unit"]) == (value, unit)
    assert data["sample"] == 2


@pytest.mark.parametrize(
    ("key", "value", "unit"),
    [
        ("rate", 2000.0, "UN / 100.000 km"),
        ("quantity", 1.5, "UN / evento"),
    ],
)
def test_single_support_statistics_follow_the_selected_product(demand_records, key, value, unit):
    spec = CATALOG[f"doc_13_{key}"]
    data = describe_historical_demand(spec, demand_records, {"code": "A.*"})
    assert (data["value"], data["unit"], data["sample"]) == (value, unit, 1)
    assert data["warnings"] == []
    with pytest.raises(MissingDashboardFacts, match="sin mezclar poblaciones"):
        describe_historical_demand(spec, demand_records, {})


@pytest.mark.parametrize(
    ("key", "values", "unit"),
    [
        ("rates", [2000, None], "según unidad · / 100.000 km"),
        ("events_rank", [6, 2], "eventos"),
        ("km_rank", [300, 100], "km"),
    ],
)
def test_support_rankings_keep_their_measure_and_missing_values(demand_records, key, values, unit):
    data = describe_historical_demand(CATALOG[f"doc_13_{key}"], demand_records, {})
    assert data["unit"] == unit
    assert [row["value"] for row in data["rows"]] == values
    assert data["rows"][0]["label"] == "F1 · FILTRO · Sin sistema · UN"


def test_quality_scatter_and_product_tables_keep_separate_evidence(demand_records):
    quality = describe_historical_demand(CATALOG["doc_13_quality"], demand_records, {})
    assert [(row["padron"], row["distance"]) for row in quality["rows"]] == [("2", 5.0)]
    scatter = describe_historical_demand(CATALOG["doc_13_scatter"], demand_records, {})
    assert scatter["rows"] == [{"label": "1 · FILTRO · UN", "x": 150.0, "value": 3}]
    product = describe_historical_demand(CATALOG["doc_13_product"], demand_records, {})
    associations = describe_historical_demand(CATALOG["doc_13_associations"], demand_records, {})
    assert "source_unit" in product["columns"]
    assert "future_km" in associations["columns"]
    assert product["rows"][0]["price"] == 12.0
    assert product["rows"][0]["work_order"] == "OT-A"


def test_support_groups_put_the_sufficiency_rule_before_warnings(demand_records):
    origins = describe_historical_demand(CATALOG["doc_13_origin_groups"], demand_records, {})
    states = describe_historical_demand(CATALOG["doc_13_confidence_groups"], demand_records, {})
    assert [(row["label"], row["value"]) for row in origins["rows"]] == [
        ("Familia · 12 meses", 1),
        ("Flota", 1),
    ]
    assert [(row["label"], row["value"]) for row in states["rows"]] == [
        ("Respaldo insuficiente", 1),
        ("Respaldo suficiente", 1),
    ]
    assert states["warnings"][0].startswith("Suficiencia operativa")


def test_support_rates_keep_small_known_values_and_reject_mixed_units(demand_records):
    demand_records[0]["rate"] = "0.25"
    spec = CATALOG["doc_13_rates"]
    ranked = describe_historical_demand(spec, demand_records, {})
    assert [row["value"] for row in ranked["rows"]] == [0.25, None]
    demand_records[1]["unit"] = "L"
    with pytest.raises(MissingDashboardFacts, match="comparar tasas en una misma escala"):
        describe_historical_demand(spec, demand_records, {})


def test_support_table_presents_numbers_without_internal_selection_fields(demand_records):
    table = describe_historical_demand(CATALOG["doc_13_table"], demand_records, {})
    assert [row["distance"] for row in table["rows"]] == [300.0, 100.0]
    assert [row["rate"] for row in table["rows"]] == [2000.0, None]
    assert "observed_buses" not in table["rows"][0]


def test_historical_event_evidence_filters_and_orders_the_unpriced_net_rows():
    event = {
        "date": "2026-11-03",
        "padron": "1",
        "family": "QA",
        "component": "FILTRO",
        "system": "MOTOR",
        "work_order": "OT-1",
        "codes": ["A.N"],
        "description": "Filtro",
        "quantity": "1.25",
        "unit": "GLN",
        "rows": [{"description": "Filtro QA"}, {"description": "Filtro QA"}],
    }
    events = [
        event,
        dict(event, date="2026-11-05", work_order="OT-2"),
        dict(event, date="2026-11-07", work_order="OT-3", unit="UN"),
        dict(event, date="2026-11-08", work_order="AJENA", codes=["B.N"]),
    ]
    result = describe_historical_demand(
        CATALOG["doc_13_table"],
        events,
        {"evidence": True, "unit": "GLN", "code": "A.*", "work_order": "OT-*", "query": "FILTRO"},
    )
    assert (result["total"], result["sample"], result["priced"], result["unpriced"]) == (2, 2, 0, 0)
    assert [row["work_order"] for row in result["rows"]] == ["OT-2", "OT-1"]
    assert result["rows"][0]["quantity"] == 1.25
    assert result["rows"][0]["source_count"] == 2
    assert result["rows"][0]["description"] == "Filtro QA"


def test_empty_historical_card_retains_zero_counters():
    result = describe_historical_demand(CATALOG["doc_12_historical"], [], {})
    assert (result["total"], result["sample"], result["priced"], result["unpriced"]) == (0, 0, 0, 0)


def test_additional_needs_distinguish_empty_filter_from_unknown_quantity(demand_records):
    card = CATALOG["doc_12_historical"]
    missing = describe_historical_demand(card, demand_records, {"code": "ausente"})
    unknown = describe_historical_demand(card, demand_records, {"code": "C.N"})
    assert (missing["sample"], missing["value"]) == (0, 0)
    assert (unknown["sample"], unknown["value"]) == (1, None)


def test_product_cost_breakdown_keeps_description_code_and_partial_price_status(demand_records):
    products = describe_historical_demand(CATALOG["doc_12_total"], demand_records, {})
    assert {r["code"]: r["price_status"] for r in products["rows"]} == {
        "A.N": "Conocido",
        "B.N": "Parcial",
        "C.N": "Parcial",
        "D.N": "Parcial",
    }
    cost = describe_historical_demand(CATALOG["doc_12_cost"], demand_records, {"code": "A.N"})
    assert cost["rows"] == [
        {
            "label": "Filtro motor · A.N",
            "value": 18,
            "series": [
                {"label": "Preventivo", "value": 12},
                {"label": "Histórico adicional", "value": 6},
            ],
        }
    ]


def test_unresolved_priced_demand_is_partial_and_preserves_preventive_cost(demand_records):
    need = dict(
        demand_records[2], total_quantity="1", additional_quantity=None, state="Por resolver"
    )
    result = describe_historical_demand(CATALOG["doc_12_waterfall"], [demand_records[0], need], {})
    assert (result["value"], result["priced"], result["unpriced"]) == (12, 1, 0)
    assert result["rows"] == [
        {"label": "Preventivo conocido", "value": 12},
        {"label": "Histórico adicional conocido", "value": None},
    ]
    assert result["warnings"][0].startswith("Costo conocido parcial")
    assert result["warnings"][1].startswith("1 necesidades")

    unpriced = dict(need, unit_price=None, state="Resuelta")
    result = describe_historical_demand(
        CATALOG["doc_12_waterfall"], [demand_records[0], unpriced], {}
    )
    assert (result["value"], result["priced"], result["unpriced"]) == (None, 0, 1)
    assert len(result["warnings"]) == 1
    assert result["warnings"][0].startswith("Costo conocido parcial")


def test_insufficient_rate_warning_precedes_the_pending_need(demand_records):
    result = describe_historical_demand(CATALOG["doc_13_rate"], demand_records, {"code": "B.N"})
    assert (result["value"], result["sample"]) == (None, 1)
    assert result["warnings"][0].startswith("Respaldo insuficiente")
    assert result["warnings"][1].startswith("1 necesidades")
    assert result["warnings"][2].startswith("Hay cohortes con respaldo insuficiente")


def test_product_unit_and_backing_unit_keep_different_filters(demand_records):
    demand_records[0]["unit"] = "L"
    demand_records[2].update(
        unit="GLN",
        source_unit="L",
        selection_evidence=dict(demand_records[2]["selection_evidence"], unit="GALÓN"),
    )
    demands = describe_historical_demand(
        CATALOG["doc_12_total"], demand_records, {"unit": "GLN", "origin": "padron"}
    )
    assert [(row["code"], row["unit"]) for row in demands["rows"]] == [("A.N", "GLN")]
    attached = describe_historical_demand(
        CATALOG["doc_13_product"], demand_records, {"unit": "GLN"}
    )
    assert [row["code"] for row in attached["rows"]] == ["A.N"]
    assert attached["rows"][0]["source_unit"] == "GALÓN"
    support = describe_historical_demand(
        CATALOG["doc_13_events"], demand_records, {"unit": "L", "query": "FILTRO"}
    )
    assert (support["value"], support["sample"]) == (6, 1)
