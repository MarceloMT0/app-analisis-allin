from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, RootModel, model_validator


class AnalysisComponentScope(RootModel[tuple[str, str]]):
    """Exact component/system identity; an empty system is not an omitted filter."""

    @model_validator(mode="after")
    def validate_scope(self):
        if not self.root[0].strip() or any(len(value) > 300 for value in self.root):
            raise ValueError("Invalid component/system identity")
        return self


class AnalysisPanelPublication(BaseModel):
    calculation_id: UUID
    batch_key: str


class AnalysisPanelScope(BaseModel):
    component: str
    system: str


class AnalysisPanelOptions(AnalysisPanelPublication):
    sites: list[dict[str, str]] = Field(default_factory=list)
    sites_available: bool = False
    min_date: date | None
    max_date: date | None
    families: list[str]
    components: list[AnalysisPanelScope]
    padrones: list[dict[str, str]] = Field(default_factory=list)
    systems: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    part_states: list[str] = Field(default_factory=list)
    projection_units: list[str] = Field(default_factory=list)
    output_units: list[str] = Field(default_factory=list)
    case_units: list[str] = Field(default_factory=list)
    maintenance_types: list[str] = Field(default_factory=list)
    case_types: list[str] = Field(default_factory=list)
    severities: list[str] = Field(default_factory=list)


class AnalysisPanelCounts(BaseModel):
    outputs: int
    estimated_cost: float | None
    priced_outputs: int
    unpriced_outputs: int


class AnalysisPanelMonth(AnalysisPanelCounts):
    month: str


class AnalysisPanelSummary(AnalysisPanelPublication):
    kpis: AnalysisPanelCounts
    evolution: list[AnalysisPanelMonth]
    details: dict[str, int | str | None] = Field(default_factory=dict)


class AnalysisPanelRank(AnalysisPanelCounts):
    component: str | None = None
    system: str | None = None
    padron: str | None = None
    family: str | None = None


class AnalysisPanelRanking(AnalysisPanelPublication):
    items: list[AnalysisPanelRank]
    unpriced_groups: int
    dimension: Literal["component", "padron", "family", "system"]
    metric: Literal["outputs", "cost"]


AnalysisRankingDimension = Literal["component", "system", "family", "padron"]
AnalysisRankingMetric = Literal["outputs", "quantity", "cost"]
AnalysisComponentRankingDimension = Literal["padron", "family", "code"]
AnalysisComponentRankingMetric = Literal["outputs", "cost"]


