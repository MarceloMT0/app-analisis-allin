from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from allin_core import OdometerReading
from allin_core.historical_demand import (
    aggregate_historical_products,
    build_historical_demand,
    daily_exposure,
    demand_projection,
    window_start,
)
from test_projection import movement, readings, selection, sources, status


def calculate(*, history=None, buses=4, reading_map=None, projection=None, patch=None, scopes=None):
    chosen = selection()
    statuses = [status(str(i)) for i in range(buses)]
    chosen["technical_profiles"] = {s.padron: chosen["technical_profiles"]["564"] for s in statuses}
    chosen["movements"] = (
        history
        if history is not None
        else [
            replace(
                movement(padron=str(i % 3), ot=str(i)),
                quantity=10,
                movement_date=date(2026, 2, 1) + timedelta(days=i),
            )
            for i in range(6)
        ]
    )
    if patch:
        patch(chosen)
    return build_historical_demand(
        statuses,
        reading_map or {s.padron: readings(61) for s in statuses},
        date(2026, 3, 3),
        projection or {"needs": []},
        master_rows=sources()[1],
        component_scopes=scopes,
        **chosen,
    )


def rows(product, kind, **match):
    return [
        r
        for r in product["rows"]
        if r["kind"] == kind and all(r.get(k) == v for k, v in match.items())
    ]


def test_zero_event_buses_contribute_and_rates_use_units_not_event_medians():
    result = calculate()
    backing = rows(result, "support")[0]
    assert backing["events"] == 6 and backing["event_buses"] == 3 and backing["buses"] == 4
    assert backing["months"] == 12
    assert Decimal(backing["distance"]) == 4 * 61 * 100
    need = rows(result, "need", padron="3", horizon=30)[0]
    assert Decimal(need["expected_quantity"]) == Decimal(60) / 24400 * 3000
    assert need["origin"] == "flota" and need["code"] == "A.N"


def test_new_and_repaired_quantities_are_both_forecast_as_new_products():
    history = [
        replace(
            movement(padron=str(i % 3), ot=str(i)),
            quantity=10,
            code="A.R" if i < 3 else "A.N",
            condition="Reparado" if i < 3 else "Nuevo",
        )
        for i in range(6)
    ]

    def patch(chosen):
        chosen["catalog"]["A.R"] = SimpleNamespace(
            **vars(chosen["catalog"]["A.N"]) | {"code": "A.R"}
        )

    result = calculate(history=history, patch=patch)
    assert Decimal(rows(result, "support")[0]["quantity"]) == 60
    assert all(r["code"] == "A.N" for r in rows(result, "need"))


def test_missing_daily_km_excludes_its_events_but_keeps_other_valid_portions():
    readings_map = {str(i): readings(61) for i in range(4)}
    readings_map["0"] = [r for r in readings_map["0"] if r.reading_date != date(2026, 2, 1)]
    result = calculate(reading_map=readings_map)
    backing = rows(result, "support")[0]
    assert backing["events"] == 5
    assert Decimal(backing["distance"]) == 24300
    assert any("Salida en un día" in r["reason"] for r in rows(result, "quality"))


def test_first_odometer_is_a_baseline_and_zero_is_valid_negative_is_not():
    sample = readings(4)
    sample[2] = replace(sample[2], distance_km=0)
    sample[3] = replace(sample[3], distance_km=-5)
    exposure = daily_exposure(sample, date(2026, 3, 3))
    assert sample[0].reading_date not in exposure
    assert exposure[sample[2].reading_date] == 0
    assert sample[3].reading_date not in exposure
    assert sum(exposure.values()) == 200


def test_insufficient_backing_is_unknown_not_zero_and_uses_24_months():
    result = calculate(history=[movement(padron="0")])
    assert rows(result, "support")[0]["months"] == 24
    need = rows(result, "need")[0]
    assert need["additional_quantity"] is None
    assert "Respaldo insuficiente" in need["reason"]


