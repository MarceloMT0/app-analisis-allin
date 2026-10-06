from datetime import date

import pytest
from allin_contracts import MaintenanceStatus
from allin_core import (
    InvalidMaintenanceTransition,
    normalize_identifier,
    normalize_maintenance_type,
    parse_excel_date,
    validate_initial_maintenance_status,
    validate_maintenance_transition,
)


def test_legacy_identifier_and_date_normalization() -> None:
    assert normalize_identifier(500.0) == "500"
    assert normalize_maintenance_type(" MP 2 ") == "MP2"
    assert parse_excel_date(1) == date(1899, 12, 31)


def test_maintenance_status_transitions_preserve_history() -> None:
    validate_maintenance_transition(MaintenanceStatus.DRAFT, MaintenanceStatus.CONFIRMED)
    validate_maintenance_transition(MaintenanceStatus.CONFIRMED, MaintenanceStatus.VOIDED)

    with pytest.raises(InvalidMaintenanceTransition):
        validate_maintenance_transition(MaintenanceStatus.CONFIRMED, MaintenanceStatus.DRAFT)
    with pytest.raises(InvalidMaintenanceTransition):
        validate_initial_maintenance_status(MaintenanceStatus.VOIDED)
