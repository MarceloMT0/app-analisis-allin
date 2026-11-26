from types import SimpleNamespace

import pytest
from allin_core import ComponentCodeFamilies, IndependentComponentPolicy
from allin_core.component_configuration import current_component_configuration, frequency_summary


def item(**overrides):
    return SimpleNamespace(
        **{
            "code": "OIL",
            "effective_component": "ACEITE MOTOR",
            "effective_system": "MOTOR",
            "frequency_km": 10000,
            "classification_version": None,
            "issues": ["Hay cambios del plan sin una frecuencia válida."],
            "plan_usages": [
                SimpleNamespace(family="A", activity_types=["CAMBIO"], frequency_km=None)
            ],
            **overrides,
        }
    )


def fleet(*motors):
    return {
        str(i): {
            "fields": {
                "family": {"state": "known", "value": "A", "value_id": "family-a"},
                "engine_make": {
                    "state": "known" if motor else "unknown",
                    "value_id": motor,
                    "value": motor,
                },
                "gearbox_make": {"state": "known", "value_id": "ZF", "value": "ZF"},
            }
        }
        for i, motor in enumerate(motors)
    }


def policy(**overrides):
    return {
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "active": True,
        "alternatives": [[{"attribute": "engine_make", "values": ["FPT"]}]],
        "variant_id": "15w40",
        "variant_name": "15W40",
        "version": 3,
        **overrides,
    }


def review(settings=None, rule=None, vehicles=None, target=None):
    return current_component_configuration(
        target or item(),
        settings if settings is not None else {"default_frequency_km": 15000},
        rule,
        vehicles if vehicles is not None else fleet("FPT", "CUMMINS"),
        {"FPT": "FPT"},
    )


def test_current_general_replaces_old_plan_missing_and_keeps_compatibility_explicit():
    result = review(rule=policy())
    assert result["frequency_km"] == 15000
    assert result["status"] == "correct"
    assert result["issues"] == []
    config = result["configuration"]
    assert config["alternatives"] == ["Motor: FPT"]
    assert config["families"][0]["compatibility"] == {"compatible": 1, "incompatible": 1}


def test_retired_family_exception_cannot_hide_a_valid_general_frequency():
    result = review({"default_frequency_km": 15000, "family_frequencies": {"A": {"OIL": None}}})
    assert result["status"] == "correct"
    assert result["frequency_km"] == 15000
    assert result["observations"] == []


def test_variant_override_resolves_family_exception_using_shared_precedence():
    result = review(
        {
            "default_frequency_km": 15000,
            "variant_frequencies": {"15w40": 20000},
            "family_frequencies": {"A": {"OIL": None}},
        },
        policy(),
    )
    assert result["frequency_km"] == 20000
    assert result["status"] == "correct"


def test_current_unknown_motor_is_pending_but_no_rule_is_not_automatic_compatibility():
    assert review(rule=policy(), vehicles=fleet(None))["status"] == "pending"
    assert review()["configuration"]["compatibility_defined"] is False
    assert review()["status"] == "correct"


def test_technical_frequency_exception_and_missing_data():
    settings = {
        "default_frequency_km": 15000,
        "frequency_exceptions": {
            "15w40": [
                {
                    "id": "zf",
                    "frequency_km": 12000,
                    "conditions": [{"attribute": "gearbox_make", "values": ["ZF"]}],
                }
            ]
        },
    }
    assert review(settings, policy())["frequency_km"] == 12000
    vehicles = fleet("FPT")
    vehicles["0"]["fields"]["gearbox_make"]["state"] = "unknown"
    result = review(settings, policy(), vehicles)
    assert result["status"] == "pending"
    assert result["frequency_km"] is None


def test_old_subject_policy_is_conflict_and_does_not_grant_compatibility():
    result = review(rule=policy(component="ACEITE CAJA"))
    assert result["status"] == "conflict"
    assert not result["configuration"]["compatibility_defined"]
    assert [item["kind"] for item in result["observations"]] == ["association_conflict"]