def test_subtract_only_same_bus_same_system_and_horizon_keep_mp_if_larger():
    plan = dict(
        need_id="mp-1",
        padron="0",
        family="FAMILIA A",
        component="FILTRO",
        system="MOTOR",
        maintenance_type="MP2",
        planned_quantity=10,
        planned_unit="UN",
        projected_date="2026-04-10",
    )
    projection = {"needs": [dict(plan, issues=["Aviso del plan"])]}
    demand_input = demand_projection(projection)
    assert demand_input == {"needs": [plan]}
    result = calculate(projection=demand_input)
    assert result == calculate(projection=projection)
    early = rows(result, "need", padron="0", horizon=30)[0]
    later = rows(result, "need", padron="0", horizon=60)[0]
    other = rows(result, "need", padron="1", horizon=60)[0]
    assert early["preventive_quantity"] == "0"
    assert later["preventive_quantity"] == "10"
    assert Decimal(later["additional_quantity"]) == Decimal(other["additional_quantity"]) - 10
    larger_plan = demand_projection({"needs": [dict(plan, planned_quantity=100)]})
    assert larger_plan != demand_input
    large = calculate(projection=larger_plan)
    later = rows(large, "need", padron="0", horizon=60)[0]
    assert later["additional_quantity"] == "0" and later["total_quantity"] == "100"


def test_unknown_history_keeps_known_preventive_quantity():
    plan = dict(
        need_id="mp",
        padron="0",
        family="FAMILIA A",
        component="FILTRO",
        system="MOTOR",
        maintenance_type="MP1",
        planned_quantity=4,
        planned_unit="UN",
        projected_date="2026-03-03",
    )
    result = calculate(history=[movement(padron="0")], projection={"needs": [plan]})
    line = rows(result, "need", padron="0", horizon=30)[0]
    assert line["total_quantity"] == "4" and line["additional_quantity"] is None
    product = aggregate_historical_products([line])[0]
    assert product["preventive"] == product["total"] == product["prepare"] == 4
    assert product["additional"] is None and product["additional_cost"] is None
    assert product["partial"] == 1


def test_only_eligible_new_compatible_code_selected_not_repaired_or_plan_fallback():
    def patch(chosen):
        chosen["compatibility_policies"] = []

    result = calculate(patch=patch)
    assert all(r["code"] == "" and r["additional_quantity"] is None for r in rows(result, "need"))
    assert rows(result, "support")[0]["state"] == "Respaldo insuficiente"


def test_events_group_multiple_rows_same_bus_date_ot_and_ambiguous_ot_is_excluded():
    history = [
        movement(padron="0", ot="X"),
        movement(padron="0", ot="X"),
        movement(padron="1", ot=""),
    ]
    result = calculate(history=history)
    assert rows(result, "support")[0]["events"] == 1
    assert len(result["events"][0]["rows"]) == 2
    assert any("Sin OT" in r["reason"] for r in rows(result, "quality"))


def test_round_only_aggregate_code_and_unit_and_preserve_decimal_liquids():
    needs = [
        dict(
            code="X.N",
            unit="UN",
            description="X",
            padron=str(i),
            preventive_quantity="0",
            additional_quantity="0.2",
            total_quantity="0.2",
            unit_price=None,
        )
        for i in range(10)
    ]
    result = aggregate_historical_products(needs)[0]
    assert result["prepare"] == 2 and result["total"] == 2
    needs[0].update(unit="L", total_quantity="0.23", additional_quantity="0.23")
    liquid = next(r for r in aggregate_historical_products(needs) if r["unit"] == "L")
    assert liquid["prepare"] == 0.23 and liquid["total_cost"] is None


def test_window_is_calendar_months_anchored_to_cutoff():
    assert window_start(date(2026, 11, 12), 12) == date(2025, 12, 1)
    assert window_start(date(2026, 11, 12), 24) == date(2024, 12, 1)


def test_falls_back_to_24_months_and_keeps_actual_window():
    history = [
        replace(
            movement(padron=str(i % 3), ot=str(i)),
            movement_date=date(2025, 3, 1) + timedelta(days=i),
        )
        for i in range(6)
    ]
    reading_map = {
        str(i): [
            OdometerReading(date(2024, 4, 1), 1000),
            *(OdometerReading(date(2025, 3, 1) + timedelta(days=d), 100) for d in range(6)),
            *readings(61)[1:],
        ]
        for i in range(4)
    }
    result = calculate(history=history, reading_map=reading_map)
    backing = rows(result, "support")[0]
    assert backing["months"] == 24 and backing["events"] == 6
    assert backing["state"] == "Respaldo suficiente"


