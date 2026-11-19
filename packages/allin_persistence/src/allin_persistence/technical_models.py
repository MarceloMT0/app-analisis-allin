"""Operational declarations and immutable worker snapshots."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from allin_persistence.models import JSON_DOCUMENT, Base


class ComponentCodeState(Base):
    __tablename__ = "operation_component_code_states"
    __table_args__ = (
        Index("ix_component_code_state_actor", "updated_by"),
        CheckConstraint("version > 0", name="ck_component_code_state_version"),
    )
    code: Mapped[str] = mapped_column(String(200), primary_key=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    reason: Mapped[str] = mapped_column(String(2000), nullable=False)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class TechnicalValue(Base):
    __tablename__ = "technical_values"
    __table_args__ = (UniqueConstraint("attribute", "label"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    attribute: Mapped[str] = mapped_column(String(50), nullable=False)
    label: Mapped[str] = mapped_column(String(300), nullable=False)


class TechnicalAlias(Base):
    __tablename__ = "technical_aliases"
    __table_args__ = (
        UniqueConstraint("attribute", "label"),
        Index("ix_technical_alias_value", "value_id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    attribute: Mapped[str] = mapped_column(String(50), nullable=False)
    label: Mapped[str] = mapped_column(String(300), nullable=False)
    value_id: Mapped[UUID] = mapped_column(ForeignKey("technical_values.id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class VehicleTechnicalCorrection(Base):
    __tablename__ = "operation_vehicle_technical_corrections"
    __table_args__ = (
        UniqueConstraint("padron", "attribute"),
        Index("ix_technical_correction_value", "value_id"),
        Index("ix_technical_correction_actor", "updated_by"),
        CheckConstraint(
            "state IN ('known', 'unknown', 'not_applicable')", name="ck_technical_state"
        ),
        CheckConstraint(
            "(state = 'known' AND value_id IS NOT NULL) OR (state <> 'known' AND value_id IS NULL)",
            name="ck_technical_value_state",
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    padron: Mapped[str] = mapped_column(String(50), nullable=False)
    attribute: Mapped[str] = mapped_column(String(50), nullable=False)
    value_id: Mapped[UUID | None] = mapped_column(ForeignKey("technical_values.id"))
    state: Mapped[str] = mapped_column(String(30), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    reason: Mapped[str] = mapped_column(String(2000), nullable=False)
    known_since: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class CompatibilitySubject(Base):
    __tablename__ = "operation_compatibility_subjects"
    __table_args__ = (UniqueConstraint("component", "system"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    component: Mapped[str] = mapped_column(String(300), nullable=False)
    system: Mapped[str] = mapped_column(String(300), nullable=False)
    exclusions: Mapped[list] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class ComponentVariant(Base):
    __tablename__ = "operation_component_variants"
    __table_args__ = (
        UniqueConstraint("subject_id", "name"),
        Index("ix_component_variant_subject", "subject_id"),
        Index("ix_component_variant_actor", "updated_by"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    subject_id: Mapped[UUID] = mapped_column(
        ForeignKey("operation_compatibility_subjects.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    alternatives: Mapped[list] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ComponentWorkspaceSettings(Base):
    __tablename__ = "operation_component_workspace"
    __table_args__ = (
        Index("ix_component_workspace_actor", "updated_by"),
        CheckConstraint("version > 0", name="ck_component_workspace_version"),
        CheckConstraint(
            "default_frequency_km IS NULL OR default_frequency_km > 0",
            name="ck_component_workspace_frequency",
        ),
    )
    subject_id: Mapped[UUID] = mapped_column(
        ForeignKey("operation_compatibility_subjects.id"), primary_key=True
    )
    keywords: Mapped[list] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    dismissed_codes: Mapped[list] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    default_alternatives: Mapped[list] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    consumption_policy: Mapped[dict | None] = mapped_column(JSON_DOCUMENT)
    ficha_tracking: Mapped[bool | None] = mapped_column(Boolean)
    default_frequency_km: Mapped[float | None] = mapped_column(Numeric(14, 3))
    variant_frequencies: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    code_frequencies: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    frequency_exceptions: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    family_frequencies: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class VariantKeywords(Base):
    __tablename__ = "operation_variant_keywords"
    __table_args__ = (Index("ix_variant_keywords_actor", "updated_by"),)
    variant_id: Mapped[UUID] = mapped_column(
        ForeignKey("operation_component_variants.id"), primary_key=True
    )
    patterns: Mapped[list] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class CompatibilityPolicy(Base):
    __tablename__ = "operation_compatibility_policies"
    __table_args__ = (
        UniqueConstraint("code"),
        Index("ix_compatibility_policy_subject", "subject_id"),
        Index("ix_compatibility_policy_actor", "updated_by"),
        Index("ix_compatibility_policy_variant", "variant_id"),
        CheckConstraint(
            "NOT inherit_variant OR variant_id IS NOT NULL", name="ck_policy_variant_inheritance"
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    subject_id: Mapped[UUID] = mapped_column(
        ForeignKey("operation_compatibility_subjects.id"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(200), nullable=False)
    variant_id: Mapped[UUID | None] = mapped_column(ForeignKey("operation_component_variants.id"))
    inherit_variant: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    alternatives: Mapped[list] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    reason: Mapped[str] = mapped_column(String(2000), nullable=False)
    evidence: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class DerivedTechnicalProfile(Base):
    __tablename__ = "derived_technical_profiles"
    __table_args__ = (Index("ix_technical_profile_batch", "batch_id"),)
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id", ondelete="CASCADE"), primary_key=True
    )
    padron: Mapped[str] = mapped_column(String(50), primary_key=True)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)


class DerivedCompatibility(Base):
    __tablename__ = "derived_component_compatibility"
    __table_args__ = (
        Index("ix_compatibility_batch", "batch_id"),
        Index("ix_compatibility_scope", "calculation_run_id", "component", "code", "state"),
        Index("ix_compatibility_subject", "subject_id"),
        Index("ix_compatibility_policy_snapshot", "policy_snapshot_id"),
    )
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id", ondelete="CASCADE"), primary_key=True
    )
    padron: Mapped[str] = mapped_column(String(50), primary_key=True)
    code: Mapped[str] = mapped_column(String(200), primary_key=True)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    subject_id: Mapped[UUID] = mapped_column(
        ForeignKey("operation_compatibility_subjects.id"), nullable=False
    )
    component: Mapped[str] = mapped_column(String(300), nullable=False)
    system: Mapped[str] = mapped_column(String(300), nullable=False)
    state: Mapped[str] = mapped_column(String(30), nullable=False)
    policy_snapshot_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("compatibility_policy_snapshots.id")
    )
    payload: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)
