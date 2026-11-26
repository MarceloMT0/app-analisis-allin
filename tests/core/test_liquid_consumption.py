from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from allin_core.liquid_consumption import (
    DailyDistance,
    DailyDistanceIndex,
    DailyQuantity,
    LiquidVehicle,
    distance_windows,
    evaluate_distance_windows,
    evaluate_period,
    evaluate_recent_outputs,
    gallon_totals,
    gallons,
    month_periods,
    period_start,
    prepare_facts,
    rank_recent_activity,
    rank_recent_outputs,
)
from allin_core.maintenance_package import PlanSourceRow
from allin_core.repeated_outputs import OutputQuotaPolicy

END = date(2026, 10, 28)
START = date(2026, 10, 22)


def evaluate(vehicles, distances, quantities, **kwargs):
    return evaluate_period(
        vehicles,
        distances,
        quantities,
        start=START,
        end=END,
        coverage_start=START,
        coverage_end=END,
        unit="GLN",
        **kwargs,
    )


def readings(padron, distance=100):
    return [DailyDistance(padron, START + timedelta(days=i), distance) for i in range(7)]


def test_recent_volume_keeps_zero_outputs_separate_from_unknown_quantities():
    start, end = date(2026, 10, 1), date(2026, 10, 2)
    vehicles = [
        dict(padron=str(i), family="A", minimum_peers=1, units=[unit])
        for i, unit in enumerate(("GLN", "GLN", "CAJA"), start=1)
    ]
    outputs = [("1", start, "GLN", 5, ""), ("1", end, "CAJA", 3, "Unidad sin definir")]

    result = evaluate_recent_outputs(vehicles, "1", outputs, {start: 150}, start, end)

    assert [item["quantity"] for item in result["items"]] == [5, None]
    assert result["total"]["quantity"] is None
    assert result["total"]["fleet_quantity"]["sample_count"] == 1
    assert result["total"]["fleet_quantity"]["value"] == 0
    assert result["total"]["distance_km"] == 150


def test_activity_rank_starts_at_previous_calendar_month_and_keeps_review_unranked():
    end = date(2026, 10, 28)
    start = date(2026, 9, 1)
    rows = [
        dict(
            padron="old",
            status="comparable",
            last_distance_ordinal=(start - timedelta(days=1)).toordinal(),
        ),
        dict(padron="included", status="comparable", last_distance_ordinal=start.toordinal()),
        dict(padron="review", status="review", last_distance_ordinal=end.toordinal()),
    ]
    boundary, visible = rank_recent_activity(rows, end)
    assert boundary == start
    assert [(row["padron"], row["rank"]) for row in visible] == [("included", 1), ("review", None)]


def test_zero_outputs_and_self_exclusion():
    buses = [LiquidVehicle(str(i), "A", 2) for i in range(3)]
    result = evaluate(
        buses,
        [row for bus in buses for row in readings(bus.padron)],
        [DailyQuantity("0", END, "GLN", 7)],
    )
    high, *others = result
    assert high["quantity"] == 7
    assert high["rate_per_15000_km"] == 150
    assert high["family_rate"]["value"] == 0
    assert high["family_rate"]["sample_count"] == 2
    assert high["family_difference_percent"] is None
    assert all(row["rate_per_15000_km"] == 0 for row in others)
    assert others[0]["fleet_rate"]["value"] == 75


@pytest.mark.parametrize("unit", ["L", "LTR", "lt", "Lts.", " litros ", "LITRO", "LITRE", "ℓ"])
def test_liter_aliases_are_converted_to_us_gallons(unit):
    assert gallons("3.785411784", unit) == pytest.approx(1)


def test_unrecognized_units_are_never_assumed_to_be_volume():
    assert gallons(4, "UN") is None
    assert gallons(4, "") is None
    assert gallons(4, "ML") is None
    assert gallons(4, "galones") == 4