class AnalysisKpisRead(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    outputs: int
    quantity: float
    estimated_cost: float | None
    priced_outputs: int
    unpriced_outputs: int
    affected_vehicles: int
    affected_families: int
    affected_systems: int
    affected_components: int
    erp_codes: int
    latest_movement_date: date | None


class AnalysisEvolutionPointRead(BaseModel):
    month: str
    outputs: int
    quantity: float
    estimated_cost: float | None


class AnalysisRankingItemRead(BaseModel):
    label: str
    outputs: int
    quantity: float
    estimated_cost: float | None
    affected_vehicles: int
    latest_movement_date: date | None


class AnalysisFilterOptionsRead(BaseModel):
    sites: list[dict[str, str]] = Field(default_factory=list)
    sites_available: bool = False
    families: list[str]
    systems: list[str]
    components: list[str]
    padrones: list[str]
    min_date: date | None
    max_date: date | None


class AnalysisGeneralRead(BaseModel):
    rules_version: str
    kpis: AnalysisKpisRead
    evolution: list[AnalysisEvolutionPointRead]
    ranking: list[AnalysisRankingItemRead]
    ranking_dimension: AnalysisRankingDimension
    ranking_metric: AnalysisRankingMetric
    ranking_dimensions: list[dict[str, str]]
    ranking_metrics: list[dict[str, str]]
    options: AnalysisFilterOptionsRead
    batch_key: str
    calculation_id: UUID
    calculated_at: datetime


class AnalysisComponentOptionRead(BaseModel):
    component: str
    system: str


class AnalysisComponentKpisRead(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    outputs: int
    estimated_cost: float | None
    priced_outputs: int
    unpriced_outputs: int
    affected_vehicles: int
    affected_families: int
    erp_codes: int
    latest_movement_date: date | None


class AnalysisComponentQuantityRead(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    unit: str
    quantity: float
    outputs: int


class AnalysisComponentMovementRead(BaseModel):
    sites: list[str] = Field(default_factory=list)
    model_config = ConfigDict(allow_inf_nan=False)

    id: int
    movement_date: date
    work_order: str
    padron: str
    family: str
    code: str
    description: str
    quantity: float
    unit: str
    condition: str
    estimated_cost: float | None
    odometer_km: float | None


class AnalysisOutputRead(BaseModel):
    site_attributions: list[dict] = Field(default_factory=list)
    sites: list[str] = Field(default_factory=list)
    model_config = ConfigDict(allow_inf_nan=False)

    id: int
    movement_date: date
    work_order: str
    padron: str
    family: str
    code: str
    description: str
    quantity: float
    unit: str
    component: str
    system: str
    condition: str
    odometer_km: float | None


class AnalysisOutputPageRead(BaseModel):
    items: list[AnalysisOutputRead]
    total: int
    offset: int
    limit: int
    options: AnalysisFilterOptionsRead
    batch_key: str
    calculation_id: UUID
    source_calculation_id: UUID
    calculated_at: datetime


class AnalysisOutputDetailRead(BaseModel):
    item: AnalysisOutputRead
    batch_key: str
    calculation_id: UUID
    source_calculation_id: UUID
    calculated_at: datetime


class AnalysisComponentRead(BaseModel):
    rules_version: str
    selection_required: bool
    component: str
    system: str
    kpis: AnalysisComponentKpisRead
    quantities_by_unit: list[AnalysisComponentQuantityRead]
    evolution: list[AnalysisEvolutionPointRead]
    ranking: list[AnalysisRankingItemRead]
    ranking_dimension: AnalysisComponentRankingDimension
    ranking_metric: AnalysisComponentRankingMetric
    ranking_dimensions: list[dict[str, str]]
    ranking_metrics: list[dict[str, str]]
    recent_movements: list[AnalysisComponentMovementRead]
    recent_total: int
    component_options: list[AnalysisComponentOptionRead]
    families: list[str]
    padrones: list[str]
    conditions: list[dict[str, str]]
    units: list[str]
    min_date: date | None
    max_date: date | None
    batch_key: str
    calculation_id: UUID
    calculated_at: datetime


class RepeatedOutputEventRead(BaseModel):
    sites: list[str] = Field(default_factory=list)
    date: date
    work_order: str
    padron: str
    family: str
    component: str
    system: str
    codes: list[str]
    descriptions: list[str]
    quantity: float | None
    unit: str
    odometer_km: float | None
    frequency_km: float | None
    condition: str


class RepeatedOutputCaseRead(BaseModel):
    sites: list[str] = Field(default_factory=list)
    id: int
    case_type: str
    reason_code: str
    severity: str
    padron: str
    family: str
    component: str
    system: str
    start_date: date
    end_date: date
    start_km: float | None
    end_km: float | None
    quantity_total: float | None
    unit: str
    event_count: int
    codes: list[str]
    median_quantity: float | None
    median_scope: str
    median_sample_count: int
    days_between: int | None
    km_between: float | None
    frequency_km: float | None
    life_percent: float | None
    quota_quantity: float | None
    tolerance_percent: float | None
    effective_limit: float | None
    window_km: float | None
    excess_quantity: float | None
    usage_percent: float | None
    incomplete: bool
    issues: list[str]
    events: list[RepeatedOutputEventRead]


class RepeatedOutputPanelRead(BaseModel):
    sites: list[dict[str, str]] = Field(default_factory=list)
    sites_available: bool = False
    rules_version: str
    items: list[RepeatedOutputCaseRead]
    total: int
    offset: int
    limit: int
    counts: dict[str, int]
    families: list[str]
    components: list[str]
    padrones: list[str]
    case_types: list[dict[str, str]]
    severities: list[dict[str, str]]
    batch_key: str
    calculation_id: UUID
    calculated_at: datetime
    source_calculation_id: UUID | None = None


class RepeatedOutputDetailRead(BaseModel):
    item: RepeatedOutputCaseRead
    calculation_id: UUID
    source_calculation_id: UUID
    batch_key: str
    calculated_at: datetime
