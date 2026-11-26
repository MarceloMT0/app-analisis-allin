from dataclasses import replace
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from allin_core import (
    AnalysisMovement,
    OdometerReading,
    PreventiveStatus,
    build_analysis_movements,
    build_preventive_projection,
)
from allin_core.maintenance_package import PlanSourceRow


def status(padron="564") -> PreventiveStatus:
    return PreventiveStatus(
        padron=padron,
        family="FAMILIA A",
        operational_status="OPERATIVO",
        current_odometer_km=10_000,
        last_odometer_date=date(2026, 3, 3),
        last_maintenance_type="MP1",
        last_maintenance_date=date(2026, 1, 1),
        last_work_order="OT-1",
        last_maintenance_source="excel",
        last_maintenance_odometer_km=5_000,
        odometer_anchor_date=date(2026, 1, 1),
        odometer_anchor_source="excel",
        next_maintenance_type="MP2",
        interval_km=6_000,
        target_odometer_km=11_000,
        remaining_km=1_000,
        base_state="Al dia",
        display_state="Al dia",
        crossing_date=None,
        issues=(),
    )


def readings(days: int) -> list[OdometerReading]:
    start = date(2026, 1, 1)
    return [
        OdometerReading(start, 5_000),
        *(OdometerReading(start + timedelta(days=index), 100) for index in range(1, days + 1)),
    ]


def sources():
    return (
        {
            "564": {
                "status": "ready",
                "changes": [
                    {
                        "source_row": 17,
                        "code": "A.R",
                        "component": "FILTRO",
                        "system": "MOTOR",
                        "description": "Filtro",
                        "quantity": 2,
                        "unit": "UN",
                        "warnings": [],
                    }
                ],
            }
        },
        [
            PlanSourceRow(
                3,
                {
                    "Codigo Producto": "A.N",
                    "Componente Controlado": "FILTRO",
                    "Sistema": "MOTOR",
                    "Precio Referencial": 50,
                    "Unidad Medida": "UN",
                    "Descripcion ERP": "Filtro nuevo",
                },
            )
        ],
    )


def movement(
    *,
    code="A.N",
    padron="564",
    movement_date=date(2026, 3, 1),
    unit="UN",
    ot="OT-1",
    description="Filtro",
):
    return AnalysisMovement(
        movement_date=movement_date,
        movement_month=movement_date.strftime("%Y-%m"),
        work_order=ot,
        padron=padron,
        family="FAMILIA A",
        code=code,
        description=description,
        quantity=1,
        unit=unit,
        condition="Nuevo",
        movement_count=1,
        component="FILTRO",
        system="MOTOR",
        frequency_km=None,
        reference_price=50,
        currency="PEN",
        estimated_cost=50,
        odometer_km=10_000,
    )


def selection():
    return {
        "movements": [movement()],
        "catalog": {
            "A.N": SimpleNamespace(
                code="A.N",
                effective_component="FILTRO",
                effective_system="MOTOR",
                is_active=True,
                status="correct",
            )
        },
        "technical_profiles": {
            "564": {"fields": {"engine_make": {"state": "known", "value_id": "fpt"}}}
        },
        "compatibility_policies": [
            {
                "code": "A.N",
                "component": "FILTRO",
                "system": "MOTOR",
                "active": True,
                "alternatives": [[{"attribute": "engine_make", "values": ["fpt"]}]],
                "exclusions": [],
            }
        ],
    }


def project(package, master, *, selected=None, statuses=None, cutoff=date(2026, 3, 3), days=61):
    return build_preventive_projection(
        statuses or [status()],
        package,
        {"564": readings(days)},
        master,
        cutoff,
        **(selected or selection()),
    )


def test_projection_uses_continuous_travel_and_compatible_vehicle_history():
    package, master = sources()
    result = project(package, master)
    vehicle = result["vehicles"][0]
    assert vehicle["projected_date"] == "2026-03-13"
    assert vehicle["within_horizon"]
    assert vehicle["lines"][0]["code"] == "A.N"
    assert vehicle["lines"][0]["estimated_cost"] == 100
    assert vehicle["lines"][0]["selection_origin"] == "padron"
    assert vehicle["lines"][0]["selection_evidence"]["work_order"] == "OT-1"
    assert result["demand"][0]["quantity"] == 2
    assert result["demand"][0]["known_cost"] == 100
    assert result["demand"][0]["buses"] == 1


