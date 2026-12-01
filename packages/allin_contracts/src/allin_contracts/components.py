from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from allin_contracts.operations import AuditReason


class ComponentPlanUsageRead(BaseModel):
    source_row: int
    family: str
    activity: str
    activity_types: list[str]
    maintenance_types: list[str]
    frequency_km: float | None
    description: str = ""
    quantity_by_mp: list[tuple[str, float | None]] = Field(default_factory=list)
    unit: str = ""


class FamilyPlanPartRead(BaseModel):
    code: str
    associated_codes: list[str]
    is_active: bool = True
    inactive_associated_codes: list[str] = Field(default_factory=list)
    substitution_version: int | None = None
    description: str
    component: str
    quantity_by_mp: dict[str, float | None]
    unit: str
    source_row: int


class PlanCodeSubstitutionWrite(BaseModel):
    primary_code: str = Field(min_length=1, max_length=200)
    substitute_codes: list[str] = Field(max_length=100)
    expected_version: int | None = Field(default=None, ge=1)


class PlanCodeSubstitutionRead(BaseModel):
    primary_code: str
    substitute_codes: list[str]
    version: int


class FamilyPlanComponentActivityRead(BaseModel):
    family: str
    activity: str
    component: str
    system: str
    activity_role: Literal["change", "review", "other"]
    activity_types: list[str]
    maintenance_types: list[str]
    codes: list[str]
    frequency_km: float | None
    frequency_role: Literal["sequence_interval", "component_interval", "unresolved"]
    conflicting: bool = False
    source_rows: list[int]
    parts: list[FamilyPlanPartRead]


class FamilyPlanSequenceStepRead(BaseModel):
    current_maintenance: str
    next_maintenance: str
    interval_km: float
    imported_interval_km: float
    override_version: int | None = None


class PlanSequenceIntervalWrite(BaseModel):
    family: str = Field(min_length=1, max_length=200)
    current_maintenance: str = Field(min_length=1, max_length=30)
    next_maintenance: str = Field(min_length=1, max_length=30)
    interval_km: float = Field(gt=0, le=10_000_000)
    reason: AuditReason
    expected_version: int | None = Field(default=None, ge=1)
    recalculate: bool = True

    @field_validator("family", "current_maintenance", "next_maintenance")
    @classmethod
    def strip_sequence_text(cls, value: str) -> str:
        return value.strip()


class PlanSequenceIntervalRestoreWrite(BaseModel):
    family: str = Field(min_length=1, max_length=200)
    current_maintenance: str = Field(min_length=1, max_length=30)
    next_maintenance: str = Field(min_length=1, max_length=30)
    reason: AuditReason
    expected_version: int = Field(ge=1)
    recalculate: bool = True

    @field_validator("family", "current_maintenance", "next_maintenance")
    @classmethod
    def strip_restore_text(cls, value: str) -> str:
        return value.strip()


class FamilyPlanSpecialMaintenanceRead(BaseModel):
    base_maintenance: str
    special_maintenance: str
    milestone_km: float
    repetition_km: float
    tolerance_km: float


class FamilyPlanPanelRead(BaseModel):
    family: str
    families: list[str]
    maintenance_types: list[str]
    vehicle_count: int
    sequence_steps: list[FamilyPlanSequenceStepRead]
    special_maintenances: list[FamilyPlanSpecialMaintenanceRead]
    activities: list[FamilyPlanComponentActivityRead]
    batch_key: str


class ComponentCatalogObservationRead(BaseModel):
    kind: Literal[
        "unclassified",
        "classification_conflict",
        "frequency_conflict",
        "frequency_missing",
        "association_conflict",
        "compatibility_missing_data",
        "frequency_technical_missing",
        "frequency_current_missing",
        "frequency_current_conflict",
        "configuration_conflict",
    ]
    message: str
    family: str = ""
    activity: str = ""
    source_row: int | None = None
    padrons: list[str] = Field(default_factory=list)


class ComponentCatalogItemRead(BaseModel):
    code: str
    erp_name: str
    erp_description: str | None = None
    erp_movement_count: int = 0
    erp_last_movement_date: date | None = None
    erp_description_variants: int = 0
    imported_component: str
    imported_system: str
    effective_component: str
    effective_system: str
    equivalent_codes: list[str]
    families: list[str]
    activities: list[str]
    plan_usages: list[ComponentPlanUsageRead]
    frequency_km: float | None
    status: Literal["correct", "pending", "conflict", "unclassified", "corrected"]
    frequency_state: Literal["uniform", "variable", "missing", "undefined"] = "undefined"
    frequency_min_km: float | None = None
    frequency_max_km: float | None = None
    issues: list[str]
    observations: list[ComponentCatalogObservationRead] = Field(default_factory=list)
    classification_version: int | None
    is_active: bool = True
    activity_version: int | None = None
    affected_vehicle_count: int = 0


