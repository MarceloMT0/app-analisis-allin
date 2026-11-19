import pytest
from allin_contracts.dashboard import CATALOG
from allin_core.dashboard import MissingDashboardFacts, describe, recurrence, statistics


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


def test_month_gaps_and_missing_prices_are_different():
    card = {**spec(), "visual": "line", "dimension": "month", "measure": "cost"}
    result = describe(
        card, [dict(date="2026-01-05", cost=None), dict(date="2026-03-05", cost=0)], {}
    )
    assert [r["label"] for r in result["rows"]] == ["2026-01", "2026-02", "2026-03"]
    assert [r["value"] for r in result["rows"]] == [None, 0, 0]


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
