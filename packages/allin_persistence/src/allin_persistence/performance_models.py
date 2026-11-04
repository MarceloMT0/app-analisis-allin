"""Additive query representations; imported evidence and publications stay immutable."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from allin_persistence.models import JSON_DOCUMENT, Base


class QueryPreparation(Base):
    __tablename__ = "query_preparations"
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(60), primary_key=True)
    version: Mapped[str] = mapped_column(String(60), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    prepared_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ErpCodeSummary(Base):
    __tablename__ = "query_erp_codes"
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), primary_key=True)
    code: Mapped[str] = mapped_column(String(200), primary_key=True)
    movement_count: Mapped[int] = mapped_column(Integer, nullable=False)
    descriptions: Mapped[list] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)


class ErpDescriptionSummary(Base):
    __tablename__ = "query_erp_descriptions"
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), primary_key=True)
    code: Mapped[str] = mapped_column(String(200), primary_key=True)
    description_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    movement_count: Mapped[int] = mapped_column(Integer, nullable=False)
    last_movement_date: Mapped[date | None] = mapped_column(Date)
    first_source_row: Mapped[int] = mapped_column(BigInteger, nullable=False)


class DomainRevision(Base):
    __tablename__ = "operation_domain_revisions"
    domain: Mapped[str] = mapped_column(String(60), primary_key=True)
    version: Mapped[int] = mapped_column(BigInteger, nullable=False)


class PublishedQueryData(Base):
    """Small versioned slices, activated by a marker only after complete preparation."""

    __tablename__ = "published_query_data"
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(60), primary_key=True)
    identity: Mapped[str] = mapped_column(String(300), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)


class CalculationInputSnapshot(Base):
    __tablename__ = "calculation_input_snapshots"
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id"), primary_key=True
    )
    signature: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)


class PhaseArtifact(Base):
    __tablename__ = "calculation_phase_artifacts"
    signature: Mapped[str] = mapped_column(String(64), primary_key=True)
    phase: Mapped[str] = mapped_column(String(60), nullable=False)
    source_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id"), nullable=False, index=True
    )
    payload: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)


class CalculationProductReference(Base):
    __tablename__ = "calculation_product_references"
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id"), primary_key=True
    )
    product: Mapped[str] = mapped_column(String(60), primary_key=True)
    source_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id"), nullable=False, index=True
    )
    signature: Mapped[str] = mapped_column(String(64), nullable=False)


class RecalculationTrigger(Base):
    __tablename__ = "recalculation_triggers"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    job_id: Mapped[UUID] = mapped_column(
        ForeignKey("recalculation_jobs.id"), nullable=False, index=True
    )
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(200), nullable=False)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class CompatibilityPolicySnapshot(Base):
    __tablename__ = "compatibility_policy_snapshots"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(200), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)