class ComponentPanelRead(BaseModel):
    items: list[ComponentCatalogItemRead]
    total: int
    offset: int
    limit: int
    review_total: int
    observation_total: int = 0
    unclassified_total: int
    conflict_total: int
    corrected_total: int
    components: list[str]
    component_systems: dict[str, list[str]] = Field(default_factory=dict)
    systems: list[str]
    families: list[str]
    statuses: list[dict[str, str]]
    batch_key: str


class ComponentFrequencyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    component: str
    family: str
    frequency_km: float
    reason: str
    version: int


class ErpDescriptionEvidenceRead(BaseModel):
    description: str
    movement_count: int = Field(ge=1)
    last_movement_date: date | None = None


class CurrentFamilyConfigurationRead(BaseModel):
    family: str
    vehicles: int
    compatibility: dict[str, int]
    frequency_km: float | None
    frequency_min_km: float | None
    frequency_max_km: float | None
    frequency_state: Literal["uniform", "variable", "missing", "undefined"]
    frequency_source: str


class CurrentComponentConfigurationRead(BaseModel):
    frequency_km: float | None
    frequency_min_km: float | None
    frequency_max_km: float | None
    frequency_state: Literal["uniform", "variable", "missing", "undefined"]
    frequency_source: str
    variant_name: str | None
    compatibility_defined: bool
    alternatives: list[str]
    exclusions: list[str]
    policy_version: int | None
    variant_version: int | None
    families: list[CurrentFamilyConfigurationRead]
    batch_key: str
    revisions: dict[str, int]


class ComponentDetailRead(BaseModel):
    item: ComponentCatalogItemRead
    classification_id: UUID | None = None
    classification_reason: str | None = None
    frequency_overrides: list[ComponentFrequencyRead] = Field(default_factory=list)
    erp_descriptions: list[ErpDescriptionEvidenceRead] = Field(default_factory=list)
    current_configuration: CurrentComponentConfigurationRead | None = None


class ControlledComponentGroupRead(BaseModel):
    component: str
    system: str
    systems: list[str]
    codes: list[str]
    families: list[str]
    issues: list[str]
    affected_vehicle_count: int = 0


class ControlledComponentPanelRead(BaseModel):
    items: list[ControlledComponentGroupRead]
    total: int
    offset: int
    limit: int
    systems: list[str]
    families: list[str]
    batch_key: str


class ControlledComponentCodeRead(BaseModel):
    item: ComponentCatalogItemRead
    erp_descriptions: list[ErpDescriptionEvidenceRead] = Field(default_factory=list)


class ControlledComponentFamilyFrequencyRead(BaseModel):
    family: str
    frequency_km: float | None
    conflicting: bool = False
    override_version: int | None = None


class IndependentFrequencyRuleValue(BaseModel):
    code: str = Field(default="", max_length=200)
    family: str = Field(default="", max_length=200)
    frequency_km: float = Field(gt=0, le=10_000_000)

    @field_validator("code", "family")
    @classmethod
    def strip_rule_text(cls, value: str) -> str:
        return value.strip()


class ComponentCodeFamiliesValue(BaseModel):
    code: str = Field(min_length=1, max_length=200)
    families: list[str] = Field(default_factory=list, max_length=500)

    @field_validator("code")
    @classmethod
    def strip_code(cls, value: str) -> str:
        return value.strip()


class IndependentComponentPolicyRead(BaseModel):
    default_frequency_km: float
    vary_by_code: bool
    vary_by_family: bool
    restrict_codes_by_family: bool
    frequency_rules: list[IndependentFrequencyRuleValue] = Field(default_factory=list)
    code_families: list[ComponentCodeFamiliesValue] = Field(default_factory=list)
    reason: str
    version: int


class IndependentComponentPolicyWrite(BaseModel):
    default_frequency_km: float = Field(gt=0, le=10_000_000)
    vary_by_code: bool = False
    vary_by_family: bool = False
    restrict_codes_by_family: bool = False
    frequency_rules: list[IndependentFrequencyRuleValue] = Field(
        default_factory=list, max_length=5_000
    )
    code_families: list[ComponentCodeFamiliesValue] = Field(default_factory=list, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)


class RepeatedOutputQuotaPolicyRead(BaseModel):
    family: str
    policy_type: Literal["liquid", "installed_units"]
    unit: str
    quota_quantity: float | None
    window_km: float
    tolerance_percent: float
    minimum_samples: int
    effective_limit: float | None
    reason: str
    version: int


