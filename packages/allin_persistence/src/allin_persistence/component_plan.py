"""Storage for explicit edits to one component's family/MP plan slot."""

from datetime import datetime
from uuid import UUID

from allin_core.component_plan import (
    ComponentPlanSetting as CorePlanSetting,
)
from allin_core.component_plan import apply_component_plan_settings
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column

from allin_persistence.models import JSON_DOCUMENT, Base
from allin_persistence.technical_models import CompatibilitySubject


class ComponentPlanSetting(Base):
    __tablename__ = "operation_component_plan_settings"
    __table_args__ = (
        UniqueConstraint("subject_id", "family", "maintenance_type"),
        CheckConstraint(
            "mode IN ('inherited', 'excluded', 'manual')", name="ck_component_plan_mode"
        ),
        CheckConstraint("version > 0", name="ck_component_plan_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[UUID] = mapped_column(ForeignKey("operation_compatibility_subjects.id"))
    family: Mapped[str] = mapped_column(String(200))
    maintenance_type: Mapped[str] = mapped_column(String(20))
    mode: Mapped[str] = mapped_column(String(20))
    items: Mapped[list] = mapped_column(JSON_DOCUMENT, default=list)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


def effective_plan_rows(session, plan_rows, master_rows, classifications):
    rows = session.execute(
        select(ComponentPlanSetting, CompatibilitySubject.component, CompatibilitySubject.system)
        .join(CompatibilitySubject)
        .where(ComponentPlanSetting.mode != "inherited")
        .order_by(ComponentPlanSetting.id)
    )
    return apply_component_plan_settings(
        plan_rows,
        master_rows,
        classifications,
        (
            CorePlanSetting(
                row.id, component, system, row.family, row.maintenance_type, row.mode, row.items
            )
            for row, component, system in rows
        ),
    )
