"""Versioned, partial operations for the component workspace."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool, model_validator

from allin_contracts.compatibility import Condition, Declaration, require_unique_attributes


class FrequencyException(BaseModel):
    id: UUID
    conditions: list[Condition] = Field(min_length=1, max_length=15)
    frequency_km: float = Field(gt=0, le=10_000_000, allow_inf_nan=False)

    @model_validator(mode="after")
    def unique_attributes(self):
        require_unique_attributes(
            [condition.attribute for condition in self.conditions],
            "Usa una sola condición por característica.",
        )
        return self


class WorkspaceChange(BaseModel):
    component: str = Field(min_length=1, max_length=300)
    system: str = Field(default="", max_length=300)
    expected_version: int | None = Field(default=None, ge=1)
    action: Literal[
        "keywords",
        "dismiss",
        "frequency",
        "compatibility",
        "frequency_exceptions",
        "tracking",
    ]
    family: str = Field(default="", max_length=300)
    codes: list[str] = Field(default_factory=list, max_length=1000)
    inherit: bool = False
    patterns: list[str] = Field(default_factory=list, max_length=20)
    code: str = Field(default="", max_length=200)
    dismissed: bool = True
    scope: Literal["component", "variant", "code"] = "component"
    variant_id: UUID | None = None
    variant_expected_version: int | None = Field(default=None, ge=1)
    frequency_km: float | None = Field(default=None, gt=0, le=10_000_000)
    alternatives: list[list[Condition]] = Field(default_factory=list, max_length=30)
    frequency_exceptions: list[FrequencyException] = Field(default_factory=list, max_length=100)
    ficha_tracking: StrictBool | None = None

    def _validate_tracking_scope(self):
        if "ficha_tracking" not in self.model_fields_set:
            raise ValueError("Indica Sí, No o restaurar el valor importado.")
        if self.scope != "component" or self.code or self.variant_id:
            raise ValueError("El seguimiento se configura por componente y sistema.")

    def _validate_frequency_scope(self):
        if self.scope == "variant" and (not self.variant_id or not self.variant_expected_version):
            raise ValueError("Selecciona la variante y su versión vigente.")
        if self.scope == "code" or (
            self.scope == "component" and (self.variant_id or self.variant_expected_version)
        ):
            raise ValueError("Selecciona la frecuencia general o una variante.")

    @model_validator(mode="after")
    def validate_conditions(self):
        if self.action == "tracking":
            self._validate_tracking_scope()
            return self
        if not self.system.strip():
            raise ValueError("Selecciona el sistema del componente.")
        if self.action == "frequency_exceptions":
            self._validate_frequency_scope()
        if len({r.id for r in self.frequency_exceptions}) != len(self.frequency_exceptions):
            raise ValueError("Las excepciones necesitan identificadores distintos.")
        Declaration(
            component=self.component,
            system=self.system,
            code="preview",
            alternatives=self.alternatives,
        )
        return self


class FrequencyPreview(WorkspaceChange):
    action: Literal["frequency_exceptions"] = "frequency_exceptions"
    scope: Literal["component", "variant"] = "variant"
    code: str = Field(min_length=1, max_length=200)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=25, ge=1, le=100)


class WorkspaceMove(BaseModel):
    component: str = Field(min_length=1, max_length=300)
    system: str = Field(min_length=1, max_length=300)
    code: str = Field(min_length=1, max_length=200)
    variant_id: UUID | None = None
    variant_expected_version: int | None = Field(default=None, ge=1)
    expected_version: int | None = Field(default=None, ge=1)


class VariantDelete(BaseModel):
    expected_version: int = Field(ge=1)
    policy_versions: dict[str, int] = Field(default_factory=dict)


class WorkspaceConsumption(BaseModel):
    component: str = Field(min_length=1, max_length=300)
    policy_type: Literal["pieces", "liquid", "installed_units"]
    unit: str = Field(default="", max_length=50)
    quota_quantity: float | None = Field(default=None, gt=0, le=1_000_000)
    window_km: float = Field(default=15000, gt=0, le=10_000_000)
    tolerance_percent: float = Field(default=20, ge=0, le=1000)
    minimum_samples: int = Field(default=10, ge=3, le=10000)
    expected_versions: dict[str, int] = Field(default_factory=dict)