def test_projection_due_from_recent_reading_is_shown_on_cutoff_date():
    package, master = sources()
    due = replace(status(), remaining_km=100)
    result = project(package, master, statuses=[due], cutoff=date(2026, 3, 5))
    assert result["vehicles"][0]["projected_date"] == "2026-03-05"


def test_projection_does_not_invent_date_without_sixty_continuous_days():
    package, master = sources()
    result = project(package, master, days=59)
    vehicle = result["vehicles"][0]
    assert vehicle["projected_date"] is None
    assert vehicle["issues"] == ["PROMEDIO_INSUFICIENTE"]
    assert not result["demand"]


def test_projection_uses_all_ninety_days_and_accepts_a_reading_at_the_age_limit():
    package, master = sources()
    series = readings(100)
    series[10] = replace(series[10], distance_km=10_000)
    for index in (11, 100):
        series[index] = replace(series[index], distance_km=190)
    last = series[-1].reading_date
    cutoff = last + timedelta(days=7)
    series.append(OdometerReading(cutoff + timedelta(days=1), 10_000))
    result = build_preventive_projection(
        [status()], package, {"564": series}, master, cutoff, **selection()
    )
    (vehicle,) = result["vehicles"]
    assert vehicle["issues"] == []
    assert vehicle["daily_average_km"] == 102
    assert vehicle["projected_date"] == (last + timedelta(days=10)).isoformat()


@pytest.mark.parametrize(
    ("series", "expected_issue"),
    [
        ([], "SIN_KILOMETRAJE"),
        (readings(40), "KILOMETRAJE_DESACTUALIZADO"),
        ([OdometerReading(date(2026, 3, 3), 5_000)], "PROMEDIO_INSUFICIENTE"),
        (readings(61)[:20] + readings(61)[21:], "PROMEDIO_INSUFICIENTE"),
        ([replace(item, distance_km=0) for item in readings(61)], "PROMEDIO_NO_POSITIVO"),
    ],
    ids=["missing", "stale", "baseline-only", "gap", "no-travel"],
)
def test_projection_keeps_separate_kilometer_review_reasons(series, expected_issue):
    package, master = sources()
    result = build_preventive_projection(
        [status()], package, {"564": series}, master, date(2026, 3, 3), **selection()
    )
    vehicle = result["vehicles"][0]
    assert vehicle["projected_date"] is None
    assert vehicle["issues"] == [expected_issue]
    assert not result["demand"]


def test_projection_reports_out_of_range_date_for_a_tiny_positive_daily_average():
    package, master = sources()
    series = [replace(item, distance_km=1e-308) for item in readings(61)]
    result = build_preventive_projection(
        [status()], package, {"564": series}, master, date(2026, 3, 3), **selection()
    )
    vehicle = result["vehicles"][0]
    assert vehicle["projected_date"] is None
    assert vehicle["issues"] == ["FECHA_FUERA_DE_RANGO"]
    assert not result["demand"]


@pytest.mark.parametrize(("remaining", "projected"), [(149.99, "2026-03-04"), (150, "2026-03-05")])
def test_projection_rounds_half_a_travel_day_up(remaining, projected):
    package, master = sources()
    target = replace(status(), remaining_km=remaining)
    result = project(package, master, statuses=[target])
    assert result["vehicles"][0]["projected_date"] == projected


@pytest.mark.parametrize(
    ("remaining", "projected", "issues"),
    [(0, "2026-03-03", []), (0.5, None, ["SIN_KILOMETRAJE"])],
)
def test_only_a_due_mp_skips_the_need_for_recent_readings(remaining, projected, issues):
    package, master = sources()
    target = replace(status(), remaining_km=remaining)
    result = build_preventive_projection(
        [target], package, {}, master, date(2026, 3, 3), **selection()
    )
    assert result["vehicles"][0]["projected_date"] == projected
    assert result["vehicles"][0]["issues"] == issues


def test_projection_keeps_resolved_demand_without_unknown_price():
    package, master = sources()
    master[0].values["Precio Referencial"] = None
    result = project(package, master)
    line = result["vehicles"][0]["lines"][0]
    assert line["quantity"] == 2
    assert line["estimated_cost"] is None
    assert line["issues"] == ["CODIGO_NUEVO_SIN_PRECIO"]
    assert result["demand"][0]["missing_price_events"] == 1


