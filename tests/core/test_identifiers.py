from datetime import date, datetime
from decimal import Decimal

import pytest
from allin_core import normalize_identifier, parse_decimal, parse_excel_date


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1.0, "1"),
        (1.25, "1.25"),
        (Decimal("1.00"), "1"),
        (Decimal("1.20"), "1.20"),
        (Decimal("Infinity"), "Infinity"),
        (Decimal("sNaN"), "sNaN"),
    ],
)
def test_excel_identifiers_only_remove_decimals_from_integral_numeric_cells(value, expected):
    assert normalize_identifier(value) == expected


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), 10**100, -(10**100)])
def test_excel_date_rejects_boolean_and_out_of_range_serials(value):
    assert parse_excel_date(value) is None


@pytest.mark.parametrize(
    "value", [46023, 46023.75, "2026-01-01T18:00:00", datetime(2026, 1, 1, 18)]
)
def test_excel_date_keeps_the_calendar_day(value):
    assert parse_excel_date(value) == date(2026, 1, 1)


@pytest.mark.parametrize("value", ["NaN", "sNaN", "Infinity", "-Infinity"])
def test_excel_decimal_rejects_non_finite_text(value):
    assert parse_decimal(value) is None


def test_excel_decimal_handles_empty_cells_and_decimal_comma():
    assert parse_decimal("") is None
    assert parse_decimal(" 1,25 ") == Decimal("1.25")
