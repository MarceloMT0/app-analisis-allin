from datetime import date, timedelta

import pytest
from allin_contracts.dashboard import CATALOG
from allin_core.dashboard import MissingDashboardFacts, describe, recurrence, statistics
from allin_core.dashboard_cross import compare_life_with_reference


def spec(**values):
    return dict(
        domain="outputs",
        visual="bars",
        measure="count",
        dimension="component",
        time="period",
        **values,
    )


def test_boxes_ignore_missing_and_keep_zero_and_exact_quantiles():
    assert statistics([None, 0, 10, 20, 30, float("nan")]) == dict(
        n=4, low=0, q1=7.5, value=15, q3=22.5, high=30
    )
    assert statistics([None])["value"] is None


def test_recurrence_groups_same_ot_codes_without_claiming_installation():
    base = dict(padron="1", component="FILTRO", system="", condition="NUEVO")
    rows = [
        dict(base, date="2026-01-01", work_order="1", code="A", odometer=10),
        dict(base, date="2026-01-01", work_order="1", code="B", odometer=10),
        dict(base, date="2026-01-03", work_order="2", code="A", odometer=10),
        dict(base, date="2026-01-05", work_order="3", code="A", odometer=5),
        dict(base, date="2026-01-06", work_order="4", code="A", odometer=None),
    ]
    intervals = recurrence(rows)
    assert len(intervals) == 3
    assert [r["distance"] for r in intervals] == [0, None, None]
    assert intervals[0]["days"] == 2


def test_pareto_has_full_denominator_and_exact_system_identities():
    rows = [dict(component="A", system="", cost=i) for i in range(1, 5)]
    rows += [dict(component="A", system="MOTOR", cost=2)]
    result = describe({**spec(), "visual": "pareto", "measure": "cost"}, rows, {"top": 1})
    assert result["total"] == 2
    assert result["rows"][0]["cumulative"] == pytest.approx(1000 / 12)
    assert result["rows"][1]["label"] == "Otros"
    assert result["rows"][1]["cumulative"] == 100


def test_quantities_never_merge_different_units_and_unknown_cost_is_null():
    rows = [
        dict(component="A", system="", unit="GLN", quantity=2, cost=None),
        dict(component="A", system="", unit="L", quantity=3, cost=0),
    ]
    result = describe({**spec(), "measure": "quantity"}, rows, {})
    assert sorted(r["value"] for r in result["rows"]) == [2, 3]
    assert (
        describe(
            {**spec(), "visual": "indicator", "dimension": None, "measure": "cost"}, [rows[0]], {}
        )["value"]
        is None
    )
    with pytest.raises(MissingDashboardFacts):
        describe(
            {**spec(), "visual": "indicator", "dimension": None, "measure": "quantity"}, rows, {}
        )


@pytest.mark.parametrize(
    ("values", "expected", "has_conflict"),
    [([None], None, False), ([None, 0, 0], 0, False), ([0, 200], None, True)],
)
def test_single_vehicle_indicator_distinguishes_unknown_zero_and_conflicting_values(
    values, expected, has_conflict
):
    resolved = describe(
        CATALOG["doc_06_odometer"],
        [dict(padron="800", odometer=value) for value in values],
        {"padron": "800"},
    )

    assert resolved["value"] == expected
    assert ("Hay varios valores; consulta su desglose." in resolved["warnings"]) == has_conflict


def test_preventive_quantity_groups_keep_exact_component_system_for_navigation():
    card = CATALOG["doc_12_quantity_component"]
    output = describe(
        card,
        [
            dict(component="A", system="", unit="UN", quantity=1),
            dict(component="A", system="MOTOR", unit="UN", quantity=2),
            dict(component="A", system="MOTOR", unit="L", quantity=3),
        ],
        {},
    )
    assert [(r["label"], r["component"], r["system"], r["value"]) for r in output["rows"]] == [
        ("A · MOTOR · L", "A", "MOTOR", 3),
        ("A · MOTOR · UN", "A", "MOTOR", 2),
        ("A · Sin sistema · UN", "A", "", 1),
    ]