def test_mixed_units_share_one_distance_and_keep_unknown_volume_for_review():
    vehicles = [{"padron": "1", "units": ["GLN", "LTR"]}, {"padron": "2", "units": ["UN"]}]
    totals = gallon_totals(
        vehicles,
        {"1": {"distance_km": 700}},
        [("1", "GLN", 2, 0), ("1", "LTR", "3.785411784", 0), ("2", "UN", 1, 0)],
        {},
    )
    assert totals["1"]["quantity"] == 3
    assert totals["1"]["distance_km"] == 700
    assert totals["1"]["quantity_incomplete"] == 0
    assert totals["2"]["quantity_incomplete"] == 1


def test_unit_separation_and_uncertainty():
    buses = [LiquidVehicle("1", "A"), LiquidVehicle("2", "A")]
    result = evaluate(
        buses,
        readings("1") + readings("2"),
        [
            DailyQuantity("1", END, " gln ", 2),
            DailyQuantity("1", END, "LTR", 99),
            DailyQuantity("2", END, "", 4),
        ],
    )
    assert result[0]["quantity"] == 2
    assert result[1]["rank"] is None
    assert "Unidad no informada" in result[1]["issues"]


def test_missing_day_is_zero_distance_in_period_comparisons():
    vehicles = [LiquidVehicle("1", "A")]
    outputs = [DailyQuantity("1", END, "GLN", 3)]
    recorded = readings("1")[:-1]
    row = evaluate(vehicles, recorded, outputs)[0]
    assert row == evaluate(vehicles, [*recorded, DailyDistance("1", END, 0)], outputs)[0]
    assert row["distance_km"] == 600
    assert row["rate_per_15000_km"] == 75


@pytest.mark.parametrize("distance", [0, -1, float("nan")])
def test_invalid_or_zero_distance_never_ranks(distance):
    km = readings("1", distance)
    row = evaluate([LiquidVehicle("1", "A")], km, [DailyQuantity("1", END, "GLN", 3)])[0]
    assert row["quantity"] == 3
    assert row["rate_per_15000_km"] is None
    assert row["rank"] is None


def test_missing_sample_and_separate_fleet_reference():
    buses = [LiquidVehicle("1", "A", 2), *[LiquidVehicle(str(i), "B", 2) for i in (2, 3)]]
    rows = evaluate(buses, sum((readings(b.padron) for b in buses), []), [])
    one = next(r for r in rows if r["padron"] == "1")
    assert one["family_rate"]["value"] is None
    assert one["fleet_rate"]["value"] == 0


def test_outside_coverage_is_not_zero_consumption():
    row = evaluate_period(
        [LiquidVehicle("1", "A")],
        readings("1"),
        [],
        start=START,
        end=END,
        coverage_start=START + timedelta(days=1),
        coverage_end=END,
        unit="GLN",
    )[0]
    assert row["status"] == "review"
    assert row["rate_per_15000_km"] is None


def test_calendar_boundaries_and_partial_month():
    periods = month_periods(date(2024, 3, 15), 3)
    assert periods == [
        (date(2024, 1, 1), date(2024, 1, 31)),
        (date(2024, 2, 1), date(2024, 2, 29)),
        (date(2024, 3, 1), date(2024, 3, 15)),
    ]
    assert month_periods(date(2026, 1, 2), 3)[0][0] == date(2025, 11, 1)


def test_monthly_liquid_history_keeps_only_representable_calendar_months():
    end = date(1, 2, 3)

    assert month_periods(end, 3) == [
        (date(1, 1, 1), date(1, 1, 31)),
        (date(1, 2, 1), end),
    ]


def test_recent_liquid_period_starts_on_the_first_representable_day():
    assert period_start(date(1, 1, 3), 7) == date.min


@pytest.mark.parametrize(
    ("days", "start"),
    [(1, END), (7, START), (365, END - timedelta(days=364))],
)
def test_period_start_includes_the_last_day_and_accepts_both_limits(days, start):
    assert period_start(END, days) == start


@pytest.mark.parametrize("days", [0, 366])
def test_period_start_rejects_days_outside_its_limits(days):
    with pytest.raises(ValueError, match="entre 1 y 365"):
        period_start(END, days)


def test_multiple_distance_rows_preserve_existing_additive_semantics():
    row = evaluate(
        [LiquidVehicle("1", "A")],
        readings("1") + [DailyDistance("1", END, 50)],
        [DailyQuantity("1", END, "GLN", 7.5)],
    )[0]
    assert row["distance_km"] == 750
    assert row["rate_per_15000_km"] == 150


