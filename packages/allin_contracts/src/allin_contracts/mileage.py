from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

MileageObservation = Literal["current", "behind", "negative", "missing"]


class MileageVehicle(BaseModel):
    padron: str
    family: str | None
    reading_date: date | None
    accumulated_km: float | None
    distance_km: float | None
    observation: MileageObservation


class MileagePage(BaseModel):
    calculation_id: UUID
    latest_reading_date: date | None
    items: list[MileageVehicle]
    families: list[str]
    total: int
    offset: int
    limit: int


class MileageSourceRow(BaseModel):
    row_number: int
    distance_km: float


class MileageDay(BaseModel):
    reading_date: date
    accumulated_km: float
    distance_km: float
    source_rows: list[MileageSourceRow]


class MileageHistory(BaseModel):
    calculation_id: UUID
    batch_key: str
    source_file: str
    source_table: str
    padron: str
    family: str | None
    latest_reading_date: date | None
    accumulated_km: float | None
    items: list[MileageDay]
    total: int
    offset: int
    limit: int
