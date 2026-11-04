"""Audited external interventions, independent of ERP quantities."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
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


class ComponentCampaign(Base):
    __tablename__ = "operation_component_campaigns"
    __table_args__ = (CheckConstraint("version > 0", name="ck_campaign_version"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(200))
    items: Mapped[list] = mapped_column(JSON_DOCUMENT, default=list)
    notes: Mapped[str] = mapped_column(String(2000), default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ComponentIntervention(Base):
    __tablename__ = "operation_component_interventions"
    __table_args__ = (
        UniqueConstraint(
            "request_id", "padron", "component", "system", name="uq_intervention_request"
        ),
        CheckConstraint(
            "odometer_km >= 0 AND life_km > 0 AND version > 0", name="ck_intervention_values"
        ),
        CheckConstraint("condition IN ('new', 'repair')", name="ck_intervention_condition"),
        CheckConstraint("quantity BETWEEN 1 AND 1000000", name="ck_intervention_quantity"),
        Index("ix_intervention_vehicle_component", "padron", "component", "system", "performed_on"),
        Index("ix_intervention_campaign", "campaign_id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    request_id: Mapped[UUID] = mapped_column(Uuid)
    request_signature: Mapped[str] = mapped_column(String(64))
    campaign_id: Mapped[UUID | None] = mapped_column(ForeignKey("operation_component_campaigns.id"))
    campaign_name: Mapped[str] = mapped_column(String(200), default="")
    padron: Mapped[str] = mapped_column(String(50))
    component: Mapped[str] = mapped_column(String(300))
    system: Mapped[str] = mapped_column(String(300))
    code: Mapped[str] = mapped_column(String(200), default="")
    condition: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    performed_on: Mapped[date] = mapped_column(Date)
    odometer_km: Mapped[Decimal] = mapped_column(Numeric(24, 6))
    life_km: Mapped[Decimal] = mapped_column(Numeric(24, 6))
    base_frequency_km: Mapped[Decimal | None] = mapped_column(Numeric(24, 6))
    notes: Mapped[str] = mapped_column(String(2000), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