def test_states_matrix_contains_states_instead_of_counts():
    result = describe(
        dict(
            domain="parts",
            visual="matrix",
            measure="count",
            dimension="padron",
            series="component",
            operation="states",
            time="cutoff",
        ),
        [dict(padron="1", component="A", system="", state="Vencido")],
        {},
    )
    assert result["rows"][0]["series"][0]["value"] == "Vencido"


def test_table_paginates_after_search_and_filters_keep_wildcards():
    rows = [
        dict(
            padron=str(i),
            component="ACEITE",
            description="TOTAL 10W40",
            code="A.N",
            work_order=str(i),
            date="2026-10-01",
        )
        for i in range(63)
    ]
    result = describe(
        {**spec(), "visual": "table", "dimension": None},
        rows,
        dict(query="*aceite*total*", code="*10w40*", offset=25),
    )
    assert result["total"] == 63 and len(result["rows"]) == 25
    assert result["offset"] == 25


def test_previous_calendar_period_is_separate_and_zero_is_not_percent_base():
    result = describe(
        {**spec(), "visual": "indicator", "dimension": None, "operation": "variation"},
        [dict(date="2026-09-30"), dict(date="2026-10-01"), dict(date="2026-10-02")],
        {},
        date_from="2026-10-01",
        date_to="2026-10-02",
    )
    assert result["value"] == 100 and result["sample"] == 2
    empty = describe(
        {**spec(), "visual": "indicator", "dimension": None, "operation": "variation"},
        [],
        {},
        date_from="2026-10-01",
        date_to="2026-10-02",
    )
    assert empty["value"] is None


@pytest.mark.parametrize(("begin", "previous"), [("0001-01-01", 0), ("0001-01-02", 1)])
def test_calendar_comparison_keeps_only_representable_previous_dates(begin, previous):
    card = CATALOG["doc_01_comparison"]
    rows = [{"date": day} for day in ("0001-01-01", "0001-01-02", "0001-01-03")]

    result = describe(card, rows, {}, date_from=begin, date_to="0001-01-03")

    assert result["rows"] == [
        {"label": "Anterior", "value": previous},
        {"label": "Actual", "value": len(rows) - previous},
    ]


def test_every_declared_visual_accepts_empty_facts_without_fake_numbers():
    for card in CATALOG.values():
        try:
            describe(card, [], {}, date_from="2026-01-01", date_to="2026-10-31")
        except MissingDashboardFacts:
            pass


def test_history_comparisons_separate_new_and_repaired():
    rows = [
        dict(component="A", system="", condition="NUEVO", distance=100),
        dict(component="A", system="", condition="REPARADO", distance=20),
    ]
    card = dict(
        domain="historical", visual="bars", measure="distance", dimension="component", time="period"
    )
    result = describe(card, rows, {})
    assert sorted(r["value"] for r in result["rows"]) == [20, 100]
    with pytest.raises(MissingDashboardFacts):
        describe({**card, "visual": "indicator", "dimension": None}, rows, {})


def test_history_by_padron_keeps_bus_identity_when_split_by_condition():
    card = CATALOG["doc_04_life_padron"]
    rows = [
        dict(padron="800", condition="NUEVO", distance=100),
        dict(padron="800", condition="REPARADO", distance=20),
    ]
    result = describe(card, rows, {})
    assert [(r["label"], r["padron"], r["value"]) for r in result["rows"]] == [
        ("800 · NUEVO", "800", 100),
        ("800 · REPARADO", "800", 20),
    ]


def test_month_gaps_and_missing_prices_are_different():
    card = {**spec(), "visual": "line", "dimension": "month", "measure": "cost"}
    result = describe(
        card, [dict(date="2026-01-05", cost=None), dict(date="2026-03-05", cost=0)], {}
    )
    assert [r["label"] for r in result["rows"]] == ["2026-01", "2026-02", "2026-03"]
    assert [r["value"] for r in result["rows"]] == [None, 0, 0]