@pytest.mark.parametrize("unit, quantity", [("L", 3.785411784), ("GLN", 1)])
def test_liquid_conversion_and_price_use_verified_gallon_equivalence(unit, quantity):
    from allin_core.maintenance_package import PlanSourceRow

    chosen = selection()
    statuses = [status(str(i)) for i in range(3)]
    chosen["technical_profiles"] = {s.padron: chosen["technical_profiles"]["564"] for s in statuses}
    chosen["movements"] = [
        replace(movement(padron=str(i % 3), ot=str(i), unit=unit), quantity=quantity)
        for i in range(6)
    ]
    master = [
        PlanSourceRow(
            1, {"Codigo Producto": "A.N", "Precio Referencial": 50, "Unidad Medida": "GLN"}
        )
    ]
    result = build_historical_demand(
        statuses,
        {s.padron: readings(61) for s in statuses},
        date(2026, 3, 3),
        {"needs": []},
        master_rows=master,
        **chosen,
    )
    row = rows(result, "need", horizon=30)[0]
    assert row["source_unit"] == "L" and row["unit"] == unit
    expected = Decimal(6) * Decimal(str(quantity)) / 18300 * 3000
    assert abs(Decimal(row["expected_quantity"]) - expected) < Decimal("1e-20")
    price = Decimal(row["unit_price"])
    if unit == "GLN":
        assert price == 50
    else:
        assert abs(price * Decimal("3.785411784") - 50) < Decimal("1e-20")


def test_selection_does_not_change_product_to_hide_unconvertible_historical_unit():
    history = [
        replace(movement(padron=str(i % 3), ot=str(i), unit="BALDE"), quantity=1) for i in range(6)
    ]
    # The newest eligible product is in UN. Do not infer a bucket capacity.
    history.append(movement(padron="0", movement_date=date(2026, 3, 2), unit="UN"))
    result = calculate(history=history)
    unresolved = [
        r for r in rows(result, "need") if r["source_unit"] == "BALDE" and r["padron"] in ("0", "3")
    ]
    assert unresolved and all(r["code"] == "A.N" for r in unresolved)
    assert all("Unidad por resolver" in r["reason"] for r in unresolved)
    assert all(r["additional_quantity"] is None for r in unresolved)


def test_unconfirmed_event_bus_remains_a_target_in_later_units_of_the_same_scope():
    def no_rules(chosen):
        chosen["compatibility_policies"] = []

    result = calculate(
        history=[movement(padron="0", unit="L"), movement(padron="1", unit="UN")],
        patch=no_rules,
        scopes={"1": [("FILTRO", "MOTOR")]},
    )
    later_need = rows(result, "need", padron="0", source_unit="UN", horizon=30)[0]
    assert "Compatibilidad de la población no confirmada" in later_need["reason"]
    assert not rows(result, "exposure", padron="0")


def test_future_km_does_not_accept_negative_daily_distance_as_progress():
    reading_map = {str(i): readings(61) for i in range(4)}
    reading_map["0"][-1] = replace(reading_map["0"][-1], distance_km=-1)
    row = rows(calculate(reading_map=reading_map), "need", padron="0", horizon=30)[0]
    assert row["future_km"] is None and row["additional_quantity"] is None


def test_published_component_association_backs_exposure_without_implying_product_compatibility():
    def no_rules(chosen):
        chosen["compatibility_policies"] = []

    result = calculate(patch=no_rules, scopes={str(i): [("FILTRO", "MOTOR")] for i in range(4)})
    backing = rows(result, "support")[0]
    assert backing["state"] == "Respaldo suficiente" and backing["buses"] == 4
    need = rows(result, "need", padron="3", horizon=30)[0]
    assert Decimal(need["additional_quantity"]) > 0
    assert not need["code"] and "Sin código nuevo activo y compatible" in need["reason"]
    wrong_system = calculate(patch=no_rules, scopes={str(i): [("FILTRO", "")] for i in range(4)})
    assert rows(wrong_system, "support")[0]["state"] == "Respaldo insuficiente"