def test_projection_keeps_unresolved_need_out_of_usable_demand():
    package, master = sources()
    selected = selection()
    selected["movements"] = []
    result = project(package, master, selected=selected)
    line = result["vehicles"][0]["lines"][0]
    assert line["code"] == ""
    assert line["issues"] == ["CODIGO_COMPATIBLE_NO_RESUELTO"]
    assert result["demand"] == []
    assert result["needs"][0]["selection_origin"] == "unresolved"


def test_projection_keeps_the_last_day_of_each_period_and_counts_only_inside_horizon():
    package, master = sources()
    cutoff = readings(60)[-1].reading_date
    deadlines = {"564": 30, "565": 60, "566": 90, "567": 91, "568": 60}
    targets = [replace(status(bus), remaining_km=days * 100) for bus, days in deadlines.items()]
    selected = selection()
    selected["technical_profiles"].update(
        {bus: selected["technical_profiles"]["564"] for bus in ("565", "566", "567")}
    )
    result = build_preventive_projection(
        targets,
        {bus: package["564"] for bus in deadlines},
        {bus: readings(60) for bus in deadlines},
        master,
        cutoff,
        **selected,
    )
    by_bus = {vehicle["padron"]: vehicle for vehicle in result["vehicles"]}
    assert by_bus["566"]["daily_average_km"] == 100
    assert by_bus["566"]["within_horizon"]
    assert not by_bus["567"]["within_horizon"] and by_bus["567"]["lines"] == []
    for period, count in ((30, 1), (60, 2), (90, 3)):
        (aggregate,) = result["demand_periods"][str(period)]
        assert (aggregate["quantity"], aggregate["events"], aggregate["buses"]) == (
            count * 2,
            count,
            count,
        )
        assert aggregate["known_cost"] == 100 * count
        assert aggregate["unresolved_code_events"] == 0
        unresolved = result["unresolved_periods"][str(period)]
        assert [need["padron"] for need in unresolved] == (["568"] if period >= 60 else [])


def test_projection_prioritizes_the_code_with_more_demand_events():
    package, master = sources()
    selected = selection()
    selected["catalog"]["B.N"] = SimpleNamespace(
        **{**vars(selected["catalog"]["A.N"]), "code": "B.N"}
    )
    selected["compatibility_policies"].append(
        {**selected["compatibility_policies"][0], "code": "B.N"}
    )
    cutoff = date(2026, 3, 3)
    selected["movements"] = [
        movement(movement_date=cutoff),
        movement(padron="566", code="B.N", movement_date=cutoff - timedelta(days=1)),
    ]
    buses = ("564", "565", "566")
    selected["technical_profiles"].update(
        {bus: selected["technical_profiles"]["564"] for bus in buses[1:]}
    )
    result = build_preventive_projection(
        [replace(status(bus), remaining_km=0) for bus in buses],
        {bus: package["564"] for bus in buses},
        {},
        master,
        cutoff,
        **selected,
    )
    assert [(item["code"], item["events"]) for item in result["demand"]] == [("A.N", 2), ("B.N", 1)]


def test_projection_skips_repaired_and_incompatible_recent_output():
    package, master = sources()
    selected = selection()
    selected["movements"] = [
        movement(movement_date=date(2026, 3, 2), ot="OT-2"),
        movement(code="A.R", movement_date=date(2026, 3, 3), ot="OT-3"),
    ]
    selected["compatibility_policies"][0]["alternatives"] = [
        [{"attribute": "engine_make", "values": ["other"]}]
    ]
    result = project(package, master, selected=selected)
    line = result["vehicles"][0]["lines"][0]
    assert line["code"] == ""
    assert line["issues"][0] == "CODIGO_COMPATIBLE_NO_RESUELTO"


