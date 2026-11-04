"""Additive settings, temporal references, immutable evidence and simulations."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from allin_persistence.models import JSON_DOCUMENT, Base


class OperationalAlertSettings(Base):
    __tablename__ = "operation_alert_settings"
    __table_args__ = (CheckConstraint("version > 0", name="ck_alert_settings_version"),)
    scope: Mapped[str] = mapped_column(String(50), primary_key=True)
    subject_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("operation_compatibility_subjects.id"), unique=True
    )
    thresholds: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    compatibility_from: Mapped[date | None] = mapped_column(Date)
    repeated_from: Mapped[date | None] = mapped_column(Date)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AlertTechnicalSnapshot(Base):
    __tablename__ = "alert_technical_snapshots"
    __table_args__ = (
        Index("ix_alert_snapshot_latest", "captured_at", "id"),
        Index("ix_alert_snapshot_batch", "batch_id"),
        Index("ix_alert_snapshot_source", "source_run_id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    source_run_id: Mapped[UUID] = mapped_column(ForeignKey("calculation_runs.id"), nullable=False)
    observed_through: Mapped[date] = mapped_column(Date, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)


class AlertEvidence(Base):
    __tablename__ = "derived_operational_alert_evidence"
    occurrence_id: Mapped[UUID] = mapped_column(
        ForeignKey("derived_alert_occurrences.id"), primary_key=True
    )
    ordinal: Mapped[int] = mapped_column(Integer, primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)


class AlertSimulation(Base):
    __tablename__ = "operation_alert_simulations"
    __table_args__ = (
        Index("ix_alert_simulation_actor", "actor_id"),
        Index("ix_alert_simulation_source", "source_run_id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    source_run_id: Mapped[UUID] = mapped_column(ForeignKey("calculation_runs.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    request: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)
    revisions: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)
    result: Mapped[dict | None] = mapped_column(JSON_DOCUMENT)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
