from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ComponentEvidenceRead(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    date: date
    work_order: str | None
    odometer_km: float
    quantity: float | None
    unit: str | None
    codes: list[str]
    condition: str
    resolution: str
    source_rows: list[int]
    cancellation_rows: list[int]
    kind: Literal["erp_evidence", "app_confirmation", "manual_intervention"]
    intervention_id: UUID | None = None
    observation: str | None = None
    base_frequency_km: float | None = None
    maintenance_record_id: UUID | None = None
    plan_source_row: int | None = None


class ComponentProgressRead(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    frequency_km: float | None
    frequency_source: str
    frequency_source_rows: list[int]
    distance_km: float | None
    percent: float | None
    bar_percent: float | None
    remaining_km: float | None
    over_plan: bool
    distance_label: str
    reason: str
    evidence: ComponentEvidenceRead | None


class PlannedItemRead(BaseModel):
    source_row: int
    master_source_rows: list[int]
    kind: Literal["change", "task", "pending"]
    code: str
    description: str
    component: str
    system: str
    activity: str
    activity_types: list[str]
    quantity: float | None
    unit: str
    warnings: list[str]
    progress: ComponentProgressRead | None = None


class PackageSourceRead(BaseModel):
    file_name: str
    table_name: str
    sha256: str | None


class InspectionGroupRead(BaseModel):
    title: str
    references: list[PlannedItemRead]


class MaintenancePackageRead(BaseModel):
    code_descriptions: dict[str, str] = Field(default_factory=dict)
    rules_version: str
    family: str
    maintenance_type: str
    status: Literal["ready", "review", "no_next_mp", "no_family_plan", "no_package"]
    message: str
    changes: list[PlannedItemRead]
    tasks: list[PlannedItemRead]
    pending: list[PlannedItemRead]
    sources: list[PackageSourceRead]
    batch_key: str
    calculation_id: UUID
    calculated_at: datetime
    progress_version: str | None = None
    cutoff_date: date | None = None
    cutoff_odometer_km: float | None = None
    last_reading_date: date | None = None
    inspection_groups: list[InspectionGroupRead] | None = None


class CompatiblePartRead(BaseModel):
    code: str
    description: str


class CompatiblePartsRead(BaseModel):
    items: list[CompatiblePartRead] = Field(default_factory=list)
    calculation_id: UUID
    compatibility_calculation_id: UUID | None = None
    status: Literal["ready", "pending"]
    message: str = ""