class RepeatedOutputQuotaPolicyWrite(BaseModel):
    family: str = Field(min_length=1, max_length=200)
    policy_type: Literal["liquid", "installed_units"] = "liquid"
    unit: str = Field(min_length=1, max_length=50)
    quota_quantity: float | None = Field(default=None, gt=0, le=1_000_000)
    window_km: float = Field(gt=0, le=10_000_000)
    tolerance_percent: float = Field(default=0, ge=0, le=1000)
    minimum_samples: int = Field(default=10, ge=3, le=10_000)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("family", "unit")
    @classmethod
    def strip_quota_text(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def validate_policy_quantity(self) -> RepeatedOutputQuotaPolicyWrite:
        if self.policy_type == "installed_units" and self.quota_quantity is None:
            raise ValueError("El cupo de unidades instaladas requiere una cantidad.")
        return self


class ControlledComponentDetailRead(BaseModel):
    group: ControlledComponentGroupRead
    codes: list[ControlledComponentCodeRead]
    frequencies: list[ControlledComponentFamilyFrequencyRead]
    classification_versions: dict[str, int | None]
    is_in_plan: bool = False
    available_families: list[str] = Field(default_factory=list)
    independent_policy: IndependentComponentPolicyRead | None = None
    output_quota_policies: list[RepeatedOutputQuotaPolicyRead] = Field(default_factory=list)


class ControlledComponentFrequencyWrite(BaseModel):
    family: str = Field(min_length=1, max_length=200)
    frequency_km: float = Field(gt=0, le=10_000_000)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("family")
    @classmethod
    def strip_family(cls, value: str) -> str:
        return value.strip()


class ComponentVariantAssignment(BaseModel):
    code: str = Field(min_length=1, max_length=200)
    variant_id: UUID
    variant_expected_version: int = Field(ge=1)
    expected_version: int | None = Field(default=None, ge=1)


class ControlledComponentCorrectionWrite(BaseModel):
    current_component: str = Field(min_length=1, max_length=300)
    expected_batch_key: str | None = Field(default=None, min_length=1, max_length=300)
    component: str = Field(min_length=1, max_length=300)
    system: str = Field(min_length=1, max_length=300)
    codes: list[str] = Field(max_length=500)
    expected_codes: list[str] = Field(max_length=500)
    classification_versions: dict[str, int | None] = Field(default_factory=dict)
    require_unclassified_codes: list[str] = Field(default_factory=list, max_length=500)
    frequencies: list[ControlledComponentFrequencyWrite] = Field(
        default_factory=list, max_length=100
    )
    independent_policy: IndependentComponentPolicyWrite | None = None
    output_quota_policies: list[RepeatedOutputQuotaPolicyWrite] = Field(
        default_factory=list, max_length=500
    )
    expected_output_quota_versions: dict[str, int] | None = None
    variant_assignments: list[ComponentVariantAssignment] = Field(
        default_factory=list, max_length=500
    )
    reason: str = Field(default="", max_length=2_000)
    recalculate: bool = True

    @field_validator("current_component", "component", "system", "reason")
    @classmethod
    def strip_controlled_text(cls, value: str) -> str:
        return value.strip()


class ControlledComponentDetachCodesWrite(BaseModel):
    component: str = Field(min_length=1, max_length=300)
    system: str = Field(max_length=300)
    expected_batch_key: str = Field(min_length=1, max_length=300)
    expected_codes: list[str] = Field(min_length=1)
    classification_versions: dict[str, int | None]


class FrequencyCorrectionWrite(BaseModel):
    family: str = Field(min_length=1, max_length=200)
    frequency_km: float = Field(gt=0, le=10_000_000)
    reason: str = Field(default="", max_length=2_000)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("family", "reason")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class ComponentCodeStateWrite(BaseModel):
    active: bool
    expected_version: int | None = Field(default=None, ge=1)
    reason: str = Field(default="", max_length=2000)


class CodeVariantSelection(BaseModel):
    variant_id: UUID | None = None
    variant_expected_version: int | None = Field(default=None, ge=1)
    expected_version: int | None = Field(default=None, ge=1)


class CodeVariantOptionRead(BaseModel):
    id: UUID
    name: str
    version: int


class CodeVariantOptionsRead(BaseModel):
    variants: list[CodeVariantOptionRead]
    current_variant_id: UUID | None
    policy_version: int | None


class ComponentCorrectionWrite(BaseModel):
    component: str = Field(min_length=1, max_length=300)
    system: str = Field(default="", max_length=300)
    equivalent_codes: list[str] = Field(default_factory=list, max_length=100)
    reason: str = Field(default="", max_length=2_000)
    expected_version: int | None = Field(default=None, ge=1)
    frequency: FrequencyCorrectionWrite | None = None
    variant_assignment: CodeVariantSelection | None = None
    recalculate: bool = True

    @field_validator("component", "system", "reason")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class ComponentUndoWrite(BaseModel):
    expected_version: int = Field(ge=1)
    reason: AuditReason
    recalculate: bool = True


class ComponentHistoryRead(BaseModel):
    id: UUID
    entity_kind: Literal[
        "classification",
        "frequency",
        "independent_policy",
        "output_quota",
        "vehicle_technical",
        "compatibility",
        "technical_catalog",
        "code_state",
        "variant_keywords",
        "component_workspace",
        "minimum_quantity",
        "component_plan",
    ]
    entity_id: str
    action: str
    actor: str
    occurred_at: datetime
    previous_values: dict | None
    new_values: dict | None
