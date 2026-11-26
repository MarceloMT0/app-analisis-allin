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
from allin_core.preventive_status import (
    PlanSequenceOverride,
    overdue_special_progress,
    preventive_cutoff_date,
)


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


def test_latest_reliable_date_with_one_row_minimum_still_needs_both_sources():
    shared = date(2026, 10, 27)
    outputs_only = date(2026, 10, 28)
    assert (
        latest_reliable_source_date({shared: 1, outputs_only: 1}, {shared: 1}, minimum_records=1)
        == shared
    )


def test_cutoff_uses_manual_date_and_falls_back_for_today_or_invalid_input():
    today = date(2026, 10, 28)
    for value, expected in (
        ("2026-10-20", date(2026, 10, 20)),
        (" hoy ", today),
        ("sin fecha", today),
    ):
        assert (
            preventive_cutoff_date([{"Parametro": " Fecha_Corte ", "Valor": value}], today)
            == expected
        )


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


def test_plan_keeps_only_active_ordinary_transitions_with_a_positive_interval():
    valid = {
        "FAMILIA": " qa ",
        "MP_ACTUAL": "MP 1",
        "MP_SIGUIENTE_BASE": "mp2",
        "INTERVALO_KM": 0.5,
        "ACTIVO": "SI",
    }
    invalid = (
        {"FAMILIA": ""},
        {"MP_ACTUAL": ""},
        {"MP_ACTUAL": "MP0"},
        {"MP_SIGUIENTE_BASE": "MP0"},
        {"INTERVALO_KM": 0},
        {"INTERVALO_KM": -1},
        {"ACTIVO": "NO", "INTERVALO_KM": 15_000},
    )
    plan = build_preventive_plan([valid, *({**valid, **patch} for patch in invalid)], [])
    assert list(plan.sequence) == [("QA", "MP1")]
    rule = plan.sequence["QA", "MP1"]
    assert (rule.next_maintenance, rule.interval_km) == ("MP2", 0.5)


def test_interval_override_requires_a_finite_positive_value_and_the_same_imported_transition():
    imported = [
        {"FAMILIA": "QA", "MP_ACTUAL": "MP1", "MP_SIGUIENTE_BASE": "MP2", "INTERVALO_KM": 1000}
    ]
    valid = PlanSequenceOverride(" qa ", "MP 1", "mp2", 0.5)
    assert build_preventive_plan(imported, [], (valid,)).sequence["QA", "MP1"].interval_km == 0.5
    for value in (0, -1, float("inf"), float("nan")):
        with pytest.raises(ValueError, match="mayor que cero"):
            build_preventive_plan(imported, [], (PlanSequenceOverride("QA", "MP1", "MP2", value),))
    with pytest.raises(ValueError, match="ya no conduce a MP3"):
        build_preventive_plan(imported, [], (PlanSequenceOverride("QA", "MP1", "MP3", 1000),))


def test_extraordinary_rules_ignore_incomplete_rows_and_keep_the_higher_mp_on_a_tie():
    base = {
        "FAMILIA": "QA",
        "MP_BASE": "MP1",
        "MP_ESPECIAL": "MP5",
        "KM_HITO_ESPECIAL": 100,
        "ACTIVO": "SI",
    }
    others = (
        {"MP_BASE": "MP2", "MP_ESPECIAL": "MP9"},
        {"MP_ESPECIAL": "MP7"},
        {"FAMILIA": "", "MP_ESPECIAL": "MP20"},
        {"MP_BASE": "", "MP_ESPECIAL": "MP20"},
        {"MP_ESPECIAL": ""},
        {"MP_ESPECIAL": "MP30", "ACTIVO": "NO"},
    )
    plan = build_preventive_plan([], [base, *({**base, **patch} for patch in others)])
    assert set(plan.specials) == {("QA", "MP1"), ("QA", "MP2")}
    assert [rule.special_maintenance for rule in plan.specials["QA", "MP1"]] == ["MP7", "MP5"]
    assert resolve_special_maintenance(plan, "QA", "MP1", 100) == "MP7"
    assert due_special_maintenance(plan, "QA", 100).maintenance_type == "MP9"


def test_recurring_extraordinary_mp_uses_the_nearest_nominal_milestone_and_closed_tolerance():
    plan = build_preventive_plan(
        [],
        [
            {
                "FAMILIA": "QA",
                "MP_BASE": "MP1",
                "MP_ESPECIAL": "MP5",
                "KM_HITO_ESPECIAL": 100,
                "MULTIPLO_REPETICION_KM": 50,
                "TOLERANCIA_KM": 5,
            }
        ],
    )
    for target in (95, 100, 145, 155, 200):
        assert resolve_special_maintenance(plan, "QA", "MP1", target) == "MP5"
    for target in (45, 94, 156):
        assert resolve_special_maintenance(plan, "QA", "MP1", target) == "MP1"