def test_product_aggregation_keeps_known_costs_and_ignores_unresolved_or_empty_totals():
    priced = dict(
        code="A.N",
        description="Filtro",
        unit="UN",
        padron="0",
        preventive_quantity="2.5",
        additional_quantity="0.5",
        total_quantity="3",
        unit_price="10",
    )
    unpriced = dict(
        priced,
        padron="1",
        preventive_quantity="1",
        additional_quantity="1",
        total_quantity="2",
        unit_price=None,
    )
    result = aggregate_historical_products(
        [
            priced,
            unpriced,
            dict(priced, code=""),
            dict(priced, total_quantity=None),
            dict(priced, code="Z.N", total_quantity="0"),
        ]
    )
    assert result == [
        dict(
            code="A.N",
            description="Filtro",
            unit="UN",
            buses=2,
            needs=2,
            unpriced=1,
            partial=0,
            preventive=3.5,
            additional=1.5,
            total=5,
            prepare=5,
            preventive_cost=25,
            additional_cost=5,
            total_cost=30,
        )
    ]


@pytest.mark.parametrize("months, start", [(12, date(2025, 4, 1)), (24, date(2024, 4, 1))])
def test_cohort_includes_both_bounds_and_counts_valid_zero_days(months, start):
    cutoff = date(2026, 3, 3)
    event_days = [start + timedelta(days=i) for i in range(4)] + [cutoff]
    history = [movement(padron=str(i % 3), movement_date=day) for i, day in enumerate(event_days)]
    history.extend(
        [
            movement(padron="0", movement_date=date(2024, 3, 31), ot="antes"),
            movement(padron="0", movement_date=date(2026, 3, 4), ot="después"),
            movement(padron="999", movement_date=cutoff, ot="ajeno"),
            replace(movement(padron="0", movement_date=cutoff, ot="ambiguo"), system="FRENOS"),
        ]
    )
    reading_map = {
        str(i): [
            OdometerReading(date(2024, 3, 1), 1000),
            *(OdometerReading(day, 0.03125 if i < 3 else 0) for day in event_days),
        ]
        for i in range(4)
    }

    result = calculate(history=history, reading_map=reading_map)

    support = rows(result, "support")[0]
    assert support["months"] == months
    assert support["origin"] == f"Familia · {months} meses"
    assert support["observed_buses"] == ["0", "1", "2", "3"]
    assert support["events"] == 5 and support["event_buses"] == 3
    assert Decimal(support["distance"]) == Decimal("0.46875")
    assert Decimal(support["rate"]) == Decimal(5) / Decimal("0.46875") * 100000
    assert [e["date"] for e in result["events"]] == [day.isoformat() for day in event_days]
    assert (
        rows(result, "quality", reason="Clasificación no inequívoca")[0]["work_order"] == "ambiguo"
    )
    missing = rows(result, "quality", reason="Días sin kilometraje válido", padron="3")[0]
    assert missing["days"] == (cutoff - start).days + 1 - len(event_days)
    need = rows(result, "need", padron="3", horizon=30)[0]
    assert "PROMEDIO_INSUFICIENTE" in need["reason"]
    assert need["future_km"] is None


@pytest.mark.parametrize("event_buses, distance", [(1, 100), (3, 0)])
def test_cohort_requires_distinct_event_buses_and_positive_distance(event_buses, distance):
    history = [movement(padron=str(i % event_buses), ot=str(i)) for i in range(5)]
    reading_map = {
        str(i): [replace(r, distance_km=distance) for r in readings(61)] for i in range(4)
    }
    support = rows(calculate(history=history, reading_map=reading_map), "support")[0]
    assert support["events"] == 5 and support["event_buses"] == event_buses
    assert support["buses"] == 4 and support["months"] == 24
    assert support["state"] == "Respaldo insuficiente" and support["rate"] is None


def _planned_need(need_id, projected_date, *, unit="UN"):
    return dict(
        need_id=need_id,
        projected_date=projected_date,
        planned_quantity=1,
        planned_unit=unit,
        padron="0",
        family="FAMILIA A",
        component="FILTRO",
        system="MOTOR",
        maintenance_type="MP2",
    )


