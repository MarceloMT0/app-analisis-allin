from dataclasses import replace
from datetime import date, timedelta

import pytest
from allin_core import AnalysisMovement, OutputQuotaPolicy, build_repeated_output_cases


def movement(
    day: int,
    *,
    padron: str = "564",
    family: str = "FAMILIA A",
    code: str = "A.N",
    quantity: float = 1,
    unit: str = "UN",
    component: str = "FILTRO",
    odometer: float | None = None,
    frequency: float | None = 10_000,
    work_order: str | None = None,
) -> AnalysisMovement:
    movement_date = date(2026, 1, 1) + timedelta(days=day)
    return AnalysisMovement(
        movement_date=movement_date,
        movement_month=movement_date.strftime("%Y-%m"),
        work_order=work_order or f"OT-{day}",
        padron=padron,
        family=family,
        code=code,
        description=f"Descripción {code}",
        quantity=quantity,
        unit=unit,
        condition="NUEVO",
        movement_count=1,
        component=component,
        system="GENERAL",
        frequency_km=frequency,
        reference_price=None,
        currency="",
        estimated_cost=None,
        odometer_km=odometer,
    )


def policy(kind: str, *, family: str = "FAMILIA A") -> OutputQuotaPolicy:
    return OutputQuotaPolicy(
        component="ACEITE MOTOR" if kind == "liquid" else "RESORTE",
        family=family,
        policy_type=kind,
        unit="GL" if kind == "liquid" else "UN",
        quota_quantity=None if kind == "liquid" else 4,
        window_km=15_000 if kind == "liquid" else 10_000,
        tolerance_percent=20 if kind == "liquid" else 0,
        minimum_samples=10,
    )


def test_unclassified_outputs_remain_history_without_becoming_a_shared_component():
    rows = [
        movement(0, component="", code="UNKNOWN-A.N"),
        movement(1, component="", code="UNKNOWN-B.N"),
    ]
    assert build_repeated_output_cases(rows) == []


def test_ordinary_uses_previous_code_frequency_or_twenty_days() -> None:
    cases = build_repeated_output_cases(
        [
            movement(0, odometer=1_000),
            movement(30, odometer=8_499),
            movement(60, odometer=16_000),
            movement(80, odometer=None),
        ]
    )
    repeated = [case for case in cases if case.case_type == "REPEATED"]
    assert len(repeated) == 2
    assert repeated[0].reason_code == "WITHIN_20_DAYS"
    assert repeated[0].severity == "review"
    assert repeated[1].reason_code == "BEFORE_75_PERCENT"
    assert repeated[1].severity == "medium"
    assert repeated[1].life_percent == 74.99


def test_ordinary_marks_only_prior_code_below_threshold_in_shared_ot() -> None:
    cases = build_repeated_output_cases(
        [
            movement(0, code="A.N", frequency=10_000, odometer=1_000, work_order="OT-X"),
            movement(0, code="B.N", frequency=20_000, odometer=1_000, work_order="OT-X"),
            movement(30, code="C.N", odometer=9_000),
        ]
    )
    repeated = [case for case in cases if case.case_type == "REPEATED"]
    assert len(repeated) == 1
    assert repeated[0].codes == ("B.N",)
    assert repeated[0].frequency_km == 20_000
    assert repeated[0].life_percent == 40
    assert repeated[0].severity == "medium"
    assert repeated[0].events[0].codes == ("A.N", "B.N")


def test_ordinary_excludes_exactly_75_percent_outside_the_day_window() -> None:
    cases = build_repeated_output_cases([movement(0, odometer=1_000), movement(21, odometer=8_500)])
    assert cases == []


def test_repeated_events_use_shared_any_repaired_code_condition() -> None:
    cases = build_repeated_output_cases(
        [
            movement(0, code="A.N", odometer=1000, work_order="SHARED"),
            movement(0, code="A.U", odometer=1000, work_order="SHARED"),
            movement(10, code="A.N", odometer=2000),
        ]
    )
    assert cases
    assert all(case.events[0].condition == "REPARADO" for case in cases)
    assert all(case.events[0].codes == ("A.N", "A.U") for case in cases)