def test_extraordinary_rules_skip_zero_milestones_and_allow_positive_subkilometer_targets():
    base = {"FAMILIA": "QA", "MP_BASE": "MP1", "MP_ESPECIAL": "MP5", "KM_HITO_ESPECIAL": 0}
    plan = build_preventive_plan([], [base])
    assert resolve_special_maintenance(plan, "QA", "MP1", 0) == "MP1"
    assert due_special_maintenance(plan, "QA", 0) is None

    plan = build_preventive_plan(
        [], [{**base, "KM_HITO_ESPECIAL": 0.5, "MULTIPLO_REPETICION_KM": 1}]
    )
    assert resolve_special_maintenance(plan, "QA", "MP1", 0.5) == "MP5"
    assert resolve_special_maintenance(plan, "QA", "MP1", 2.5) == "MP5"
    assert due_special_maintenance(plan, "QA", 2.5).target_odometer_km == 2.5


def _short_plan(interval=100, milestone=None, following="MP2"):
    sequence = {
        "FAMILIA": "QA",
        "MP_ACTUAL": "MP1",
        "MP_SIGUIENTE_BASE": following,
        "INTERVALO_KM": interval,
    }
    specials = (
        []
        if milestone is None
        else [
            {"FAMILIA": "QA", "MP_BASE": "MP1", "MP_ESPECIAL": "MP5", "KM_HITO_ESPECIAL": milestone}
        ]
    )
    return build_preventive_plan([sequence], specials)


def _status_for(plan, readings, events, cutoff):
    return calculate_preventive_status(
        padron="500",
        family="QA",
        operational_status="OPERATIVO",
        readings=readings,
        maintenance_events=events,
        plan=plan,
        cutoff_date=cutoff,
    )


def test_crossing_uses_each_days_final_odometer_in_source_order():
    first, second, third = (date(2026, 1, day) for day in range(1, 4))
    readings = [
        OdometerReading(second, -20, 4),
        OdometerReading(third, 15, 5),
        OdometerReading(first, 70, 1),
        OdometerReading(second, 110, 3),
        OdometerReading(first, 30, 2),
    ]
    history = [MaintenanceEvent(first, "MP1", "OT-1", "excel")]
    result = _status_for(_short_plan(), readings, history, third)
    assert result.display_state == "Vencido MP2"
    assert result.crossing_date == third
    assert result.current_odometer_km == 205
    assert result.odometer_anchor_source == "Exacta"
    assert overdue_special_progress(result) is None


def test_a_same_day_app_mp_wins_and_the_crossing_starts_after_its_anchor():
    first, second = date(2026, 1, 1), date(2026, 1, 2)
    history = [
        MaintenanceEvent(first, "MP 1", "APP", "app", 1, 100),
        MaintenanceEvent(first, "MP1", "EXCEL", "excel", 99),
        MaintenanceEvent(second, "MP0", "ENGRASE", "excel", 100),
    ]
    readings = [OdometerReading(first, 130), OdometerReading(second, 1)]
    result = _status_for(_short_plan(interval=25), readings, history, second)
    assert result.last_work_order == "APP"
    assert result.target_odometer_km == 125
    assert result.crossing_date == second


@pytest.mark.parametrize(("milestone", "maintenance"), [(None, "MP2"), (0.001, "MP5")])
def test_exact_one_meter_over_target_is_still_due_today(milestone, maintenance):
    first, second = date(2026, 1, 1), date(2026, 1, 2)
    readings = [OdometerReading(first, 0.0005), OdometerReading(second, 0.0015)]
    history = [MaintenanceEvent(first, "MP1", "OT-1", "excel")]
    result = _status_for(
        _short_plan(interval=0.0005, milestone=milestone), readings, history, second
    )
    assert result.display_state == f"Corresponde {maintenance}"
    assert result.crossing_date == second
    assert result.remaining_km == 0
    assert overdue_special_progress(result) is None
    if milestone is not None:
        assert result.last_maintenance_odometer_km is None


