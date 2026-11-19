from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

JSON_DOCUMENT = JSON().with_variant(JSONB(), "postgresql")
BIGINT_ID = BigInteger().with_variant(Integer(), "sqlite")


class Base(DeclarativeBase):
    pass


class Actor(Base):
    __tablename__ = "actors"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint(
            "status IN ('importing', 'staged', 'published', 'failed')",
            name="ck_import_batches_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    batch_key: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    source_path: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    source_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    manifest: Mapped[dict[str, Any]] = mapped_column(JSON_DOCUMENT, nullable=False)
    row_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)


class ExcelImportJob(Base):
    """Durable upload, validation, user approval and publication record."""

    __tablename__ = "excel_import_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('receiving', 'queued', 'validating', 'ready', 'approved', "
            "'importing', 'completed', 'unchanged', 'failed', 'cancelled')",
            name="ck_excel_import_jobs_status",
        ),
        Index("ix_excel_import_jobs_status_created", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    base_batch_id: Mapped[UUID | None] = mapped_column(ForeignKey("import_batches.id"))
    result_batch_id: Mapped[UUID | None] = mapped_column(ForeignKey("import_batches.id"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="receiving")
    selected_files: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, nullable=False)
    uploaded_files: Mapped[dict[str, Any]] = mapped_column(
        JSON_DOCUMENT, nullable=False, default=dict
    )
    report: Mapped[dict[str, Any]] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text)
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ImportFile(Base):
    __tablename__ = "import_files"
    __table_args__ = (UniqueConstraint("batch_id", "file_name"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(
        ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)


class ImportedSourceRow(Base):
    __tablename__ = "import_source_rows"
    __table_args__ = (
        UniqueConstraint("batch_id", "source_alias", "source_row_number"),
        Index("ix_import_source_rows_batch_alias", "batch_id", "source_alias"),
    )

    id: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True, autoincrement=True)
    batch_id: Mapped[UUID] = mapped_column(
        ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False
    )
    source_alias: Mapped[str] = mapped_column(String(80), nullable=False)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON_DOCUMENT, nullable=False)


class ImportedVehicle(Base):
    __tablename__ = "import_vehicles"
    __table_args__ = (
        UniqueConstraint("batch_id", "padron"),
        Index("ix_import_vehicles_batch_plate", "batch_id", "plate"),
    )

    id: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True, autoincrement=True)
    batch_id: Mapped[UUID] = mapped_column(
        ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    padron: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    plate: Mapped[str | None] = mapped_column(String(50))
    operational_status: Mapped[str | None] = mapped_column(String(100))
    family: Mapped[str | None] = mapped_column(String(200))
    brand: Mapped[str | None] = mapped_column(String(200))
    manufacture_year: Mapped[int | None] = mapped_column(Integer)
    fuel: Mapped[str | None] = mapped_column(String(100))


class ImportedOdometerReading(Base):
    __tablename__ = "import_odometer_readings"
    __table_args__ = (
        Index("ix_import_odometer_batch_padron_date", "batch_id", "padron", "reading_date"),
    )

    id: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True, autoincrement=True)
    batch_id: Mapped[UUID] = mapped_column(
        ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False
    )
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    padron: Mapped[str] = mapped_column(String(50), nullable=False)
    reading_date: Mapped[date] = mapped_column(Date, nullable=False)
    distance_km: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)


class ImportedMaintenance(Base):
    __tablename__ = "import_maintenance_history"
    __table_args__ = (
        Index("ix_import_maintenance_batch_padron_date", "batch_id", "padron", "performed_on"),
    )

    id: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True, autoincrement=True)
    batch_id: Mapped[UUID] = mapped_column(
        ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False
    )
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    padron: Mapped[str] = mapped_column(String(50), nullable=False)
    performed_on: Mapped[date] = mapped_column(Date, nullable=False)
    maintenance_type: Mapped[str] = mapped_column(String(50), nullable=False)
    work_order: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)


