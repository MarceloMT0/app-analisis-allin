"""Versioned exact-code overrides; imported Maestro rows remain immutable."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from allin_core.minimum_change import MinimumChangeOverride, resolve_minimum_quantity
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    func,
    select,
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


def minimum_change_overrides(session, batch_id=None, catalog=None):
    exact = [
        MinimumChangeOverride(row.code, float(row.quantity))
        for row in session.scalars(
            select(ComponentMinimumQuantity).where(ComponentMinimumQuantity.is_active.is_(True))
        )
    ]
    if batch_id is None:
        return exact
    from allin_persistence import CompatibilityPolicy, CompatibilitySubject, ComponentVariant
    from allin_persistence.compatibility import effective_catalog

    settings = {row.subject_id: row for row in session.scalars(select(ComponentMinimumSettings))}
    if not settings:
        return exact
    subjects = {
        (row.component, row.system): row.id for row in session.scalars(select(CompatibilitySubject))
    }
    variants = {row.id: row for row in session.scalars(select(ComponentVariant))}
    policies = {row.code: row for row in session.scalars(select(CompatibilityPolicy))}
    overrides = {row.code: row.quantity for row in exact}
    catalog = catalog if catalog is not None else effective_catalog(session, batch_id)
    for code, item in catalog.items():
        subject_id = subjects.get((item.effective_component, item.effective_system))
        row = settings.get(subject_id)
        if row is None:
            continue
        policy = policies.get(code)
        variant = variants.get(policy.variant_id) if policy else None
        variant_id = (
            str(variant.id)
            if variant and variant.subject_id == subject_id and policy.subject_id == subject_id
            else None
        )
        value, source = resolve_minimum_quantity(
            row.default_quantity, row.variant_quantities.get(variant_id), overrides.get(code)
        )
        if source not in {"default", "excel", "conflict"}:
            overrides[code] = value
    return [MinimumChangeOverride(code, quantity) for code, quantity in sorted(overrides.items())]


def enqueue_minimum_reassignment(session, batch, actor, code, subject_id, previous, current):
    """Only association changes that alter the inherited threshold need a preventive job."""
    if previous == current:
        return
    settings = session.get(ComponentMinimumSettings, subject_id)
    if settings is None:
        return
    exact = session.get(ComponentMinimumQuantity, code)
    if exact and exact.is_active:
        return

    def threshold(variant_id):
        value = settings.variant_quantities.get(str(variant_id), settings.default_quantity)
        return float(value) if value is not None else None

    if threshold(previous) != threshold(current):
        from allin_persistence.job_queue import enqueue_job

        enqueue_job(
            session, batch.id, actor.id, "preventive_status", "component_minimum_quantity", code
        )
