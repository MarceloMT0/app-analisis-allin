"""Versioned component thresholds and retained legacy settings."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from allin_persistence.models import JSON_DOCUMENT, Base


class ComponentMinimumSettings(Base):
    __tablename__ = "operation_component_minimum_settings"
    __table_args__ = (
        CheckConstraint(
            "default_quantity IS NULL OR (default_quantity > 0 AND default_quantity <= 1000000)",
            name="ck_component_minimum_default",
        ),
        CheckConstraint("version > 0", name="ck_component_minimum_settings_version"),
    )
    subject_id: Mapped[UUID] = mapped_column(
        ForeignKey("operation_compatibility_subjects.id"), primary_key=True
    )
    default_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    variant_quantities: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ComponentMinimumQuantity(Base):
    __tablename__ = "operation_component_minimum_quantities"
    __table_args__ = (
        CheckConstraint(
            "quantity > 0 AND quantity <= 1000000", name="ck_component_minimum_quantity"
        ),
        CheckConstraint("version > 0", name="ck_component_minimum_version"),
    )
    code: Mapped[str] = mapped_column(String(200), primary_key=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    reason: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
