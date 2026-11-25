from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

AuditReason = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=2000)
]


class MaintenanceStatus(StrEnum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    VOIDED = "voided"


class AlertStatus(StrEnum):
    PENDING = "pending"
    REVIEWED = "reviewed"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class MaintenanceExecutionSelection(BaseModel):
    source_row: int
    completed: bool = True
    observation: str | None = Field(default=None, max_length=2000)

    @field_validator("source_row")
    @classmethod
    def plan_row_has_identity(cls, value: int) -> int:
        # Imported rows are positive and activities created in Allin have stable negative IDs.
        if value == 0:
            raise ValueError("Selecciona una actividad del plan.")
        return value

    @field_validator("observation", mode="after")
    @classmethod
    def empty_observation_is_none(cls, value: str | None) -> str | None:
        return value.strip() if value and value.strip() else None


class MaintenanceRecordCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    padron: str = Field(min_length=1, max_length=50)
    maintenance_type: str = Field(min_length=1, max_length=50)
    performed_on: date
    work_order: str = Field(min_length=1, max_length=100)
    notes: str | None = Field(default=None, max_length=2000)
    status: MaintenanceStatus = MaintenanceStatus.CONFIRMED
    execution_items: list[MaintenanceExecutionSelection] | None = None

    @field_validator("notes", mode="after")
    @classmethod
    def empty_notes_are_none(cls, value: str | None) -> str | None:
        return value or None
