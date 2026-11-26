import importlib.util
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from allin_core import IndependentComponentPolicy
from allin_core import erp_events as erp
from allin_core.component_progress import build_component_context
from allin_core.historical_life import build_historical_life, historical_minimum_intervals
from allin_core.maintenance_package import PlanSourceRow
from allin_core.preventive_status import OdometerReading
from allin_core.repeated_outputs import OutputQuotaPolicy


def event(day, km, code="ALT.N", condition="Nuevo", padron="500", system="ELECTRICO"):
    return [
        day,
        f"OT-{day}",
        padron,
        code,
        "Alternador ERP",
        1,
        "ALTERNADOR",
        system,
        "",
        km,
        condition,
        40000,
        "Plan",
        condition,
        "Codigo unico",
    ]


def context(events):
    return replace(
        build_component_context([], [], [], {}, {}, date(2026, 10, 1)),
        historical_events=events,
        exact_frequency={("FAMILIA A", "ALT.N"): 40000, ("FAMILIA A", "ALT.R"): 40000},
    )


def summary(snapshots, family="", code="", condition="GLOBAL", system="ELECTRICO"):
    snapshot = next(s for s in snapshots if s["system"] == system)
    return next(
        s
        for s in snapshot["summaries"]
        if (s["family"], s["code"], s["condition"]) == (family, code, condition)
    )


def test_history_attributes_to_previous_code_and_keeps_short_and_long_intervals():
    fleet = {str(p): [str(p), "", "", "FAMILIA A"] for p in range(500, 504)}
    events = []
    for padron, distance in zip(fleet, [1000, 20000, 40000, 100000], strict=True):
        events.extend(
            [
                event("2026-01-01", 100000, padron=padron),
                event("2026-02-01", 100000 + distance, "ALT.R", "Reparado", padron),
            ]
        )
    intervals, snapshots = build_historical_life(context(events), fleet, [])
    row = summary(snapshots, "FAMILIA A", "ALT.N", "NUEVO")
    assert row["median_km"] == 30000
    assert row["p25_km"] == 15250
    assert row["p75_km"] == 55000
    assert row["minimum_km"] == 1000
    assert row["maximum_km"] == 100000
    assert row["affected_vehicles"] == 4
    assert row["frequency_min_km"] == 40000
    assert all(i.code == "ALT.N" and i.condition == "NUEVO" for i in intervals)
    assert summary(snapshots, code="ALT.R")["valid_intervals"] == 0


def test_invalid_boundaries_are_preserved_and_open_intervals_do_not_count():
    events = [
        event("2026-01-01", 10000),
        event("2026-02-01", 0),
        event("2026-03-01", 30000, "", "No resuelta"),
        event("2026-04-01", 40000),
        event("2026-05-01", 35000),
        event("2026-05-01", 36000),
    ]
    intervals, snapshots = build_historical_life(
        context(events), {"500": ["", "", "", "FAMILIA A"]}, []
    )
    assert len(intervals) == 5
    assert all(not i.valid for i in intervals)
    assert summary(snapshots)["median_km"] is None
    assert summary(snapshots)["excluded_intervals"] == 5
    assert intervals[2].issue == "Condición inicial no resuelta."


def test_rounded_zero_distance_does_not_count_as_a_liquid_interval():
    fleet = {"500": ["500", "", "", "FAMILIA A"]}
    events = [
        event("2026-01-01", 500),
        event("2026-01-02", 500.0004),
        event("2026-01-02", 500.5),
    ]
    ctx = replace(context(events), output_interval_events=events)
    policies = [OutputQuotaPolicy("ALTERNADOR", "FAMILIA A", "liquid", "L", None, 15000)]
    intervals, snapshots = build_historical_life(ctx, fleet, policies)
    assert intervals[0].distance_km == 0
    assert intervals[0].issue == "Kilometraje sin avance o con retroceso."
    assert intervals[1].valid and intervals[1].distance_km == 0.5
    assert summary(snapshots)["valid_intervals"] == 1


def test_positive_subkilometer_anchors_form_a_valid_historical_interval():
    events = [event("2026-01-01", 0.25), event("2026-01-02", 0.75)]
    fleet = {"500": ["500", "", "", "FAMILIA A"]}
    intervals, snapshots = build_historical_life(context(events), fleet, [])
    (interval,) = intervals
    assert interval.valid and interval.distance_km == 0.5
    assert summary(snapshots)["valid_intervals"] == 1


