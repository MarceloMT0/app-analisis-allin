from datetime import date

import pytest
from allin_core import (
    MaintenanceEvent,
    OdometerReading,
    build_preventive_plan,
    calculate_preventive_status,
    due_special_maintenance,
    latest_reliable_source_date,
    resolve_special_maintenance,
)
from allin_core.preventive_status import overdue_special_progress


@pytest.mark.parametrize(
    ("outputs", "odometers", "expected"),
    [
        (
            {date(2026, 10, 27): 20, date(2026, 10, 28): 50},
            {date(2026, 10, 27): 20, date(2026, 10, 28): 19},
            date(2026, 10, 27),
        ),
        (
            {date(2026, 10, 28): 19},
            {date(2026, 10, 28): 100},
            None,
        ),
        (
            {date(2026, 10, 28): 100},
            {date(2026, 10, 27): 100},
            None,
        ),
    ],
)
def test_latest_reliable_source_date_requires_twenty_records_in_both_sources(
    outputs, odometers, expected
):
    assert latest_reliable_source_date(outputs, odometers) == expected


@pytest.mark.parametrize(
    "reading_days,event,cutoff,issue,anchor",
    [
        (
            [(1, 10_000), (15, 500)],
            MaintenanceEvent(date(2026, 1, 12), "MP1", "OT-A", "excel", 1),
            date(2026, 1, 15),
            "KM_ANCLA_DESACTUALIZADO",
            10_000,
        ),
        (
            [(1, 10_000), (15, 500)],
            MaintenanceEvent(date(2026, 1, 12), "MP1", "OT-B", "app", 1, odometer_km=18_000),
            date(2026, 1, 15),
            "KM_REGRESIVO",
            18_000,
        ),
        (
            [(1, 10_000), (15, 12_000)],
            MaintenanceEvent(date(2026, 1, 1), "MP1", "OT-C", "excel", 1),
            date(2026, 1, 14),
            "CRUCE_POSTERIOR_CORTE",
            10_000,
        ),
        (
            [(1, 0), (2, 100)],
            MaintenanceEvent(date(2026, 1, 1), "MP1", "OT-D", "excel", 1),
            date(2026, 1, 2),
            "KM_INVALIDO",
            0,
        ),
        (
            [(1, 100), (2, -100)],
            MaintenanceEvent(date(2026, 1, 1), "MP1", "OT-E", "excel", 1),
            date(2026, 1, 2),
            "KM_INVALIDO",
            100,
        ),
    ],
)
def test_preventive_review_preserves_anchor_for_invalid_comparisons(
    reading_days, event, cutoff, issue, anchor
):
    result = calculate_preventive_status(
        padron="500",
        family="Familia A",
        operational_status="OPERATIVO",
        readings=[
            OdometerReading(date(2026, 1, day), distance, index)
            for index, (day, distance) in enumerate(reading_days, 1)
        ],
        maintenance_events=[event],
        plan=_plan(),
        cutoff_date=cutoff,
    )

    assert result.base_state == result.display_state == "Revisar"
    assert result.last_maintenance_odometer_km == anchor
    assert result.last_work_order == event.work_order
    assert [reason.code for reason in result.issues] == [issue]


def test_positive_equal_kilometres_and_a_seven_day_anchor_remain_valid():
    result = calculate_preventive_status(
        padron="500",
        family="Familia A",
        operational_status="OPERATIVO",
        readings=[OdometerReading(date(2026, 1, 1), 1, 1)],
        maintenance_events=[MaintenanceEvent(date(2026, 1, 8), "MP1", "OT-F", "excel", 1)],
        plan=_plan(),
        cutoff_date=date(2026, 1, 8),
    )

    assert result.base_state == "Al dia"
    assert result.last_maintenance_odometer_km == result.current_odometer_km == 1
    assert result.remaining_km == 10_000
    assert result.issues == ()


