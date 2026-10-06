from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from allin_contracts.maintenance_package import ComponentProgressRead
from allin_contracts.preventivos import PreventiveStatusRead


class VehicleSheetComponentRead(BaseModel):
    component: str
    system: str
    state: Literal[
        "Vencido",
        "Proximo",
        "Revisar",
        "Sin registro",
        "Sin referencia",
        "Vigente",
        "Inoperativo",
    ]
    planned: bool
    catalog_codes: list[str]
    plan_codes: list[str]
    last_codes: list[str]
    progress: ComponentProgressRead


class VehicleComponentSheetRead(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    rules_version: str
    cutoff_date: date
    current_odometer_km: float | None
    last_reading_date: date | None
    upcoming_threshold: float
    state_counts: dict[str, int]
    components: list[VehicleSheetComponentRead]


class FichaVehicleRead(BaseModel):
    padron: str
    plate: str | None
    operational_status: str | None
    family: str | None
    brand: str | None
    manufacture_year: int | None
    fuel: str | None
    preventive_state: str | None = None
    next_maintenance_type: str | None = None
    remaining_km: int | None = None
    component_attention_count: int = 0


class FichaPanelRead(BaseModel):
    items: list[FichaVehicleRead]
    total: int
    offset: int
    limit: int
    families: list[str]
    operational_statuses: list[str]
    batch_key: str
    calculated_at: datetime | None
    calculation_id: UUID | None


class FichaVehicleDetailRead(BaseModel):
    vehicle: FichaVehicleRead
    preventive_status: PreventiveStatusRead | None
    component_sheet: VehicleComponentSheetRead | None
    batch_key: str
    calculation_id: UUID | None
    calculated_at: datetime | None


class FichaComponentSummaryRead(BaseModel):
    component: str
    system: str
    vehicle_count: int
    attention_count: int
    planned_vehicle_count: int
    state_counts: dict[str, int]
    families: list[str]
    frequency_min_km: float | None
    frequency_max_km: float | None


class FichaComponentPanelRead(BaseModel):
    items: list[FichaComponentSummaryRead]
    total: int
    offset: int
    limit: int
    systems: list[str]
    batch_key: str
    calculated_at: datetime | None
    calculation_id: UUID | None


class FichaComponentVehicleRead(BaseModel):
    padron: str
    plate: str | None
    family: str | None
    operational_status: str | None
    current_odometer_km: float | None
    last_reading_date: date | None
    cutoff_date: date
    state: Literal[
        "Vencido",
        "Proximo",
        "Revisar",
        "Sin registro",
        "Sin referencia",
        "Vigente",
        "Inoperativo",
    ]
    planned: bool
    catalog_codes: list[str]
    plan_codes: list[str]
    last_codes: list[str]
    progress: ComponentProgressRead


class FichaComponentDetailRead(BaseModel):
    rules_version: str
    component: str
    system: str
    vehicle_count: int
    attention_count: int
    state_counts: dict[str, int]
    families: list[str]
    items: list[FichaComponentVehicleRead]
    total: int
    offset: int
    limit: int
    batch_key: str
    calculated_at: datetime | None
    calculation_id: UUID | None


class FichaCriticalComponentItemRead(VehicleSheetComponentRead):
    excess_percent: float | None
    overdue_km: float | None


class FichaCriticalVehicleRead(BaseModel):
    padron: str
    plate: str | None
    family: str | None
    operational_status: str | None
    current_odometer_km: float | None
    last_reading_date: date | None
    cutoff_date: date
    matched_count: int
    overdue_count: int
    upcoming_count: int
    review_count: int
    worst_percent: float | None
    worst_excess_percent: float | None
    worst_overdue_km: float | None
    components: list[FichaCriticalComponentItemRead]


class FichaCriticalComparisonRead(BaseModel):
    rules_version: str
    selection_count: int
    included_states: list[str]
    sort: str
    items: list[FichaCriticalVehicleRead]
    total: int
    offset: int
    limit: int
    families: list[str]
    operational_statuses: list[str]
    state_options: list[dict[str, str]]
    sort_options: list[dict[str, str]]
    batch_key: str
    calculated_at: datetime | None
    calculation_id: UUID | None
