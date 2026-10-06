import pytest
from allin_core import erp_events as erp


@pytest.mark.parametrize(
    "code,expected",
    [
        ("3502.0005.N", "Nuevo"),
        ("3502.0005.R", "Reparado"),
        ("3502.0005.U", "Reparado"),
        (" weichai8 ", "Nuevo"),
        ("PART.r", "Reparado"),
        (" PART.u ", "Reparado"),
        ("PART.R.EXTRA", "Nuevo"),
        ("PART.U.EXTRA", "Nuevo"),
        ("PART", "Nuevo"),
    ],
)
def test_suffix_classification_is_shared_for_movements_and_history(code, expected):
    assert erp.condition_from_code(code) == expected
    assert erp.historical_condition_from_code(code) == expected.upper()


@pytest.mark.parametrize(
    "codes,expected,resolution",
    [
        (["3502.0005.N", "3502.0005.R"], "Reparado", "Multicodigo; prevalece reparado"),
        (["PART.N", "PART.U"], "Reparado", "Multicodigo; prevalece reparado"),
        (["WEICHAI8", "PART.R"], "Reparado", "Multicodigo; prevalece reparado"),
        (["PART.R", "PART.U"], "Reparado", "Multicodigo uniforme"),
        (["PART.N", "WEICHAI8"], "Nuevo", "Multicodigo uniforme"),
        (["WEICHAI8"], "Nuevo", "Codigo unico"),
        (["PART.U"], "Reparado", "Codigo unico"),
    ],
)
def test_any_repaired_code_dominates_a_consolidated_event(codes, expected, resolution):
    candidates = [{"code": code} for code in codes]
    assert erp.resolve_historical_event_condition(candidates) == (expected, resolution)
    assert erp.resolve_historical_event_condition(list(reversed(candidates))) == (
        expected,
        resolution,
    )


def test_missing_code_is_a_data_issue_instead_of_a_present_code_with_unknown_suffix():
    assert erp.historical_condition_from_code(None) == "NO RESUELTA"
    assert erp.resolve_historical_event_condition([]) == ("No resuelta", "Multicodigo no resuelto")
