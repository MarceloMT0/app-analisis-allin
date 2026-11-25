from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from allin_contracts.maintenance_package import MaintenancePackageRead, PlannedItemRead
from allin_contracts.operations import AlertStatus, MaintenanceStatus


class ImportBatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_key: str
    status: str
    row_count: int
    source_created_at: datetime
    published_at: datetime | None


class OverdueSpecialRead(BaseModel):
    distance_since_last_mp_km: int | None


class VehicleSummary(BaseModel):
    padron: str
    plate: str | None
    operational_status: str | None
    family: str | None
    preventive_state: str | None = None
    next_maintenance_type: str | None = None
    remaining_km: int | None = None
    overdue_special: OverdueSpecialRead | None = None
    projected_date: date | None = None
    projection_issues: list[str] = Field(default_factory=list)


class PreventiveIssueRead(BaseModel):
    code: str
    message: str
    severity: str


class PreventiveStatusRead(BaseModel):
    calculated_at: datetime
    rules_version: str
    current_odometer_km: int
    last_odometer_date: date | None
    last_maintenance_type: str
    last_maintenance_date: date | None
    last_work_order: str | None
    last_maintenance_source: str | None
    last_maintenance_odometer_km: int | None
    odometer_anchor_date: date | None
    odometer_anchor_source: str | None
    next_maintenance_type: str
    interval_km: int | None
    target_odometer_km: int | None
    remaining_km: int | None
    state: str
    crossing_date: date | None
    issues: list[PreventiveIssueRead]


class MaintenanceExecutionItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    plan_source_row: int
    item_kind: str
    code: str
    description: str
    component: str
    system: str
    activity: str
    activity_types: list[str]
    quantity: float | None
    unit: str
    completed: bool
    observation: str | None


class MaintenanceActivityGroupRead(BaseModel):
    activity: str
    items: list[PlannedItemRead]


class MaintenanceHistoryItem(BaseModel):
    id: str
    source: str
    performed_on: date
    maintenance_type: str
    work_order: str | None
    odometer_km: int | None
    notes: str | None
    status: MaintenanceStatus
    version: int | None = None
    allowed_statuses: list[MaintenanceStatus] = Field(default_factory=list)
    execution_items: list[MaintenanceExecutionItemRead] = Field(default_factory=list)


class MaintenancePlanRead(BaseModel):
    batch_id: UUID
    batch_key: str
    padron: str
    family: str
    maintenance_type: str
    available_mps: list[str]
    status: str
    message: str
    items: list[PlannedItemRead]
    part_groups: list[MaintenanceActivityGroupRead]
    independent_tasks: list[PlannedItemRead]


class PadronDetail(BaseModel):
    vehicle: VehicleSummary
    current_odometer_km: int | None
    last_odometer_date: date | None
    maintenance_history: list[MaintenanceHistoryItem]
    preventive_status: PreventiveStatusRead | None = None
    next_maintenance_package: MaintenancePackageRead | None = None


class MaintenanceRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    padron: str
    maintenance_type: str
    performed_on: date
    odometer_km: int | None
    work_order: str
    notes: str | None
    status: MaintenanceStatus
    version: int
    created_by: UUID
    created_at: datetime
    updated_by: UUID
    updated_at: datetime
    plan_batch_id: UUID | None
    plan_family: str | None
    plan_rules_version: str | None
    execution_items: list[MaintenanceExecutionItemRead] = Field(default_factory=list)


class MaintenanceStatusUpdate(BaseModel):
    status: MaintenanceStatus
    expected_version: int = Field(ge=1)
    reason: str | None = Field(default=None, max_length=2000)


class AlertActionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    status: AlertStatus
    comment: str | None = Field(default=None, max_length=2000)
    dismissal_reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def dismissed_requires_reason(self) -> AlertActionCreate:
        if self.status is AlertStatus.DISMISSED and not self.dismissal_reason:
            raise ValueError("Descartar una alerta requiere un motivo.")
        return self


class AlertRead(BaseModel):
    id: UUID
    padron: str
    alert_code: str
    title: str
    detail: str | None
    severity: str | None
    current_status: AlertStatus
    last_action_at: datetime | None
