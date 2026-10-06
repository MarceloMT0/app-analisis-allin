from datetime import date

import pytest
from allin_contracts import (
    AlertActionCreate,
    AlertStatus,
    MaintenanceRecordCreate,
    MaintenanceStatus,
)
from pydantic import ValidationError


def test_confirmed_maintenance_contract() -> None:
    record = MaintenanceRecordCreate(
        padron=" 500 ",
        maintenance_type="MP2",
        performed_on=date(2026, 9, 3),
        work_order="OT-100",
    )

    assert record.padron == "500"
    assert record.status is MaintenanceStatus.CONFIRMED
    assert record.notes is None


def test_maintenance_requires_work_order() -> None:
    with pytest.raises(ValidationError):
        MaintenanceRecordCreate(
            padron="500",
            maintenance_type="MP2",
            performed_on=date(2026, 9, 3),
            work_order="",
        )


def test_execution_observation_is_trimmed():
    record = MaintenanceRecordCreate(
        padron="500",
        maintenance_type="MP2",
        performed_on=date(2026, 9, 3),
        work_order="OT-100",
        execution_items=[
            {"source_row": 12, "completed": False, "observation": "  No llegó  "}
        ],
    )
    assert record.execution_items[0].observation == "No llegó"


def test_alert_statuses_match_pilot_contract() -> None:
    assert {status.value for status in AlertStatus} == {
        "pending",
        "reviewed",
        "in_progress",
        "resolved",
        "dismissed",
    }


def test_dismissed_alert_requires_reason() -> None:
    with pytest.raises(ValidationError, match="requiere un motivo"):
        AlertActionCreate(status=AlertStatus.DISMISSED)

    action = AlertActionCreate(
        status=AlertStatus.DISMISSED,
        dismissal_reason="No corresponde al padron.",
    )
    assert action.dismissal_reason == "No corresponde al padron."