def test_no_control_does_not_require_frequency_for_inventory_only():
    result = review({}, target=item(plan_usages=[], frequency_km=None, issues=[]))
    assert result["status"] == "correct"
    assert result["configuration"]["families"] == []


def test_real_classification_warning_is_preserved():
    warning = "El maestro contiene clasificaciones diferentes para el mismo código."
    result = review(target=item(issues=[warning]))
    assert result["status"] == "conflict"
    assert result["issues"] == [warning]


def test_missing_fleet_does_not_require_a_frequency_from_mp_membership():
    unresolved = review({}, vehicles={})
    assert unresolved["status"] == "correct"
    assert unresolved["frequency_state"] == "undefined"
    assert unresolved["issues"] == unresolved["observations"] == []
    assert unresolved["configuration"]["families"] == []
    assert review(vehicles={})["status"] == "correct"


def test_different_technical_configurations_in_one_family_have_a_frequency_range():
    settings = {
        "default_frequency_km": 15000,
        "frequency_exceptions": {
            "15w40": [
                {
                    "id": "zf",
                    "frequency_km": 12000,
                    "conditions": [{"attribute": "gearbox_make", "values": ["ZF"]}],
                }
            ]
        },
    }
    vehicles = fleet("FPT", "FPT")
    vehicles["1"]["fields"]["gearbox_make"]["value_id"] = "MERITOR"
    result = review(settings, policy(), vehicles)
    assert result["status"] == "correct"
    assert result["frequency_km"] is None
    assert result["frequency_state"] == "variable"
    assert result["frequency_min_km"] == 12000
    assert result["frequency_max_km"] == 15000


def test_inactive_compatibility_declaration_does_not_approve_old_plan_use():
    result = review(rule=policy(active=False))
    assert result["status"] == "correct"
    assert not result["configuration"]["compatibility_defined"]
    assert result["configuration"]["families"][0]["compatibility"] == {"undefined": 2}


def test_catalog_uses_plan_family_scope_until_a_technical_rule_declares_its_own_scope():
    vehicles = fleet("FPT", "FPT")
    vehicles["1"]["fields"]["family"] = {"state": "known", "value": "B", "value_id": "family-b"}
    target = item(
        plan_usages=[SimpleNamespace(family="A", activity_types=["CAMBIO"], frequency_km=12_000)]
    )
    plan_only = review({}, vehicles=vehicles, target=target)
    assert plan_only["frequency_km"] == 12_000
    assert [group["family"] for group in plan_only["configuration"]["families"]] == ["A"]

    declared = review({}, policy(), vehicles, target)
    assert declared["frequency_state"] == "variable"
    assert [
        (group["family"], group["frequency_km"], group["compatibility"])
        for group in declared["configuration"]["families"]
    ] == [("A", 12_000, {"compatible": 1}), ("B", 10_000, {"compatible": 1})]


def test_current_observations_target_the_actual_rule_or_affected_vehicles():
    technical = review(rule=policy(), vehicles=fleet(None, "FPT"))
    observation = next(
        value
        for value in technical["observations"]
        if value["kind"] == "compatibility_missing_data"
    )
    assert observation["padrons"] == ("0",)
    assert all(
        value["kind"] not in {"frequency_missing", "frequency_conflict"}
        for value in technical["observations"]
    )
    stale = review(rule=policy(component="ACEITE CAJA"))
    assert stale["observations"][0]["kind"] == "association_conflict"
    missing = review({"family_frequencies": {"A": {"OIL": None}}}, policy())
    assert missing["observations"] == []
    assert missing["status"] == "correct"
    assert missing["frequency_state"] == "undefined"
    resolved = review({"default_frequency_km": 15000}, policy())
    assert resolved["observations"] == []


