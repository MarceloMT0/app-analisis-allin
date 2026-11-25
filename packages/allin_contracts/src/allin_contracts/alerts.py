"""Versioned severe-alert settings and attention commands."""

from datetime import date
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from allin_contracts.operations import AuditReason

AlertKind = Literal["incompatibility", "liquid", "repeated", "overdue"]


class AlertThresholds(BaseModel):
    enabled: dict[AlertKind, bool] = Field(
        default_factory=lambda: {
            "incompatibility": True,
            "liquid": True,
            "repeated": True,
            "overdue": True,
        }
    )
    liquid_multiple: float = Field(default=2, gt=1, le=100)
    repeated_life_percent: float = Field(default=20, gt=0, le=75)
    installed_multiple: float = Field(default=2, gt=1, le=100)
    overdue_percent: float = Field(default=150, gt=100, le=10000)

    @field_validator("enabled")
    @classmethod
    def all_kinds(cls, value):
        if set(value) != {"incompatibility", "liquid", "repeated", "overdue"}:
            raise ValueError("La configuración debe incluir los cuatro tipos de alerta.")
        return value


class AlertSettingsWrite(BaseModel):
    expected_version: int | None = Field(default=None, ge=1)
    thresholds: AlertThresholds | None = None
    reason: AuditReason
    simulation_id: UUID


class AlertSimulationWrite(BaseModel):
    thresholds: AlertThresholds
    subject_id: UUID | None = None
    expected_version: int | None = Field(default=None, ge=1)
    restore: bool = False


class AlertAttentionWrite(BaseModel):
    expected_version: int = Field(ge=1)
    calculation_id: UUID
    status: Literal["pending", "reviewed", "in_progress", "resolved", "dismissed"]
    comment: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def require_reason(self):
        if self.status in {"resolved", "dismissed"} and not (self.comment or "").strip():
            raise ValueError("Resolver o descartar requiere un motivo.")
        return self


class SevereAlertRead(BaseModel):
    id: UUID
    version: int
    episode: int
    kind: AlertKind
    padron: str
    subject_id: UUID | None
    component: str
    system: str
    family: str
    codes: list[str]
    title: str
    event_date: date
    metrics: dict[str, Any]
    condition_state: Literal["detected", "not_detected", "indeterminate"]
    status: Literal["pending", "reviewed", "in_progress", "resolved", "dismissed"]
    persists: bool


class SevereAlertPanelRead(BaseModel):
    calculation_id: UUID
    items: list[SevereAlertRead]
    total: int
    offset: int
    limit: int


class SevereAlertDetailRead(SevereAlertRead):
    calculation_id: UUID
    sources: dict[str, str]
    history: list[dict[str, Any]]


class AlertEvidenceRead(BaseModel):
    items: list[dict[str, Any]]
    total: int
    offset: int
    limit: int


class OperationalAlertResult(BaseModel):
    calculation_run_id: UUID
    batch_id: UUID
    status: str
    row_count: int = 0
