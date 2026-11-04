from types import SimpleNamespace

from allin_core.component_configuration import current_component_configuration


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


def test_explicit_missing_family_exception_is_not_replaced_by_general():
    result = review({"default_frequency_km": 15000, "family_frequencies": {"A": {"OIL": None}}})
    assert result["status"] == "pending"
    assert result["frequency_km"] is None
    assert result["frequency_state"] == "missing"
    assert "actuales" in result["issues"][0]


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


def test_no_control_does_not_require_frequency_for_inventory_only():
    result = review({}, target=item(plan_usages=[], frequency_km=None, issues=[]))
    assert result["status"] == "correct"
    assert result["configuration"]["families"] == []


def test_real_classification_warning_is_preserved():
    warning = "La actividad del plan no coincide claramente con la clasificación del maestro."
    result = review(target=item(issues=[warning]))
    assert result["status"] == "pending"
    assert result["issues"] == [warning]


def test_missing_fleet_preserves_unresolved_fallback_without_inventing_buses():
    unresolved = review({}, vehicles={})
    assert unresolved["status"] == "pending"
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