def test_worker_preparation_includes_buses_without_outputs_and_keeps_net_refills():
    from allin_core.component_progress import build_component_context
    from allin_core.preventive_status import OdometerReading

    fleet = {p: [p, "", "OPERATIVO", "A"] for p in ("1", "2", "3")}
    fleet["4"] = ["4", "", "OPERATIVO", "B"]
    master = [
        PlanSourceRow(
            2,
            {
                "Codigo Producto": "OIL",
                "Componente Controlado": "ACEITE",
                "Sistema": "MOTOR",
                "Cantidad Minima Cambio": 2,
                "Activo en Ficha": "SI",
            },
        )
    ]
    sale = {
        "Fecha Movimiento": END.isoformat(),
        "Padron": "1",
        "Codigo Producto": "OIL",
        "Orden Mantenimiento": "OT",
        "Descripcion": "ACEITE ERP",
        "Unidad": "GLN",
        "Cantidad": 1,
    }
    rows = [
        PlanSourceRow(2, sale),
        PlanSourceRow(3, {**sale, "Cantidad": 0.25, "Descripcion Formulario": "ANULACION"}),
        PlanSourceRow(4, {**sale, "Padron": "2"}),
        PlanSourceRow(5, {**sale, "Padron": "2", "Descripcion Formulario": "ANULACION"}),
        PlanSourceRow(6, {**sale, "Padron": "3", "Codigo Producto": "AMB"}),
        PlanSourceRow(7, {**sale, "Padron": "4"}),
    ]
    master.extend(
        PlanSourceRow(number, {**master[0].values, "Codigo Producto": "AMB", "Sistema": system})
        for number, system in ((3, "MOTOR"), (4, "CAJA"))
    )
    context = build_component_context(
        [],
        master,
        rows,
        fleet,
        {"1": [OdometerReading(END, 100)]},
        END,
        output_interval_families={("ACEITE", "A")},
    )
    policy = OutputQuotaPolicy(
        component="ACEITE",
        family="A",
        policy_type="liquid",
        unit="GLN",
        quota_quantity=None,
        window_km=15000,
    )
    facts = prepare_facts(context, master, fleet, [policy], rows)
    assert set(facts["liquids"]["ACEITE\0MOTOR"]["vehicles"]) == {"1", "2", "3"}
    assert {row["padron"] for row in facts["evidence"]} == {"1", "3"}
    assert [row["quantity"] for row in facts["quantities"] if row["padron"] == "1"] == [0.75]
    assert all(
        row["payload"]["issue"] == "Código con clasificación ambigua"
        for row in facts["evidence"]
        if row["padron"] == "3"
    )
    assert context.historical_events == []  # Below change minimum, still counts here.


@pytest.mark.parametrize(
    ("observed_units", "expected"),
    [(["GLN", "galón", "LTR"], "GLN"), (["GLN", "LTR"], ""), (["LT"], "LTR"), ([], "")],
)
def test_missing_liquid_units_use_the_unique_volume_mode(observed_units, expected):
    units = [*observed_units, " ", "BAL", ""]
    context = SimpleNamespace(
        km={},
        cutoff=END,
        liquid_net_rows=[
            {
                "_padron": "1",
                "_code": "OIL",
                "_fecha": END,
                "_source_row": index,
                "_ot": str(index),
                "Unidad": unit,
                "Cantidad": 1,
                "_quantity_issue": "Anulación sin unidad" if index == len(units) else "",
            }
            for index, unit in enumerate(units, 1)
        ],
    )
    master = [
        PlanSourceRow(
            2,
            {"Codigo Producto": "OIL", "Componente Controlado": "ACEITE", "Sistema": "MOTOR"},
        )
    ]
    policy = OutputQuotaPolicy(
        component="ACEITE",
        family="A",
        policy_type="liquid",
        unit="GLN",
        quota_quantity=None,
        window_km=15000,
    )
    facts = prepare_facts(
        context,
        master,
        {"1": ["1", "", "OPERATIVO", "A"]},
        [policy],
        [],
    )
    missing, explicit, uncertain = facts["evidence"][-3:]
    assert missing["unit"] == expected
    assert missing["payload"].get("assumed_unit", "") == expected
    assert missing["payload"]["issue"] == ""
    if expected:
        assert missing["payload"]["original_unit"] == ""
    assert explicit["unit"] == "BAL"
    assert uncertain["unit"] == ""
    assert uncertain["payload"]["issue"] == "Anulación sin unidad"


