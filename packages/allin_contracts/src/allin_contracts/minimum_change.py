from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

MinimumSource = Literal["excel", "override", "default", "conflict", "component", "variant"]


class MinimumChangeLevel(BaseModel):
    quantity: float | None
    source: MinimumSource
    own: bool
    units: list[str]


class MinimumChangeVariant(MinimumChangeLevel):
    id: UUID
    name: str
    version: int


class MinimumChangeItem(BaseModel):
    code: str
    description: str
    quantity: float | None
    imported_quantities: list[float]
    units: list[str]
    source: MinimumSource
    version: int | None
    variant_id: UUID | None = None
    is_active: bool = True
    inherited_quantity: float | None = None
    inherited_source: MinimumSource = "default"


class MinimumChangeRead(BaseModel):
    batch_key: str
    items: list[MinimumChangeItem]
    general: MinimumChangeLevel
    variants: list[MinimumChangeVariant]
    settings_version: int | None


class MinimumChangeWrite(BaseModel):
    component: str = Field(min_length=1, max_length=300)
    system: str = Field(min_length=1, max_length=300)
    scope: Literal["component", "variant", "code"] = "code"
    code: str = Field(default="", max_length=200)
    variant_id: UUID | None = None
    variant_expected_version: int | None = Field(default=None, ge=1)
    quantity: Decimal | None = Field(gt=0, le=1000000, decimal_places=6)
    expected_version: int | None = Field(default=None, ge=1)
    expected_batch_key: str = Field(min_length=1, max_length=200)
    reason: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def validate_target(self):
        if self.scope == "code" and not self.code.strip():
            raise ValueError("Selecciona un código.")
        if self.scope == "variant" and self.variant_id is None:
            raise ValueError("Selecciona una variante.")
        return self
