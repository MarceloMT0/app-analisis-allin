from copy import deepcopy
from datetime import date
from hashlib import sha256

import pytest
from allin_contracts.alerts import AlertThresholds
from allin_core.operational_alerts import (
    advance_timeline,
    component_overdue,
    group_observations,
    identity,
    incompatibility_observation,
    liquid_observation,
    mp_overdue,
    new_episode,
    observation,
    repeated_observation,
    temporal_value,
)


def config():
    return {"global": AlertThresholds().model_dump(), "components": {}}


def vehicle():
    return {
        "padron": "1",
        "family": "F",
        "interval_km": 10000,
        "current_odometer_km": 25000,
        "target_odometer_km": 20000,
        "next_maintenance_type": "MP2",
        "issues": [],
    }


def test_alert_keys_are_stable_for_ordered_semantic_evidence_and_non_ascii_codes():
    evidence = {"tipo": "Padrón", "código": "AÑ-1"}
    expected = sha256('[{"código": "AÑ-1", "tipo": "Padrón"}]'.encode()).hexdigest()
    assert identity(evidence) == identity(dict(reversed(evidence.items()))) == expected


@pytest.mark.parametrize("title, expected", [(None, "Vencimiento severo"), ("Prueba", "Prueba")])
def test_observation_publishes_title_and_zero_magnitude_without_a_ratio(title, expected):
    result = observation(
        "overdue",
        "1",
        None,
        "FILTRO",
        "MOTOR",
        "F",
        date(2026, 11, 5),
        {},
        detected="indeterminate",
        title=title,
    )
    assert (result["title"], result["magnitude"]) == (expected, 0)


def test_overdue_boundaries_effective_repair_life_and_unknown():
    item = {
        "component": "RADIADOR",
        "system": "MOTOR",
        "state": "Vencido",
        "progress": {"frequency_km": 10000, "distance_km": 15000, "evidence": {}},
    }
    assert (
        component_overdue(vehicle(), item, "subject", config(), date.today())["condition_state"]
        == "detected"
    )
    item["progress"]["distance_km"] = 14999
    assert (
        component_overdue(vehicle(), item, "subject", config(), date.today())["condition_state"]
        == "not_detected"
    )
    item["progress"]["frequency_km"] = 5000
    assert (
        component_overdue(vehicle(), item, "subject", config(), date.today())["metrics"][
            "excess_km"
        ]
        == 9999
    )
    item["state"] = "Sin cambio registrado"
    assert (
        component_overdue(vehicle(), item, "subject", config(), date.today())["condition_state"]
        == "indeterminate"
    )


@pytest.mark.parametrize(
    "frequency, distance, state, percent, excess",
    [
        (5000, 0, "not_detected", 0, 0),
        (5000, 1250, "not_detected", 25, 0),
        (5000, -1, "indeterminate", None, None),
        (None, 200, "indeterminate", None, None),
    ],
)
def test_component_measurements_keep_valid_zero_and_missing_evidence(
    frequency, distance, state, percent, excess
):
    item = {
        "component": "RADIADOR",
        "system": "MOTOR",
        "state": "Al día",
        "progress": {"frequency_km": frequency, "distance_km": distance},
    }
    result = component_overdue(vehicle(), item, "subject", config(), date(2026, 11, 5))
    assert result["condition_state"] == state
    assert result["evidence"] == []
    assert result["metrics"]["percent"] == percent
    assert result["metrics"]["excess_km"] == excess
    assert result["metrics"]["ratio"] == (percent / 100 if percent is not None else 0)


def test_mp_extraordinary_uses_repetition_not_total_odometer():
    v = vehicle()
    v.update(interval_km=None, current_odometer_km=1025000, target_odometer_km=1000000)
    assert mp_overdue(v, config(), date.today(), 50000)["metrics"]["percent"] == 150
    assert mp_overdue(v, config(), date.today(), None)["condition_state"] == "indeterminate"