def test_distance_window_boundary_and_average_instead_of_median():
    vehicles = [
        {"padron": str(i), "family": "A", "minimum_peers": 10, "units": ["GLN"]} for i in range(4)
    ]
    distances = [
        {
            "padron": v["padron"],
            "day": END - timedelta(days=i),
            "distance_km": 2500,
            "invalid_count": 0,
        }
        for v in vehicles
        for i in range(8)
    ]
    windows = distance_windows(vehicles, distances, END, END - timedelta(days=100))
    assert windows["0"]["window_start"] == END - timedelta(days=5)
    assert windows["0"]["distance_km"] == 15000
    totals = {
        str(i): {"quantity": q, "quantity_incomplete": 0} for i, q in enumerate([90, 0, 0, 30])
    }
    result = evaluate_distance_windows(vehicles, windows, totals)
    row = next(r for r in result if r["padron"] == "0")
    assert row["family_rate"]["value"] == 10  # Mean of other buses: 0, 0, 30.
    assert row["family_rate"]["minimum_samples"] == 3
    assert row["fleet_rate"]["value"] is None
    assert row["fleet_rate"]["minimum_samples"] == 10
    assert row["family_difference_percent"] == 800
    assert row["rate_per_15000_km"] == 90

    totals["3"]["quantity_incomplete"] = True
    result = evaluate_distance_windows(vehicles, windows, totals)
    assert all(row["family_rate"]["value"] is None for row in result)
    review = next(row for row in result if row["padron"] == "3")
    assert review["family_rate"]["sample_count"] == 3
    assert review["family_rate"]["minimum_samples"] == 4


def test_short_missing_and_invalid_distance_windows():
    vehicles = [{"padron": "1", "family": "A", "minimum_peers": 1, "units": ["GLN"]}]
    short = [{"padron": "1", "day": END, "distance_km": 700, "invalid_count": 0}]
    windows = distance_windows(vehicles, short, END, START)
    row = evaluate_distance_windows(vehicles, windows, {"1": {"quantity": 7}})[0]
    assert row["rate_per_15000_km"] is None
    assert row["quantity"] == 7
    assert row["rank"] is None
    assert (
        "Historial inferior a 15.000 km"
        in distance_windows(vehicles, [], END, START)["1"]["issues"]
    )
    sparse = [
        {"padron": "1", "day": END - timedelta(days=2), "distance_km": 16000, "invalid_count": 0}
    ]
    explicit_zero = [
        {**sparse[0], "day": END - timedelta(days=i), "distance_km": 0} for i in (0, 1)
    ]
    windows = distance_windows(vehicles, sparse, END, START)
    assert windows == distance_windows(vehicles, [*sparse, *explicit_zero], END, START)
    assert not windows["1"]["issues"]
    assert (
        evaluate_distance_windows(vehicles, windows, {"1": {"quantity": 7}})[0]["rate_per_15000_km"]
        == 7
    )
    invalid = [{"padron": "1", "day": END, "distance_km": 16000, "invalid_count": 1}]
    assert "Kilometraje inválido" in distance_windows(vehicles, invalid, END, START)["1"]["issues"]