def test_frequency_technical_observation_identifies_only_vehicles_missing_required_data():
    settings = {
        "default_frequency_km": 15000,
        "frequency_exceptions": {
            "15w40": [
                {
                    "id": "zf",
                    "frequency_km": 12000,
                    "conditions": [{"attribute": "gearbox_make", "values": ["ZF"]}],
                }
            ]
        },
    }
    vehicles = fleet("FPT", "FPT", "FPT", "CUMMINS")
    vehicles["1"]["fields"]["gearbox_make"]["state"] = "unknown"
    vehicles["2"]["fields"]["gearbox_make"]["state"] = "unknown"
    result = review(settings, policy(), vehicles)
    observation = next(
        value for value in result["observations"] if value["kind"] == "frequency_technical_missing"
    )
    assert observation["padrons"] == ("1", "2")


def test_retired_family_values_never_override_component_variant_or_code_frequency():
    from allin_core.component_workspace import resolve_vehicle_frequency

    settings = {
        "default_frequency_km": 10000,
        "family_frequencies": {"A": {"X": None}, "B": {"X": 500}},
    }
    for family in ("A", "B"):
        profile = {"family": {"value": family}}
        assert resolve_vehicle_frequency(settings, "X", None, profile)["km"] == 10000
        settings["variant_frequencies"] = {"V": 20000}
        assert resolve_vehicle_frequency(settings, "X", "V", profile)["km"] == 20000
        settings["code_frequencies"] = {"X": 30000}
        assert resolve_vehicle_frequency(settings, "X", "V", profile)["km"] == 30000
        settings.pop("code_frequencies")


def test_new_technical_frequency_exception_cannot_use_a_family_condition():
    import pytest
    from allin_core.component_workspace import validate_frequency_exceptions

    with pytest.raises(ValueError, match="familia"):
        validate_frequency_exceptions(
            [
                {
                    "id": "old",
                    "frequency_km": 10000,
                    "conditions": [{"attribute": "family", "values": ["A"]}],
                }
            ]
        )


def test_mp_membership_without_frequency_is_neutral_with_or_without_compatibility():
    for vehicles in (fleet("FPT", "FPT"), {}):
        for rule in (None, policy(), policy(active=False)):
            result = review({}, rule=rule, vehicles=vehicles, target=item(frequency_km=None))
            assert result["status"] == "correct"
            assert result["frequency_state"] == "undefined"
            assert result["frequency_km"] is None
            assert result["issues"] == result["observations"] == []


def test_incomplete_mp_fallback_does_not_become_a_configuration_conflict():
    target = item(
        frequency_km=None,
        plan_usages=[
            SimpleNamespace(family="A", activity_types=["CAMBIO"], frequency_km=value)
            for value in (10000, 20000, None)
        ],
        issues=["El plan contiene frecuencias diferentes para la misma familia."],
    )
    for vehicles in (fleet("FPT"), {}):
        result = review({}, vehicles=vehicles, target=target)
        assert result["status"] == "correct"
        assert result["frequency_state"] == "undefined"
        assert result["issues"] == result["observations"] == []


def test_defined_mp_fallback_remains_readable_without_requiring_a_frequency():
    target = item(
        frequency_km=12000,
        issues=[],
        plan_usages=[SimpleNamespace(family="A", activity_types=["CAMBIO"], frequency_km=12000)],
    )
    for vehicles in (fleet("FPT"), {}):
        result = review({}, vehicles=vehicles, target=target)
        assert result["status"] == "correct"
        assert result["frequency_km"] == 12000
        assert result["frequency_state"] == "uniform"
        if vehicles:
            (family,) = result["configuration"]["families"]
            assert family["frequency_km"] == 12000