def test_projection_skips_recent_incompatible_code_and_finds_older_compatible_output():
    package, master = sources()
    selected = selection()
    selected["catalog"]["B.N"] = SimpleNamespace(
        code="B.N",
        effective_component="FILTRO",
        effective_system="MOTOR",
        is_active=True,
        status="correct",
    )
    selected["compatibility_policies"].append(
        {
            "code": "B.N",
            "component": "FILTRO",
            "system": "MOTOR",
            "active": True,
            "alternatives": [[{"attribute": "engine_make", "values": ["other"]}]],
            "exclusions": [],
        }
    )
    selected["movements"] = [
        movement(movement_date=date(2026, 3, 1), ot="OT-OLD"),
        replace(movement(movement_date=date(2026, 3, 2), ot="OT-NEW"), code="B.N"),
    ]
    result = project(package, master, selected=selected)
    assert result["vehicles"][0]["lines"][0]["code"] == "A.N"
    assert result["vehicles"][0]["lines"][0]["selection_evidence"]["work_order"] == "OT-OLD"


def test_projection_selects_the_latest_eligible_output_including_the_cutoff_day():
    package, master = sources()
    cutoff = date(2026, 3, 3)
    selected = selection()
    selected["movements"] = [
        movement(movement_date=cutoff - timedelta(days=1), ot="ANTERIOR"),
        movement(movement_date=cutoff + timedelta(days=1), ot="FUTURO"),
        replace(movement(movement_date=cutoff, ot="ANULADO"), quantity=0),
        replace(movement(movement_date=cutoff, ot="VIGENTE"), quantity=0.5),
    ]
    (line,) = project(package, master, selected=selected, cutoff=cutoff)["needs"]
    assert line["selection_evidence"]["work_order"] == "VIGENTE"
    assert line["selection_origin"] == "padron"


@pytest.mark.parametrize("missing", ["perfil", "regla", "componente", "sistema"])
def test_projection_rejects_unverified_or_stale_recipient_scope(missing):
    package, master = sources()
    selected = selection()
    if missing == "perfil":
        selected["technical_profiles"].clear()
    elif missing == "regla":
        selected["compatibility_policies"].clear()
    else:
        key = "component" if missing == "componente" else "system"
        selected["compatibility_policies"][0][key] = "OTRO"
    result = project(package, master, selected=selected)
    (line,) = result["unresolved"]
    assert line["issues"] == ["CODIGO_COMPATIBLE_NO_RESUELTO"]
    assert line["selection_origin"] == "unresolved"


def test_projection_rejects_inactive_ambiguous_or_misclassified_history():
    package, master = sources()
    selected = selection()
    selected["catalog"]["A.N"].is_active = False
    result = project(package, master, selected=selected)
    assert result["vehicles"][0]["lines"][0]["code"] == ""

    selected = selection()
    selected["catalog"]["A.N"].status = "conflict"
    result = project(package, master, selected=selected)
    assert result["vehicles"][0]["lines"][0]["code"] == ""

    selected = selection()
    selected["catalog"]["A.N"].effective_component = "ACEITE MOTOR"
    result = project(package, master, selected=selected)
    assert result["vehicles"][0]["lines"][0]["code"] == ""


def test_projection_rejects_fleet_output_when_incompatible_for_recipient():
    package, master = sources()
    selected = selection()
    selected["movements"] = [movement(padron="999", ot="OT-FLEET")]
    selected["compatibility_policies"][0]["alternatives"] = [
        [{"attribute": "engine_make", "values": ["other"]}]
    ]
    result = project(package, master, selected=selected)
    assert result["vehicles"][0]["lines"][0]["code"] == ""


def test_projection_keeps_suggested_code_pending_when_unit_is_not_verifiable():
    package, master = sources()
    package["564"]["changes"][0].update(quantity=2, unit="UN")
    selected = selection()
    selected["movements"] = [movement(unit="CAJA")]
    result = project(package, master, selected=selected)
    line = result["vehicles"][0]["lines"][0]
    assert line["code"] == "A.N"
    assert line["quantity"] is None
    assert line["unit"] == "CAJA"
    assert "UNIDAD_NO_CONVERTIBLE" in line["issues"]
    assert result["demand"] == []
    assert result["unresolved"][0]["code"] == "A.N"


@pytest.mark.parametrize("quantity", [0, -0.5])
def test_projection_preserves_nonpositive_plan_quantities_only_as_context(quantity):
    package, master = sources()
    package["564"]["changes"][0]["quantity"] = quantity
    result = project(package, master)
    (line,) = result["unresolved"]
    assert line["code"] == "A.N"
    assert line["planned_quantity"] == quantity
    assert line["quantity"] is None and line["estimated_cost"] is None
    assert line["issues"] == ["CANTIDAD_NO_VALIDA"]
    assert result["demand"] == []