@pytest.mark.parametrize(
    "source,message",
    [
        ("excel", "No existe kilometraje anterior o igual a la fecha del ultimo MP."),
        ("app", "Todavia no existe kilometraje importado para la fecha del ultimo MP."),
    ],
)
def test_missing_anchor_explains_the_source_requirements(source, message):
    result = calculate_preventive_status(
        padron="500",
        family="Familia A",
        operational_status="OPERATIVO",
        readings=[],
        maintenance_events=[MaintenanceEvent(date(2026, 1, 2), "MP1", "OT-G", source, 1)],
        plan=_plan(),
        cutoff_date=date(2026, 1, 2),
    )

    assert result.odometer_anchor_date is None
    assert result.last_maintenance_odometer_km is None
    assert result.issues[0].code == "KM_ANCLA_NO_DISPONIBLE"
    assert result.issues[0].message == message


def _plan():
    return build_preventive_plan(
        [
            {
                "FAMILIA": "Familia A",
                "MP_ACTUAL": "MP1",
                "MP_SIGUIENTE_BASE": "MP2",
                "INTERVALO_KM": 10_000,
                "ACTIVO": "SI",
            }
        ],
        [
            {
                "FAMILIA": "Familia A",
                "MP_BASE": "MP2",
                "MP_ESPECIAL": "MP10",
                "KM_HITO_ESPECIAL": 200_000,
                "MULTIPLO_REPETICION_KM": 0,
                "TOLERANCIA_KM": 100,
                "ACTIVO": "SI",
            }
        ],
    )


def test_plan_does_not_publish_an_unrepresentable_kilometer_interval():
    plan = build_preventive_plan(
        [
            {
                "FAMILIA": "QA",
                "MP_ACTUAL": "MP1",
                "MP_SIGUIENTE_BASE": "MP2",
                "INTERVALO_KM": "1E500",
                "ACTIVO": "SI",
            }
        ],
        [],
    )
    assert not plan.sequence


def test_extraordinary_maintenance_counts_exact_tolerance_on_due_and_completion():
    plan = _plan()
    assert due_special_maintenance(plan, "Familia A", 199899.99) is None
    due = due_special_maintenance(plan, "Familia A", 199900)
    assert due.target_odometer_km == 200000
    assert due_special_maintenance(plan, "Familia A", 199900, 199899.99) == due
    assert due_special_maintenance(plan, "Familia A", 199900, 199900) is None


def test_calculates_next_mp_and_proximity_like_legacy() -> None:
    result = calculate_preventive_status(
        padron="500",
        family="Familia A",
        operational_status="OPERATIVO",
        readings=[
            OdometerReading(date(2026, 1, 1), 100_000, 1),
            OdometerReading(date(2026, 1, 2), 1_000, 2),
            OdometerReading(date(2026, 1, 3), 4_000, 3),
            OdometerReading(date(2026, 1, 4), 4_000, 4),
        ],
        maintenance_events=[MaintenanceEvent(date(2026, 1, 2), "MP1", "OT-1", "excel", 1)],
        plan=_plan(),
        cutoff_date=date(2026, 1, 4),
    )

    assert result.last_maintenance_odometer_km == 101_000
    assert result.next_maintenance_type == "MP2"
    assert result.target_odometer_km == 111_000
    assert result.remaining_km == 2_000
    assert result.base_state == "Al dia"
    assert result.display_state == "Proximo MP2"


def test_uses_exact_odometer_from_confirmed_app_mp() -> None:
    result = calculate_preventive_status(
        padron="500",
        family="Familia A",
        operational_status="OPERATIVO",
        readings=[
            OdometerReading(date(2026, 1, 1), 100_000, 1),
            OdometerReading(date(2026, 1, 3), 10_000, 2),
        ],
        maintenance_events=[
            MaintenanceEvent(
                date(2026, 1, 2),
                "MP1",
                "OT-APP",
                "app",
                1,
                odometer_km=105_000,
            )
        ],
        plan=_plan(),
        cutoff_date=date(2026, 1, 3),
    )

    assert result.last_maintenance_source == "app"
    assert result.last_maintenance_odometer_km == 105_000
    assert result.target_odometer_km == 115_000
    assert result.remaining_km == 5_000