def test_week_axis_uses_mondays_and_fills_the_gap_across_years():
    card = {**spec(), "visual": "line", "dimension": "week"}
    result = describe(card, [dict(date="2026-01-03"), dict(date="2026-01-14")], {})
    assert [(row["label"], row["value"]) for row in result["rows"]] == [
        ("2025-12-29", 1),
        ("2026-01-05", 0),
        ("2026-01-12", 1),
    ]


@pytest.mark.parametrize(("dimension", "label"), [("month", "9999-12"), ("day", "9999-12-31")])
def test_last_calendar_period_is_rendered_without_a_successor(dimension, label):
    card = {**spec(), "visual": "line", "dimension": dimension}
    result = describe(card, [dict(date="9999-12-31")], {})
    assert [(row["label"], row["value"]) for row in result["rows"]] == [(label, 1)]


def test_daily_series_caps_large_gaps_and_keeps_the_strongest_breakdown():
    card = {**spec(), "visual": "line", "dimension": "day", "measure": "cost"}
    rows = [
        {"date": "2024-01-01", "family": "AJUSTE", "cost": -20},
        {"date": "2024-01-01", "family": "SALIDA", "cost": 10},
        {"date": "2026-01-01", "family": "SALIDA", "cost": None},
    ]
    result = describe(card, rows, {})
    assert result["total"] == 500
    assert any("primeros 500 períodos" in warning for warning in result["warnings"])
    breakdown = describe({**card, "series": "family"}, rows, {"top": 1})
    assert breakdown["rows"][0]["series"] == [{"label": "AJUSTE", "value": -20, "n": 1}]


def test_frequency_range_distinguishes_multiple_unique_and_missing_values():
    card = {**spec(), "domain": "parts", "measure": "frequency", "operation": "range"}
    rows = [
        {"component": key, "system": "MOTOR", "frequency": frequency}
        for key, values in {"A": (50, 100, None), "B": (0, 0), "C": (None,)}.items()
        for frequency in values
    ]
    groups = {row["label"]: row for row in describe(card, rows, {})["rows"]}
    assert [
        tuple(groups[f"{key} · MOTOR"][field] for field in ("low", "high", "values", "value"))
        for key in ("A", "B", "C")
    ] == [(50, 100, [50, 100], None), (0, 0, [0], 0), (None, None, [], None)]


def test_moving_average_and_cumulative_use_the_calendar_order():
    card = {**spec(), "visual": "line", "dimension": "day", "measure": "cost"}
    amounts = [4, 8, None, 18, 12]
    rows = [{"date": f"2026-01-{i:02}", "cost": value} for i, value in enumerate(amounts, 1)]
    moving = describe({**card, "operation": "moving_average"}, rows, {})
    assert [row["series"][1]["value"] for row in moving["rows"]] == [4, 6, 6, 13, 15]
    cumulative = describe({**card, "operation": "cumulative"}, rows, {})
    assert [row["value"] for row in cumulative["rows"]] == [4, 12, None, 30, 42]


def test_historical_distance_subtracts_the_exact_current_reference():
    row = {"padron": "01", "component": "FILTRO", "system": "", "distance": 150}
    unrelated = {**row, "system": "MOTOR", "frequency": 600}
    reference = {**row, "frequency": 250}
    [result] = compare_life_with_reference([row], [unrelated, reference])
    assert (result["frequency"], result["difference"]) == (250, -100)
    [conflict] = compare_life_with_reference([row], [reference, {**reference, "frequency": 0}])
    assert (conflict["frequency"], conflict["difference"]) == (None, None)


def test_cost_shares_use_the_full_known_total_and_keep_unknown_prices():
    card = {**spec(), "operation": "share", "measure": "cost", "visual": "coverage"}
    rows = [
        dict(component="A", system="", cost=10),
        dict(component="B", system="", cost=30),
        dict(component="C", system="", cost=None),
    ]
    result = describe(card, rows, {"top": 1})
    assert result["unit"] == "%" and result["rows"][0]["value"] == 75
    assert result["unpriced"] == 1 and result["total"] == 3


