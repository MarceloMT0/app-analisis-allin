from decimal import Decimal

import pytest
from allin_core.component_workspace import resolve_frequency, unified_suggestions, uniform_frequency


def test_technical_frequency_exception_known_missing_and_overlap():
    from allin_core.component_workspace import (
        resolve_vehicle_frequency,
        validate_frequency_exceptions,
    )

    rule = {
        "id": "meritor",
        "conditions": [{"attribute": "gearbox_make", "values": ["meritor"]}],
        "frequency_km": 15000,
    }
    settings = {
        "default_frequency_km": 20000,
        "variant_frequencies": {"v": 10000},
        "frequency_exceptions": {"v": [rule]},
    }

    def field(value):
        return {"gearbox_make": {"state": "known", "value_id": value}}

    assert resolve_vehicle_frequency(settings, "A", "v", field("meritor"))["km"] == 15000
    assert resolve_vehicle_frequency(settings, "A", "v", field("zf"))["km"] == 10000
    assert resolve_vehicle_frequency(settings, "A", None, field("meritor"))["km"] == 20000
    assert resolve_vehicle_frequency(settings, "A", "v", {})["origin"] == "missing_data"
    settings["variant_frequencies"] = {}
    assert resolve_vehicle_frequency(settings, "A", "v", field("zf"))["km"] == 20000
    assert resolve_vehicle_frequency(settings, "A", "v", field("meritor"))["km"] == 15000
    with pytest.raises(ValueError, match="coinciden"):
        validate_frequency_exceptions([rule, rule])
    with pytest.raises(ValueError, match="contradice"):
        validate_frequency_exceptions([rule], [[{"attribute": "gearbox_make", "values": ["zf"]}]])
    joint = {
        **rule,
        "conditions": [*rule["conditions"], {"attribute": "chassis", "values": ["vw"]}],
    }
    settings["frequency_exceptions"] = {"v": [joint]}
    assert resolve_vehicle_frequency(settings, "A", "v", field("zf"))["km"] == 20000
    settings["frequency_exceptions"] = {"v": [rule, rule]}
    assert resolve_vehicle_frequency(settings, "A", "v", field("meritor"))["origin"] == "conflict"


def test_frequency_inheritance_explicit_children_and_restore():
    settings = {
        "default_frequency_km": 15000,
        "variant_frequencies": {"v": 20000},
        "code_frequencies": {"B": 25000},
    }
    assert resolve_frequency(settings, "A", "v") == (20000, "variant")
    assert resolve_frequency(settings, "B", "v") == (25000, "code")
    assert resolve_frequency(settings, "C") == (15000, "component")
    settings["variant_frequencies"].clear()
    assert resolve_frequency(settings, "A", "v") == (15000, "component")
    assert resolve_frequency(settings, "B", "v") == (25000, "code")
    assert resolve_frequency({}, "A", fallback=12000) == (12000, "existing")
    assert resolve_frequency({}, "A") == (None, "undefined")
    assert uniform_frequency([15000, 20000]) is None
    assert uniform_frequency([15000, None]) is None


@pytest.mark.parametrize("invalid", [0, -1, float("inf"), float("nan")])
def test_invalid_code_frequency_keeps_inheritance_and_breaks_a_uniform_summary(invalid):
    settings = {"code_frequencies": {"A": invalid}, "variant_frequencies": {"v": 0.75}}
    assert resolve_frequency(settings, "A", "v") == (0.75, "variant")
    assert uniform_frequency([0.75, invalid]) is None


def test_uniform_frequency_accepts_matching_positive_subkilometer_values():
    assert uniform_frequency(iter([0.75, Decimal("0.75"), "0.75"])) == 0.75
    assert uniform_frequency([]) is None


def test_unified_suggestions_one_card_specific_before_base_and_ambiguous_choices():
    rows = [
        {"code": "A", "descriptions": [{"description": "Aceite motor 10 W-40", "source": "ERP"}]},
        {"code": "B", "descriptions": [{"description": "Aceite motor", "source": "ERP"}]},
    ]
    result = unified_suggestions(
        rows,
        {"component": ["*aceite*motor*"], "v10": ["*10*w*40*"], "v-other": ["*10*w*40*"]},
        ["A"],
    )
    assert result[0]["destinations"] == ["v10", "v-other"]
    assert result[0]["dismissed"] is True
    assert result[1]["destinations"] == ["component"]