def test_ordinary_day_boundary_and_life_severity_boundaries() -> None:
    cases = build_repeated_output_cases(
        [
            movement(0, odometer=1_000, padron="A"),
            movement(20, odometer=9_000, padron="A"),
            movement(0, odometer=1_000, padron="B"),
            movement(30, odometer=2_999, padron="B"),
            movement(0, odometer=1_000, padron="C"),
            movement(30, odometer=4_999, padron="C"),
            movement(0, odometer=1_000, padron="D"),
            movement(30, odometer=8_500, padron="D"),
        ]
    )
    repeated = {case.padron: case for case in cases if case.case_type == "REPEATED"}
    assert repeated["A"].severity == "review"
    assert repeated["B"].severity == "critical"
    assert repeated["C"].severity == "high"
    assert "D" not in repeated


@pytest.mark.parametrize(
    ("start", "end", "frequency", "distance", "life", "severity"),
    [
        (0.5, 0.5, 0.5, 0, 0, "critical"),
        (0.5, 0.75, 0.5, 0.25, 50, "medium"),
        (1, 21, 100, 20, 20, "high"),
        (0, 1, 10_000, None, None, "review"),
        (1, 0, 10_000, None, None, "review"),
        (2, 1, 10_000, None, None, "review"),
        (1, 2, 0, 1, None, "review"),
        (1, 2, -1, 1, None, "review"),
        (1, 2, None, 1, None, "review"),
    ],
)
def test_ordinary_same_day_outputs_keep_exact_distance_frequency_and_severity(
    start, end, frequency, distance, life, severity
):
    rows = [
        movement(0, odometer=end, work_order="OT-B", quantity=3),
        movement(0, odometer=start, work_order="OT-A", frequency=frequency, quantity=2),
    ]
    (case,) = build_repeated_output_cases(rows, normal_window_days=0)
    assert [event.work_order for event in case.events] == ["OT-A", "OT-B"]
    assert case.days_between == 0
    assert (case.km_between, case.life_percent, case.severity) == (distance, life, severity)
    assert case.frequency_km == (frequency if frequency and frequency > 0 else None)
    assert (case.unit, case.quantity_total) == ("UN", 5)


@pytest.mark.parametrize(("unit", "second_unit"), [("UN", "PZA"), ("", ""), ("UN", "")])
def test_ordinary_never_adds_quantities_with_incompatible_or_missing_units(unit, second_unit):
    (case,) = build_repeated_output_cases(
        [movement(0, unit=unit, quantity=2), movement(1, unit=second_unit, quantity=3)]
    )
    assert case.quantity_total is None and case.unit == ""
    assert [event.unit for event in case.events] == [unit, second_unit]


def test_policy_effective_limit_preserves_capacity_and_applies_configured_tolerance():
    installed = replace(policy("installed_units"), tolerance_percent=20)
    liquid_with_base = replace(policy("liquid"), quota_quantity=5)
    assert installed.effective_limit == 4
    assert liquid_with_base.effective_limit == 6
    assert policy("liquid").effective_limit is None


def test_installed_units_use_capacity_and_report_close_output_without_ordinary_rule() -> None:
    moves = [
        movement(0, component="RESORTE", quantity=2, odometer=1_000),
        movement(10, component="RESORTE", quantity=2, odometer=2_000),
        movement(15, component="RESORTE", quantity=1, odometer=3_000),
    ]
    cases = build_repeated_output_cases(moves, [policy("installed_units")])
    assert [case.case_type for case in cases].count("CLOSE_OUTPUT") == 1
    assert [case.case_type for case in cases].count("QUOTA_EXCEEDED") == 1
    assert not [case for case in cases if case.case_type == "REPEATED"]
    quota = next(case for case in cases if case.case_type == "QUOTA_EXCEEDED")
    assert quota.effective_limit == 4
    assert quota.quantity_total == 5
    assert (quota.tolerance_percent, quota.excess_quantity, quota.usage_percent) == (0, 1, 125)