def test_compact_distance_index_preserves_windows_across_older_and_newer_cuts():
    rows = [
        {
            "padron": "1",
            "day": END - timedelta(days=i),
            "distance_km": 125.25,
            "invalid_count": int(i == 35),
        }
        for i in range(400)
    ]
    index = DailyDistanceIndex()
    # Read newest block, prepend older history, then append a newer day.
    for block in (
        rows[:180],
        rows[180:],
        [{"day": END + timedelta(days=1), "distance_km": 12, "invalid_count": 0}],
    ):
        index.extend(
            (r["day"], r["distance_km"], r["invalid_count"])
            for r in sorted(block, key=lambda r: r["day"])
        )
    rows += [{"padron": "1", "day": END + timedelta(days=1), "distance_km": 12, "invalid_count": 0}]
    for offset in (0, 30, 179, 250, 399, -1):
        cutoff = END - timedelta(days=offset)
        expected = distance_windows([{"padron": "1"}], rows, cutoff, END - timedelta(days=399))["1"]
        assert index.window(cutoff, END - timedelta(days=399)) == expected
    assert index.storage_bytes == len(rows) * 16
    with pytest.raises(ValueError, match="overlap"):
        index.extend([(END, 1, 0)])


def test_gallon_totals_keep_confirmed_subtotal_and_mark_unverified_conversion():
    vehicles = [dict(padron="1", units=["GLN"]), dict(padron="2", units=["BAL"])]
    totals = gallon_totals(
        vehicles,
        {"1": {"distance_km": 700}},
        [("1", "GLN", 99, 1), ("3", "LTR", "3.785411784", 0)],
        {"1": [("GLN", 3), ("LTR", "3.785411784"), ("BAL", 100)]},
    )

    assert totals == {
        "1": {"quantity": 4, "quantity_incomplete": 1, "distance_km": 700},
        "2": {"quantity": 0, "quantity_incomplete": 1},
        "3": {"quantity": 1, "quantity_incomplete": 0},
    }


def test_recent_comparison_uses_the_selected_bus_and_keeps_a_known_unit_issue_unknown():
    vehicles = [
        dict(padron="first", family="B", minimum_peers=4, units=["GLN"]),
        dict(padron="target", family="A", minimum_peers=0, units=["GLN"]),
    ]
    outputs = [("target", START, "GLN", 3, "Cantidad incierta"), ("target", END, "GLN", 0.25, "")]
    result = evaluate_recent_outputs(vehicles, "target", outputs, {START: None}, START, END)

    assert result["family"] == "A"
    assert result["items"][0]["quantity"] is None
    assert result["items"][1]["quantity"] == 0
    assert result["items"][-1]["quantity"] == 0.25
    assert result["total"]["quantity"] is result["total"]["distance_km"] is None
    assert result["total"]["fleet_quantity"] == {
        "value": 0,
        "sample_count": 1,
        "minimum_samples": 1,
    }


def test_recent_family_mean_requires_four_comparable_buses_from_the_same_family():
    vehicles = [dict(padron="external", family="B", minimum_peers=1, units=["GLN"])] + [
        dict(padron=padron, family="A", minimum_peers=1, units=["GLN"])
        for padron in ("target", "peer-1", "peer-2", "peer-3")
    ]
    outputs = [("target", START, "GLN", 2, ""), ("target", END, "GLN", 2, "Cantidad incierta")]
    outputs += [
        (padron, day, "GLN", quantity, "")
        for padron, quantity in (("external", 100), ("peer-1", 4), ("peer-2", 8), ("peer-3", 12))
        for day in (START, END)
    ]
    result = evaluate_recent_outputs(vehicles, "target", outputs, {}, START, END)

    assert result["items"][0]["family_quantity"] == {
        "value": 8,
        "sample_count": 3,
        "minimum_samples": 3,
    }
    assert result["items"][0]["fleet_quantity"]["value"] == 31
    assert result["items"][-1]["family_quantity"] == {
        "value": None,
        "sample_count": 3,
        "minimum_samples": 4,
    }


def test_recent_ranking_puts_fractional_confirmed_volume_before_zero_and_unknown_last():
    vehicles = [dict(padron=p, family="A", units=["GLN"]) for p in ("known", "zero", "unknown")]
    outputs = [("known", START, "GLN", 0.25, ""), ("unknown", START, "BAL", 9, "")]

    assert [
        (row["padron"], row["quantity"], row["rank"])
        for row in rank_recent_outputs(vehicles, outputs)
    ] == [
        ("known", 0.25, 1),
        ("zero", 0, 2),
        ("unknown", None, None),
    ]


