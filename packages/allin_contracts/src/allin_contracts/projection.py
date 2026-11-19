"""Read-only contract for the first preventive projection."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ProjectionLineRead(BaseModel):
    padron: str
    family: str
    maintenance_type: str
    projected_date: date
    original_code: str
    code: str
    component: str
    system: str
    description: str
    quantity: float | None
    unit: str
    reference_price: float | None
    currency: str
    estimated_cost: float | None
    issues: list[str]
    need_id: str = ""
    source_row: int | None = None
    planned_quantity: float | None = None
    planned_unit: str = ""
    selection_origin: str = "unresolved"
    selection_evidence: dict = Field(default_factory=dict)
    conversion: str | None = None
    price_unit: str = ""


class ProjectionVehicleSummaryRead(BaseModel):
    padron: str
    family: str
    maintenance_type: str
    target_odometer_km: float | None
    remaining_km: float | None
    last_reading_date: date | None
    daily_average_km: float | None
    projected_date: date | None
    within_horizon: bool
    issues: list[str]
    preventive_state: str | None = None


class ProjectionVehicleRead(ProjectionVehicleSummaryRead):
    lines: list[ProjectionLineRead]


class ProjectionDemandRead(BaseModel):
    code: str
    component: str
    unit: str
    quantity: float
    events: int
    known_cost: float
    missing_price_events: int
    unresolved_code_events: int = 0
    description: str = ""
    buses: int = 0
    needs: list[str] = Field(default_factory=list)


class ProjectionNeedRead(ProjectionLineRead):
    pass


class ProjectionPanelRead(BaseModel):
    rules_version: str
    cutoff_date: date
    horizon_days: int
    vehicles: list[ProjectionVehicleRead]
    demand: list[ProjectionDemandRead]
    batch_key: str
    calculation_id: UUID
    calculated_at: datetime


class ProjectionSummaryRead(BaseModel):
    rules_version: str
    cutoff_date: date
    horizon_days: int
    families: list[str]
    upcoming_count: int
    review_count: int
    demand_count: int
    known_cost: float
    missing_price_events: int
    unresolved_code_events: int
    unresolved_count: int = 0
    batch_key: str
    calculation_id: UUID
    calculated_at: datetime


class ProjectionPageRead[Item](BaseModel):
    items: list[Item]
    total: int
    offset: int
    limit: int
    batch_key: str
    calculation_id: UUID
    calculated_at: datetime


class ProjectionVehicleDetailRead(ProjectionPageRead[ProjectionLineRead]):
    vehicle: ProjectionVehicleSummaryRead