@pytest.mark.parametrize(
    "code, active, state",
    [
        ("A.R", True, "correct"),
        ("A.N", False, "correct"),
        ("A.N", True, "ambiguous"),
    ],
)
def test_ineligible_catalog_item_cannot_confirm_the_population(code, active, state):
    def patch(chosen):
        chosen["catalog"] = {
            code: SimpleNamespace(
                **vars(chosen["catalog"]["A.N"])
                | {
                    "code": code,
                    "is_active": active,
                    "status": state,
                }
            )
        }
        chosen["compatibility_policies"][0]["code"] = code

    plan = _planned_need("plan", "2026-04-02")
    result = calculate(
        history=[movement(padron="0", code=code)], patch=patch, projection={"needs": [plan]}
    )
    assert rows(result, "support")[0]["observed_buses"] == []
    assert rows(result, "exposure") == []
    need = rows(result, "need", padron="0", horizon=30)[0]
    assert "Compatibilidad de la población no confirmada" in need["reason"]


def test_forecast_includes_preventive_needs_on_each_horizon_and_excludes_later_needs():
    plan = [
        _planned_need(str(i), day)
        for i, day in enumerate(["2026-04-02", "2026-05-02", "2026-06-01", "2026-06-02"])
    ]
    result = calculate(projection={"needs": plan})
    for count, horizon in enumerate((30, 60, 90), start=1):
        need = rows(result, "need", padron="0", horizon=horizon)[0]
        assert need["preventive_needs"] == [str(i) for i in range(count)]
        assert Decimal(need["future_km"]) == 100 * horizon
        expected = Decimal(60) / 24400 * 100 * horizon
        assert Decimal(need["preventive_quantity"]) == count
        assert Decimal(need["additional_quantity"]) == expected - count
        assert Decimal(need["total_quantity"]) == expected


def test_forecast_retains_historical_expectation_when_preventive_unit_is_incompatible():
    plan = _planned_need("sin conversión", "2026-04-02", unit="BALDE")
    result = calculate(projection={"needs": [plan]})
    need = rows(result, "need", padron="0", source_unit="UN", horizon=30)[0]
    assert Decimal(need["expected_quantity"]) > 0
    assert need["preventive_needs"] == ["sin conversión"]
    assert (
        need["preventive_quantity"] is need["additional_quantity"] is need["total_quantity"] is None
    )
    assert need["reason"] == "Cantidad preventiva no convertible; cruce por resolver"


@pytest.mark.parametrize(
    "reading_age, invalid_age, expected_km, reason",
    [
        (0, 90, Decimal("8800.75") / 3, ""),
        (7, 89, None, "Kilometraje reciente no válido"),
    ],
)
def test_invalid_km_uses_the_same_90_days_as_the_forecast_average(
    reading_age, invalid_age, expected_km, reason
):
    last_reading = date(2026, 3, 3) - timedelta(days=reading_age)
    reading_map = {str(i): readings(61) for i in range(4)}
    reading_map["0"] = [
        OdometerReading(last_reading - timedelta(days=91), 1000),
        *(
            OdometerReading(last_reading - timedelta(days=age), km)
            for age, km in enumerate([0, 0.75, *([100] * 89)])
            if age != invalid_age
        ),
        OdometerReading(last_reading - timedelta(days=invalid_age), -1),
        OdometerReading(date(2026, 3, 4), -1),
    ]
    need = rows(calculate(reading_map=reading_map), "need", padron="0", horizon=30)[0]
    assert need["reason"] == reason
    if expected_km is None:
        assert need["future_km"] is None
    else:
        assert abs(Decimal(need["future_km"]) - expected_km) < Decimal("1e-10")


def test_an_ancient_reading_and_a_future_reading_do_not_create_a_recent_window():
    reading_map = {str(i): readings(61) for i in range(4)}
    reading_map["0"] = [
        OdometerReading(date.min, -1),
        OdometerReading(date(2026, 3, 4), -1),
    ]
    reading_map["1"] = [OdometerReading(date(2026, 3, 4), -1)]

    result = calculate(reading_map=reading_map)

    for bus, issue in [("0", "KILOMETRAJE_DESACTUALIZADO"), ("1", "SIN_KILOMETRAJE")]:
        need = rows(result, "need", padron=bus, horizon=30)[0]
        assert need["future_km"] is None
        assert need["reason"] == "Respaldo insuficiente: mínimo 5 eventos y 3 buses · " + issue