@pytest.mark.parametrize(
    "planned, independent, expected",
    [(None, None, None), (None, 180000, 180000), (40000, 180000, 40000)],
)
def test_historical_reference_resolves_plan_before_independent_control(
    planned, independent, expected
):
    events = [event("2026-01-01", 1000), event("2026-02-01", 2000)]
    fleet = {"500": ["500", "", "", "FAMILIA A"]}
    ctx = replace(
        context(events),
        exact_frequency={("FAMILIA A", "ALT.N"): planned} if planned is not None else {},
        independent_policies=(
            {"ALTERNADOR": IndependentComponentPolicy("ALTERNADOR", independent)}
            if independent is not None
            else {}
        ),
    )
    _, snapshots = build_historical_life(ctx, fleet, [])
    row = summary(snapshots, code="ALT.N")
    assert (row["frequency_min_km"], row["frequency_max_km"]) == (expected, expected)
    assert row["missing_references"] == int(expected is None)


def test_exact_code_reference_keeps_an_explicitly_unresolved_vehicle_frequency():
    fleet = {p: [p, "", "", "FAMILIA A"] for p in ("500", "501")}
    events = [event("2026-01-01", 500, padron=p) for p in fleet]
    ctx = replace(
        context(events),
        operational_frequencies={
            "ALT.N": (25000, "General"),
            ("501", "ALT.N"): (None, "Faltan datos técnicos"),
        },
    )
    _, snapshots = build_historical_life(ctx, fleet, [])
    row = summary(snapshots, family="FAMILIA A", code="ALT.N")
    assert (row["frequency_min_km"], row["frequency_max_km"], row["missing_references"]) == (
        25000,
        25000,
        1,
    )


def test_last_historical_change_uses_date_odometer_then_order_with_first_exact_tie():
    first = event("2026-01-01", 2000, condition="General")
    first[1] = "OT-C"
    tie = [*first]
    tie[3] = "OTRA.N"
    same_km = [*first]
    same_km[1] = "OT-A"
    later_unresolved = event("2026-02-01", 2500, condition="No resuelta")
    lower_km = event("2026-01-01", 1000)
    lower_km[1] = "OT-Z"
    result = erp.build_last_change_index([first, [1], later_unresolved, tie, same_km, lower_km])
    assert result[("500", "ALTERNADOR", "ELECTRICO")] is first


def test_repaired_multicode_events_feed_repaired_and_family_without_duplicate_code_attribution():
    fleet = {str(p): [str(p), "", "", "FAMILIA A"] for p in range(500, 504)}
    events = [
        e
        for p in fleet
        for e in [
            event("2026-01-01", 10000, "ALT.N | ALT.R", "Reparado", p),
            event("2026-02-01", 30000, padron=p),
        ]
    ]
    intervals, snapshots = build_historical_life(context(events), fleet, [])
    assert summary(snapshots)["median_km"] == 20000
    assert summary(snapshots, "FAMILIA A", condition="REPARADO")["valid_intervals"] == 4
    assert summary(snapshots, code="ALT.N")["valid_intervals"] == 0
    assert all(not i.code for i in intervals)
    assert summary(snapshots)["unattributed_intervals"] == 4


def test_minimum_sample_and_homonymous_systems_and_explicit_consumption_policies():
    events = [
        event("2026-01-01", 10000),
        event("2026-02-01", 30000),
        event("2026-01-01", 50000, system="OTRO"),
        event("2026-02-01", 60000, system="OTRO"),
    ]
    fleet = {"500": ["", "", "", "FAMILIA A"]}
    intervals, snapshots = build_historical_life(context(events), fleet, [])
    assert len(snapshots) == 2
    assert summary(snapshots)["median_km"] is None
    assert summary(snapshots, system="OTRO")["valid_intervals"] == 1
    policy = OutputQuotaPolicy("ALTERNADOR", "FAMILIA A", "installed_units", "UN", 2, 15000)
    intervals, snapshots = build_historical_life(context(events), fleet, [policy])
    assert all(not i.valid and i.issue for i in intervals)
    assert summary(snapshots)["excluded_intervals"] == 1
    assert historical_minimum_intervals([]) == 4
    assert (
        historical_minimum_intervals([{"Parametro": "MIN_INTERVALOS_HIST_SELECCION", "Valor": 7}])
        == 7
    )
    assert (
        historical_minimum_intervals(
            [{"Parametro": "MIN_INTERVALOS_HIST_SELECCION", "Valor": "NaN"}]
        )
        == 4
    )


