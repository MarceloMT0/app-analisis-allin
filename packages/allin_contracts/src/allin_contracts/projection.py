"""Read-only contract for the first preventive projection."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel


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


class ProjectionVehicleRead(BaseModel):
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
    lines: list[ProjectionLineRead]


class ProjectionDemandRead(BaseModel):
    code: str
    component: str
    unit: str
    quantity: float
    events: int
    known_cost: float
    missing_price_events: int
    unresolved_code_events: int


class ProjectionPanelRead(BaseModel):
    rules_version: str
    cutoff_date: date
    horizon_days: int
    vehicles: list[ProjectionVehicleRead]
    demand: list[ProjectionDemandRead]
    batch_key: str
    calculation_id: UUID
    calculated_at: datetime