def test_extraordinary_crossing_respects_the_cutoff_without_a_previous_mp():
    first, second = date(2026, 1, 1), date(2026, 1, 2)
    readings = [OdometerReading(first, 90), OdometerReading(second, 20)]
    plan = _short_plan(milestone=100)
    overdue = _status_for(plan, readings, [], second)
    assert overdue.display_state == "Vencido MP5"
    assert overdue.crossing_date == second
    assert overdue_special_progress(overdue) == {"distance_since_last_mp_km": None}
    review = _status_for(plan, readings, [], first)
    assert review.display_state == "Revisar"
    assert [issue.code for issue in review.issues] == ["CRUCE_MP_EXTRAORDINARIO_NO_LOCALIZADO"]


def test_extraordinary_mp_uses_the_completed_days_odometer_to_clear_a_milestone():
    first, second, third = (date(2026, 1, day) for day in range(1, 4))
    readings = [OdometerReading(first, 90), OdometerReading(second, 10), OdometerReading(third, 20)]
    events = [
        MaintenanceEvent(first, "MP1", "ORDINARIO", "excel"),
        MaintenanceEvent(second, "MP5", "ESPECIAL", "excel"),
    ]
    result = _status_for(_short_plan(milestone=100), readings, events, third)
    assert result.next_maintenance_type == "MP2"
    assert result.last_work_order == "ORDINARIO"


@pytest.mark.parametrize(("reported", "anchored"), [(0, None), (0.5, 0.5)])
def test_overdue_extraordinary_mp_uses_the_latest_positive_anchor_up_to_current_odometer(
    reported, anchored
):
    first, second = date(2026, 1, 1), date(2026, 1, 2)
    history = [
        MaintenanceEvent(first, "MP1", "ANTERIOR", "app", odometer_km=0.25),
        MaintenanceEvent(second, "MP2", "ULTIMO", "app", odometer_km=reported),
    ]
    result = _status_for(
        _short_plan(milestone=0.4), [OdometerReading(second, 0.5)], history, second
    )
    assert result.display_state == "Vencido MP5"
    assert result.last_work_order == "ULTIMO"
    assert result.last_maintenance_odometer_km == anchored


def test_overdue_extraordinary_mp_accepts_an_imported_anchor_seven_days_before_the_event():
    first, event, last = (date(2026, 1, day) for day in (1, 8, 9))
    readings = [OdometerReading(first, 50), OdometerReading(last, 50)]
    history = [MaintenanceEvent(event, "MP1", "OT-1", "excel")]
    result = _status_for(_short_plan(milestone=75), readings, history, last)
    assert result.display_state == "Vencido MP5"
    assert result.odometer_anchor_date == first
    assert result.last_maintenance_odometer_km == 50


def test_ordinary_mp_above_twenty_percent_remaining_is_still_on_time():
    day = date(2026, 1, 1)
    readings = [OdometerReading(day, 100)]
    history = [MaintenanceEvent(day, "MP1", "OT-1", "excel")]
    result = _status_for(_short_plan(interval=10_000), readings, history, day)
    assert result.display_state == "Al dia"
    assert result.remaining_km == 10_000


def test_ordinary_sequence_lists_all_skipped_orders_and_checks_the_365_day_boundary():
    first = date(2025, 1, 1)
    readings = [OdometerReading(first, 50)]
    history = [MaintenanceEvent(first, "MP1", "OT-1", "excel")]
    plan = _short_plan(following="MP4")
    boundary = _status_for(plan, readings, history, date(2026, 1, 1))
    assert [issue.code for issue in boundary.issues] == ["SECUENCIA_INCOMPLETA"]
    assert boundary.issues[0].message.endswith("falta orden 2, 3.")
    expired = _status_for(plan, readings, history, date(2026, 1, 2))
    assert [issue.code for issue in expired.issues] == [
        "SECUENCIA_INCOMPLETA",
        "MP_REGISTRO_ANTIGUO",
    ]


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


def test_imported_extraordinary_order_does_not_rank_mp_zero_as_mp_one():
    rule = {
        "FAMILIA": "Familia A",
        "MP_BASE": "MP2",
        "MP_ESPECIAL": "MP0",
        "KM_HITO_ESPECIAL": 80_000,
        "MULTIPLO_REPETICION_KM": 0,
        "TOLERANCIA_KM": 0,
        "ACTIVO": "SI",
    }
    plan = build_preventive_plan(
        [],
        [
            rule,
            {**rule, "MP_BASE": "MP3"},
            {**rule, "MP_BASE": "MP3", "MP_ESPECIAL": "MP1"},
        ],
    )

    assert resolve_special_maintenance(plan, "FAMILIA A", "MP3", 80_000) == "MP1"
    due = due_special_maintenance(plan, "Familia A", 80_000)
    assert due is not None and due.maintenance_type == "MP1"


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