def test_disabling_overdue_keeps_metrics_but_does_not_treat_missing_inputs_as_resolved():
    settings = config()
    settings["global"]["enabled"]["overdue"] = False
    valid = vehicle()
    observed = mp_overdue(valid, settings, date.today())
    assert observed["metrics"]["percent"] == 150
    assert observed["condition_state"] == "not_detected"

    valid["target_odometer_km"] = None
    unknown = mp_overdue(valid, settings, date.today())
    assert unknown["metrics"]["percent"] is None
    assert unknown["metrics"]["ratio"] == 0
    assert unknown["condition_state"] == "indeterminate"


def test_mp_overdue_uses_the_next_target_and_full_interval_for_severity():
    values = vehicle()
    current = mp_overdue(values, config(), date(2026, 11, 5))
    assert current["condition_state"] == "detected"
    assert current["metrics"]["threshold"] == 1.5
    assert current["metrics"]["distance_km"] == 15000
    assert current["metrics"]["excess_km"] == 5000

    values["current_odometer_km"] = 17500
    before = mp_overdue(values, config(), date(2026, 11, 5))
    assert before["condition_state"] == "not_detected"
    assert before["metrics"]["distance_km"] == 7500
    assert before["metrics"]["excess_km"] == 0
    assert before["metrics"]["ratio"] == 0.75


def test_liquid_mean_fallback_zero_and_exact_two_times():
    row = {
        "padron": "1",
        "family": "F",
        "quantity": 20,
        "distance_km": 15000,
        "rate_per_15000_km": 20,
        "family_rate": {"value": 10, "sample_count": 10},
        "fleet_rate": {"value": 5, "sample_count": 20},
    }
    liquid = {"id": "oil", "component": "ACEITE", "system": "MOTOR"}
    result = liquid_observation(row, liquid, "subject", config(), date.today())
    assert (
        result["condition_state"] == "detected" and result["metrics"]["reference_scope"] == "family"
    )
    assert result["metrics"]["ratio"] == 2
    assert result["metrics"]["difference_percent"] == 100
    row["family_rate"]["value"] = None
    assert (
        liquid_observation(row, liquid, "subject", config(), date.today())["metrics"][
            "reference_scope"
        ]
        == "fleet"
    )
    observed = liquid_observation(row, liquid, "subject", config(), date.today())
    assert observed["metrics"]["reference_count"] == 20
    assert observed["metrics"]["ratio"] == 4
    assert observed["metrics"]["difference_percent"] == 300
    row["issues"] = ["Lectura incompleta"]
    observed = liquid_observation(row, liquid, "subject", config(), date.today())
    assert observed["condition_state"] == "indeterminate"
    assert observed["metrics"]["ratio"] == 0
    assert observed["metrics"]["difference_percent"] is None
    row["issues"] = []
    row["fleet_rate"]["value"] = 0
    assert (
        liquid_observation(row, liquid, "subject", config(), date.today())["condition_state"]
        == "indeterminate"
    )
    row["fleet_rate"]["value"] = 0.5
    row["rate_per_15000_km"] = 1
    observed = liquid_observation(row, liquid, "subject", config(), date(2026, 11, 5))
    assert observed["condition_state"] == "detected" and observed["metrics"]["ratio"] == 2


def repeated():
    return {
        "case_key": "old",
        "case_type": "REPEATED",
        "padron": "1",
        "component": "BUJIA",
        "system": "MOTOR",
        "family": "F",
        "end_date": "2026-11-01",
        "life_percent": 19.99,
        "km_between": 1999,
        "frequency_km": 10000,
        "events": [
            {"movement_date": "2026-10-30", "work_order": "OT1", "codes": ["A"]},
            {"movement_date": "2026-11-01", "work_order": "OT2", "codes": ["B"]},
        ],
    }