@pytest.mark.parametrize(
    ("elapsed", "odometer", "expected_distance"),
    [(20, 100, 0), (20, 101, 1), (21, 101, None), (19, 99, None)],
)
def test_installed_units_includes_twentieth_day_and_requires_nondecreasing_distance(
    elapsed, odometer, expected_distance
):
    rows = [
        movement(0, component="RESORTE", code="A.N", odometer=100, quantity=2),
        movement(elapsed, component="RESORTE", code="B.N", odometer=odometer),
    ]
    cases = build_repeated_output_cases(rows, [policy("installed_units")])
    if expected_distance is None:
        assert cases == []
        return
    (case,) = cases
    assert case.case_type == "CLOSE_OUTPUT"
    assert (case.days_between, case.km_between) == (20, expected_distance)
    assert (case.quantity_total, case.codes, case.tolerance_percent) == (3, ("A.N", "B.N"), 0)


@pytest.mark.parametrize(
    ("odometer", "window", "reason"),
    [
        (0, 10_000, "MISSING_ODOMETER"),
        (0.5, 0, "MISSING_ODOMETER"),
        (0.5, 0.5, "INSTALLED_UNIT_QUOTA_EXCEEDED"),
    ],
)
def test_installed_units_records_invalid_distance_without_rejecting_positive_fractions(
    odometer, window, reason
):
    configuration = replace(policy("installed_units"), window_km=window)
    row = movement(0, component="RESORTE", quantity=5, frequency=None, odometer=odometer)
    (case,) = build_repeated_output_cases([row], [configuration])
    assert case.reason_code == reason
    assert case.event_count == 1 and case.events[0].odometer_km == odometer


def test_installed_unit_window_excludes_threshold_and_later_work_orders():
    moves = [
        movement(0, component="RESORTE", quantity=4, odometer=1_000),
        movement(0, component="RESORTE", quantity=2, odometer=20_000, work_order="OT-IGNORE"),
        movement(1, component="RESORTE", quantity=3, odometer=11_000, work_order="OT-A"),
        movement(1, component="RESORTE", quantity=2, odometer=11_000, work_order="OT-B"),
        movement(1, component="RESORTE", quantity=1, odometer=10_000, work_order="OT-C"),
    ]
    quotas = [
        case
        for case in build_repeated_output_cases(moves, [policy("installed_units")])
        if case.case_type == "QUOTA_EXCEEDED"
    ]
    assert len(quotas) == 1
    assert quotas[0].case_key.endswith("OT-B|564|RESORTE|GENERAL")
    assert quotas[0].quantity_total == 5
    assert [event.work_order for event in quotas[0].events] == ["OT-A", "OT-B", "OT-0", "OT-C"]
    assert quotas[0].end_km == 10_000


def test_installed_units_keep_only_relevant_unit_and_odometer_quality_evidence():
    moves = [
        movement(0, component="RESORTE", quantity=3, odometer=5_000),
        movement(1, component="RESORTE", quantity=9, unit="PZA", odometer=5_500),
        movement(2, component="RESORTE", quantity=2, odometer=6_000),
        movement(3, component="RESORTE", quantity=1, odometer=None),
    ]
    cases = build_repeated_output_cases(moves, [policy("installed_units")])
    by_reason = {case.reason_code: case for case in cases}
    assert set(by_reason) == {
        "QUOTA_NOT_EVALUABLE",
        "INSTALLED_UNIT_QUOTA_EXCEEDED",
        "MISSING_ODOMETER",
    }
    assert [event.work_order for event in by_reason["QUOTA_NOT_EVALUABLE"].events] == [
        "OT-0",
        "OT-1",
    ]
    assert by_reason["QUOTA_NOT_EVALUABLE"].tolerance_percent == 0
    quota = by_reason["INSTALLED_UNIT_QUOTA_EXCEEDED"]
    assert quota.incomplete
    assert quota.quantity_total == 5
    assert [event.work_order for event in quota.events] == ["OT-0", "OT-1", "OT-2"]