class MaintenanceRecord(Base):
    __tablename__ = "operation_maintenance_records"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'confirmed', 'voided')",
            name="ck_operation_maintenance_status",
        ),
        Index("ix_operation_maintenance_padron_date", "padron", "performed_on"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    padron: Mapped[str] = mapped_column(String(50), nullable=False)
    maintenance_type: Mapped[str] = mapped_column(String(50), nullable=False)
    performed_on: Mapped[date] = mapped_column(Date, nullable=False)
    odometer_km: Mapped[int | None] = mapped_column(Integer)
    work_order: Mapped[str] = mapped_column(String(100), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    plan_batch_id: Mapped[UUID | None] = mapped_column(ForeignKey("import_batches.id"))
    plan_family: Mapped[str | None] = mapped_column(String(200))
    plan_rules_version: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class MaintenanceExecutionItem(Base):
    __tablename__ = "operation_maintenance_execution_items"
    __table_args__ = (
        UniqueConstraint("maintenance_record_id", "plan_source_row"),
        CheckConstraint(
            "(completed AND observation IS NULL) OR "
            "(NOT completed AND length(trim(observation)) > 0)",
            name="ck_maintenance_execution_observation",
        ),
        CheckConstraint(
            "item_kind IN ('change', 'task', 'pending')",
            name="ck_maintenance_execution_kind",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    maintenance_record_id: Mapped[UUID] = mapped_column(
        ForeignKey("operation_maintenance_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    plan_source_row: Mapped[int] = mapped_column(Integer, nullable=False)
    item_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    code: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    component: Mapped[str] = mapped_column(String(300), nullable=False)
    system: Mapped[str] = mapped_column(String(300), nullable=False)
    activity: Mapped[str] = mapped_column(Text, nullable=False)
    activity_types: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, nullable=False)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(16, 6))
    unit: Mapped[str] = mapped_column(String(100), nullable=False)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    observation: Mapped[str | None] = mapped_column(Text)


class ComponentClassificationOverride(Base):
    """Editable classification layered over immutable imported master rows."""

    __tablename__ = "operation_component_classifications"
    __table_args__ = (
        UniqueConstraint("code"),
        Index("ix_component_classifications_active", "is_active", "code"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(200), nullable=False)
    component: Mapped[str] = mapped_column(String(300), nullable=False)
    system: Mapped[str] = mapped_column(String(300), nullable=False)
    equivalent_codes: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ComponentFrequencyOverride(Base):
    """Single current plan frequency for one component and vehicle family."""

    __tablename__ = "operation_component_frequencies"
    __table_args__ = (
        UniqueConstraint("component", "family"),
        Index("ix_component_frequencies_active", "is_active", "component", "family"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    component: Mapped[str] = mapped_column(String(300), nullable=False)
    family: Mapped[str] = mapped_column(String(200), nullable=False)
    frequency_km: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class IndependentComponentPolicy(Base):
    """Editable kilometre policy for a component absent from every active plan."""

    __tablename__ = "operation_independent_component_policies"
    __table_args__ = (
        UniqueConstraint("component"),
        Index("ix_independent_component_policies_active", "is_active", "component"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    component: Mapped[str] = mapped_column(String(300), nullable=False)
    default_frequency_km: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    vary_by_code: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    vary_by_family: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    restrict_codes_by_family: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    frequency_rules: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_DOCUMENT, nullable=False, default=list
    )
    code_families: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_DOCUMENT, nullable=False, default=list
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class RepeatedOutputQuotaPolicy(Base):
    """Editable rolling-kilometre quota for one component and vehicle family."""

    __tablename__ = "operation_repeated_output_quota_policies"
    __table_args__ = (
        UniqueConstraint("component", "family"),
        CheckConstraint(
            "policy_type IN ('liquid', 'installed_units')", name="ck_output_quota_type"
        ),
        CheckConstraint(
            "policy_type = 'liquid' OR quota_quantity > 0",
            name="ck_output_quota_quantity",
        ),
        CheckConstraint("window_km > 0", name="ck_output_quota_window"),
        CheckConstraint(
            "tolerance_percent >= 0 AND tolerance_percent <= 1000",
            name="ck_output_quota_tolerance",
        ),
        Index("ix_output_quota_active", "is_active", "family", "component"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    component: Mapped[str] = mapped_column(String(300), nullable=False)
    family: Mapped[str] = mapped_column(String(200), nullable=False)
    policy_type: Mapped[str] = mapped_column(String(30), nullable=False)
    unit: Mapped[str] = mapped_column(String(50), nullable=False)
    quota_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    window_km: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    tolerance_percent: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, default=0)
    minimum_samples: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class PlanSequenceIntervalOverride(Base):
    """Editable distance for one transition, layered over the imported family plan."""

    __tablename__ = "operation_plan_sequence_intervals"
    __table_args__ = (
        UniqueConstraint("family", "current_maintenance"),
        Index(
            "ix_plan_sequence_intervals_active",
            "is_active",
            "family",
            "current_maintenance",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    family: Mapped[str] = mapped_column(String(200), nullable=False)
    current_maintenance: Mapped[str] = mapped_column(String(30), nullable=False)
    next_maintenance: Mapped[str] = mapped_column(String(30), nullable=False)
    interval_km: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class PlanCodeSubstitution(Base):
    """Approved substitutes for one primary ERP code in the active family plans."""

    __tablename__ = "operation_plan_code_substitutions"
    __table_args__ = (UniqueConstraint("primary_code"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    primary_code: Mapped[str] = mapped_column(String(200), nullable=False)
    substitute_codes: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class CalculationRun(Base):
    __tablename__ = "calculation_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('calculating', 'published', 'failed')",
            name="ck_calculation_runs_status",
        ),
        Index("ix_calculation_runs_batch_type", "batch_id", "calculation_type"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    calculation_type: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    rules_version: Mapped[str] = mapped_column(String(100), nullable=False)
    operations_cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)


class DerivedPreventiveStatus(Base):
    __tablename__ = "derived_preventive_status"
    __table_args__ = (
        UniqueConstraint("calculation_run_id", "padron"),
        Index("ix_derived_preventive_status_batch_padron", "batch_id", "padron"),
        Index("ix_derived_preventive_status_run_state", "calculation_run_id", "display_state"),
    )

    id: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True, autoincrement=True)
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    padron: Mapped[str] = mapped_column(String(50), nullable=False)
    family: Mapped[str] = mapped_column(String(200), nullable=False)
    operational_status: Mapped[str] = mapped_column(String(100), nullable=False)
    current_odometer_km: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    last_odometer_date: Mapped[date | None] = mapped_column(Date)
    last_maintenance_type: Mapped[str] = mapped_column(String(100), nullable=False)
    last_maintenance_date: Mapped[date | None] = mapped_column(Date)
    last_work_order: Mapped[str | None] = mapped_column(String(100))
    last_maintenance_source: Mapped[str | None] = mapped_column(String(30))
    last_maintenance_odometer_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    odometer_anchor_date: Mapped[date | None] = mapped_column(Date)
    odometer_anchor_source: Mapped[str | None] = mapped_column(String(100))
    next_maintenance_type: Mapped[str] = mapped_column(String(100), nullable=False)
    interval_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    target_odometer_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    remaining_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    base_state: Mapped[str] = mapped_column(String(100), nullable=False)
    display_state: Mapped[str] = mapped_column(String(100), nullable=False)
    crossing_date: Mapped[date | None] = mapped_column(Date)
    issues: Mapped[list[dict[str, Any]]] = mapped_column(JSON_DOCUMENT, nullable=False)
    next_maintenance_package: Mapped[dict[str, Any] | None] = mapped_column(JSON_DOCUMENT)
    vehicle_component_sheet: Mapped[dict[str, Any] | None] = mapped_column(JSON_DOCUMENT)


class DerivedProjectionSnapshot(Base):
    """Published preventive demand projection for one calculation and horizon."""

    __tablename__ = "derived_projection_snapshots"
    __table_args__ = (UniqueConstraint("calculation_run_id", "horizon_days"),)

    id: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True, autoincrement=True)
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON_DOCUMENT, nullable=False)


class DerivedAnalysisMovement(Base):
    """Classified, net ERP movement published by a calculation run."""

    __tablename__ = "derived_analysis_movements"
    __table_args__ = (
        Index("ix_analysis_movements_run_date", "calculation_run_id", "movement_date"),
        Index("ix_analysis_movements_run_family", "calculation_run_id", "family"),
        Index("ix_analysis_movements_run_system", "calculation_run_id", "system"),
        Index("ix_analysis_movements_run_component", "calculation_run_id", "component"),
        Index("ix_analysis_movements_run_padron", "calculation_run_id", "padron"),
    )

    id: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True, autoincrement=True)
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    movement_date: Mapped[date] = mapped_column(Date, nullable=False)
    movement_month: Mapped[str] = mapped_column(String(7), nullable=False)
    work_order: Mapped[str] = mapped_column(String(100), nullable=False)
    padron: Mapped[str] = mapped_column(String(50), nullable=False)
    family: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    unit: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    condition: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    movement_count: Mapped[int] = mapped_column(Integer, nullable=False)
    component: Mapped[str] = mapped_column(String(300), nullable=False)
    system: Mapped[str] = mapped_column(String(300), nullable=False)
    frequency_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    reference_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    currency: Mapped[str] = mapped_column(String(20), nullable=False)
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    odometer_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))


class DerivedHistoricalLifeSnapshot(Base):
    """Exact historical statistics for every selectable component scope."""

    __tablename__ = "derived_historical_life_snapshots"
    __table_args__ = (
        UniqueConstraint("calculation_run_id", "component", "system"),
        Index("ix_historical_snapshots_batch", "batch_id"),
    )

    id: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True, autoincrement=True)
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    component: Mapped[str] = mapped_column(String(300), nullable=False)
    system: Mapped[str] = mapped_column(String(300), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON_DOCUMENT, nullable=False)


class DerivedHistoricalLifeInterval(Base):
    """Completed consecutive ERP intervals, including excluded evidence."""

    __tablename__ = "derived_historical_life_intervals"
    __table_args__ = (
        Index(
            "ix_historical_intervals_scope", "calculation_run_id", "component", "system", "end_date"
        ),
        Index("ix_historical_intervals_batch", "batch_id"),
    )

    id: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True, autoincrement=True)
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    component: Mapped[str] = mapped_column(String(300), nullable=False)
    system: Mapped[str] = mapped_column(String(300), nullable=False)
    padron: Mapped[str] = mapped_column(String(50), nullable=False)
    family: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(200), nullable=False)
    condition: Mapped[str] = mapped_column(String(30), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    end_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    distance_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    issue: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON_DOCUMENT, nullable=False)


class DerivedRepeatedOutputCase(Base):
    """One published repeated-output, quota or data-quality episode."""

    __tablename__ = "derived_repeated_output_cases"
    __table_args__ = (
        UniqueConstraint("calculation_run_id", "case_key"),
        Index("ix_repeated_output_cases_run_type", "calculation_run_id", "case_type"),
        Index("ix_repeated_output_cases_run_date", "calculation_run_id", "end_date"),
        Index("ix_repeated_output_cases_run_padron", "calculation_run_id", "padron"),
        Index("ix_repeated_output_cases_run_component", "calculation_run_id", "component"),
    )

    id: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True, autoincrement=True)
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    case_key: Mapped[str] = mapped_column(String(1000), nullable=False)
    case_type: Mapped[str] = mapped_column(String(50), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(100), nullable=False)
    severity: Mapped[str] = mapped_column(String(30), nullable=False)
    padron: Mapped[str] = mapped_column(String(50), nullable=False)
    family: Mapped[str] = mapped_column(String(200), nullable=False)
    component: Mapped[str] = mapped_column(String(300), nullable=False)
    system: Mapped[str] = mapped_column(String(300), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    end_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    quantity_total: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    unit: Mapped[str] = mapped_column(String(50), nullable=False)
    event_count: Mapped[int] = mapped_column(Integer, nullable=False)
    codes: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, nullable=False)
    median_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    median_scope: Mapped[str] = mapped_column(String(30), nullable=False)
    median_sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    days_between: Mapped[int | None] = mapped_column(Integer)
    km_between: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    frequency_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    life_percent: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    quota_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    tolerance_percent: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    effective_limit: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    window_km: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    excess_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    usage_percent: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    incomplete: Mapped[bool] = mapped_column(Boolean, nullable=False)
    issues: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, nullable=False)
    events: Mapped[list[dict[str, Any]]] = mapped_column(JSON_DOCUMENT, nullable=False)


class AlertCase(Base):
    __tablename__ = "alert_cases"
    __table_args__ = (
        Index("ix_alert_cases_padron", "padron"),
        UniqueConstraint("logical_key", "episode", name="uq_alert_case_episode"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    padron: Mapped[str] = mapped_column(String(50), nullable=False)
    alert_code: Mapped[str] = mapped_column(String(100), nullable=False)
    source_key: Mapped[str] = mapped_column(String(300), nullable=False, unique=True)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    kind: Mapped[str | None] = mapped_column(String(30), index=True)
    subject_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("operation_compatibility_subjects.id"), index=True
    )
    logical_key: Mapped[str | None] = mapped_column(String(64), index=True)
    episode: Mapped[int | None] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class DerivedAlertOccurrence(Base):
    __tablename__ = "derived_alert_occurrences"
    __table_args__ = (
        UniqueConstraint("calculation_run_id", "alert_case_id"),
        Index("ix_alert_occurrences_run", "calculation_run_id"),
        Index(
            "ix_alert_occurrences_condition", "calculation_run_id", "condition_state", "event_date"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id", ondelete="CASCADE"), nullable=False
    )
    alert_case_id: Mapped[UUID] = mapped_column(
        ForeignKey("alert_cases.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text)
    severity: Mapped[str | None] = mapped_column(String(30))
    condition_state: Mapped[str | None] = mapped_column(String(30))
    family: Mapped[str | None] = mapped_column(String(200))
    event_date: Mapped[date | None] = mapped_column(Date)
    magnitude: Mapped[Decimal | None] = mapped_column(Numeric(24, 6))
    search_text: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict | None] = mapped_column(JSON_DOCUMENT)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AlertAction(Base):
    __tablename__ = "operation_alert_actions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'reviewed', 'in_progress', 'resolved', 'dismissed')",
            name="ck_operation_alert_action_status",
        ),
        CheckConstraint(
            "status <> 'dismissed' OR dismissal_reason IS NOT NULL",
            name="ck_operation_alert_dismissal_reason",
        ),
        Index("ix_operation_alert_actions_alert_date", "alert_case_id", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    alert_case_id: Mapped[UUID] = mapped_column(
        ForeignKey("alert_cases.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    dismissal_reason: Mapped[str | None] = mapped_column(Text)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RecalculationJob(Base):
    __tablename__ = "recalculation_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')",
            name="ck_recalculation_jobs_status",
        ),
        Index("ix_recalculation_jobs_status_requested", "status", "requested_at"),
        Index(
            "uq_recalculation_pending_key",
            "coalesce_key",
            unique=True,
            postgresql_where=text("status = 'pending' AND coalesce_key IS NOT NULL"),
            sqlite_where=text("status = 'pending' AND coalesce_key IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    job_type: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    trigger_entity_type: Mapped[str | None] = mapped_column(String(100))
    trigger_entity_id: Mapped[str | None] = mapped_column(String(100))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)
    coalesce_key: Mapped[str | None] = mapped_column(String(200))
    target_mode: Mapped[str] = mapped_column(String(20), nullable=False, server_default="live")
    requested_batch_id: Mapped[UUID | None] = mapped_column(ForeignKey("import_batches.id"))
    effective_batch_id: Mapped[UUID | None] = mapped_column(ForeignKey("import_batches.id"))
    not_before: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    calculation_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("calculation_runs.id"))


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_entity", "entity_type", "entity_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    previous_values: Mapped[dict[str, Any] | None] = mapped_column(JSON_DOCUMENT)
    new_values: Mapped[dict[str, Any] | None] = mapped_column(JSON_DOCUMENT)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DerivedAnalysisSite(Base):
    """Net contributions by historical site; parent operational identity is unchanged."""

    __tablename__ = "derived_analysis_sites"
    __table_args__ = (
        UniqueConstraint("movement_id", "site"),
        Index("ix_analysis_sites_run_site", "calculation_run_id", "site", "movement_id"),
    )
    id: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True, autoincrement=True)
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id", ondelete="CASCADE"), nullable=False
    )
    movement_id: Mapped[int] = mapped_column(
        ForeignKey("derived_analysis_movements.id", ondelete="CASCADE"), nullable=False
    )
    site: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    movement_count: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    source_rows: Mapped[list[dict[str, Any]]] = mapped_column(JSON_DOCUMENT, nullable=False)


class DerivedSiteMembership(Base):
    """Participation of sites in an immutable composite observation."""

    __tablename__ = "derived_site_memberships"
    __table_args__ = (
        UniqueConstraint("calculation_run_id", "domain", "identity", "site"),
        Index("ix_site_memberships_lookup", "calculation_run_id", "domain", "site", "identity"),
    )
    id: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True, autoincrement=True)
    calculation_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("calculation_runs.id", ondelete="CASCADE"), nullable=False
    )
    domain: Mapped[str] = mapped_column(String(30), nullable=False)
    identity: Mapped[str] = mapped_column(String(100), nullable=False)
    site: Mapped[str] = mapped_column(Text, nullable=False)