@pytest.mark.parametrize("days", [1, 365])
def test_liquid_evaluation_includes_both_volume_boundaries_of_allowed_periods(days):
    start = END - timedelta(days=days - 1)
    quantities = [
        DailyQuantity("1", start - timedelta(days=1), "GLN", 5),
        DailyQuantity("1", start, "GLN", 0.25),
        DailyQuantity("1", END, "GLN", 0.5),
        DailyQuantity("1", END + timedelta(days=1), "GLN", 5),
    ]
    [row] = evaluate_period(
        [LiquidVehicle("1", "A", 0)],
        [DailyDistance("1", END, 0.5)],
        quantities,
        start=start,
        end=END,
        coverage_start=start,
        coverage_end=END,
        unit="GLN",
    )

    assert (row["quantity"], row["rate_per_15000_km"], row["issues"]) == (0.75, 22500, [])
    assert row["minimum_peers"] == 1
    assert row["fleet_rate"] == {"value": None, "sample_count": 0, "minimum_samples": 1}


@pytest.mark.parametrize("days", [0, 366])
def test_liquid_evaluation_rejects_empty_or_oversized_periods(days):
    with pytest.raises(ValueError, match="entre 1 y 365"):
        evaluate_period(
            [],
            [],
            [],
            start=END - timedelta(days=days - 1),
            end=END,
            coverage_start=START,
            coverage_end=END,
            unit="GLN",
        )


@pytest.mark.parametrize("invalid_km", [-1, float("nan")])
def test_period_with_one_invalid_distance_is_not_comparable_even_with_positive_travel(invalid_km):
    [row] = evaluate(
        [LiquidVehicle("1", "A")],
        [DailyDistance("1", START, 100), DailyDistance("1", END, invalid_km)],
        [DailyQuantity("1", END, "GLN", 1)],
    )

    assert row["distance_km"] > 0
    assert row["issues"] == ["Kilometraje inválido"]
    assert row["rate_per_15000_km"] is None


@pytest.mark.parametrize(
    ("quantity", "issue", "issues"),
    [
        (0, "", []),
        (0.125, "Incierto", ["Incierto"]),
        (-1, "", ["Cantidad inválida"]),
        (float("nan"), "", ["Cantidad inválida"]),
    ],
)
def test_period_keeps_confirmed_subtotal_when_an_output_is_invalid_or_uncertain(
    quantity, issue, issues
):
    [row] = evaluate(
        [LiquidVehicle("1", "A")],
        [DailyDistance("1", START, 15000)],
        [DailyQuantity("1", START, "GLN", 0.25), DailyQuantity("1", END, "GLN", quantity, issue)],
    )

    assert row["quantity"] == 0.25 and row["issues"] == issues
    assert row["rate_per_15000_km"] == (None if issues else 0.25)


def test_period_ranks_equal_fractional_rates_by_volume_before_padron():
    vehicles = [LiquidVehicle(p, "A", 1) for p in ("A", "B", "Z")]
    rows = evaluate(
        vehicles,
        [DailyDistance(p, END, km) for p, km in (("A", 3000), ("B", 6000), ("Z", 5000))],
        [DailyQuantity("A", END, "GLN", 0.1), DailyQuantity("B", END, "GLN", 0.2)],
    )

    assert [(row["padron"], row["rate_per_15000_km"], row["rank"]) for row in rows] == [
        ("B", 0.5, 1),
        ("A", 0.5, 2),
        ("Z", 0, 3),
    ]
    assert rows[0]["family_difference_percent"] == 100