@pytest.mark.parametrize("units", [("",), ("UN", "GLN")], ids=["vacía", "mezclada"])
def test_projection_does_not_use_the_plan_unit_for_an_erp_output_without_verified_unit(units):
    package, master = sources()
    cutoff = date(2026, 3, 3)
    imported = [
        PlanSourceRow(
            i,
            {
                "Fecha Movimiento": date(2026, 3, 1),
                "Orden Mantenimiento": "OT-1",
                "Padron": "564",
                "Codigo Producto": "A.N",
                "Descripcion": "Filtro",
                "Cantidad": 1,
                "Unidad Medida": unit,
            },
        )
        for i, unit in enumerate(units, 10)
    ]
    selected = selection()
    selected["movements"] = build_analysis_movements(
        [], master, imported, {"564": ["564", "QA", "OPERATIVO", "FAMILIA A"]}, {}, cutoff
    )
    assert len(selected["movements"]) == 1 and selected["movements"][0].unit == ""

    result = project(package, master, selected=selected, cutoff=cutoff)
    line = result["vehicles"][0]["lines"][0]
    assert line["code"] == "A.N"
    assert line["selection_evidence"]["unit"] == ""
    assert (line["planned_quantity"], line["planned_unit"]) == (2, "UN")
    assert line["quantity"] is None and line["unit"] == ""
    assert "UNIDAD_NO_RESUELTA" in line["issues"]
    assert line["estimated_cost"] is None
    assert result["demand"] == []
    assert result["unresolved"] == [line]


def test_projection_uses_fleet_fallback_only_when_compatible_with_target():
    package, master = sources()
    selected = selection()
    selected["movements"] = [movement(padron="999", ot="OT-FLEET")]
    result = project(package, master, selected=selected)
    line = result["vehicles"][0]["lines"][0]
    assert line["code"] == "A.N"
    assert line["selection_origin"] == "flota"
    assert line["selection_evidence"]["padron"] == "999"


def test_projection_converts_liters_to_us_gallons_without_rounding_early():
    package, master = sources()
    package["564"]["changes"][0].update(quantity=3.785411784, unit="L")
    selected = selection()
    selected["movements"] = [movement(unit="GLN")]
    result = project(package, master, selected=selected)
    line = result["vehicles"][0]["lines"][0]
    assert line["quantity"] == 1
    assert line["unit"] == "GLN"
    assert line["conversion"]


def test_projection_uses_liters_and_skips_zero_master_price_for_the_first_verified_price():
    package, master = sources()
    package["564"]["changes"][0].update(quantity=0.5, unit="GLN")
    master[0].values.update({"Precio Referencial": 0, "Unidad Medida": "L"})
    price = {**master[0].values, "Precio Referencial": 0.5}
    selected = selection()
    selected["movements"] = [movement(unit="L")]
    (line,) = project(package, [*master, PlanSourceRow(4, price)], selected=selected)["needs"]
    assert line["quantity"] == pytest.approx(1.892705892)
    assert line["unit"] == "L"
    assert line["reference_price"] == 0.5
    assert line["estimated_cost"] == 0.95


@pytest.mark.parametrize(
    "missing_fields",
    [
        {"target_odometer_km": None, "remaining_km": None},
        {"target_odometer_km": None},
        {"remaining_km": None},
    ],
)
def test_projection_shows_missing_mp_as_root_issue(missing_fields):
    package, master = sources()
    missing = replace(status(), **missing_fields)
    result = project(package, master, statuses=[missing])
    vehicle = result["vehicles"][0]
    assert vehicle["projected_date"] is None
    assert vehicle["issues"] == ["MP_NO_PROYECTABLE"]
    assert vehicle["lines"] == result["needs"] == result["demand"] == []


def test_projection_keeps_the_date_when_the_next_mp_has_no_component_package():
    _, master = sources()
    package = {"564": {"status": "no_package", "changes": []}}
    result = project(package, master)
    vehicle = result["vehicles"][0]
    assert vehicle["projected_date"] == "2026-03-13"
    assert vehicle["within_horizon"]
    assert vehicle["issues"] == ["MP_SIN_PAQUETE_COMPONENTES"]
    assert vehicle["lines"] == result["needs"] == result["demand"] == []
