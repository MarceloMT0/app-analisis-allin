import pytest
from allin_core.compatibility import branches_result, evaluate, oil_grade


def field(value=None, state="known"):
    return {"value_id": value, "value": value, "state": state}


def test_alternatives_and_unknown_dominance():
    profile = {"engine_make": field("FPT"), "gearbox_model": field(state="unknown")}
    alternatives = [
        [
            {"attribute": "engine_make", "values": ["CUMMINS"]},
            {"attribute": "gearbox_model", "values": ["ZF"]},
        ],
        [{"attribute": "engine_make", "values": ["FPT"]}],
    ]
    assert branches_result(alternatives[:1], profile)[0] == "false"
    policy = {"active": True, "alternatives": alternatives, "version": 2}
    assert evaluate(profile, policy, [])["state"] == "compatible"
    assert (
        evaluate(profile, {**policy, "alternatives": alternatives[:1]}, [])["state"]
        == "incompatible"
    )
    profile["engine_make"] = field(state="unknown")
    assert evaluate(profile, policy, [])["state"] == "missing_data"


def test_multiple_conditions_and_values_are_explicit():
    policy = {
        "active": True,
        "alternatives": [
            [
                {"attribute": "engine_make", "values": ["FPT", "CUMMINS"]},
                {"attribute": "gearbox_model", "values": ["ZF"]},
            ]
        ],
    }
    assert (
        evaluate({"engine_make": field("FPT"), "gearbox_model": field("ZF")}, policy, [])["state"]
        == "compatible"
    )
    assert (
        evaluate({"engine_make": field("FPT"), "gearbox_model": field("FAST")}, policy, [])["state"]
        == "incompatible"
    )
    assert (
        evaluate({"engine_make": field("NEW"), "gearbox_model": field("ZF")}, policy, [])["state"]
        == "incompatible"
    )


def test_exclusion_conflict_and_undefined_precedence():
    exclusion = [[{"attribute": "fuel", "values": ["ELECTRICO"]}]]
    assert evaluate({"fuel": field("ELECTRICO")}, None, exclusion)["state"] == "not_applicable"
    assert evaluate({}, None, [], "Código reclasificado")["state"] == "conflict"
    assert evaluate({}, None, [])["state"] == "undefined"


@pytest.mark.parametrize(
    ("text", "grade"),
    [
        ("ACEITE 15W40", "15W40"),
        ("aceite 10w-40", "10W40"),
        ("15 W - 40", "15W40"),
        ("10W-30-50", None),
        ("115W40", None),
        ("15W400", None),
        ("10W40 y 15W40", None),
    ],
)
def test_oil_recognition(text, grade):
    assert oil_grade([text]) == grade


def test_contradictory_descriptions():
    assert oil_grade(["ACEITE 15W40", "ACEITE 10W40"]) is None