@pytest.mark.parametrize(
    "initial_codes,condition,owner",
    [
        (["ALT.N", "ALT.R"], "REPARADO", ""),
        (["ALT.N", "ALT.U"], "REPARADO", ""),
        (["WEICHAI8"], "NUEVO", "WEICHAI8"),
    ],
)
def test_real_event_builder_publishes_new_condition_without_duplicate_code_life(
    initial_codes, condition, owner
):
    fleet = {str(p): [str(p), "", "", "FAMILIA A"] for p in range(500, 504)}
    masters = [
        PlanSourceRow(
            n,
            {
                "Codigo Producto": code,
                "Activo en Ficha": "SI",
                "Componente Controlado": "ALTERNADOR",
                "Sistema": "ELECTRICO",
                "Cantidad Minima Cambio": 1,
            },
        )
        for n, code in enumerate(sorted(set([*initial_codes, "ALT.N"])), 2)
    ]
    sales = []
    for padron in fleet:
        for day, codes in [(date(2026, 1, 1), initial_codes), (date(2026, 3, 1), ["ALT.N"])]:
            for code in codes:
                sales.append(
                    PlanSourceRow(
                        len(sales) + 2,
                        {
                            "Padron": padron,
                            "Codigo Producto": code,
                            "Cantidad": 1,
                            "Fecha Movimiento": day,
                            "Orden Mantenimiento": f"{padron}-{day}",
                            "Descripcion": "Alternador ERP",
                            "Unidad": "UN",
                        },
                    )
                )
    readings = {
        p: [
            OdometerReading(date(2026, 1, 1), 10000, 1),
            OdometerReading(date(2026, 3, 1), 20000, 2),
        ]
        for p in fleet
    }
    ctx = build_component_context([], masters, sales, fleet, readings, date(2026, 10, 1))
    intervals, snapshots = build_historical_life(ctx, fleet, [])
    assert len(intervals) == 4
    assert all(i.valid and i.condition == condition and i.code == owner for i in intervals)
    assert summary(snapshots, "FAMILIA A", condition=condition)["median_km"] == 20000
    assert summary(snapshots)["valid_intervals"] == 4
    assert snapshots[0]["rules_version"] == "historical-life-v5"
    if not owner:
        assert summary(snapshots, code="ALT.N")["valid_intervals"] == 0
        assert summary(snapshots)["unattributed_intervals"] == 4


def test_liquid_outputs_include_refills_and_publish_exact_scopes_with_invalid_boundaries():
    fleet = {str(p): [str(p), "", "", "FAMILIA A"] for p in range(500, 504)}
    events = []
    for padron, distance in zip(fleet, [1000, 20000, 40000, 100000], strict=True):
        events.extend(
            [
                event("2026-01-01", 10000, padron=padron),
                event("2026-02-01", 10000 + distance, padron=padron),
                event("2026-03-01", 0, padron=padron),
                event("2026-04-01", 150000, padron=padron),
            ]
        )
    policy = OutputQuotaPolicy("ALTERNADOR", "FAMILIA A", "liquid", "LT", 0, 15000)
    intervals, snapshots = build_historical_life(context(events), fleet, [policy])
    assert len(intervals) == 12
    for family, code in [("", ""), ("FAMILIA A", ""), ("", "ALT.N"), ("FAMILIA A", "ALT.N")]:
        row = summary(snapshots, family, code)
        assert row["metric_kind"] == "output_interval"
        assert row["median_km"] == 30000
        assert row["valid_intervals"] == row["affected_vehicles"] == 4
        assert row["excluded_intervals"] == 8
        assert row["frequency_min_km"] == 40000
    assert all("kilometraje" in i.issue for i in intervals if not i.valid)


def test_liquid_positive_same_day_intervals_count_but_missing_km_and_rollback_do_not():
    events = [
        event("2026-01-01", 10000, "", "No resuelta"),
        event("2026-01-01", 11000),
        event("2026-02-01", 9000),
        event("2026-03-01", float("nan")),
    ]
    policy = OutputQuotaPolicy("ALTERNADOR", "FAMILIA A", "liquid", "LT", 0, 15000)
    intervals, snapshots = build_historical_life(
        context(events), {"500": ["", "", "", "FAMILIA A"]}, [policy]
    )
    assert intervals[0].valid and intervals[0].distance_km == 1000
    assert "retroceso" in intervals[1].issue
    assert "Falta kilometraje" in intervals[2].issue
    assert summary(snapshots)["metric_kind"] == "output_interval"
    assert summary(snapshots)["valid_intervals"] == 1
    assert summary(snapshots)["excluded_intervals"] == 2


