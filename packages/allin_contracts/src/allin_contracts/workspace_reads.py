"""Independent configuration, inbox and publication-state read contracts."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from allin_contracts.compatibility import Condition, PublicationRead
from allin_contracts.component_workspace import FrequencyException


class WorkspaceCodeRead(BaseModel):
    model_config = {"extra": "allow"}
    code: str
    description: str
    classification_version: int | None
    policy_version: int | None
    activity_version: int | None
    is_active: bool
    destinations: list[str]
    dismissed: bool


class WorkspaceInboxRead(BaseModel):
    items: list[WorkspaceCodeRead] = Field(default_factory=list)
    total: int = 0
    counts: dict[str, int] = Field(default_factory=dict)
    offset: int = 0
    limit: int = 25
    batch_key: str
    subject_id: UUID | None


class WorkspaceSettingsRead(BaseModel):
    ficha_tracking: bool | None = None
    version: int | None
    keywords: list[str]
    dismissed_codes: list[str]
    default_alternatives: list[list[Condition]]
    consumption_policy: dict | None = None
    default_frequency_km: float | None
    variant_frequencies: dict[str, float]
    family_frequencies: dict[str, dict[str, float | None]] = Field(default_factory=dict)
    code_frequencies: dict[str, float]
    frequency_exceptions: dict[str, list[FrequencyException]] = Field(default_factory=dict)


class WorkspaceFrequencyRead(BaseModel):
    km: float | None
    origin: Literal["component", "variant", "code", "existing", "undefined"]
    inherited_km: float | None
    inherited_origin: str


class WorkspaceTrackingRead(BaseModel):
    enabled: bool
    imported_enabled: bool
    source: Literal["imported", "configuration"]


class WorkspaceConfigurationRead(WorkspaceInboxRead):
    tracking: WorkspaceTrackingRead
    settings: WorkspaceSettingsRead
    frequency_results: dict[str, WorkspaceFrequencyRead]
    legacy_frequency_km: float | None
    legacy_code_frequencies: dict[str, float | None]
    publication: PublicationRead


class PublicationCoverageRead(BaseModel):
    stock_captured_at: str | None = None
    demand_cutoff: str | None = None
    stock_scope: dict | None = None
    calculation_id: UUID | None
    batch_key: str
    salidas_through: date | None
    kilometraje_through: date | None


class PublicationStateRead(BaseModel):
    batch_key: str
    publications: dict[str, PublicationRead]
    revisions: dict[str, int]
    import_job: dict | None = Field(alias="import")
    active: bool
