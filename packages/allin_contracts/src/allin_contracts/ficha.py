from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from allin_contracts.maintenance_package import ComponentProgressRead
from allin_contracts.preventivos import OverdueSpecialRead, PreventiveStatusRead


class InsufficientOutputRead(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    date: date
    work_order: str
    code: str
    description: str
    quantity: float
    minimum_quantity: float
    units: list[str]
    movement_count: int
    source_rows: list[int]


class FichaInsufficientOutputsRead(BaseModel):
    items: list[InsufficientOutputRead]
    total: int
    offset: int
    limit: int
    available: bool
    batch_key: str
    calculation_id: UUID
    calculated_at: datetime | None


class FichaRecentOutputRead(BaseModel):
    sites: list[str] = Field(default_factory=list)
    model_config = ConfigDict(allow_inf_nan=False)

    id: int
    date: date
    work_order: str
    code: str
    description: str
    quantity: float
    unit: str


class FichaRecentOutputsRead(BaseModel):
    items: list[FichaRecentOutputRead]
    batch_key: str
    calculation_id: UUID
    source_calculation_id: UUID
    calculated_at: datetime | None


class FichaVehicleOutputRead(FichaRecentOutputRead):
    component: str
    system: str
    odometer_km: float | None


class FichaVehicleOutputsRead(FichaRecentOutputsRead):
    items: list[FichaVehicleOutputRead]
    total: int
    offset: int
    limit: int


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
    overdue_special: OverdueSpecialRead | None = None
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
    code_descriptions: dict[str, str] = Field(default_factory=dict)
    vehicle: FichaVehicleRead
    preventive_status: PreventiveStatusRead | None
    component_sheet: VehicleComponentSheetRead | None
    batch_key: str
    calculation_id: UUID | None
    calculated_at: datetime | None


class FichaComponentSummaryRead(BaseModel):
    matched_codes: list[str] = Field(default_factory=list)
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
    code_search_available: bool = False
    items: list[FichaComponentSummaryRead]
    total: int
    offset: int
    limit: int
    systems: list[str]
    batch_key: str
    calculated_at: datetime | None
    calculation_id: UUID | None


class FichaCodeEvidenceRead(BaseModel):
    date: date
    work_order: str | None
    odometer_km: float | None
    codes: list[str]
    kind: Literal["erp_evidence", "app_confirmation", "manual_intervention"]
    source_rows: list[int]
    maintenance_record_ids: list[str]


class FichaCodeUsageRead(BaseModel):
    code: str
    status: Literal["en_uso", "reemplazado", "sin_registro", "revisar"]
    distance_km: float | None
    start: FichaCodeEvidenceRead | None
    end: FichaCodeEvidenceRead | None
    issues: list[str]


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
    code_usage: FichaCodeUsageRead | None = None


class FichaComponentDetailRead(BaseModel):
    rules_version: str
    component: str
    system: str
    vehicle_count: int
    attention_count: int
    state_counts: dict[str, int]
    families: list[str]
    code_options: list[str] = []
    code_descriptions: dict[str, str] = {}
    selected_code: str | None = None
    code_usage_available: bool = False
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
    code_descriptions: dict[str, str] = Field(default_factory=dict)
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