@pytest.mark.parametrize(
    "operation,value,labels,counts",
    [
        ("evaluation_coverage", 2 / 3 * 100, ["Evaluables", "Sin evaluación"], [2, 1]),
        ("overdue_coverage", 50, ["Vencidos evaluables", "Otros evaluables"], [1, 1]),
    ],
)
def test_coverage_distinguishes_evaluation_and_overdue_denominators(
    operation, value, labels, counts
):
    rows = [
        dict(evaluable=True, overdue=True),
        dict(evaluable=True, overdue=False),
        dict(evaluable=False, overdue=True),
    ]
    card = {**spec(), "visual": "indicator", "dimension": None, "operation": operation}
    result = describe(card, rows, {})
    assert result["value"] == pytest.approx(value)
    assert result["unit"] == "%"
    assert [(r["label"], r["value"]) for r in result["rows"]] == list(
        zip(labels, counts, strict=True)
    )
    assert result["total"] == 2


def test_histogram_keeps_unit_and_real_sample_counts():
    card = {**spec(), "visual": "histogram", "measure": "distance"}
    result = describe(card, [{"distance": value} for value in (10, 20, 30, None)], {})
    assert result["x_unit"] == "km" and result["unit"] == "observaciones"
    assert [(r["low"], r["high"], r["value"]) for r in result["rows"]] == [
        (10, 20, 1),
        (20, 30, 2),
    ]
    assert result["sample"] == 4 and result["total"] == 2


def test_histogram_reports_exact_bucket_labels_when_measurements_are_equal_or_sparse():
    card = {**spec(), "visual": "histogram", "measure": "distance"}
    equal = describe(card, [{"distance": 3.5}] * 4, {})
    assert equal["rows"] == [
        {"label": "3.5–4.5", "value": 4, "low": 3.5, "high": 4.5},
        {"label": "4.5–5.5", "value": 0, "low": 4.5, "high": 5.5},
    ]
    sparse = describe(card, [{"distance": value} for value in (2, 3, 5, 6, 8)], {})
    assert sparse["rows"] == [
        {"label": "2.0–4.0", "value": 2, "low": 2, "high": 4},
        {"label": "4.0–6.0", "value": 1, "low": 4, "high": 6},
        {"label": "6.0–8.0", "value": 2, "low": 6, "high": 8},
    ]


@pytest.mark.parametrize(
    ("metric", "value"),
    [("evaluated", 2), ("unverifiable", 3), ("coverage", 40), ("compliance", 65)],
)
def test_evaluation_indicators_count_only_evaluated_compliance(metric, value):
    card = {**spec(), "visual": "indicator", "dimension": None, "measure": metric}
    rows = [
        {"evaluated": True, "compliance": 30},
        {"evaluated": True, "compliance": 100},
        {"evaluated": False, "compliance": 40},
        {"compliance": 90},
        {"evaluated": False},
    ]
    assert describe(card, rows, {})["value"] == value


def test_distinct_groups_omit_empty_family_and_preserve_component_system_pairs():
    card = {**spec(), "visual": "indicator", "measure": "distinct"}
    rows = [
        {"family": "A", "component": "FILTRO", "system": "MOTOR"},
        {"family": "A", "component": "FILTRO", "system": "MOTOR"},
        {"family": "B", "component": "FILTRO", "system": "AIRE"},
        {"family": "", "component": "FILTRO", "system": "AIRE"},
    ]
    assert describe({**card, "dimension": "family"}, rows, {})["value"] == 2
    assert describe(card, rows, {})["value"] == 2


def test_scatter_uses_the_axis_contract_and_preserves_unresolved_frequency_range():
    card = {**spec(), "visual": "scatter", "measure": "distance"}
    rows = [
        {"component": "Única", "distance": 100, "frequency": 600},
        {"component": "Única", "distance": 200, "frequency": 600},
        {"component": "Varias", "distance": 100, "frequency": 500},
        {"component": "Varias", "distance": 300, "frequency": 700},
        {"component": "Varias", "distance": 400, "frequency": None},
    ]
    frequencies = describe({**card, "x": "frequency"}, rows, {})
    frequency_axis = {row["component"]: row["x"] for row in frequencies["rows"]}
    assert frequency_axis == {"Única": 600, "Varias": None}
    assert "Referencias múltiples" in " ".join(frequencies["warnings"])
    sample_axis = {row["component"]: row["x"] for row in describe(card, rows, {})["rows"]}
    assert sample_axis == {"Única": 2, "Varias": 3}


