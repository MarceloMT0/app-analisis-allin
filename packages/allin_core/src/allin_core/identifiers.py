from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from math import isfinite
from typing import Any

_EXCEL_EPOCH_ORDINAL = date(1899, 12, 30).toordinal()


def normalize_identifier(value: Any) -> str:
    """Normaliza identificadores de Excel sin convertir enteros en `123.0`."""

    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).upper()
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, Decimal) and value.is_finite() and value == value.to_integral_value():
        return str(int(value))
    return str(value).strip()


def normalize_maintenance_type(value: Any) -> str:
    return normalize_identifier(value).upper().replace(" ", "")


def parse_excel_date(value: Any) -> date | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        if isinstance(value, (int, float)):
            return date.fromordinal(_EXCEL_EPOCH_ORDINAL + int(value))
        return datetime.fromisoformat(str(value)[:10]).date()
    except (ValueError, OverflowError):
        return None


def parse_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    text = str(value).replace(",", ".").strip()
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def parse_finite_float(value: Any) -> float | None:
    decimal = parse_decimal(value)
    if decimal is None:
        return None
    numeric = float(decimal)
    return numeric if isfinite(numeric) else None