def test_installed_unit_quota_ends_one_episode_before_starting_another():
    moves = [
        movement(0, component="RESORTE", quantity=4, odometer=1_000),
        movement(1, component="RESORTE", quantity=2, odometer=1_500),
        movement(25, component="RESORTE", quantity=4, odometer=20_000),
        movement(26, component="RESORTE", quantity=1, odometer=20_500),
    ]
    quotas = [
        case
        for case in build_repeated_output_cases(moves, [policy("installed_units")])
        if case.case_type == "QUOTA_EXCEEDED"
    ]
    assert [(case.end_date, case.quantity_total) for case in quotas] == [
        (moves[3].movement_date, 5),
        (moves[1].movement_date, 6),
    ]
    assert [[event.work_order for event in case.events] for case in quotas] == [
        ["OT-25", "OT-26"],
        ["OT-0", "OT-1"],
    ]


def test_liquid_uses_ten_other_buses_and_one_case_per_alerted_ot() -> None:
    baseline = [
        movement(
            -20 + index,
            padron=f"B{index}",
            component="ACEITE MOTOR",
            quantity=5,
            unit="GL",
            odometer=100_000,
        )
        for index in range(10)
    ]
    target = [
        movement(0, component="ACEITE MOTOR", quantity=6, unit="GL", odometer=100_000),
        movement(1, component="ACEITE MOTOR", quantity=1, unit="GL", odometer=101_000),
    ]
    cases = build_repeated_output_cases(baseline + target, [policy("liquid")])
    alerts = [case for case in cases if case.case_type == "LIQUID_OVERUSE" and case.padron == "564"]
    assert len(alerts) == 2
    assert {case.end_date for case in alerts} == {target[0].movement_date, target[1].movement_date}
    assert all(case.median_quantity == 5 for case in alerts)
    assert all(case.median_scope == "family" for case in alerts)
    assert all(case.median_sample_count == 10 for case in alerts)
    assert alerts[0].effective_limit == 6
    assert alerts[0].excess_quantity == 1
    assert alerts[0].usage_percent == pytest.approx(7 / 6 * 100)


def test_liquid_falls_back_to_fleet_and_excludes_current_bus() -> None:
    baseline = [
        movement(
            -20 + index,
            padron=f"B{index}",
            family="FAMILIA B",
            component="ACEITE MOTOR",
            quantity=5,
            unit="GL",
            odometer=100_000,
        )
        for index in range(10)
    ]
    target = movement(0, component="ACEITE MOTOR", quantity=6, unit="GL", odometer=100_000)
    cases = build_repeated_output_cases(
        baseline + [target], [policy("liquid"), policy("liquid", family="FAMILIA B")]
    )
    alert = next(
        case for case in cases if case.case_type == "LIQUID_OVERUSE" and case.padron == "564"
    )
    assert alert.median_scope == "fleet"
    assert alert.median_sample_count == 10


def test_general_liquid_policy_converts_volume_and_preserves_original_evidence() -> None:
    common = {"component": "ACEITE MOTOR", "odometer": 100_000}
    rows = [
        movement(-3, padron="B1", unit="LTR", quantity=3.785411784, **common),
        movement(-2, padron="B2", unit="GLN", quantity=1, **common),
        movement(-1, padron="B3", unit="L", quantity=3.785411784, **common),
        movement(0, unit="LTR", quantity=7.570823568, **common),
        movement(1, unit="UND", quantity=2, **common),
    ]
    legacy = replace(policy("liquid"), unit="GLN", minimum_samples=3)
    current = replace(legacy, convert_volume_units=True)

    cases = [case for case in build_repeated_output_cases(rows, [current]) if case.padron == "564"]
    alert = next(case for case in cases if case.case_type == "LIQUID_OVERUSE")
    assert alert.unit == "GLN"
    assert alert.quantity_total == pytest.approx(2)
    assert alert.median_quantity == pytest.approx(1)
    assert alert.median_sample_count == 3
    assert alert.events[0].unit == "LTR"
    assert alert.events[0].quantity == 7.570823568
    assert any(
        case.reason_code == "LIQUID_UNIT_NOT_COMPARABLE" and case.unit == "UND" for case in cases
    )
    assert not any(
        case.case_type == "LIQUID_OVERUSE" for case in build_repeated_output_cases(rows, [legacy])
    )
    liters = replace(current, unit="L")
    alert = next(
        case
        for case in build_repeated_output_cases(rows, [liters])
        if case.padron == "564" and case.case_type == "LIQUID_OVERUSE"
    )
    assert alert.unit == "L"
    assert alert.median_quantity == pytest.approx(3.785411784)
    assert alert.quantity_total == pytest.approx(7.570823568)