def test_repeated_exact_boundaries_grouping_and_quality():
    case = repeated()
    first = repeated_observation(case, "subject", config())
    assert first["condition_state"] == "detected"
    assert first["metrics"]["ratio"] == 100 / 19.99
    case["life_percent"] = 20
    assert repeated_observation(case, "subject", config())["condition_state"] == "not_detected"
    case["life_percent"] = None
    unknown = repeated_observation(case, "subject", config())
    assert unknown["condition_state"] == "indeterminate"
    assert unknown["metrics"]["ratio"] == 0
    second = deepcopy(first)
    second["codes"] = ["C"]
    assert len(group_observations([first, second])) == 1
    assert set(group_observations([first, second])[first["logical_key"]]["codes"]) == {
        "A",
        "B",
        "C",
    }
    case.update(case_type="QUOTA_EXCEEDED", quota_quantity=6, quantity_total=12, unit="UN")
    assert repeated_observation(case, "subject", config())["condition_state"] == "detected"
    assert repeated_observation(case, "subject", config())["metrics"]["ratio"] == 2
    case["quantity_total"] = 6
    assert repeated_observation(case, "subject", config())["condition_state"] == "not_detected"
    case["quantity_total"] = None
    missing = repeated_observation(case, "subject", config())
    assert missing["condition_state"] == "indeterminate" and missing["metrics"]["ratio"] == 0
    case["quantity_total"] = 12
    case["incomplete"] = True
    assert repeated_observation(case, "subject", config())["condition_state"] == "indeterminate"


def test_installed_component_close_output_does_not_create_a_severe_alert():
    case = dict(repeated(), case_type="CLOSE_OUTPUT")
    observed = repeated_observation(case, "subject", config())
    assert observed is None
    assert group_observations([observed]) == {}


def test_repeated_identity_anchors_first_and_last_events_without_dropping_evidence():
    case = repeated()
    original = repeated_observation(case, "subject", config())
    middle = {"movement_date": "2026-10-31", "work_order": "OT-middle", "codes": ["M"]}
    case["events"].insert(1, middle)
    extended = repeated_observation(case, "subject", config())
    assert extended["logical_key"] == original["logical_key"]
    assert extended["evidence"][1] == middle
    case["events"][0] = {**case["events"][0], "work_order": "OT-other"}
    assert repeated_observation(case, "subject", config())["logical_key"] != original["logical_key"]


def test_temporal_values_include_first_and_last_dates_and_leave_imported_gaps_unknown():
    entries = [
        {"from": "2026-11-04", "through": "2026-11-07", "value": "first"},
        {"from": "2026-11-09", "through": None, "value": "second"},
    ]
    assert temporal_value(entries, date(2026, 11, 3)) is None
    assert temporal_value(entries, date(2026, 11, 4)) == "first"
    assert temporal_value(entries, date(2026, 11, 7)) == "first"
    assert temporal_value(entries, date(2026, 11, 8)) is None
    assert temporal_value(entries, date(2026, 11, 9)) == "second"


def test_grouped_alerts_prefer_a_detection_and_keep_the_first_on_a_tie():
    observation = repeated_observation(repeated(), "subject", config())
    first = {**observation, "condition_state": "not_detected", "magnitude": 20, "marker": "quiet"}
    detected = {**observation, "condition_state": "detected", "magnitude": 2, "marker": "first"}
    tied = {**detected, "marker": "second"}
    grouped = group_observations([first, detected, tied])
    chosen = grouped[observation["logical_key"]]
    assert chosen["marker"] == "first"
    assert chosen["evidence"] == observation["evidence"]