def test_liquid_metric_is_scoped_to_policy_family_instead_of_component_name():
    fleet = {"500": ["", "", "", "FAMILIA A"], "501": ["", "", "", "FAMILIA B"]}
    events = [
        e
        for p in fleet
        for e in [event("2026-01-01", 10000, padron=p), event("2026-02-01", 30000, padron=p)]
    ]
    policy = OutputQuotaPolicy("ALTERNADOR", "FAMILIA A", "liquid", "LT", 0, 15000)
    _, snapshots = build_historical_life(context(events), fleet, [policy])
    assert summary(snapshots)["metric_kind"] == "output_interval"
    assert summary(snapshots, "FAMILIA A")["metric_kind"] == "output_interval"
    assert summary(snapshots, "FAMILIA B")["metric_kind"] == "observed_life"


def test_liquid_builder_keeps_small_net_refills_without_changing_operational_events():
    fleet = {"500": ["", "", "", "FAMILIA A"]}
    masters = [
        PlanSourceRow(
            2,
            {
                "Codigo Producto": "ALT.N",
                "Activo en Ficha": "SI",
                "Componente Controlado": "ALTERNADOR",
                "Sistema": "ELECTRICO",
                "Cantidad Minima Cambio": 10,
            },
        )
    ]
    sales = [
        PlanSourceRow(
            n + 2,
            {
                "Padron": "500",
                "Codigo Producto": "ALT.N",
                "Cantidad": quantity,
                "Fecha Movimiento": date(2026, month, 1),
                "Orden Mantenimiento": f"OT-{month}",
                "Descripcion": "Relleno",
                "Descripcion Formulario": movement,
                "Unidad": " lt ",
            },
        )
        for n, (month, quantity, movement) in enumerate(
            [
                (1, 12, "Salida"),
                (2, 0.5, "Salida"),
                (3, 2, "Salida"),
                (3, -2, "Anulacion Salida"),
                (4, 1, "Salida"),
                (5, 1, "Salida"),
                (6, 12, "Salida"),
            ]
        )
    ]
    readings = {
        "500": [OdometerReading(date(2026, month, 1), 10000, month) for month in range(1, 7)]
    }
    baseline = build_component_context([], masters, sales, fleet, readings, date(2026, 10, 1))
    ctx = build_component_context(
        [],
        masters,
        sales,
        fleet,
        readings,
        date(2026, 10, 1),
        output_interval_families={("ALTERNADOR", "FAMILIA A")},
    )
    assert ctx.latest == baseline.latest
    assert ctx.historical_events == baseline.historical_events
    assert len(ctx.output_interval_events) == 5
    assert all(event[0] != "2026-03-01" for event in ctx.output_interval_events)
    policy = OutputQuotaPolicy("ALTERNADOR", "FAMILIA A", "liquid", "LT", 0, 15000)
    intervals, snapshots = build_historical_life(ctx, fleet, [policy])
    assert len(intervals) == 4
    assert summary(snapshots)["median_km"] == 10000
    assert summary(snapshots)["valid_intervals"] == 4
    assert summary(snapshots)["affected_vehicles"] == 1
    rate = summary(snapshots)["quantity_rates"][0]
    assert rate["unit"] == "LT"
    assert rate["total_quantity"] == 14.5
    assert rate["total_distance_km"] == 50000
    assert rate["rate_per_15000_km"] == 4.35
    assert intervals[1].evidence["start_quantities"] == [
        {"unit": "LT", "quantity": 0.5, "issue": ""}
    ]


