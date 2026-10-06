from dataclasses import replace
from datetime import date, timedelta

from allin_core import OdometerReading, PreventiveStatus, build_preventive_projection
from allin_core.maintenance_package import PlanSourceRow


def status() -> PreventiveStatus:
    return PreventiveStatus(
        padron="564",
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
                },
            )
        ],
    )


def test_projection_uses_continuous_recent_travel_and_new_code_price() -> None:
    package, master = sources()
    result = build_preventive_projection(
        [status()], package, {"564": readings(61)}, master, date(2026, 3, 3)
    )
    vehicle = result["vehicles"][0]
    assert vehicle["projected_date"] == "2026-03-13"
    assert vehicle["within_horizon"]
    assert vehicle["lines"][0]["code"] == "A.N"
    assert vehicle["lines"][0]["estimated_cost"] == 100
    assert result["demand"][0]["quantity"] == 2
    assert result["demand"][0]["known_cost"] == 100


def test_projection_due_from_recent_reading_is_shown_on_cutoff_date() -> None:
    package, master = sources()
    due = replace(status(), remaining_km=100)
    result = build_preventive_projection(
        [due], package, {"564": readings(61)}, master, date(2026, 3, 5)
    )
    assert result["vehicles"][0]["projected_date"] == "2026-03-05"


def test_projection_does_not_invent_date_without_sixty_continuous_days() -> None:
    package, master = sources()
    result = build_preventive_projection(
        [status()], package, {"564": readings(59)}, master, date(2026, 3, 3)
    )
    vehicle = result["vehicles"][0]
    assert vehicle["projected_date"] is None
    assert vehicle["issues"] == ["PROMEDIO_INSUFICIENTE"]
    assert not result["demand"]


def test_projection_keeps_quantity_but_no_cost_when_new_code_has_no_price() -> None:
    package, master = sources()
    master[0].values["Precio Referencial"] = None
    result = build_preventive_projection(
        [status()], package, {"564": readings(61)}, master, date(2026, 3, 3)
    )
    line = result["vehicles"][0]["lines"][0]
    assert line["quantity"] == 2
    assert line["estimated_cost"] is None
    assert line["issues"] == ["CODIGO_NUEVO_SIN_PRECIO"]
    assert result["demand"][0]["missing_price_events"] == 1


def test_projection_keeps_unresolved_code_quantity_visible_for_review() -> None:
    package, _ = sources()
    result = build_preventive_projection(
        [status()], package, {"564": readings(61)}, [], date(2026, 3, 3)
    )
    line = result["vehicles"][0]["lines"][0]
    assert line["code"] == ""
    assert line["issues"] == ["CODIGO_NUEVO_NO_RESUELTO"]
    demand = result["demand"][0]
    assert demand["code"] == "A.R"
    assert demand["quantity"] == 2
    assert demand["unresolved_code_events"] == 1
    assert demand["missing_price_events"] == 1


def test_projection_shows_missing_real_mp_as_a_root_issue() -> None:
    package, master = sources()
    missing = replace(status(), target_odometer_km=None, remaining_km=None)
    result = build_preventive_projection(
        [missing], package, {"564": readings(61)}, master, date(2026, 3, 3)
    )
    assert result["vehicles"][0]["issues"] == ["MP_NO_PROYECTABLE"]
    assert not result["demand"]