def test_temporal_compatibility_never_uses_future_profile_or_policy():
    profiles = {
        "1": {"fields": {"engine_make": {"state": "known", "value_id": "FPT", "value": "FPT"}}}
    }
    policies = [
        {
            "code": "OIL",
            "subject_id": "s",
            "active": True,
            "version": 1,
            "alternatives": [[{"attribute": "engine_make", "values": ["CUMMINS"]}]],
            "exclusions": [],
            "value_labels": {"CUMMINS": "Cummins registrado"},
        }
    ]
    timeline = advance_timeline(
        None, profiles, policies, date(2026, 11, 4), date(2026, 11, 3), date(2026, 11, 3)
    )
    movement = {
        "movement_date": "2026-11-03",
        "padron": "1",
        "code": "OIL",
        "component": "ACEITE",
        "system": "MOTOR",
        "family": "F",
        "quantity": 1,
        "unit": "GLN",
        "work_order": "OT",
    }
    assert (
        incompatibility_observation(movement, timeline, "s", config())["condition_state"]
        == "indeterminate"
    )
    movement["movement_date"] = "2026-11-04"
    detected = incompatibility_observation(movement, timeline, "s", config())
    assert detected["condition_state"] == "detected"
    assert detected["metrics"]["ratio"] == 1
    assert detected["metrics"]["allowed_configurations"] == ["Motor: Cummins registrado"]
    assert detected["metrics"]["excluded_configurations"] == []
    movement["quantity"] = 0
    assert incompatibility_observation(movement, timeline, "s", config())["condition_state"] == (
        "not_detected"
    )
    movement["quantity"] = 1
    exclusion_profile = deepcopy(profiles)
    exclusion_profile["1"]["fields"]["padron"] = {"state": "known", "value_id": "1", "value": "1"}
    exclusion_policy = {**policies[0], "exclusions": [[{"attribute": "padron", "values": ["1"]}]]}
    excluded_timeline = advance_timeline(
        None,
        exclusion_profile,
        [exclusion_policy],
        date(2026, 11, 4),
        date(2026, 11, 3),
        date(2026, 11, 3),
    )
    excluded = incompatibility_observation(movement, excluded_timeline, "s", config())
    assert excluded["metrics"]["state"] == "not_applicable"
    assert excluded["metrics"]["attributes"]["padron"]["label"] == "Padrón"
    profiles["1"]["fields"]["engine_make"] = {
        "state": "known",
        "value_id": "CUMMINS",
        "value": "CUMMINS",
    }
    updated = advance_timeline(
        timeline, profiles, policies, date(2026, 11, 4), date(2026, 11, 9), date(2026, 11, 10)
    )
    movement["movement_date"] = "2026-11-06"
    assert (
        incompatibility_observation(movement, updated, "s", config())["condition_state"]
        == "indeterminate"
    )
    movement["movement_date"] = "2026-11-11"
    assert (
        incompatibility_observation(movement, updated, "s", config())["condition_state"]
        == "not_detected"
    )
    assert timeline["fields"]["1:engine_make"][0]["through"] is None


def test_episodes_do_not_reopen_just_because_a_calculation_repeats():
    old = {"condition_state": "detected", "anchor": "event"}
    current = {"condition_state": "detected", "anchor": "event"}
    assert not new_episode("overdue", old, current, "2026-11-03", "2026-11-04")
    old["condition_state"] = "indeterminate"
    assert not new_episode("liquid", old, current, "2026-11-03", "2026-11-04")
    old["condition_state"] = "not_detected"
    assert not new_episode("liquid", old, current, "2026-11-03", "2026-11-03")
    assert new_episode("liquid", old, current, "2026-11-03", "2026-11-04")
    assert not new_episode("repeated", old, current, "2026-11-03", "2026-11-04")


def test_policy_history_changes_only_on_a_new_rule_and_closes_the_previous_day():
    activation = date(2026, 11, 4)
    policy = {"code": "A", "active": True, "subject_id": "s", "alternatives": [], "exclusions": []}
    original = advance_timeline(None, {}, [policy], activation, activation, activation)
    next_day = date(2026, 11, 5)
    repeated = advance_timeline(
        original, {}, [{**policy, "version": 2}], activation, next_day, next_day
    )
    assert len(repeated["policies"]["A"]) == 1
    removed = advance_timeline(repeated, {}, [], activation, next_day, next_day)
    timeline = removed["policies"]["A"]
    assert timeline[0]["through"] == "2026-11-05"
    assert timeline[1]["from"] == "2026-11-06"
    assert temporal_value(timeline, next_day) == policy
    assert temporal_value(timeline, date(2026, 11, 6)) is None
    observed_again = advance_timeline(removed, {}, [], activation, next_day, date(2026, 11, 6))
    assert observed_again["policies"]["A"] == timeline


