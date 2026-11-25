from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


def require_unique_attributes(attributes: list[str], message: str) -> None:
    if len(set(attributes)) != len(attributes):
        raise ValueError(message)


def unique_attribute_model_validator(field_name: str, message: str):
    """Validate parsed attributes while preserving a model-level error."""

    @model_validator(mode="after")
    def validate(self):
        require_unique_attributes([item.attribute for item in getattr(self, field_name)], message)
        return self

    return validate


class Condition(BaseModel):
    attribute: str = Field(min_length=1, max_length=50)
    values: list[str] = Field(min_length=1, max_length=500)


class Declaration(BaseModel):
    component: str = Field(min_length=1, max_length=300)
    system: str = Field(min_length=1, max_length=300)
    code: str = Field(min_length=1, max_length=200)
    alternatives: list[list[Condition]] = Field(default_factory=list, max_length=30)
    exclusions: list[list[Condition]] | None = Field(default=None, max_length=30)
    active: bool = True
    variant_id: UUID | None = None
    inherit_variant: bool = False
    inherit_component: bool = False
    variant_expected_version: int | None = Field(default=None, ge=1)
    expected_version: int | None = Field(default=None, ge=1)
    subject_expected_version: int | None = Field(default=None, ge=1)
    reason: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def bounded_branches(self):
        if self.inherit_variant and (not self.variant_id or not self.variant_expected_version):
            raise ValueError("Selecciona una variante y su versión vigente.")
        for branch in (*self.alternatives, *(self.exclusions or [])):
            if not branch or len(branch) > 15:
                raise ValueError("Cada alternativa necesita entre una y quince condiciones.")
            require_unique_attributes(
                [item.attribute for item in branch],
                "Usa una sola condición por atributo dentro de cada alternativa.",
            )
        return self


class VariantAssignment(BaseModel):
    code: str = Field(min_length=1, max_length=200)
    expected_version: int | None = Field(default=None, ge=1)


class KeywordWrite(BaseModel):
    patterns: list[str] = Field(default_factory=list, max_length=20)
    expected_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def bounded_patterns(self):
        if any(not p.strip() or len(p.strip()) > 200 for p in self.patterns):
            raise ValueError("Cada palabra clave debe tener entre 1 y 200 caracteres.")
        return self


class KeywordSettingsRead(BaseModel):
    variant_id: UUID
    patterns: list[str]
    version: int | None


class KeywordSuggestionRead(BaseModel):
    code: str
    description: str
    classification_version: int | None
    policy_version: int | None
    matches: list[dict[str, str]]
    also_variants: list[dict[str, str]]


class KeywordSuggestionsRead(BaseModel):
    variant_id: UUID
    variant_version: int
    keyword_version: int | None
    patterns: list[str]
    items: list[KeywordSuggestionRead]
    total: int
    offset: int
    limit: int
    batch_key: str


class VariantWrite(BaseModel):
    component: str = Field(min_length=1, max_length=300)
    system: str = Field(min_length=1, max_length=300)
    name: str = Field(min_length=1, max_length=300)
    alternatives: list[list[Condition]] = Field(default_factory=list, max_length=30)
    exclusions: list[list[Condition]] | None = Field(default=None, max_length=30)
    active: bool = True
    expected_version: int | None = Field(default=None, ge=1)
    subject_expected_version: int | None = Field(default=None, ge=1)
    assignments: list[VariantAssignment] = Field(default_factory=list, max_length=500)
    reason: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def validate_rules(self):
        Declaration(
            component=self.component,
            system=self.system,
            code="preview",
            alternatives=self.alternatives,
            exclusions=self.exclusions,
        )
        if len({a.code.strip().upper() for a in self.assignments}) != len(self.assignments):
            raise ValueError("No repitas un código en la variante.")
        return self


class BulkDeclarations(BaseModel):
    declarations: list[Declaration] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def unique_codes(self):
        codes = [item.code.strip().upper() for item in self.declarations]
        if len(set(codes)) != len(codes):
            raise ValueError("No repitas un código en la operación.")
        return self


class TechnicalChange(BaseModel):
    attribute: str = Field(min_length=1, max_length=50)
    value_id: UUID | None = None
    state: Literal["known", "unknown", "not_applicable"] = "known"
    expected_version: int | None = Field(default=None, ge=1)
    reason: str = Field(default="", max_length=2000)
    known_since: datetime | None = None

    @model_validator(mode="after")
    def value_state(self):
        if (self.state == "known") != (self.value_id is not None):
            raise ValueError(
                "Un dato informado necesita un valor; desconocido/no aplica no lo admite."
            )
        return self


class TechnicalChanges(BaseModel):
    changes: list[TechnicalChange] = Field(min_length=1, max_length=14)

    unique_attributes = unique_attribute_model_validator("changes", "No repitas un atributo.")


class TechnicalRestore(BaseModel):
    attribute: str
    expected_version: int = Field(ge=1)
    reason: str = Field(default="Usar dato de Excel", max_length=2000)


class CatalogValueWrite(BaseModel):
    attribute: str = Field(min_length=1, max_length=50)
    label: str = Field(min_length=1, max_length=300)


class AliasWrite(CatalogValueWrite):
    value_id: UUID
    expected_version: int | None = Field(default=None, ge=1)


class PublicationRead(BaseModel):
    status: Literal["pending", "calculating", "updated", "failed"]
    calculation_id: UUID | None
    calculated_at: datetime | None
    batch_key: str
    rules_version: str | None


class TechnicalFieldRead(BaseModel):
    model_config = ConfigDict(extra="allow")
    attribute: str
    label: str
    value_id: str | None
    value: str | None
    state: Literal["known", "unknown", "not_applicable", "conflict"]
    imported: Any = None
    corrected: bool = False
    differs_from_excel: bool = False
    correction: dict | None = None


class TechnicalProfileRead(BaseModel):
    padron: str
    plate: str | None
    fields: dict[str, TechnicalFieldRead]
    source_observed_at: datetime
    publication: PublicationRead
    published_profile: dict | None


class CompatibilityPolicyRead(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: UUID
    subject_id: UUID
    component: str
    system: str
    code: str
    alternatives: list[list[Condition]]
    exclusions: list[list[Condition]]
    active: bool
    version: int
    subject_version: int
    reason: str
    evidence: dict
    updated_at: datetime


class CompatibilityItemRead(BaseModel):
    model_config = ConfigDict(extra="allow")
    padron: str
    code: str
    state: Literal[
        "not_applicable", "conflict", "undefined", "compatible", "missing_data", "incompatible"
    ]
    label: str
    reason: str
    alternatives: list[dict]
    exclusions: list[dict]
    attributes: dict[str, TechnicalFieldRead]
    policy_version: int | None
    rules_version: str


class CompatibilityPanelRead(BaseModel):
    publication: PublicationRead
    policies: list[CompatibilityPolicyRead]
    variants: list[dict] = Field(default_factory=list)
    items: list[CompatibilityItemRead]
    total: int
    counts: dict[str, int]
    states: dict[str, str]
    candidates: list[dict]
    proposals: list[dict]
    offset: int
    limit: int


class CompatibilityPreviewRead(BaseModel):
    items: list[CompatibilityItemRead]
    total: int
    counts: dict[str, int]
    states: dict[str, str]
    batch_key: str
    preview: bool
