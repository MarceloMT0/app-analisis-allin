from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class MinimumChangeLevel(BaseModel):
    quantity: float
    source: Literal["excel", "default", "component"]
    own: bool
    units: list[str]


class MinimumChangeRead(BaseModel):
    batch_key: str
    code_count: int
    general: MinimumChangeLevel
    imported_quantities: list[float]
    settings_version: int | None


class MinimumChangeWrite(BaseModel):
    model_config = {"extra": "forbid"}

    component: str = Field(min_length=1, max_length=300)
    system: str = Field(max_length=300)
    scope: Literal["component"] = "component"
    quantity: Decimal | None = Field(gt=0, le=1000000, decimal_places=6)
    expected_version: int | None = Field(default=None, ge=1)
    expected_batch_key: str = Field(min_length=1, max_length=200)
    reason: str = Field(default="", max_length=2000)