def test_app_mp_without_manual_odometer_waits_for_same_day_import() -> None:
    waiting = calculate_preventive_status(
        padron="500",
        family="Familia A",
        operational_status="OPERATIVO",
        readings=[OdometerReading(date(2026, 1, 1), 100_000, 1)],
        maintenance_events=[MaintenanceEvent(date(2026, 1, 2), "MP1", "OT-APP", "app", 1)],
        plan=_plan(),
        cutoff_date=date(2026, 1, 2),
    )
    assert waiting.base_state == "Revisar"
    assert waiting.last_maintenance_odometer_km is None
    assert waiting.issues[-1].code == "KM_ANCLA_NO_DISPONIBLE"

    completed = calculate_preventive_status(
        padron="500",
        family="Familia A",
        operational_status="OPERATIVO",
        readings=[
            OdometerReading(date(2026, 1, 1), 100_000, 1),
            OdometerReading(date(2026, 1, 2), 5_000, 2),
            OdometerReading(date(2026, 1, 3), 2_000, 3),
        ],
        maintenance_events=[MaintenanceEvent(date(2026, 1, 2), "MP1", "OT-APP", "app", 1)],
        plan=_plan(),
        cutoff_date=date(2026, 1, 3),
    )
    assert completed.last_maintenance_odometer_km == 105_000
    assert completed.odometer_anchor_source == "Importado para la fecha del MP"
    assert completed.remaining_km == 8_000


def test_reports_overdue_crossing_date() -> None:
    result = calculate_preventive_status(
        padron="500",
        family="Familia A",
        operational_status="OPERATIVO",
        readings=[
            OdometerReading(date(2026, 1, 1), 100_000, 1),
            OdometerReading(date(2026, 1, 2), 1_000, 2),
            OdometerReading(date(2026, 1, 3), 11_000, 3),
        ],
        maintenance_events=[MaintenanceEvent(date(2026, 1, 2), "MP1", "OT-1", "excel", 1)],
        plan=_plan(),
        cutoff_date=date(2026, 1, 3),
    )

    assert result.base_state == "Vencido MP2"
    assert result.crossing_date == date(2026, 1, 3)
    assert result.remaining_km == -1_000


def test_special_mp_renames_without_moving_target() -> None:
    assert resolve_special_maintenance(_plan(), "FAMILIA A", "MP2", 200_000) == "MP10"


def test_extraordinary_mp_is_due_by_absolute_odometer_not_next_ordinary_mp() -> None:
    result = calculate_preventive_status(
        padron="500",
        family="Familia A",
        operational_status="OPERATIVO",
        readings=[
            OdometerReading(date(2026, 1, 1), 190_000, 1),
            OdometerReading(date(2026, 1, 2), 9_950, 2),
        ],
        maintenance_events=[MaintenanceEvent(date(2026, 1, 1), "MP1", "OT-1", "excel", 1)],
        plan=_plan(),
        cutoff_date=date(2026, 1, 2),
    )

    assert result.next_maintenance_type == "MP10"
    assert result.target_odometer_km == 200_000
    assert result.remaining_km == 50
    assert result.display_state == "Proximo MP10"


def test_latest_due_extraordinary_target_wins_and_higher_mp_breaks_a_tie() -> None:
    plan = build_preventive_plan(
        [
            {
                "FAMILIA": "Familia A",
                "MP_ACTUAL": "MP1",
                "MP_SIGUIENTE_BASE": "MP1",
                "INTERVALO_KM": 10_000,
                "ACTIVO": "SI",
            }
        ],
        [
            {
                "FAMILIA": "Familia A",
                "MP_BASE": "MP1",
                "MP_ESPECIAL": "MP5",
                "KM_HITO_ESPECIAL": 80_000,
                "MULTIPLO_REPETICION_KM": 160_000,
                "TOLERANCIA_KM": 5_000,
                "ACTIVO": "SI",
            },
            {
                "FAMILIA": "Familia A",
                "MP_BASE": "MP1",
                "MP_ESPECIAL": "MP7",
                "KM_HITO_ESPECIAL": 160_000,
                "MULTIPLO_REPETICION_KM": 160_000,
                "TOLERANCIA_KM": 5_000,
                "ACTIVO": "SI",
            },
            {
                "FAMILIA": "Familia A",
                "MP_BASE": "MP1",
                "MP_ESPECIAL": "MP8",
                "KM_HITO_ESPECIAL": 320_000,
                "MULTIPLO_REPETICION_KM": 320_000,
                "TOLERANCIA_KM": 5_000,
                "ACTIVO": "SI",
            },
        ],
    )

    at_320k = due_special_maintenance(plan, "Familia A", 320_000)
    at_500k = due_special_maintenance(plan, "Familia A", 500_000)

    assert at_320k is not None
    assert at_320k.maintenance_type == "MP8"
    assert at_500k is not None
    assert at_500k.maintenance_type == "MP7"
    assert at_500k.target_odometer_km == 480_000