def test_current_conditional_frequency_still_requires_a_base_outside_its_match_without_mp():
    settings = {
        "frequency_exceptions": {
            "15w40": [
                {
                    "id": "fpt",
                    "frequency_km": 12000,
                    "conditions": [{"attribute": "engine_make", "values": ["FPT"]}],
                }
            ]
        }
    }
    target = item(plan_usages=[], frequency_km=None, issues=[])
    result = review(settings, policy(alternatives=[]), target=target)
    assert result["status"] == "pending"
    assert result["observations"][0]["kind"] == "frequency_current_missing"
    assert result["frequency_state"] == "missing"
    technical = review(settings, policy(alternatives=[]), fleet(None), target)
    assert technical["status"] == "pending"
    assert technical["observations"][0]["kind"] == "frequency_technical_missing"


def test_summary_keeps_a_positive_fraction_but_excludes_zero_from_the_range():
    summary = frequency_summary([0, 0.5])
    assert summary == {
        "frequency_km": None,
        "frequency_min_km": 0.5,
        "frequency_max_km": 0.5,
        "frequency_state": "missing",
    }


def test_incompatible_family_profiles_do_not_contribute_frequencies():
    result = review(rule=policy(), vehicles=fleet("CUMMINS"))
    (family,) = result["configuration"]["families"]
    assert family["compatibility"] == {"incompatible": 1}
    assert family["frequency_km"] is None
    assert family["frequency_state"] == "undefined"


@pytest.mark.parametrize(
    "settings, expected_km, expected_source",
    [
        ({}, 4500, "Control independiente"),
        ({"default_frequency_km": 8000}, 8000, "General del componente"),
    ],
)
def test_independent_frequency_is_a_fallback_for_applicable_unplanned_codes(
    settings, expected_km, expected_source
):
    independent = IndependentComponentPolicy(
        component="ACEITE MOTOR",
        default_frequency_km=4500,
    )
    target = item(plan_usages=[], frequency_km=None, issues=[])
    result = current_component_configuration(target, settings, None, fleet("FPT"), {}, independent)
    (family,) = result["configuration"]["families"]
    assert result["status"] == "correct"
    assert family["frequency_km"] == expected_km
    assert family["frequency_source"] == expected_source
    assert result["configuration"]["frequency_source"] == expected_source


def test_unrelated_independent_control_does_not_require_frequency_from_a_planned_code():
    independent = IndependentComponentPolicy(
        component="ACEITE MOTOR",
        default_frequency_km=4500,
        restrict_codes_by_family=True,
        code_families=(ComponentCodeFamilies(code="OIL", families=("B",)),),
    )
    target = item(frequency_km=None)
    result = current_component_configuration(target, {}, None, fleet("FPT"), {}, independent)
    assert result["status"] == "correct"
    assert result["frequency_state"] == "undefined"
    assert result["observations"] == []
    (family,) = result["configuration"]["families"]
    assert family["frequency_km"] is None

    explicit = current_component_configuration(
        target, {"default_frequency_km": 9000}, None, fleet("FPT"), {}, independent
    )
    assert explicit["frequency_km"] == 9000


@pytest.mark.parametrize(
    "contradiction, expected_kind",
    [("engine_make", "configuration_conflict"), ("gearbox_make", "frequency_current_conflict")],
)
def test_conflicting_technical_values_identify_the_affected_rule(contradiction, expected_kind):
    settings = {
        "default_frequency_km": 15000,
        "frequency_exceptions": {
            "15w40": [
                {
                    "id": "zf",
                    "frequency_km": 12000,
                    "conditions": [{"attribute": "gearbox_make", "values": ["ZF"]}],
                }
            ]
        },
    }
    vehicles = fleet("FPT")
    vehicles["0"]["fields"][contradiction]["state"] = "conflict"
    result = review(settings, policy(), vehicles)
    kinds = [item["kind"] for item in result["observations"]]
    assert result["status"] == "conflict"
    assert expected_kind in kinds
    incorrect = (
        "configuration_conflict"
        if expected_kind.startswith("frequency")
        else "frequency_current_conflict"
    )
    assert incorrect not in kinds
