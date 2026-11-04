"""Immutable daily liquid facts belonging to an explicit calculation product."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Date, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from allin_persistence.models import JSON_DOCUMENT, Base


class LiquidDailyQuantity(Base):
    __tablename__ = "derived_liquid_daily_quantities"
    __table_args__ = (
        Index("ix_liquid_daily_period", "calculation_run_id", "liquid_id", "day", "unit"),
    )
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id"), primary_key=True
    )
    liquid_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    padron: Mapped[str] = mapped_column(String(50), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    unit: Mapped[str] = mapped_column(String(100), primary_key=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 6), nullable=False)
    issue: Mapped[str] = mapped_column(String(500), nullable=False)


class LiquidDailyDistance(Base):
    __tablename__ = "derived_liquid_daily_distances"
    __table_args__ = (Index("ix_liquid_distance_period", "calculation_run_id", "day"),)
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id"), primary_key=True
    )
    padron: Mapped[str] = mapped_column(String(50), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    distance_km: Mapped[Decimal] = mapped_column(Numeric(24, 6), nullable=False)
    invalid_count: Mapped[int] = mapped_column(Integer, nullable=False)


class LiquidOutputEvidence(Base):
    __tablename__ = "derived_liquid_output_evidence"
    __table_args__ = (
        Index("ix_liquid_evidence_period", "calculation_run_id", "liquid_id", "padron", "day"),
    )
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id"), primary_key=True
    )
    liquid_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_row: Mapped[int] = mapped_column(Integer, primary_key=True)
    padron: Mapped[str] = mapped_column(String(50), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    unit: Mapped[str] = mapped_column(String(100), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 6), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)