@pytest.mark.parametrize(
    ("peer_km", "reason", "sample"),
    [
        (None, "LIQUID_HISTORY_INSUFFICIENT", 0),
        (0, "LIQUID_HISTORY_INSUFFICIENT", 0),
        (0.5, "LIQUID_ABOVE_FAMILY_MEDIAN", 3),
    ],
)
def test_liquid_reference_excludes_missing_or_zero_km_and_accepts_positive_fractions(
    peer_km, reason, sample
):
    base = [
        movement(
            -1, padron=f"B{i}", component="ACEITE MOTOR", unit="GL", odometer=peer_km, quantity=5
        )
        for i in range(3)
    ]
    reading = movement(0, component="ACEITE MOTOR", unit="GL", odometer=1, quantity=7)
    cases = build_repeated_output_cases(
        [*base, reading], [replace(policy("liquid"), minimum_samples=3)]
    )
    (target,) = [case for case in cases if case.padron == "564"]
    assert (target.reason_code, target.median_sample_count) == (reason, sample)


def test_liquid_requires_distinct_other_buses_and_strict_km_window() -> None:
    baseline = [
        movement(
            -20 + index,
            padron=f"B{index}",
            component="ACEITE MOTOR",
            quantity=5,
            unit="GL",
            odometer=100_000,
        )
        for index in range(9)
    ]
    target = [
        movement(0, component="ACEITE MOTOR", quantity=5, unit="GL", odometer=100_000),
        movement(1, component="ACEITE MOTOR", quantity=2, unit="GL", odometer=115_000),
    ]
    cases = build_repeated_output_cases(baseline + target, [policy("liquid")])
    assert not [
        case for case in cases if case.case_type == "LIQUID_OVERUSE" and case.padron == "564"
    ]
    assert {case.reason_code for case in cases if case.padron == "564"} == {
        "LIQUID_HISTORY_INSUFFICIENT"
    }


def test_liquid_window_handles_kilometre_rollback_in_work_order_sequence() -> None:
    rows = [
        movement(day, component="ACEITE MOTOR", unit="GL", odometer=km, work_order=order)
        for day, km, order in (
            (0, 85_000, "LIMITE"),
            (1, 99_000, "PRIMERA"),
            (2, 104_000, "FUERA"),
            (3, 92_000, "RETROCESO"),
            (4, 100_000, "A"),
            (4, 100_000, "B"),
        )
    ]
    cases = build_repeated_output_cases(rows, [policy("liquid")])
    at_a = next(
        case
        for case in cases
        if case.reason_code == "LIQUID_HISTORY_INSUFFICIENT" and case.events[-1].work_order == "A"
    )
    assert [event.work_order for event in at_a.events] == ["PRIMERA", "RETROCESO", "A"]
    assert at_a.quantity_total == 3


@pytest.mark.parametrize(
    ("quantity", "reason", "evidence_days"),
    [
        (5.99, "LIQUID_NOT_EVALUABLE", ["OT-2", "OT-1"]),
        (6, "LIQUID_ABOVE_FAMILY_MEDIAN", ["OT-2"]),
    ],
)
def test_incompatible_liquid_units_keep_the_window_incomplete_at_the_limit(
    quantity, reason, evidence_days
) -> None:
    common = {"component": "ACEITE MOTOR", "odometer": 100_000}
    rows = [
        movement(0, padron="B1", quantity=5, unit="GL", **common),
        movement(1, unit="UND", **common),
        movement(2, quantity=quantity, unit="GL", **common),
    ]
    configured = replace(policy("liquid"), minimum_samples=1)
    entries = build_repeated_output_cases(rows, [configured])
    case = next(
        entry for entry in entries if entry.case_key.endswith("|OT-2|564|ACEITE MOTOR|GENERAL")
    )
    assert case.reason_code == reason
    assert case.incomplete
    assert case.effective_limit == 6
    assert [event.work_order for event in case.events] == evidence_days