def test_quantity_rate_is_ratio_of_totals_not_mean_of_rates_and_keeps_initial_code():
    fleet = {str(p): [str(p), "", "", "FAMILIA A"] for p in range(500, 504)}
    events = []
    quantities = {}
    for padron, distance in zip(fleet, [1000, 10000, 20000, 100000], strict=True):
        events.extend(
            [
                event("2026-01-01", 10000, padron=padron),
                event("2026-02-01", 10000 + distance, "ALT.R", "Reparado", padron),
            ]
        )
        quantities[(padron, "2026-01-01", "OT-2026-01-01", "ALTERNADOR", "ELECTRICO")] = [
            {"unit": "LT", "quantity": 10}
        ]
        quantities[(padron, "2026-02-01", "OT-2026-02-01", "ALTERNADOR", "ELECTRICO")] = [
            {"unit": "LT", "quantity": 9999}
        ]
    policy = OutputQuotaPolicy("ALTERNADOR", "FAMILIA A", "liquid", "LT", 0, 15000)
    intervals, snapshots = build_historical_life(
        replace(context(events), output_interval_quantities=quantities), fleet, [policy]
    )
    for family, code in [("", ""), ("FAMILIA A", ""), ("", "ALT.N"), ("FAMILIA A", "ALT.N")]:
        rate = summary(snapshots, family, code)["quantity_rates"][0]
        assert rate == {
            "unit": "LT",
            "total_quantity": 40,
            "total_distance_km": 131000,
            "intervals": 4,
            "affected_vehicles": 4,
            "rate_per_15000_km": 4.580153,
        }
    assert summary(snapshots, code="ALT.R")["quantity_rates"] == []
    assert all(
        i.evidence["start_quantities"] == [{"unit": "LT", "quantity": 10}] for i in intervals
    )


def test_quantity_units_and_missing_data_are_separated_and_invalid_km_do_not_contribute():
    fleet = {str(p): [str(p), "", "", "FAMILIA A"] for p in range(500, 506)}
    events = []
    quantities = {}
    for padron in fleet:
        events.extend(
            [
                event("2026-01-01", 10000, "ALT.N | OTHER", "Nuevo", padron),
                event("2026-02-01", 20000 if padron != "505" else 0, padron=padron),
            ]
        )
        quantities[(padron, "2026-01-01", "OT-2026-01-01", "ALTERNADOR", "ELECTRICO")] = (
            [{"unit": "LT", "quantity": 10}, {"unit": "GL", "quantity": 2}]
            if padron != "504"
            else [{"unit": "", "quantity": 99}]
        )
    policy = OutputQuotaPolicy("ALTERNADOR", "FAMILIA A", "liquid", "LT", 0, 15000)
    _, snapshots = build_historical_life(
        replace(context(events), output_interval_quantities=quantities), fleet, [policy]
    )
    row = summary(snapshots)
    assert row["valid_intervals"] == 5 and row["excluded_intervals"] == 1
    assert row["quantity_missing_intervals"] == 1
    assert row["quantity_rates"] == [
        {
            "unit": "GL",
            "total_quantity": 8,
            "total_distance_km": 40000,
            "intervals": 4,
            "affected_vehicles": 4,
            "rate_per_15000_km": 3,
        },
        {
            "unit": "LT",
            "total_quantity": 40,
            "total_distance_km": 40000,
            "intervals": 4,
            "affected_vehicles": 4,
            "rate_per_15000_km": 15,
        },
    ]
    assert summary(snapshots, code="ALT.N")["quantity_rates"] == []


def test_quantity_sample_minimum_and_missing_unit_do_not_remove_life_intervals():
    fleet = {"500": ["", "", "", "FAMILIA A"]}
    events = [event(f"2026-0{month}-01", month * 10000) for month in range(1, 6)]
    quantities = {
        ("500", e[0], e[1], "ALTERNADOR", "ELECTRICO"): [{"unit": "LT", "quantity": 10}]
        for e in events[:3]
    }
    policy = OutputQuotaPolicy("ALTERNADOR", "FAMILIA A", "liquid", "LT", 0, 15000)
    _, snapshots = build_historical_life(
        replace(context(events), output_interval_quantities=quantities), fleet, [policy]
    )
    row = summary(snapshots)
    assert row["median_km"] == 10000
    assert row["valid_intervals"] == 4
    assert row["quantity_missing_intervals"] == 1
    assert row["quantity_rates"][0]["intervals"] == 3
    assert row["quantity_rates"][0]["rate_per_15000_km"] is None


@pytest.mark.parametrize(
    "quantity, unit, issue",
    [
        (0, "L", ""),
        (-1, "L", ""),
        (float("nan"), "L", ""),
        (float("inf"), "L", ""),
        (3, "", ""),
        (3, "L", "Anulación sin unidad"),
    ],
)
def test_unusable_start_quantity_does_not_claim_liquid_consumption(quantity, unit, issue):
    fleet = {"500": ["500", "", "", "FAMILIA A"]}
    events = [event("2026-01-01", 1000), event("2026-02-01", 2000)]
    ctx = replace(
        context(events),
        output_interval_quantities={
            ("500", events[0][0], events[0][1], "ALTERNADOR", "ELECTRICO"): [
                {"unit": unit, "quantity": quantity, "issue": issue}
            ],
        },
    )
    policy = OutputQuotaPolicy("ALTERNADOR", "FAMILIA A", "liquid", "L", 0, 15000)
    _, snapshots = build_historical_life(ctx, fleet, [policy], minimum_intervals=1)
    row = summary(snapshots)
    assert row["valid_intervals"] == 1
    assert row["quantity_missing_intervals"] == 1
    assert row["quantity_rates"] == []


