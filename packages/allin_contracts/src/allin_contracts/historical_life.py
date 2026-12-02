from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from allin_contracts.analysis import AnalysisComponentOptionRead

HistoricalCondition = Literal["GLOBAL", "NUEVO", "REPARADO", "GENERAL", "NO RESUELTA"]
HistoricalGrouping = Literal["family", "code", "family_code"]


class HistoricalQuantityRead(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    unit: str
    quantity: float
    issue: str = ""


class HistoricalQuantityRateRead(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    unit: str
    total_quantity: float
    total_distance_km: float
    intervals: int
    affected_vehicles: int
    rate_per_15000_km: float | None = None


class HistoricalLifeSummaryRead(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    family: str = ""
    code: str = ""
    condition: str = "GLOBAL"
    metric_kind: Literal["observed_life", "output_interval"] = "observed_life"
    quantity_rates: list[HistoricalQuantityRateRead] = Field(default_factory=list)
    quantity_missing_intervals: int = 0
    valid_intervals: int = 0
    excluded_intervals: int = 0
    affected_vehicles: int = 0
    unattributed_intervals: int = 0
    median_km: float | None = None
    p25_km: float | None = None
    p75_km: float | None = None
    minimum_km: float | None = None
    maximum_km: float | None = None
    frequency_min_km: float | None = None
    frequency_max_km: float | None = None
    missing_references: int = 0


class HistoricalLifePanelRead(BaseModel):
    rules_version: str
    selection_required: bool
    component: str
    system: str
    summary: HistoricalLifeSummaryRead
    comparisons: list[HistoricalLifeSummaryRead]
    items: list[HistoricalLifeSummaryRead]
    total: int
    offset: int
    limit: int
    minimum_intervals: int
    component_options: list[AnalysisComponentOptionRead]
    families: list[str]
    codes: list[str]
    code_descriptions: dict[str, str] = Field(default_factory=dict)
    condition: HistoricalCondition
    group_by: HistoricalGrouping
    cutoff_date: date
    batch_key: str
    calculation_id: UUID
    calculated_at: datetime


class HistoricalLifeIntervalRead(BaseModel):
    sites: list[str] = Field(default_factory=list)
    start_sites: list[str] = Field(default_factory=list)
    end_sites: list[str] = Field(default_factory=list)
    model_config = ConfigDict(allow_inf_nan=False, from_attributes=True)

    id: int
    padron: str
    family: str
    code: str
    condition: str
    start_date: date
    end_date: date
    start_km: float | None
    end_km: float | None
    distance_km: float | None
    valid: bool
    issue: str
    start_work_order: str
    end_work_order: str
    start_codes: list[str]
    end_codes: list[str]
    start_description: str
    end_description: str
    event_resolution: str
    quantity_applicable: bool = False
    start_quantities: list[HistoricalQuantityRead] = Field(default_factory=list)


class HistoricalLifeIntervalsRead(BaseModel):
    items: list[HistoricalLifeIntervalRead]
    total: int
    offset: int
    limit: int
    calculation_id: UUID
