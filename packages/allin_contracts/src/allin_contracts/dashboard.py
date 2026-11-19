"""Shared declarative card catalogue and bounded read response."""

import json
from importlib.resources import files
from uuid import UUID

from pydantic import BaseModel, Field

CATALOG = {
    c["id"]: c
    for c in json.loads(
        files("allin_contracts").joinpath("dashboard_catalog.json").read_text(encoding="utf-8")
    )
}


class DashboardCardRead(BaseModel):
    calculation_id: UUID
    batch_key: str
    available: bool = True
    reason: str | None = None
    value: float | int | str | None = None
    leader: str | None = None
    unit: str = ""
    rows: list[dict] = Field(default_factory=list)
    columns: list[str] = Field(default_factory=list)
    total: int = 0
    sample: int = 0
    warnings: list[str] = Field(default_factory=list)
    offset: int = 0
    limit: int = 25
    priced: int = 0
    unpriced: int = 0
    cutoff: str | None = None
    context: str = ""
    x_unit: str = ""