def test_waterfall_compares_the_same_group_and_keeps_unknown_periods():
    card = {**spec(), "visual": "waterfall", "measure": "cost", "operation": "comparison"}
    rows = [
        {"component": "Diferencia", "date": "2026-09-30", "cost": 10},
        {"component": "Diferencia", "date": "2026-10-01", "cost": 30},
        {"component": "Cero anterior", "date": "2026-09-30", "cost": 0},
        {"component": "Cero anterior", "date": "2026-10-01", "cost": 15},
        {"component": "Cero actual", "date": "2026-09-30", "cost": 20},
        {"component": "Cero actual", "date": "2026-10-01", "cost": 0},
        {"component": "Solo anterior", "date": "2026-09-30", "cost": 60},
        {"component": "Solo actual", "date": "2026-10-01", "cost": 50},
    ]
    result = describe(card, rows, {}, date_from="2026-10-01", date_to="2026-10-01")
    assert {
        row["component"]: (row["previous"], row["current"], row["value"]) for row in result["rows"]
    } == {
        "Diferencia": (10, 30, 20),
        "Cero anterior": (0, 15, 15),
        "Cero actual": (20, 0, -20),
        "Solo anterior": (60, None, None),
        "Solo actual": (None, 50, None),
    }


def test_pareto_only_accumulates_positive_costs_and_sums_the_hidden_rows():
    card = {**spec(), "visual": "pareto", "measure": "cost"}
    rows = [
        {"component": "A", "cost": 10},
        {"component": "B", "cost": 5},
        {"component": "C", "cost": 0},
        {"component": "D", "cost": -3},
        {"component": "E", "cost": None},
    ]
    all_rows = describe(card, rows, {"top": 5})
    assert [row["cumulative"] for row in all_rows["rows"]] == pytest.approx(
        [200 / 3, 100, 100, 100, 100]
    )
    limited = describe(card, rows, {"top": 1})
    assert limited["rows"][1] == {"label": "Otros", "value": 2, "cumulative": 100}


@pytest.mark.parametrize("periods", [500, 501])
def test_daily_series_warns_only_when_it_omits_periods(periods):
    card = {**spec(), "visual": "line", "measure": "cost", "dimension": "day"}
    start = date(2025, 1, 1)
    end = start + timedelta(days=periods - 1)
    result = describe(card, [{"date": str(start), "cost": None}, {"date": str(end), "cost": 3}], {})

    assert result["total"] == len(result["rows"]) == 500
    assert result["rows"][-1]["label"] == str(start + timedelta(days=499))
    assert result["rows"][-1]["value"] == (3 if periods == 500 else 0)
    assert result["rows"][0]["value"] is None
    assert result["rows"][1]["value"] == 0
    truncated = any("primeros 500 períodos" in warning for warning in result["warnings"])
    assert truncated == (periods > 500)


def test_monthly_cost_series_distinguishes_empty_periods_zero_cost_and_unknown_cost():
    card = {**spec(), "visual": "line", "measure": "cost", "dimension": "month"}
    rows = [{"date": "2025-12-15", "cost": 0}, {"date": "2026-02-10", "cost": None}]
    result = describe(card, rows, {})

    assert [
        (row["label"], row["value"], row["n"], row["priced"], row["unpriced"])
        for row in result["rows"]
    ] == [
        ("2025-12", 0, 1, 1, 0),
        ("2026-01", 0, 0, 0, 0),
        ("2026-02", None, 1, 0, 1),
    ]


def test_leader_keeps_the_highest_identity_in_the_result_and_its_row():
    card = {**spec(), "operation": "leader", "measure": "cost"}
    result = describe(card, [{"component": "A", "cost": 2}, {"component": "B", "cost": 7}], {})
    assert result["value"] == 7 and result["leader"] == "B · Sin sistema"
    assert len(result["rows"]) == 1 and result["rows"][0]["component"] == "B"