def test_liquid_quantity_cancellations_do_not_cross_units_or_duplicate_master_targets():
    fleet = {"500": ["", "", "", "FAMILIA A"]}
    master = {
        "Codigo Producto": "ALT.N",
        "Activo en Ficha": "SI",
        "Componente Controlado": "ALTERNADOR",
        "Sistema": "ELECTRICO",
    }
    masters = [PlanSourceRow(2, master), PlanSourceRow(3, {**master, "Precio Referencial": 99})]
    sales = [
        PlanSourceRow(
            n + 2,
            {
                "Padron": "500",
                "Codigo Producto": "ALT.N",
                "Cantidad": quantity,
                "Unidad": unit,
                "Fecha Movimiento": date(2026, 1, 1),
                "Orden Mantenimiento": "OT-1",
                "Descripcion Formulario": movement,
            },
        )
        for n, (quantity, unit, movement) in enumerate(
            [
                (10, "LT", "Salida"),
                (5, "GL", "Salida"),
                (3, "LT", "Anulacion"),
                (1, "GL", "Anulacion"),
            ]
        )
    ]
    ctx = build_component_context(
        [],
        masters,
        sales,
        fleet,
        {},
        date(2026, 10, 1),
        output_interval_families={("ALTERNADOR", "FAMILIA A")},
    )
    assert ctx.output_interval_quantities[
        ("500", "2026-01-01", "OT-1", "ALTERNADOR", "ELECTRICO")
    ] == [{"unit": "GL", "quantity": 4, "issue": ""}, {"unit": "LT", "quantity": 7, "issue": ""}]
    unknown_cancellation = PlanSourceRow(10, {**sales[-1].values, "Unidad": "", "Cantidad": 1})
    ctx = build_component_context(
        [],
        masters,
        [*sales, unknown_cancellation],
        fleet,
        {},
        date(2026, 10, 1),
        output_interval_families={("ALTERNADOR", "FAMILIA A")},
    )
    assert ctx.output_interval_quantities[
        ("500", "2026-01-01", "OT-1", "ALTERNADOR", "ELECTRICO")
    ] == [
        {
            "unit": "GL",
            "quantity": 4,
            "issue": "Anulación sin unidad; cantidad neta no confirmada.",
        },
        {
            "unit": "LT",
            "quantity": 7,
            "issue": "Anulación sin unidad; cantidad neta no confirmada.",
        },
    ]


def test_compatible_historical_intervals_and_medians_match_frozen_generator():
    path = Path(__file__).resolve().parents[2] / "legacy/source/crear_ficha_local_v1.py"
    spec = importlib.util.spec_from_file_location("historical_reference", path)
    reference = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(reference)
    finally:
        sys.dont_write_bytecode = previous
    fleet = {str(p): [str(p), "", "", "FAMILIA A"] for p in range(500, 504)}
    events = []
    for padron, distance in zip(fleet, [1000, 20000, 40000, 100000], strict=True):
        events.extend(
            [
                event("2026-01-01", 10000, padron=padron),
                event("2026-03-01", 10000 + distance, "ALT.R", "Reparado", padron),
                event("2026-06-01", 10000 + distance + 15000, "ALT.N", "Nuevo", padron),
            ]
        )
    history, _, _ = reference.build_historial(events, {}, {})
    expected = reference.build_life_references(history, fleet, {})
    intervals, snapshots = build_historical_life(context(events), fleet, [])
    assert sorted(i.distance_km for i in intervals) == sorted(r[7] for r in history)
    for condition in ("NUEVO", "REPARADO"):
        actual = summary(snapshots, condition=condition)
        statistic = expected["flota"][("ALTERNADOR", "ELECTRICO", condition)]
        assert round(actual["median_km"]) == statistic[0]
        assert actual["valid_intervals"] == statistic[1]
        assert actual["affected_vehicles"] == statistic[2]
