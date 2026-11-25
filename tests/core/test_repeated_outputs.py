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
