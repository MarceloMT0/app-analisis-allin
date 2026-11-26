from datetime import date
from uuid import UUID

import pytest
from allin_contracts import (
    AlertActionCreate,
    AlertStatus,
    MaintenanceRecordCreate,
    MaintenanceStatus,
)
from allin_contracts.alerts import AlertAttentionWrite, AlertSettingsWrite, AlertThresholds
from allin_contracts.components import (
    ComponentUndoWrite,
    PlanSequenceIntervalRestoreWrite,
    PlanSequenceIntervalWrite,
)
from allin_contracts.interventions import CampaignWrite, InterventionCancel, InterventionWrite
from allin_contracts.operations import MaintenanceExecutionSelection
from pydantic import ValidationError


def test_confirmed_maintenance_contract() -> None:
    fields = dict(
        padron=" 500 ",
        maintenance_type="MP2",
        performed_on=date(2026, 9, 3),
        work_order="OT-100",
    )
    record = MaintenanceRecordCreate(**fields)

    assert record.padron == "500"
    assert record.status is MaintenanceStatus.CONFIRMED
    assert record.notes is None
    assert MaintenanceRecordCreate(**fields, notes="  Verificado  ").notes == "Verificado"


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
        execution_items=[{"source_row": 12, "completed": False, "observation": "  No llegó  "}],
    )
    assert record.execution_items[0].observation == "No llegó"


def test_checklist_accepts_imported_and_local_rows_but_requires_an_identity():
    with pytest.raises(ValidationError, match="Selecciona una actividad"):
        MaintenanceExecutionSelection(source_row=0)
    for row in (1, -1):
        assert MaintenanceExecutionSelection(source_row=row, observation=None).source_row == row
        assert MaintenanceExecutionSelection(source_row=row, observation=" \t ").observation is None


def test_alert_thresholds_require_a_setting_for_each_alert_kind():
    enabled = dict(incompatibility=True, liquid=False, repeated=False, overdue=True)
    assert AlertThresholds(enabled=enabled).enabled == enabled
    enabled.pop("liquid")
    with pytest.raises(ValidationError, match="cuatro tipos de alerta"):
        AlertThresholds(enabled=enabled)


def test_intervention_writes_reject_repeated_targets_and_blank_campaign_names():
    item = dict(component="Filtro", system="Motor")
    with pytest.raises(ValidationError, match="nombre de la campaña"):
        CampaignWrite(name=" \t ", items=[item])
    with pytest.raises(ValidationError, match="no puede repetirse"):
        CampaignWrite(name="QA", items=[item, dict(component=" filtro ", system=" motor ")])
    assert CampaignWrite(name="QA", items=[item]).items[0].component == "Filtro"

    vehicle = dict(padron="QA-1", performed_on=date(2026, 9, 3), odometer_km=0)
    with pytest.raises(ValidationError, match="padrón no puede repetirse"):
        InterventionWrite(
            request_id=UUID(int=1), vehicles=[vehicle, {**vehicle, "padron": " qa-1 "}]
        )
    assert (
        InterventionWrite(request_id=UUID(int=1), vehicles=[vehicle]).vehicles[0].padron == "QA-1"
    )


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


@pytest.mark.parametrize("status", ["resolved", "dismissed"])
def test_closing_an_alert_requires_a_comment_with_content(status):
    command = dict(status=status, expected_version=1, calculation_id=UUID(int=1))
    for comment in (None, " \t "):
        with pytest.raises(ValidationError, match="requiere un motivo"):
            AlertAttentionWrite(**command, comment=comment)
    assert AlertAttentionWrite(**command, comment="  Verificado  ").comment == "  Verificado  "


def test_alert_review_admits_an_optional_comment():
    command = AlertAttentionWrite(status="reviewed", expected_version=1, calculation_id=UUID(int=1))
    assert command.comment is None


@pytest.mark.parametrize(
    "contract,fields",
    [
        (InterventionCancel, {"expected_version": 1}),
        (AlertSettingsWrite, {"simulation_id": UUID(int=1)}),
        (ComponentUndoWrite, {"expected_version": 1}),
        (
            PlanSequenceIntervalWrite,
            {
                "family": "F1",
                "current_maintenance": "MP1",
                "next_maintenance": "MP2",
                "interval_km": 1000,
            },
        ),
        (
            PlanSequenceIntervalRestoreWrite,
            {
                "family": "F1",
                "current_maintenance": "MP1",
                "next_maintenance": "MP2",
                "expected_version": 1,
            },
        ),
    ],
)
def test_audited_operation_requires_reason_after_stripping_whitespace(contract, fields):
    with pytest.raises(ValidationError, match="reason"):
        contract(reason=" \t  ", **fields)

    with pytest.raises(ValidationError, match="reason"):
        contract(reason="  OK  ", **fields)

    assert (
        contract(reason="  Corrección de registro  ", **fields).reason == "Corrección de registro"
    )
