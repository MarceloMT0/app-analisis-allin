"""Read contracts for immutable calendar-period consumption."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

WINDOW_VERSION = "liquid-last-15000-km-mean-v3"


class LiquidReference(BaseModel):
    value: float | None
    sample_count: int
    minimum_samples: int


class LiquidRankingRow(BaseModel):
    sites: list[str] = Field(default_factory=list)
    window_start: date | None = None
    window_end: date | None = None
    padron: str
    family: str
    unit: str
    quantity: float
    distance_km: float
    rate_per_15000_km: float | None
    minimum_peers: int
    issues: list[str]
    status: Literal["review", "comparable"]
    rank: int | None
    family_rate: LiquidReference
    fleet_rate: LiquidReference
    family_quantity: LiquidReference
    fleet_quantity: LiquidReference
    family_difference_percent: float | None
    fleet_difference_percent: float | None


class LiquidOption(BaseModel):
    id: str
    component: str
    system: str
    units: list[str]


class LiquidOptionsRead(BaseModel):
    window_version: str = WINDOW_VERSION
    comparison_basis: str = "last_15000_km"
    reference_statistic: str = "mean"
    conversion_version: str = "liquid-volume-us-gallon-v1"
    calculation_id: UUID | None
    available: bool
    coverage_start: date | None = None
    coverage_end: date | None = None
    liquids: list[LiquidOption] = Field(default_factory=list)
    families: list[str] = Field(default_factory=list)


class LiquidRankingRead(BaseModel):
    window_version: str = WINDOW_VERSION
    comparison_basis: str = "last_15000_km"
    reference_statistic: str = "mean"
    conversion_version: str = "liquid-volume-us-gallon-v1"
    calculation_id: UUID
    date_from: date
    date_to: date
    activity_from: date
    items: list[LiquidRankingRow]
    total: int
    comparable_count: int
    review_count: int
    offset: int
    limit: int


class LiquidMonth(BaseModel):
    date_from: date
    date_to: date
    partial: bool
    no_distance_in_month: bool
    consumption: LiquidRankingRow


class LiquidHistoryRead(BaseModel):
    window_version: str = WINDOW_VERSION
    comparison_basis: str = "last_15000_km"
    reference_statistic: str = "mean"
    conversion_version: str = "liquid-volume-us-gallon-v1"
    calculation_id: UUID
    padron: str
    items: list[LiquidMonth]


class LiquidRecentVehicle(BaseModel):
    padron: str
    family: str


class LiquidRecentRank(LiquidRecentVehicle):
    quantity: float | None
    rank: int | None


class LiquidRecentRankingRead(BaseModel):
    calculation_id: UUID
    date_from: date
    date_to: date
    items: list[LiquidRecentRank]
    total: int
    offset: int
    limit: int


class LiquidRecentTotals(BaseModel):
    quantity: float | None
    family_quantity: LiquidReference
    fleet_quantity: LiquidReference
    distance_km: float | None


class LiquidRecentDay(LiquidRecentTotals):
    day: date


class LiquidRecentRead(LiquidRecentVehicle):
    calculation_id: UUID
    date_from: date
    date_to: date
    total: LiquidRecentTotals
    items: list[LiquidRecentDay]


class LiquidEvidence(BaseModel):
    site: str | None = None
    site_raw: str | None = None
    day: date
    source_row: int
    unit: str
    quantity: float | None
    original_quantity: float
    original_unit: str
    assumed_unit: str | None = None
    work_order: str
    code: str
    description: str
    issue: str


class LiquidEvidenceRead(BaseModel):
    conversion_version: str = "liquid-volume-us-gallon-v1"
    calculation_id: UUID
    items: list[LiquidEvidence]
    total: int
    offset: int
    limit: int