def test_window_tracks_latest_movement_or_issue_at_the_first_day_of_month():
    first = END.replace(day=1)
    previous = first - timedelta(days=1)
    oldest = previous - timedelta(days=1)
    records = [
        ("recent", first, 0.25, 0),
        ("recent", previous, -1, 0),
        ("recent", oldest, 15000, 0),
        ("invalid", first, float("nan"), 0),
        ("invalid", previous, 15000, 0),
        ("prior", previous, 15000, 0),
        ("zero", first, 0, 0),
    ]
    vehicles = [
        dict(padron=p, family="A", minimum_peers=0, units=["GLN"])
        for p in ("recent", "invalid", "prior", "zero")
    ]
    distances = [
        dict(padron=p, day=day, distance_km=km, invalid_count=bad) for p, day, km, bad in records
    ]
    windows = distance_windows(vehicles, distances, END, oldest)

    assert [windows[p]["no_distance_in_month"] for p in ("recent", "invalid", "prior", "zero")] == [
        False,
        False,
        True,
        True,
    ]
    assert [
        windows[p]["last_distance_ordinal"] for p in ("recent", "invalid", "prior", "zero")
    ] == [
        first.toordinal(),
        previous.toordinal(),
        previous.toordinal(),
        0,
    ]
    assert windows["recent"]["issues"] == windows["invalid"]["issues"] == ["Kilometraje inválido"]
    assert windows["prior"]["issues"] == []
    result = evaluate_distance_windows(vehicles, windows, {p: {"quantity": 0} for p in windows})
    assert all(row["minimum_peers"] == 1 for row in result)


def test_index_rejects_duplicate_unordered_or_overlapping_dates_without_changing_cached_rows():
    index = DailyDistanceIndex()
    end, middle = END, END - timedelta(days=1)
    start = middle - timedelta(days=5)
    index.extend([(middle, 2000, 0), (end, 13000, 0)])
    expected = index.window(end, start)

    for original in (
        [(middle, 1, 0), (middle, 2, 0)],
        [(start, 1, 0), (end, 1, 0), (middle, 1, 0)],
    ):
        with pytest.raises(ValueError, match="unique and ascending"):
            index.extend(original)
    for overlap in ([(end, 1, 0)], [(start, 1, 0), (middle, 1, 0)]):
        with pytest.raises(ValueError, match="overlap"):
            index.extend(overlap)
    assert index.window(end, start) == expected
    assert index.storage_bytes == 32


def test_recent_activity_in_first_calendar_month_keeps_date_min_as_lower_bound():
    rows = [dict(last_distance_ordinal=1, status="comparable", padron="1")]

    assert rank_recent_activity(rows, date.min) == (date.min, [dict(rows[0], rank=1)])


def test_prepared_input_facts_keep_coverage_scope_and_unique_units():
    fleet = {"1": ["1", "", "OPERATIVO", "A"]}
    master = [
        PlanSourceRow(
            2, {"Codigo Producto": "OIL", "Componente Controlado": "ACEITE", "Sistema": "MOTOR"}
        )
    ]
    policy = OutputQuotaPolicy("ACEITE", "A", "liquid", "GLN", None, 15000)
    outputs = [
        dict(
            _padron="1",
            _code="OIL",
            _fecha=END,
            _source_row=i,
            _ot="OT",
            Unidad="GLN",
            Cantidad=amount,
        )
        for i, amount in ((2, 0.25), (3, 0.5))
    ]
    after = END + timedelta(days=1)
    context = SimpleNamespace(
        cutoff=END,
        liquid_net_rows=outputs,
        km={"1": [(START, 100, 100), (END, float("nan"), 100), (after, 1, 101)]},
    )
    sales = [
        PlanSourceRow(i, {"Fecha Movimiento": day, "Sede": "COGORNO"})
        for i, day in enumerate((END, END, "inválida", after), 2)
    ]

    result = prepare_facts(context, master, fleet, [policy], sales)

    key = "ACEITE\0MOTOR"
    assert result["liquids"][key]["vehicles"]["1"]["units"] == ["GLN"]
    assert result["quantities"] == [
        dict(liquid_key=key, padron="1", day=END, unit="GLN", quantity=0.75, issue="")
    ]
    assert result["distances"] == [
        dict(padron="1", day=START, distance_km=100, invalid_count=0),
        dict(padron="1", day=END, distance_km=0, invalid_count=1),
    ]
    assert (result["coverage_start"], result["coverage_end"]) == (END, END)
    for partial_context, partial_sales in (
        (SimpleNamespace(cutoff=END, liquid_net_rows=outputs, km={}), sales),
        (context, []),
    ):
        partial = prepare_facts(partial_context, master, fleet, [policy], partial_sales)
        assert partial["coverage_start"] is partial["coverage_end"] is None
