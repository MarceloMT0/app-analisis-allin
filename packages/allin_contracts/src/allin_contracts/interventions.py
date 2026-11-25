"""Explicit external work, never ERP consumption."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from allin_contracts.operations import AuditReason


class InterventionItem(BaseModel):
    component: str = Field(min_length=1, max_length=300)
    system: str = Field(max_length=300)
    code: str = Field(default="", max_length=200)
    condition: Literal["new", "repair"] = "repair"
    quantity: int = Field(default=1, ge=1, le=1_000_000)
    life_km: float | None = Field(default=None, gt=0, le=10_000_000, allow_inf_nan=False)
    notes: str = Field(default="", max_length=2000)


class CampaignWrite(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    notes: str = Field(default="", max_length=2000)
    expected_version: int | None = Field(default=None, ge=1)
    items: list[InterventionItem] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_targets(self):
        if not self.name.strip():
            raise ValueError("Escribe el nombre de la campaña.")
        keys = [(r.component.strip().upper(), r.system.strip().upper()) for r in self.items]
        if len(keys) != len(set(keys)):
            raise ValueError("Un componente no puede repetirse en la campaña.")
        return self


class InterventionVehicle(BaseModel):
    padron: str = Field(min_length=1, max_length=50)
    performed_on: date
    odometer_km: float = Field(ge=0, le=100_000_000, allow_inf_nan=False)


class InterventionWrite(BaseModel):
    request_id: UUID
    campaign_id: UUID | None = None
    campaign_version: int | None = Field(default=None, ge=1)
    vehicles: list[InterventionVehicle] = Field(min_length=1, max_length=100)
    items: list[InterventionItem] = Field(default_factory=list, max_length=100)
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def distinct_vehicles(self):
        if len({r.padron.strip().upper() for r in self.vehicles}) != len(self.vehicles):
            raise ValueError("El padrón no puede repetirse en una ejecución.")
        return self


class InterventionCancel(BaseModel):
    expected_version: int = Field(ge=1)
    reason: AuditReason