def test_technical_correction_starts_on_next_full_lima_day():
    profiles = {"1": {"fields": {"engine_make": {"state": "known", "value_id": "A"}}}}
    old = advance_timeline(
        None, profiles, [], date(2026, 11, 4), date(2026, 11, 5), date(2026, 11, 5)
    )
    profiles["1"]["fields"]["engine_make"] = {
        "state": "known",
        "value_id": "B",
        "correction": {"active": True, "known_since": "2026-11-07T02:00:00+00:00"},
    }
    updated = advance_timeline(
        old, profiles, [], date(2026, 11, 4), date(2026, 11, 6), date(2026, 11, 6)
    )
    entries = updated["fields"]["1:engine_make"]
    assert entries[-1]["from"] == "2026-11-07"
    assert entries[-2]["through"] == "2026-11-06"


def test_only_active_correction_applies_its_lima_effective_date():
    activation = date(2026, 11, 4)
    previous = advance_timeline(
        None,
        {"1": {"fields": {"engine_make": {"state": "known", "value_id": "A"}}}},
        [],
        activation,
        date(2026, 11, 4),
        date(2026, 11, 4),
    )
    for active, expected_start in ((True, "2026-11-06"), (False, "2026-11-08")):
        profile = {
            "1": {
                "fields": {
                    "engine_make": {
                        "state": "known",
                        "value_id": "B",
                        "correction": {
                            "active": active,
                            "known_since": "2026-11-06T02:00:00+00:00",
                        },
                    }
                }
            }
        }
        updated = advance_timeline(
            previous, profile, [], activation, date(2026, 11, 7), date(2026, 11, 7)
        )
        entries = updated["fields"]["1:engine_make"]
        assert entries[-1]["from"] == expected_start
        assert entries[-2]["through"] == ("2026-11-05" if active else "2026-11-04")


def test_timeline_closes_and_refreshes_the_latest_interval_in_a_three_value_history():
    def profiles(value, *, correction=None):
        field = {"state": "known", "value_id": value}
        if correction is not None:
            field["correction"] = correction
        return {"1": {"fields": {"engine_make": field}}}

    def policies(value):
        return [
            {
                "code": "A",
                "subject_id": "s",
                "active": True,
                "exclusions": [],
                "alternatives": [[{"attribute": "engine_make", "values": [value]}]],
            }
        ]

    activation = date(2026, 11, 1)
    first = advance_timeline(None, profiles("A"), policies("A"), activation, activation, activation)
    second_day = date(2026, 11, 2)
    second = advance_timeline(
        first, profiles("B"), policies("B"), activation, second_day, second_day
    )
    corrected = profiles("C", correction={"active": True, "known_since": "2026-11-04T10:00:00Z"})
    third_day = date(2026, 11, 4)
    third = advance_timeline(second, corrected, policies("C"), activation, third_day, third_day)
    later_day = date(2026, 11, 8)
    final = advance_timeline(third, corrected, policies("C"), activation, later_day, later_day)

    fields = final["fields"]["1:engine_make"]
    assert [(item["from"], item["through"], item["observed_through"]) for item in fields] == [
        ("2026-11-01", "2026-11-01", "2026-11-01"),
        ("2026-11-03", "2026-11-04", "2026-11-02"),
        ("2026-11-05", None, "2026-11-08"),
    ]
    rules = final["policies"]["A"]
    assert [(item["from"], item["through"]) for item in rules] == [
        ("2026-11-01", "2026-11-02"),
        ("2026-11-03", "2026-11-04"),
        ("2026-11-05", None),
    ]
    assert third["fields"]["1:engine_make"][-1]["observed_through"] == "2026-11-04"