def test_special_execution_clears_older_milestones_and_ordinary_cycle_continues() -> None:
    plan = build_preventive_plan(
        [
            {
                "FAMILIA": "Familia A",
                "MP_ACTUAL": "MP1",
                "MP_SIGUIENTE_BASE": "MP2",
                "INTERVALO_KM": 15_000,
                "ACTIVO": "SI",
            },
            {
                "FAMILIA": "Familia A",
                "MP_ACTUAL": "MP2",
                "MP_SIGUIENTE_BASE": "MP1",
                "INTERVALO_KM": 15_000,
                "ACTIVO": "SI",
            },
        ],
        [
            {
                "FAMILIA": "Familia A",
                "MP_BASE": "MP2",
                "MP_ESPECIAL": "MP5",
                "KM_HITO_ESPECIAL": 120_000,
                "MULTIPLO_REPETICION_KM": 240_000,
                "TOLERANCIA_KM": 7_500,
                "ACTIVO": "SI",
            }
        ],
    )
    result = calculate_preventive_status(
        padron="500",
        family="Familia A",
        operational_status="OPERATIVO",
        readings=[
            OdometerReading(date(2026, 1, 1), 100_000, 1),
            OdometerReading(date(2026, 1, 2), 15_000, 2),
            OdometerReading(date(2026, 1, 3), 5_000, 3),
        ],
        maintenance_events=[
            MaintenanceEvent(date(2026, 1, 2), "MP1", "OT-1", "excel", 1),
            MaintenanceEvent(date(2026, 1, 3), "MP5", "OT-5", "app", 2),
        ],
        plan=plan,
        cutoff_date=date(2026, 1, 3),
    )

    assert result.next_maintenance_type == "MP2"
    assert result.last_maintenance_type == "MP1"
    assert result.base_state == "Al dia"


@pytest.mark.parametrize(
    ("last_mp", "reference"),
    [(date(2026, 1, 2), 10_000), (date(2026, 1, 12), None)],
)
def test_overdue_special_shows_travel_since_last_mp(last_mp, reference) -> None:
    plan = build_preventive_plan(
        [
            {
                "FAMILIA": "Familia A",
                "MP_ACTUAL": "MP1",
                "MP_SIGUIENTE_BASE": "MP1",
                "INTERVALO_KM": 15_000,
                "ACTIVO": "SI",
            }
        ],
        [
            {
                "FAMILIA": "Familia A",
                "MP_BASE": "MP1",
                "MP_ESPECIAL": "MP5",
                "KM_HITO_ESPECIAL": 100_000,
                "ACTIVO": "SI",
            }
        ],
    )
    status = calculate_preventive_status(
        padron="500",
        family="Familia A",
        operational_status="OPERATIVO",
        readings=[
            OdometerReading(date(2026, 1, 1), 100_000, 1),
            OdometerReading(date(2026, 1, 2), 50_000, 2),
            OdometerReading(date(2026, 1, 20), 10_000, 3),
        ],
        maintenance_events=[MaintenanceEvent(last_mp, "MP1", "OT-1", "excel", 1)],
        plan=plan,
        cutoff_date=date(2026, 1, 20),
    )
    assert status.display_state == "Vencido MP5"
    assert status.target_odometer_km == 100_000
    assert status.remaining_km == -60_000
    assert status.crossing_date == date(2026, 1, 1)
    assert overdue_special_progress(status) == {"distance_since_last_mp_km": reference}


def test_missing_family_plan_is_explicit() -> None:
    result = calculate_preventive_status(
        padron="500",
        family="Familia B",
        operational_status="OPERATIVO",
        readings=[],
        maintenance_events=[],
        plan=_plan(),
        cutoff_date=date(2026, 1, 3),
    )

    assert result.base_state == "Sin plan de mantenimiento"
    assert result.issues[0].code == "FAMILIA_SIN_PLAN_MP"
