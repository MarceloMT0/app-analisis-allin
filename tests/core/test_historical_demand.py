from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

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
        from types import SimpleNamespace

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
    from allin_core import OdometerReading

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


def test_liquid_conversion_and_price_use_verified_gallon_equivalence():
    from allin_core.maintenance_package import PlanSourceRow

    chosen = selection()
    statuses = [status(str(i)) for i in range(3)]
    chosen["technical_profiles"] = {s.padron: chosen["technical_profiles"]["564"] for s in statuses}
    chosen["movements"] = [
        replace(movement(padron=str(i % 3), ot=str(i), unit="L"), quantity=3.785411784)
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
    assert row["unit"] == "L"
    assert abs(Decimal(row["unit_price"]) * Decimal("3.785411784") - 50) < Decimal("1e-20")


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
