from datetime import date, timedelta

import pytest
from allin_core.liquid_consumption import (
    DailyDistance,
    DailyQuantity,
    LiquidVehicle,
    evaluate_period,
    evaluate_recent_outputs,
    month_periods,
    period_start,
    rank_recent_activity,
)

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
    from allin_core.liquid_consumption import gallons

    assert gallons("3.785411784", unit) == pytest.approx(1)


def test_unrecognized_units_are_never_assumed_to_be_volume():
    from allin_core.liquid_consumption import gallons

    assert gallons(4, "UN") is None
    assert gallons(4, "") is None
    assert gallons(4, "ML") is None
    assert gallons(4, "galones") == 4


def test_mixed_units_share_one_distance_and_keep_unknown_volume_for_review():
    from allin_core.liquid_consumption import gallon_totals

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
    from allin_core.liquid_consumption import prepare_facts
    from allin_core.maintenance_package import PlanSourceRow
    from allin_core.preventive_status import OdometerReading
    from allin_core.repeated_outputs import OutputQuotaPolicy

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
    from types import SimpleNamespace

    from allin_core.liquid_consumption import prepare_facts
    from allin_core.maintenance_package import PlanSourceRow
    from allin_core.repeated_outputs import OutputQuotaPolicy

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
    from allin_core.liquid_consumption import distance_windows, evaluate_distance_windows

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
    from allin_core.liquid_consumption import distance_windows, evaluate_distance_windows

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
    from allin_core.liquid_consumption import DailyDistanceIndex, distance_windows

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
