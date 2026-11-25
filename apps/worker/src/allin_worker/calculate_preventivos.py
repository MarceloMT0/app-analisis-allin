from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import asdict, replace
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import UUID

from allin_contracts import VehicleComponentSheetRead
from allin_contracts.historical_life import HistoricalLifeSummaryRead
from allin_contracts.maintenance_package import MaintenancePackageRead
from allin_core import (
    AnalysisMovement,
    MaintenanceEvent,
    PreventiveIssue,
    PreventiveStatus,
    apply_component_overrides,
    build_preventive_plan,
    build_preventive_projection,
    build_vehicle_component_sheet,
    calculate_preventive_status,
    component_upcoming_threshold,
    infer_plan_component_frequencies,
    latest_reliable_source_date,
    normalize_identifier,
    parse_excel_date,
    preventive_cutoff_date,
)
from allin_core import (
    ComponentClassificationOverride as CoreComponentClassification,
)
from allin_core import (
    ComponentCodeFamilies as CoreComponentCodeFamilies,
)
from allin_core import (
    ComponentFrequencyOverride as CoreComponentFrequency,
)
from allin_core import (
    IndependentComponentPolicy as CoreIndependentComponentPolicy,
)
from allin_core import IndependentFrequencyRule as CoreIndependentFrequencyRule
from allin_core import OutputQuotaPolicy as CoreOutputQuotaPolicy
from allin_core import (
    PlanSequenceOverride as CorePlanSequenceOverride,
)
from allin_core.component_progress import (
    RecordedComponentChange,
    apply_change_minimums_to_context,
    cumulative_readings,
    enrich_package,
)
from allin_core.component_tracking import component_scope, tracked_scopes
from allin_core.historical_demand import RULES_VERSION as HISTORY_DEMAND_VERSION
from allin_core.historical_demand import demand_projection
from allin_core.historical_life import (
    HISTORICAL_LIFE_VERSION,
    historical_minimum_intervals,
    prepare_historical_life_inputs,
)
from allin_core.maintenance_package import (
    PlanSourceRow,
    build_package_catalog,
    next_maintenance_package,
)
from allin_core.preventive_status import normalize_family
from allin_core.vehicle_sheet import update_vehicle_sheet_tracking
from allin_imports.source_specs import PREVENTIVOS_SOURCE_SPECS
from allin_persistence import (
    Actor,
    AlertCase,
    AuditEvent,
    CalculationRun,
    ComponentClassificationOverride,
    ComponentFrequencyOverride,
    DerivedAlertOccurrence,
    DerivedHistoricalLifeSnapshot,
    DerivedPreventiveStatus,
    DerivedProjectionSnapshot,
    ImportBatch,
    ImportedMaintenance,
    ImportedSourceRow,
    ImportedVehicle,
    ImportFile,
    IndependentComponentPolicy,
    MaintenanceExecutionItem,
    MaintenanceRecord,
    PlanSequenceIntervalOverride,
    RecalculationJob,
    RepeatedOutputQuotaPolicy,
    build_engine,
    build_session_factory,
)
from allin_persistence.component_workspace import operational_frequencies, workspace_consumption
from pydantic import BaseModel
from sqlalchemy import func, insert, or_, select, text
from sqlalchemy.orm import Session

from allin_worker.analysis_artifacts import AnalysisArtifacts
from allin_worker.analysis_incremental import reconcile_analysis
from allin_worker.compatibility import CompatibilityResult, calculate_compatibility
from allin_worker.event_artifacts import EventArtifacts
from allin_worker.event_context import build_scoped_context
from allin_worker.order_reconciliation import OrderReconciliation
from allin_worker.phase_cache import timed_phase
from allin_worker.replacement_choices import ReplacementChoices
from allin_worker.vehicle_sales import prepare_vehicle_sales

calculate_preventive_status = timed_phase("state")(calculate_preventive_status)
apply_component_overrides = timed_phase("normalization")(apply_component_overrides)
enrich_package = timed_phase("packages")(enrich_package)
build_vehicle_component_sheet = timed_phase("vehicle_sheets")(build_vehicle_component_sheet)


CALCULATION_TYPE = "preventive_status"
RULES_VERSION = "preventive-status-v4"
INSERT_CHUNK_SIZE = 500
LOCAL_ACTOR_ID = UUID("00000000-0000-0000-0000-000000000001")


class PreventiveCalculationResult(BaseModel):
    calculation_run_id: UUID
    batch_id: UUID
    status: str
    vehicle_count: int
    alert_count: int


def _seed_current_plan_frequencies(
    session: Session,
    plan_rows: list[PlanSourceRow],
    master_rows: list[PlanSourceRow],
    classifications: list[CoreComponentClassification],
) -> int:
    """Initialize one operational frequency per unambiguous component/family.

    Existing values are never replaced by a later Excel import. From the first
    seed onward, edits in the app own the current value and AuditEvent preserves
    its history.
    """

    actor = session.get(Actor, LOCAL_ACTOR_ID)
    if actor is None:
        actor = Actor(id=LOCAL_ACTOR_ID, display_name="Administrador local")
        session.add(actor)
        session.flush()

    existing = {
        (normalize_identifier(row.component), normalize_family(row.family)): row
        for row in session.scalars(select(ComponentFrequencyOverride))
    }
    seeded = 0
    for candidate in infer_plan_component_frequencies(
        plan_rows,
        master_rows,
        classifications,
    ):
        key = (
            normalize_identifier(candidate.component),
            normalize_family(candidate.family),
        )
        record = existing.get(key)
        previous = None
        if record is None:
            record = ComponentFrequencyOverride(
                component=candidate.component,
                family=candidate.family,
                frequency_km=Decimal(str(candidate.frequency_km)),
                reason="Valor inicial importado del plan.",
                is_active=True,
                created_by=actor.id,
                updated_by=actor.id,
            )
            session.add(record)
            action = "frequency_seeded"
        elif record.is_active:
            continue
        else:
            previous = {
                "frequency_km": float(record.frequency_km),
                "active": record.is_active,
                "version": record.version,
            }
            record.frequency_km = Decimal(str(candidate.frequency_km))
            record.reason = "Valor inicial importado del plan."
            record.is_active = True
            record.version += 1
            record.updated_by = actor.id
            action = "frequency_reinitialized"
        session.flush()
        snapshot = {
            "id": str(record.id),
            "component": record.component,
            "family": record.family,
            "frequency_km": float(record.frequency_km),
            "reason": record.reason,
            "active": record.is_active,
            "version": record.version,
        }
        session.add(
            AuditEvent(
                actor_id=actor.id,
                entity_type="component_frequency",
                entity_id=str(record.id),
                action=action,
                previous_values=previous,
                new_values=snapshot,
            )
        )
        existing[key] = record
        seeded += 1
    return seeded


def _latest_published_batch(session: Session) -> ImportBatch:
    batch = session.scalar(
        select(ImportBatch)
        .where(ImportBatch.status == "published")
        .order_by(ImportBatch.published_at.desc())
        .limit(1)
    )
    if batch is None:
        raise ValueError("No existe un lote publicado para calcular Preventivos.")
    return batch


@timed_phase("source_reads")
def _source_rows(session: Session, batch_id: UUID, alias: str) -> list[dict[str, Any]]:
    return list(
        session.scalars(
            select(ImportedSourceRow.payload)
            .where(
                ImportedSourceRow.batch_id == batch_id,
                ImportedSourceRow.source_alias == alias,
            )
            .order_by(ImportedSourceRow.source_row_number)
        )
    )


@timed_phase("source_reads")
def _package_rows(session: Session, batch_id: UUID, alias: str) -> list[PlanSourceRow]:
    return [
        PlanSourceRow(row_number, payload)
        for row_number, payload in session.execute(
            select(ImportedSourceRow.source_row_number, ImportedSourceRow.payload)
            .where(ImportedSourceRow.batch_id == batch_id, ImportedSourceRow.source_alias == alias)
            .order_by(ImportedSourceRow.source_row_number)
        )
    ]


@timed_phase("source_reads")
def _maintenance_by_padron(
    session: Session,
    batch_id: UUID,
    operations_cutoff_at: datetime,
) -> dict[str, list[MaintenanceEvent]]:
    events: dict[str, list[MaintenanceEvent]] = defaultdict(list)
    imported = session.execute(
        select(
            ImportedMaintenance.padron,
            ImportedMaintenance.performed_on,
            ImportedMaintenance.maintenance_type,
            ImportedMaintenance.work_order,
            ImportedMaintenance.source_row_number,
        ).where(ImportedMaintenance.batch_id == batch_id)
    )
    for padron, performed_on, maintenance_type, work_order, source_order in imported:
        events[padron].append(
            MaintenanceEvent(
                performed_on=performed_on,
                maintenance_type=maintenance_type,
                work_order=work_order,
                source="excel",
                source_order=source_order,
            )
        )

    operational = session.execute(
        select(
            MaintenanceRecord.padron,
            MaintenanceRecord.performed_on,
            MaintenanceRecord.maintenance_type,
            MaintenanceRecord.work_order,
            MaintenanceRecord.odometer_km,
            MaintenanceRecord.created_at,
        ).where(
            MaintenanceRecord.status == "confirmed",
            MaintenanceRecord.updated_at <= operations_cutoff_at,
        )
    )
    for padron, performed_on, maintenance_type, work_order, odometer_km, created_at in operational:
        events[padron].append(
            MaintenanceEvent(
                performed_on=performed_on,
                maintenance_type=maintenance_type,
                work_order=work_order,
                source="app",
                source_order=int(created_at.timestamp() * 1_000_000),
                odometer_km=float(odometer_km) if odometer_km is not None else None,
            )
        )
    return events


@timed_phase("source_reads")
def _recorded_component_changes(
    session: Session, operations_cutoff_at: datetime
) -> list[RecordedComponentChange]:
    rows = session.execute(
        select(MaintenanceRecord, MaintenanceExecutionItem)
        .join(
            MaintenanceExecutionItem,
            MaintenanceExecutionItem.maintenance_record_id == MaintenanceRecord.id,
        )
        .where(
            MaintenanceRecord.status == "confirmed",
            MaintenanceRecord.updated_at <= operations_cutoff_at,
            MaintenanceExecutionItem.completed.is_(True),
            MaintenanceExecutionItem.item_kind == "change",
        )
    )
    return [
        RecordedComponentChange(
            maintenance_record_id=str(record.id),
            plan_source_row=item.plan_source_row,
            padron=record.padron,
            performed_on=record.performed_on,
            work_order=record.work_order,
            odometer_km=(float(record.odometer_km) if record.odometer_km is not None else None),
            code=item.code,
            component=item.component,
            system=item.system,
            quantity=float(item.quantity) if item.quantity is not None else None,
            unit=item.unit,
        )
        for record, item in rows
    ]


def _decimal(value: float | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(round(value, 3)))


def _status_row(
    result: PreventiveStatus,
    run_id: UUID,
    batch_id: UUID,
) -> dict[str, Any]:
    return {
        "calculation_run_id": run_id,
        "batch_id": batch_id,
        "padron": result.padron,
        "family": result.family,
        "operational_status": result.operational_status,
        "current_odometer_km": _decimal(result.current_odometer_km),
        "last_odometer_date": result.last_odometer_date,
        "last_maintenance_type": result.last_maintenance_type,
        "last_maintenance_date": result.last_maintenance_date,
        "last_work_order": result.last_work_order,
        "last_maintenance_source": result.last_maintenance_source,
        "last_maintenance_odometer_km": _decimal(result.last_maintenance_odometer_km),
        "odometer_anchor_date": result.odometer_anchor_date,
        "odometer_anchor_source": result.odometer_anchor_source,
        "next_maintenance_type": result.next_maintenance_type,
        "interval_km": _decimal(result.interval_km),
        "target_odometer_km": _decimal(result.target_odometer_km),
        "remaining_km": _decimal(result.remaining_km),
        "base_state": result.base_state,
        "display_state": result.display_state,
        "crossing_date": result.crossing_date,
        "issues": [
            {"code": issue.code, "message": issue.message, "severity": issue.severity}
            for issue in result.issues
        ],
    }


def _analysis_row(
    movement: AnalysisMovement,
    run_id: UUID,
    batch_id: UUID,
) -> dict[str, Any]:
    def decimal(value: float | None, places: int = 6) -> Decimal | None:
        if value is None:
            return None
        return Decimal(str(round(value, places)))

    return {
        "calculation_run_id": run_id,
        "batch_id": batch_id,
        "movement_date": movement.movement_date,
        "movement_month": movement.movement_month,
        "work_order": movement.work_order,
        "padron": movement.padron,
        "family": movement.family,
        "code": movement.code,
        "description": movement.description,
        "quantity": decimal(movement.quantity),
        "unit": movement.unit,
        "condition": movement.condition,
        "movement_count": movement.movement_count,
        "component": movement.component,
        "system": movement.system,
        "frequency_km": decimal(movement.frequency_km, 3),
        "reference_price": decimal(movement.reference_price),
        "currency": movement.currency,
        "estimated_cost": decimal(movement.estimated_cost),
        "odometer_km": decimal(movement.odometer_km, 3),
    }


def _repeated_case_row(case, run_id: UUID, batch_id: UUID) -> dict[str, Any]:
    def decimal(value: float | None, places: int = 6) -> Decimal | None:
        if value is None:
            return None
        return Decimal(str(round(value, places)))

    return {
        "calculation_run_id": run_id,
        "batch_id": batch_id,
        "case_key": case.case_key,
        "case_type": case.case_type,
        "reason_code": case.reason_code,
        "severity": case.severity,
        "padron": case.padron,
        "family": case.family,
        "component": case.component,
        "system": case.system,
        "start_date": case.start_date,
        "end_date": case.end_date,
        "start_km": decimal(case.start_km, 3),
        "end_km": decimal(case.end_km, 3),
        "quantity_total": decimal(case.quantity_total),
        "unit": case.unit,
        "event_count": case.event_count,
        "codes": list(case.codes),
        "median_quantity": decimal(case.median_quantity),
        "median_scope": case.median_scope,
        "median_sample_count": case.median_sample_count,
        "days_between": case.days_between,
        "km_between": decimal(case.km_between, 3),
        "frequency_km": decimal(case.frequency_km, 3),
        "life_percent": decimal(case.life_percent, 4),
        "quota_quantity": decimal(case.quota_quantity),
        "tolerance_percent": decimal(case.tolerance_percent, 4),
        "effective_limit": decimal(case.effective_limit),
        "window_km": decimal(case.window_km, 3),
        "excess_quantity": decimal(case.excess_quantity),
        "usage_percent": decimal(case.usage_percent, 4),
        "incomplete": case.incomplete,
        "issues": list(case.issues),
        "events": [
            {
                "date": event.movement_date.isoformat(),
                "work_order": event.work_order,
                "padron": event.padron,
                "family": event.family,
                "component": event.component,
                "system": event.system,
                "codes": list(event.codes),
                "descriptions": list(event.descriptions),
                "quantity": event.quantity,
                "unit": event.unit,
                "odometer_km": event.odometer_km,
                "frequency_km": event.frequency_km,
                "condition": event.condition,
            }
            for event in case.events
        ],
    }


def _status_alerts(result: PreventiveStatus) -> list[PreventiveIssue]:
    alerts = list(result.issues)
    if result.display_state.startswith("Vencido"):
        alerts.append(
            PreventiveIssue(
                code="MP_VENCIDO",
                message=f"El {result.next_maintenance_type} ya supero su kilometraje objetivo.",
                severity="high",
            )
        )
    elif result.display_state.startswith("Corresponde"):
        alerts.append(
            PreventiveIssue(
                code="MP_CORRESPONDE",
                message=f"El {result.next_maintenance_type} corresponde en el kilometraje actual.",
                severity="medium",
            )
        )
    elif result.display_state.startswith("Proximo"):
        alerts.append(
            PreventiveIssue(
                code="MP_PROXIMO",
                message=f"El {result.next_maintenance_type} esta proximo.",
                severity="low",
            )
        )
    return alerts


def _publish_alerts(
    session: Session,
    run_id: UUID,
    results: list[PreventiveStatus],
) -> int:
    existing_cases = {alert.source_key: alert for alert in session.scalars(select(AlertCase)).all()}
    count = 0
    for result in results:
        if normalize_identifier(result.operational_status).upper() != "OPERATIVO":
            continue
        for issue in _status_alerts(result):
            source_key = f"preventive:{result.padron}:{issue.code}"
            alert_case = existing_cases.get(source_key)
            if alert_case is None:
                alert_case = AlertCase(
                    padron=result.padron,
                    alert_code=issue.code,
                    source_key=source_key,
                )
                session.add(alert_case)
                session.flush()
                existing_cases[source_key] = alert_case
            session.add(
                DerivedAlertOccurrence(
                    calculation_run_id=run_id,
                    alert_case_id=alert_case.id,
                    title=issue.code.replace("_", " ").title(),
                    detail=issue.message,
                    severity=issue.severity,
                )
            )
            count += 1
    return count


def calculate_preventivos(
    database_url: str, batch_id: UUID | None = None, *, force_full: bool = False
) -> PreventiveCalculationResult:
    engine = build_engine(database_url)
    session_factory = build_session_factory(engine)
    operations_cutoff_at = datetime.now(UTC)

    with session_factory() as session:
        batch = session.get(ImportBatch, batch_id) if batch_id else _latest_published_batch(session)
        if batch is None or batch.status not in {"published", "staged"}:
            raise ValueError("El lote solicitado no existe o no esta publicado.")
        run = CalculationRun(
            batch_id=batch.id,
            calculation_type=CALCULATION_TYPE,
            status="calculating",
            rules_version=RULES_VERSION,
            operations_cutoff_at=operations_cutoff_at,
        )
        session.add(run)
        session.commit()

        try:
            import hashlib

            from allin_persistence import Base
            from allin_persistence.compatibility import json_safe
            from allin_persistence.performance_models import CalculationInputSnapshot

            from allin_worker.phase_cache import CachedPhases, canonical, rules_fingerprint

            if engine.dialect.name == "postgresql":
                session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            # First read fixes the MVCC snapshot before assigning the operational cutoff.
            from allin_persistence.revisions import revision_key

            revisions = revision_key(
                session,
                (
                    "catalog",
                    "classification",
                    "frequency",
                    "compatibility",
                    "technical",
                    "keywords",
                    "minimum_quantity",
                    "plan",
                    "maintenance",
                    "consumption",
                    "tracking",
                ),
            )
            operations_cutoff_at = datetime.now(UTC)
            if engine.dialect.name == "postgresql":
                # Committed rows can be stamped by either clock. The MVCC snapshot
                # already fixes visibility, even if PostgreSQL is slightly ahead.
                operations_cutoff_at = max(
                    operations_cutoff_at, session.scalar(select(func.clock_timestamp()))
                )
            run.operations_cutoff_at = operations_cutoff_at
            frozen_operations = {}
            for table in Base.metadata.sorted_tables:
                if (
                    table.name.startswith("operation_")
                    and table.name != "operation_domain_revisions"
                ):
                    frozen_operations[table.name] = [
                        json_safe(dict(row))
                        for row in session.execute(
                            select(table).order_by(*table.primary_key.columns)
                        ).mappings()
                    ]
            input_data = {
                "batch_id": str(batch.id),
                "rules": rules_fingerprint(),
                "revisions": revisions,
                "operations": frozen_operations,
                "operations_cutoff_at": operations_cutoff_at.isoformat(),
            }
            operation_subjects = {
                str(row["id"]): (row["component"], row["system"])
                for row in frozen_operations.get("operation_compatibility_subjects", [])
            }
            ficha_tracking = {
                operation_subjects[str(row["subject_id"])]: row["ficha_tracking"]
                for row in frozen_operations.get("operation_component_workspace", [])
                if row.get("ficha_tracking") is not None
                and str(row["subject_id"]) in operation_subjects
            }
            session.add(
                CalculationInputSnapshot(
                    calculation_run_id=run.id,
                    signature=hashlib.sha256(canonical(input_data)).hexdigest(),
                    payload=json_safe(input_data),
                )
            )
            phases = CachedPhases(session, run, force=force_full)

            def load_order_index():
                from allin_imports.prepared_rows import read_source_index

                entry = batch.manifest.get("review_indexes", {}).get("Salidas")
                if entry is None:
                    return {}
                spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Salidas")
                return read_source_index(Path(batch.source_path), spec, *entry).get("scopes", {})

            reconciliation = OrderReconciliation(phases, load_order_index)
            sequence_overrides = tuple(
                CorePlanSequenceOverride(
                    family=row.family,
                    current_maintenance=row.current_maintenance,
                    next_maintenance=row.next_maintenance,
                    interval_km=float(row.interval_km),
                    version=row.version,
                )
                for row in session.scalars(
                    select(PlanSequenceIntervalOverride)
                    .where(PlanSequenceIntervalOverride.is_active.is_(True))
                    .order_by(
                        PlanSequenceIntervalOverride.family,
                        PlanSequenceIntervalOverride.current_maintenance,
                        PlanSequenceIntervalOverride.next_maintenance,
                    )
                )
            )
            plan = build_preventive_plan(
                _source_rows(session, batch.id, "PlanSecuencia"),
                _source_rows(session, batch.id, "PlanEspeciales"),
                sequence_overrides,
            )
            parameter_rows = _source_rows(session, batch.id, "Parametros")
            requested_cutoff = preventive_cutoff_date(parameter_rows, today=date.today())
            maintenance_events = _maintenance_by_padron(
                session,
                batch.id,
                operations_cutoff_at,
            )
            vehicles = session.scalars(
                select(ImportedVehicle)
                .where(ImportedVehicle.batch_id == batch.id)
                .order_by(ImportedVehicle.padron)
            ).all()
            from allin_core.source_fingerprints import VERSION as SOURCE_VERSION
            from allin_core.source_fingerprints import digest_sale, odometer_digest
            from allin_persistence.odometer import read_odometer_batch

            sales_rows = None
            readings = None
            reading_counts = None

            def get_sales():
                nonlocal sales_rows
                if sales_rows is None:
                    sales_rows = _package_rows(session, batch.id, "Salidas")
                return sales_rows

            def get_readings():
                nonlocal readings, reading_counts
                if readings is None:
                    readings, reading_counts = timed_phase("read_odometer")(read_odometer_batch)(
                        session, batch.id, (vehicle.padron for vehicle in vehicles)
                    )
                return readings

            source_manifest = batch.manifest.get("calculation_sources", {})
            erp_manifest = batch.manifest.get("erp_sources", {})
            prepared = source_manifest.get("version") == SOURCE_VERSION and not force_full
            erp_prepared = erp_manifest.get("source_version") == SOURCE_VERSION and not force_full
            if prepared:
                km_signatures = source_manifest["km_padrones"]
                odometer_date_counts = {
                    date.fromisoformat(day): count
                    for day, count in source_manifest["km_dates"].items()
                }
            else:
                km_signatures = {
                    padron: odometer_digest(
                        (r.reading_date, r.distance_km, r.source_order) for r in rows
                    )
                    for padron, rows in get_readings().items()
                }
                odometer_date_counts = reading_counts

            if prepared or erp_prepared:
                source = source_manifest if prepared else erp_manifest
                sales_signature = source["erp_digest" if prepared else "digest"]
                operative_sales = source[
                    "erp_operational_digest" if prepared else "operational_digest"
                ]
                output_date_counts = {
                    date.fromisoformat(day): count
                    for day, count in source["salidas_dates" if prepared else "dates"].items()
                }
            else:
                output_date_counts = defaultdict(int)
                sales_digest = hashlib.sha256()
                operative_digest = hashlib.sha256()
                for row in get_sales():
                    digest_sale(sales_digest, operative_digest, row.row_number, row.values)
                    movement_date = parse_excel_date(row.values.get("Fecha Movimiento"))
                    if movement_date is not None:
                        output_date_counts[movement_date] += 1
                sales_signature = sales_digest.hexdigest()
                operative_sales = operative_digest.hexdigest()
            if (
                not prepared
                and not force_full
                and (erp_prepared or engine.dialect.name == "postgresql")
            ):
                # Imported source content becomes reusable only with a valid publication.
                batch.manifest = {
                    **batch.manifest,
                    "calculation_sources": {
                        "version": SOURCE_VERSION,
                        "erp_digest": sales_signature,
                        "erp_operational_digest": operative_sales,
                        "km_padrones": km_signatures,
                        "salidas_dates": {
                            day.isoformat(): count for day, count in output_date_counts.items()
                        },
                        "km_dates": {
                            day.isoformat(): count for day, count in odometer_date_counts.items()
                        },
                    },
                }
            if force_full and source_manifest.get("version") == SOURCE_VERSION:
                phases.metrics["verify_source_content"] = {
                    "matches_import": (
                        sales_signature == source_manifest["erp_digest"]
                        and km_signatures == source_manifest["km_padrones"]
                    ),
                }
            reliable_source_date = latest_reliable_source_date(
                output_date_counts,
                odometer_date_counts,
            )
            if reliable_source_date is None:
                raise ValueError(
                    "No hay una fecha común con al menos 20 registros de Salidas y "
                    "Kilometraje; no se puede fijar el corte preventivo."
                )
            cutoff = min(requested_cutoff, reliable_source_date)
            input_data["preventive_cutoff"] = {
                "requested_date": requested_cutoff.isoformat(),
                "latest_reliable_source_date": reliable_source_date.isoformat(),
                "effective_date": cutoff.isoformat(),
                "minimum_records_per_source": 20,
                "outputs_on_source_date": output_date_counts[reliable_source_date],
                "odometer_readings_on_source_date": odometer_date_counts[reliable_source_date],
            }

            state_index = {}
            state_counts = {}

            def build_states():
                previous = phases.previous_payload("state", entry=1) or {}
                rules_hash = hashlib.sha256(
                    canonical((phases.rules("state", build_states), plan, cutoff))
                ).hexdigest()
                kept = 0
                for vehicle in vehicles:
                    identity = vehicle.padron
                    maintenance = maintenance_events.get(identity, [])
                    key = hashlib.sha256(
                        canonical(
                            (
                                rules_hash,
                                km_signatures[identity],
                                maintenance,
                                vehicle.family,
                                vehicle.operational_status,
                            )
                        )
                    ).hexdigest()
                    old = previous.get(identity)
                    if old and old[0] == key:
                        result = old[1]
                        kept += 1
                    else:
                        result = calculate_preventive_status(
                            padron=identity,
                            family=vehicle.family or "",
                            operational_status=vehicle.operational_status or "",
                            readings=get_readings()[identity],
                            maintenance_events=maintenance,
                            plan=plan,
                            cutoff_date=cutoff,
                        )
                    state_index[identity] = key, result
                state_counts.update(conserved=kept, rebuilt=len(state_index) - kept)
                return [result for _, result in state_index.values()], state_index

            results, _ = phases.call(
                "state",
                (
                    km_signatures,
                    plan,
                    maintenance_events,
                    cutoff,
                    [(v.padron, v.family, v.operational_status) for v in vehicles],
                ),
                build_states,
            )
            phases.metrics["state"].update(state_counts)
            if state_counts.get("conserved"):
                phases.metrics["state"].update(status="partial", reason="matching vehicle inputs")
            plan_rows = _package_rows(session, batch.id, "PlanComponentes")
            master_rows = _package_rows(session, batch.id, "Maestro")
            component_classifications = [
                CoreComponentClassification(
                    code=row.code,
                    component=row.component,
                    system=row.system,
                    equivalent_codes=tuple(row.equivalent_codes),
                    version=row.version,
                )
                for row in session.scalars(
                    select(ComponentClassificationOverride)
                    .where(ComponentClassificationOverride.is_active.is_(True))
                    .order_by(ComponentClassificationOverride.code)
                )
            ]
            _seed_current_plan_frequencies(
                session,
                plan_rows,
                master_rows,
                component_classifications,
            )
            from allin_core.component_plan import (
                ComponentPlanSetting,
                apply_component_plan_settings,
            )

            plan_rows = apply_component_plan_settings(
                plan_rows,
                master_rows,
                component_classifications,
                (
                    ComponentPlanSetting(
                        row["id"],
                        *operation_subjects[str(row["subject_id"])],
                        row["family"],
                        row["maintenance_type"],
                        row["mode"],
                        row["items"],
                    )
                    for row in frozen_operations.get("operation_component_plan_settings", [])
                ),
            )
            component_frequencies = [
                CoreComponentFrequency(
                    component=row.component,
                    family=row.family,
                    frequency_km=float(row.frequency_km),
                    version=row.version,
                )
                for row in session.scalars(
                    select(ComponentFrequencyOverride)
                    .where(ComponentFrequencyOverride.is_active.is_(True))
                    .order_by(
                        ComponentFrequencyOverride.component, ComponentFrequencyOverride.family
                    )
                )
            ]
            independent_policies = [
                CoreIndependentComponentPolicy(
                    component=row.component,
                    default_frequency_km=float(row.default_frequency_km),
                    vary_by_code=row.vary_by_code,
                    vary_by_family=row.vary_by_family,
                    restrict_codes_by_family=row.restrict_codes_by_family,
                    frequency_rules=tuple(
                        CoreIndependentFrequencyRule(
                            code=value.get("code", ""),
                            family=value.get("family", ""),
                            frequency_km=float(value["frequency_km"]),
                        )
                        for value in row.frequency_rules
                    ),
                    code_families=tuple(
                        CoreComponentCodeFamilies(
                            code=value["code"],
                            families=tuple(value.get("families", [])),
                        )
                        for value in row.code_families
                    ),
                    version=row.version,
                )
                for row in session.scalars(
                    select(IndependentComponentPolicy).where(
                        IndependentComponentPolicy.is_active.is_(True)
                    )
                )
            ]
            plan_rows, master_rows = apply_component_overrides(
                plan_rows,
                master_rows,
                component_classifications,
                component_frequencies,
                require_current_frequencies=True,
            )
            from allin_core.component_management import apply_code_activity
            from allin_core.minimum_change import apply_component_minimums
            from allin_persistence.code_activity import inactive_codes
            from allin_persistence.compatibility import declarations as compatibility_declarations
            from allin_persistence.compatibility import effective_catalog
            from allin_persistence.compatibility import profiles as compatibility_profiles

            operational_catalog = effective_catalog(session, batch.id)
            inactive = inactive_codes(session)
            # Activo en Ficha controls component tracking, never code lifecycle.
            inactive_codes_for_projection = inactive
            compatibility_catalog = {
                item.code: item
                for item in apply_code_activity(
                    list(operational_catalog.values()),
                    {code: (False, 0) for code in inactive_codes_for_projection},
                )
            }
            # Freeze the target profiles and effective inherited/variant rules in the
            # same calculation transaction; projection never consults a newer run.
            technical_profiles_for_projection = compatibility_profiles(session, batch.id)
            compatibility_policies = compatibility_declarations(
                session, batch.id, catalog=operational_catalog
            )
            input_data["projection_selection_inputs"] = {
                "catalog": compatibility_catalog,
                "technical_profiles": technical_profiles_for_projection,
                "policies": compatibility_policies,
            }
            configured_minimums = {
                operation_subjects[str(row["subject_id"])]: row["default_quantity"]
                for row in frozen_operations.get("operation_component_minimum_settings", [])
                if row["default_quantity"] is not None
                and str(row["subject_id"]) in operation_subjects
            }
            change_master_rows = apply_component_minimums(master_rows, configured_minimums)
            catalog = build_package_catalog(plan_rows, change_master_rows)
            consumption_defaults = workspace_consumption(session, operations_cutoff_at)
            family_quota_rows = select(RepeatedOutputQuotaPolicy).where(
                RepeatedOutputQuotaPolicy.is_active.is_(True),
                RepeatedOutputQuotaPolicy.updated_at <= operations_cutoff_at,
            )
            if consumption_defaults:
                family_quota_rows = family_quota_rows.where(
                    RepeatedOutputQuotaPolicy.component.not_in(list(consumption_defaults))
                )
            output_quota_policies = [
                CoreOutputQuotaPolicy(
                    component=row.component,
                    family=row.family,
                    policy_type=row.policy_type,
                    unit=row.unit,
                    quota_quantity=(
                        float(row.quota_quantity) if row.quota_quantity is not None else None
                    ),
                    window_km=float(row.window_km),
                    tolerance_percent=float(row.tolerance_percent),
                    minimum_samples=row.minimum_samples,
                    version=row.version,
                )
                for row in session.scalars(family_quota_rows)
            ]
            for component, policy in consumption_defaults.items():
                if policy["policy_type"] == "pieces":
                    continue
                for family in sorted({v.family for v in vehicles if v.family}):
                    output_quota_policies.append(
                        CoreOutputQuotaPolicy(
                            component=component,
                            family=family,
                            convert_volume_units=policy["policy_type"] == "liquid",
                            **{
                                key: value
                                for key, value in policy.items()
                                if key
                                in {
                                    "policy_type",
                                    "unit",
                                    "quota_quantity",
                                    "window_km",
                                    "tolerance_percent",
                                    "minimum_samples",
                                    "version",
                                }
                            },
                        )
                    )
            recorded_changes = _recorded_component_changes(session, operations_cutoff_at)
            fleet_identity = {
                v.padron: [v.padron, v.plate, v.operational_status, v.family] for v in vehicles
            }
            liquid_families = {
                (normalize_identifier(p.component).upper(), normalize_family(p.family))
                for p in output_quota_policies
                if p.policy_type == "liquid"
            }
            source_signature = hashlib.sha256(
                canonical((SOURCE_VERSION, sales_signature, km_signatures))
            ).hexdigest()
            input_data["source_signature"] = source_signature
            snapshot = session.get(CalculationInputSnapshot, run.id)
            snapshot.payload = json_safe(input_data)
            snapshot.signature = hashlib.sha256(canonical(input_data)).hexdigest()
            event_source = (
                operative_sales,
                km_signatures,
                plan_rows,
                fleet_identity,
                cutoff,
            )

            def event_inputs(rows):
                return event_source, rows, recorded_changes, independent_policies, liquid_families

            event_counts = {}
            event_archive = EventArtifacts(phases)
            prepared_vehicle_sales = None

            def get_vehicle_sales():
                nonlocal prepared_vehicle_sales
                if prepared_vehicle_sales is None:
                    prepared_vehicle_sales = timed_phase("prepare_vehicle_sales")(
                        prepare_vehicle_sales
                    )(get_sales(), fleet_identity, cutoff)
                return prepared_vehicle_sales

            event_storage = {
                "artifact_value": event_archive.store,
                "artifact_restore": event_archive.restore,
                "artifact_compression": 1,
            }

            def build_events(rows, *, previous_phase="events"):
                return build_scoped_context(
                    phases,
                    plan_rows,
                    rows,
                    get_sales(),
                    fleet_identity,
                    get_readings(),
                    km_signatures,
                    cutoff,
                    recorded_changes,
                    independent_policies,
                    liquid_families,
                    reconciliation.reconcile,
                    event_counts,
                    sales_index=get_vehicle_sales,
                    archive=event_archive,
                    previous_phase=previous_phase,
                )

            def build_effective_events():
                if force_full or not configured_minimums:
                    return build_events(change_master_rows)
                imported_minimum_rows = apply_component_minimums(master_rows, {})
                if change_master_rows == imported_minimum_rows:
                    return build_events(change_master_rows)
                baseline, _, _ = phases.call(
                    "events_base",
                    event_inputs(imported_minimum_rows),
                    build_events,
                    imported_minimum_rows,
                    across_batches=True,
                    rule_functions=(build_scoped_context, EventArtifacts.store),
                    previous_phase="events_base",
                    **event_storage,
                )
                phases.metrics["events_base"].update(event_archive.timings)
                effective = apply_change_minimums_to_context(
                    baseline,
                    plan_rows,
                    imported_minimum_rows,
                    change_master_rows,
                    get_sales(),
                    fleet_identity,
                    get_readings(),
                )
                event_archive.preserve_minimums(
                    phases.metrics["events_base"]["signature"], baseline, effective
                )
                return effective, {}, {}

            component_context, _, _ = phases.call(
                "events",
                event_inputs(change_master_rows),
                build_effective_events,
                rule_functions=(build_events, build_scoped_context, EventArtifacts.store),
                across_batches=True,
                **event_storage,
            )
            phases.metrics["events"].update(event_counts)
            phases.metrics["events"].update(event_archive.timings)
            if event_counts.get("conserved"):
                phases.metrics["events"].update(status="partial", reason="matching vehicle inputs")
            from allin_persistence.compatibility import profiles as technical_profiles

            frequency_profiles = (
                technical_profiles(session, batch.id)
                if any(
                    row.get("frequency_exceptions")
                    for row in frozen_operations.get("operation_component_workspace", [])
                )
                else {}
            )
            current_frequencies = operational_frequencies(
                session,
                batch.id,
                operations_cutoff_at,
                catalog=operational_catalog,
                technical_profiles=frequency_profiles,
            )
            input_data["frequency_profiles"] = frequency_profiles
            input_data["operational_frequencies"] = [
                {"key": list(key) if isinstance(key, tuple) else key, "value": value}
                for key, value in current_frequencies.items()
            ]
            snapshot.payload = json_safe(input_data)
            snapshot.signature = hashlib.sha256(canonical(input_data)).hexdigest()
            interventions = [
                {**r, "odometer_km": float(r["odometer_km"]), "life_km": float(r["life_km"])}
                for r in frozen_operations.get("operation_component_interventions", [])
                if r["is_active"]
            ]
            component_context = replace(
                component_context,
                operational_frequencies=current_frequencies,
                interventions=interventions,
            )

            analysis_counts = {}
            analysis_block_keys = {}
            analysis_archive = AnalysisArtifacts(phases)

            def build_net_movements():
                return reconcile_analysis(
                    phases,
                    plan_rows,
                    master_rows,
                    get_sales(),
                    fleet_identity,
                    component_context.km,
                    cutoff,
                    reconciliation.reconcile,
                    analysis_counts,
                    sales_index=get_vehicle_sales,
                    archive=analysis_archive,
                )

            def calculate_analysis():
                movements, keys = phases.call(
                    "analysis_net",
                    analysis_net_inputs,
                    build_net_movements,
                    artifact_value=analysis_archive.store,
                    artifact_restore=analysis_archive.restore,
                    artifact_compression=1,
                    rule_functions=(cumulative_readings, reconcile_analysis),
                )
                analysis_block_keys.update(keys)
                phases.metrics["analysis_net"].update(analysis_counts)
                phases.metrics["analysis_net"].update(analysis_archive.timings)
                if analysis_counts.get("conserved"):
                    phases.metrics["analysis_net"].update(
                        status="partial", reason="matching movement and mileage inputs"
                    )
                return [
                    replace(m, frequency_km=effective)
                    if (effective := movement_frequency(m)) != m.frequency_km
                    else m
                    for m in movements
                ]

            def movement_frequency(movement):
                override = current_frequencies.get(
                    (movement.padron, movement.code), current_frequencies.get(movement.code)
                )
                return override[0] if override is not None else movement.frequency_km

            from allin_contracts.sites import VERSION as SITE_VERSION
            from allin_core.liquid_consumption import LITERS_PER_GALLON, gallon_factor

            analysis_net_inputs = source_signature, event_source, master_rows, SITE_VERSION
            analysis_net_signature = phases.signature(
                "analysis_net",
                analysis_net_inputs,
                build_net_movements,
                cumulative_readings,
                reconcile_analysis,
            )
            analytical_inputs = hashlib.sha256(
                canonical(
                    (
                        phases.rules(
                            "analysis_net",
                            build_net_movements,
                            cumulative_readings,
                            reconcile_analysis,
                        ),
                        event_source,
                        master_rows,
                    )
                )
            ).hexdigest()
            effective_analysis_frequencies = {
                key: value[0]
                for key, value in current_frequencies.items()
                if isinstance(key, str)
                or key[1] not in current_frequencies
                or current_frequencies[key[1]][0] != value[0]
            }
            analysis_dependencies = analysis_net_signature, effective_analysis_frequencies
            analysis_movements = phases.call(
                "analysis",
                analysis_dependencies,
                calculate_analysis,
                product="analysis",
                reuse_value=None,
                artifact_value=lambda _: None,
                rule_functions=(movement_frequency, _analysis_row),
            )

            def get_analysis_movements():
                nonlocal analysis_movements
                if analysis_movements is None:
                    analysis_movements = calculate_analysis()
                return analysis_movements

            from allin_worker.movement_publication import (
                movement_block_signatures,
                publish_movements,
            )
            from allin_worker.repeated_publication import (
                calculate_repeated_blocks,
                publish_repeated_blocks,
            )

            movement_signatures = movement_block_signatures(
                analysis_movements or (),
                analysis_block_keys,
                effective_analysis_frequencies,
                _analysis_row,
            )

            repeated_policies = [replace(policy, version=None) for policy in output_quota_policies]

            def calculate_repeated():
                return calculate_repeated_blocks(
                    phases,
                    get_analysis_movements(),
                    movement_signatures,
                    output_quota_policies,
                    repeated_policies,
                    _repeated_case_row,
                )

            repeated_blocks = phases.call(
                "repeated",
                (
                    analytical_inputs,
                    effective_analysis_frequencies,
                    repeated_policies,
                ),
                calculate_repeated,
                product="repeated",
                reuse_value=None,
                artifact_value=lambda _: None,
                rule_functions=(calculate_repeated_blocks, _repeated_case_row),
                across_batches=True,
            )
            if repeated_blocks and repeated_blocks.kept:
                phases.metrics["repeated"].update(
                    status="partial",
                    reason="matching vehicle inputs",
                    vehicles_reused=len(repeated_blocks.kept),
                    cases_rebuilt=len(repeated_blocks.cases),
                )
            historical_inputs = timed_phase("historical_inputs")(prepare_historical_life_inputs)(
                component_context,
                fleet_identity,
                output_quota_policies,
                historical_minimum_intervals(parameter_rows),
            )
            from allin_worker.historical_publication import calculate_incremental_history
            from allin_worker.historical_rows import (
                HistoricalPublicationBlocks,
                publish_historical_rows,
            )

            historical_blocks = HistoricalPublicationBlocks()
            historical_intervals, historical_snapshots = calculate_incremental_history(
                phases, historical_inputs, publication_blocks=historical_blocks
            )
            for snapshot in historical_snapshots:
                for summary in snapshot["summaries"]:
                    HistoricalLifeSummaryRead.model_validate(summary)
            if not phases.reused("historical"):
                historical_write_started = perf_counter()
                # The empty identity is a publication marker, including runs with no events.
                session.add(
                    DerivedHistoricalLifeSnapshot(
                        calculation_run_id=run.id,
                        batch_id=batch.id,
                        component="",
                        system="",
                        payload={
                            "rules_version": HISTORICAL_LIFE_VERSION,
                            "cutoff_date": cutoff.isoformat(),
                        },
                    )
                )
                for start in range(0, len(historical_snapshots), INSERT_CHUNK_SIZE):
                    session.execute(
                        insert(DerivedHistoricalLifeSnapshot),
                        [
                            {
                                "calculation_run_id": run.id,
                                "batch_id": batch.id,
                                "component": snapshot["component"],
                                "system": snapshot["system"],
                                "payload": snapshot,
                            }
                            for snapshot in historical_snapshots[start : start + INSERT_CHUNK_SIZE]
                        ],
                    )
                written = publish_historical_rows(
                    session, run, historical_intervals, historical_blocks, INSERT_CHUNK_SIZE
                )
                phases.metrics["write_historical"] = {
                    "ms": (perf_counter() - historical_write_started) * 1000,
                    "summaries": len(historical_snapshots),
                    **written,
                }
            fingerprints = dict(
                session.execute(
                    select(ImportFile.file_name, ImportFile.sha256).where(
                        ImportFile.batch_id == batch.id
                    )
                ).all()
            )
            package_sources = [
                {
                    "file_name": spec.file_name,
                    "table_name": spec.table_name,
                    "sha256": fingerprints.get(spec.file_name),
                }
                for spec in PREVENTIVOS_SOURCE_SPECS
                if spec.alias
                in {"PlanComponentes", "Maestro", "Salidas", "Kilometraje", "Parametros"}
            ]
            sheet_threshold = component_upcoming_threshold(parameter_rows)

            def build_sheet(result, sheet_master, tracking=None):
                sheet = build_vehicle_component_sheet(
                    padron=result.padron,
                    family=result.family,
                    operational_status=result.operational_status,
                    plan_rows=plan_rows,
                    master_rows=sheet_master,
                    context=component_context,
                    upcoming_threshold=sheet_threshold,
                    tracking_overrides=tracking,
                )
                VehicleComponentSheetRead.model_validate(sheet)
                return sheet

            view_counts = {}

            def build_component_views():
                previous = phases.previous_payload("component_views")
                previous_keys = previous[2] if previous and len(previous) == 3 else {}
                packages, sheets, keys = {}, {}, {}
                globals_by_code = {
                    key: value for key, value in current_frequencies.items() if isinstance(key, str)
                }
                by_vehicle = defaultdict(dict)
                for key, value in current_frequencies.items():
                    if isinstance(key, tuple):
                        by_vehicle[key[0]][key[1]] = value
                plan_families = {family for family, _ in plan.sequence}
                common = hashlib.sha256(
                    canonical(
                        (
                            phases.rules("component_views", build_component_views, build_sheet),
                            phases.metrics["events"]["signature"],
                            plan.sequence,
                            interventions,
                            sheet_threshold,
                        )
                    )
                ).hexdigest()
                conserved = 0
                for result in results:
                    padron = result.padron
                    effective = {**globals_by_code, **by_vehicle[padron]}
                    key = hashlib.sha256(canonical((common, result, effective))).hexdigest()
                    keys[padron] = key
                    if previous_keys.get(padron) == key:
                        packages[padron] = {**previous[0][padron], "sources": package_sources}
                        sheets[padron] = previous[1][padron]
                        conserved += 1
                        continue
                    package = next_maintenance_package(
                        result.family,
                        result.next_maintenance_type,
                        normalize_family(result.family) in plan_families,
                        catalog,
                    )
                    enriched = enrich_package(
                        {**asdict(package), "sources": package_sources},
                        padron,
                        component_context,
                    )
                    MaintenancePackageRead.model_validate(
                        {
                            **enriched,
                            "batch_key": batch.batch_key,
                            "calculation_id": run.id,
                            "calculated_at": operations_cutoff_at,
                        }
                    )
                    packages[padron] = enriched
                    sheets[padron] = build_sheet(result, change_master_rows)
                view_counts.update(conserved=conserved, rebuilt=len(results) - conserved)
                return packages, sheets, keys

            packages, vehicle_sheets, _ = phases.call(
                "component_views",
                (
                    phases.metrics["events"]["signature"],
                    results,
                    plan.sequence,
                    current_frequencies,
                    interventions,
                    sheet_threshold,
                    package_sources,
                ),
                build_component_views,
                rule_functions=(build_sheet,),
            )
            phases.metrics["component_views"].update(view_counts)
            if view_counts.get("conserved"):
                phases.metrics["component_views"].update(
                    status="partial", reason="matching effective vehicle frequencies"
                )
            sheet_scopes = {
                p: sorted((item["component"], item["system"]) for item in sheet["components"])
                for p, sheet in vehicle_sheets.items()
            }
            from allin_core.liquid_consumption import VERSION as LIQUID_VERSION
            from allin_core.liquid_consumption import prepare_facts
            from allin_persistence.liquid_consumption import publish_facts

            def calculate_liquid_consumption():
                facts = prepare_facts(
                    component_context,
                    master_rows,
                    fleet_identity,
                    output_quota_policies,
                    get_sales(),
                )
                return publish_facts(session, run.id, facts)

            phases.call(
                "liquid_consumption",
                (
                    LIQUID_VERSION,
                    source_signature,
                    [
                        (
                            r.values.get("Codigo Producto"),
                            r.values.get("Componente Controlado"),
                            r.values.get("Sistema"),
                            r.values.get("Activo en Ficha"),
                        )
                        for r in master_rows
                    ],
                    sorted(
                        (p.component, p.family, p.policy_type, p.unit, p.minimum_samples)
                        for p in output_quota_policies
                    ),
                    fleet_identity,
                    cutoff,
                ),
                calculate_liquid_consumption,
                product="liquid_consumption",
                reuse_value={},
                rule_functions=(prepare_facts,),
            )
            # Progress is used in Ficha. Projection uses the plan fields and warnings,
            # including any warning that changed when the recognized change changed.
            projection_packages = {
                padron: {
                    "status": package["status"],
                    "changes": [
                        {key: value for key, value in item.items() if key != "progress"}
                        for item in package["changes"]
                    ],
                }
                for padron, package in packages.items()
            }
            selection_policies = [
                {
                    key: policy[key]
                    for key in (
                        "code",
                        "component",
                        "system",
                        "active",
                        "alternatives",
                        "exclusions",
                    )
                    if key in policy
                }
                for policy in compatibility_policies
            ]
            selection_inputs = (
                results,
                cutoff,
                analytical_inputs,
                compatibility_catalog,
                technical_profiles_for_projection,
                selection_policies,
                master_rows,
            )
            selection_signature = hashlib.sha256(canonical(selection_inputs)).hexdigest()

            replacement_choices = ReplacementChoices(phases)

            def calculate_projection():
                return build_preventive_projection(
                    results,
                    projection_packages,
                    get_readings(),
                    master_rows,
                    cutoff,
                    movements=get_analysis_movements(),
                    catalog=compatibility_catalog,
                    technical_profiles=technical_profiles_for_projection,
                    compatibility_policies=selection_policies,
                    resolve_candidate=replacement_choices.get,
                )

            projection = phases.call(
                "projection",
                (selection_signature, projection_packages, LITERS_PER_GALLON),
                calculate_projection,
                product="projection",
                reuse_value=None,
                across_batches=True,
                artifact_value=demand_projection,
                rule_functions=(gallon_factor, demand_projection, ReplacementChoices.get),
            )
            demand_plan = (
                phases.load("projection", rebuild=lambda: demand_projection(calculate_projection()))
                if projection is None
                else demand_projection(projection)
            )

            def calculate_demand():
                from allin_core.historical_demand import build_historical_demand

                return build_historical_demand(
                    results,
                    get_readings(),
                    cutoff,
                    demand_plan,
                    movements=get_analysis_movements(),
                    catalog=compatibility_catalog,
                    technical_profiles=technical_profiles_for_projection,
                    compatibility_policies=selection_policies,
                    resolve_candidate=replacement_choices.get,
                    master_rows=master_rows,
                    component_scopes=sheet_scopes,
                )

            historical_demand = phases.call(
                "historical_demand",
                (
                    HISTORY_DEMAND_VERSION,
                    selection_signature,
                    demand_plan,
                    sheet_scopes,
                    LITERS_PER_GALLON,
                ),
                calculate_demand,
                rule_functions=(gallon_factor, ReplacementChoices.get),
                product="historical_demand",
                reuse_value=None,
                across_batches=True,
                artifact_value=lambda _: None,
            )
            reconciliation.save()
            replacement_choices.save()
            insert_started = perf_counter()
            if not phases.reused("projection"):
                session.add(
                    DerivedProjectionSnapshot(
                        calculation_run_id=run.id,
                        batch_id=batch.id,
                        horizon_days=projection["horizon_days"],
                        payload=projection,
                    )
                )
            # Tracking changes presentation only. Liquids, demand and code usage
            # retain their base scopes and immutable analytical products.
            published_sheets = vehicle_sheets
            if ficha_tracking:
                if force_full:
                    published_sheets = {
                        r.padron: build_sheet(r, change_master_rows, ficha_tracking)
                        for r in results
                    }
                else:
                    inherited = tracked_scopes(r.values for r in change_master_rows)
                    followed = tracked_scopes(
                        (r.values for r in change_master_rows), ficha_tracking
                    )
                    hidden, enabled = inherited - followed, followed - inherited
                    if hidden or enabled:
                        add_master = [
                            r for r in change_master_rows if component_scope(r.values) in enabled
                        ]
                        published_sheets = {
                            r.padron: update_vehicle_sheet_tracking(
                                vehicle_sheets[r.padron],
                                hidden,
                                build_sheet(r, add_master, ficha_tracking)["components"]
                                if add_master
                                else [],
                            )
                            for r in results
                        }
            state_write_started = perf_counter()
            for start in range(0, len(results), INSERT_CHUNK_SIZE):
                session.execute(
                    insert(DerivedPreventiveStatus),
                    [
                        {
                            **_status_row(result, run.id, batch.id),
                            "next_maintenance_package": packages[result.padron],
                            "vehicle_component_sheet": published_sheets[result.padron],
                        }
                        for result in results[start : start + INSERT_CHUNK_SIZE]
                    ],
                )
            phases.metrics["write_states_and_sheets"] = {
                "ms": (perf_counter() - state_write_started) * 1000,
                "rows": len(results),
            }

            from allin_persistence.sites import prepare_sites

            index = None
            site_blocks = {}
            if not phases.reused("analysis"):
                index, metrics = timed_phase("write_movements_and_attributions")(publish_movements)(
                    session,
                    run,
                    analysis_movements,
                    movement_signatures,
                    _analysis_row,
                    INSERT_CHUNK_SIZE,
                    previous=(None, {}) if phases.force else None,
                    site_blocks=site_blocks,
                )
                phases.metrics["write_movements_and_attributions"].update(metrics)
                phases.metrics["write_movements"] = {
                    "ms": metrics["insert_movement_ms"],
                    "rows": metrics["rows"] - metrics["rows_copied"],
                }
                phases.metrics["write_attributions"] = {"ms": metrics["insert_attribution_ms"]}

            if repeated_blocks is not None:
                written = timed_phase("write_repeated")(publish_repeated_blocks)(
                    session,
                    run,
                    repeated_blocks,
                    _repeated_case_row,
                    INSERT_CHUNK_SIZE,
                )
                phases.metrics["write_repeated"].update(written)
            from allin_persistence.published_queries import (
                GROUPS,
                code_usage_identity,
                identity,
                mark_prepared,
                mark_projection_queries,
                prepare_code_usages,
                prepare_group,
                prepare_insufficient_outputs,
            )

            evidence = timed_phase("prepare_sites")(prepare_sites)(
                session, run, index=index, copied_blocks=site_blocks
            )
            phases.metrics["prepare_sites"].update(evidence)
            for group, dependencies in (
                ("ficha", (fleet_identity, published_sheets)),
                ("analysis", analysis_net_signature),
                ("projection", phases.metrics["projection"]["signature"]),
            ):
                product = f"{group}_queries"
                count = phases.call(
                    product,
                    dependencies,
                    prepare_group,
                    session,
                    run,
                    group,
                    product=product,
                    reuse_value=0,
                    rule_functions=(GROUPS[group], identity),
                    across_batches=group == "projection",
                )
                phases.metrics[product]["rows_written"] = count
            if not phases.reused("projection_queries"):
                mark_projection_queries(
                    session, run.id, phases.metrics["projection_queries"]["signature"]
                )
            mark_prepared(session, run)
            if not phases.reused("historical_demand"):
                from allin_persistence.historical_demand import prepare_historical_demand

                prepare_historical_demand(session, run.id, historical_demand)
            from allin_core.component_code_usage import build_component_code_usages

            for product, dependencies, prepare, rules in (
                (
                    "insufficient_outputs",
                    phases.metrics["events"]["signature"],
                    lambda: prepare_insufficient_outputs(
                        session, run, component_context.insufficient_outputs
                    ),
                    (prepare_insufficient_outputs, identity),
                ),
                (
                    "code_usage",
                    phases.metrics["component_views"]["signature"],
                    lambda: prepare_code_usages(
                        session,
                        run,
                        build_component_code_usages(component_context, recorded_changes),
                        vehicle_sheets,
                    ),
                    (prepare_code_usages, code_usage_identity, identity),
                ),
            ):
                phases.call(
                    product,
                    dependencies,
                    prepare,
                    product=product,
                    reuse_value=None,
                    rule_functions=rules,
                )
            phases.metrics["write_and_prepare_inclusive"] = {
                "ms": (perf_counter() - insert_started) * 1000
                + phases.metrics.get("write_historical", {}).get("ms", 0)
            }
            publish_started = perf_counter()
            alert_count = _publish_alerts(session, run.id, results)
            run.status = "published"
            run.row_count = len(results)
            run.published_at = datetime.now(UTC)
            if batch.status == "staged":
                # A new source snapshot is visible only together with its valid results.
                batch.status = "published"
                batch.published_at = run.published_at
            from allin_persistence.operational_alerts import enqueue_alerts
            from allin_persistence.stock import enqueue_stock

            from allin_worker.stock import publish_coverage_inputs

            timed_phase("stock_inputs")(publish_coverage_inputs)(
                session,
                run,
                cutoff,
                json_safe(input_data["projection_selection_inputs"]),
                movements=analysis_movements,
                projection=projection,
                historical=historical_demand,
            )
            enqueue_alerts(session, batch.id, None, "publication", run.id, pinned=True)
            enqueue_stock(session, preventive=run)
            session.commit()
            phases.metrics["publication"] = {"ms": (perf_counter() - publish_started) * 1000}
            phases.report()
        except Exception as exc:
            session.rollback()
            failed_run = session.get(CalculationRun, run.id)
            if failed_run is not None:
                failed_run.status = "failed"
                failed_run.failed_at = datetime.now(UTC)
                failed_run.error_message = str(exc)[:4_000]
                session.commit()
            raise
        finally:
            if "phases" in locals():
                phases.close()
            engine.dispose()

    return PreventiveCalculationResult(
        calculation_run_id=run.id,
        batch_id=batch.id,
        status=run.status,
        vehicle_count=len(results),
        alert_count=alert_count,
    )


_worker_resources = {}


def worker_resources(database_url):
    if database_url not in _worker_resources:
        engine = build_engine(database_url)
        _worker_resources[database_url] = (engine, build_session_factory(engine))
    return _worker_resources[database_url]


def close_worker_resources():
    for engine, _ in _worker_resources.values():
        engine.dispose()
    _worker_resources.clear()


def run_next_job(database_url: str) -> PreventiveCalculationResult | CompatibilityResult | None:
    """Serialize local workers and recover jobs interrupted by a process exit.

    The advisory lock is held on a dedicated connection for the entire job.
    It is released by PostgreSQL even when Windows terminates the worker.
    """
    guard_engine, _ = worker_resources(database_url)
    try:
        with guard_engine.connect() as guard:
            postgres = guard.dialect.name == "postgresql"
            if postgres and not guard.scalar(text("SELECT pg_try_advisory_lock(856710321)")):
                return None
            try:
                # No other compliant worker can be running while this lock is held.
                from allin_persistence.job_queue import recover_interrupted_jobs

                with worker_resources(database_url)[1]() as recovery:
                    recover_interrupted_jobs(recovery)
                    recovery.commit()
                return _run_next_job(database_url)
            finally:
                if postgres:
                    guard.execute(text("SELECT pg_advisory_unlock(856710321)"))
    finally:
        pass


def _run_next_job(database_url: str) -> PreventiveCalculationResult | CompatibilityResult | None:
    engine, session_factory = worker_resources(database_url)
    with session_factory() as session:
        job = session.scalar(
            select(RecalculationJob)
            .where(
                RecalculationJob.status == "pending",
                or_(
                    RecalculationJob.not_before.is_(None),
                    RecalculationJob.not_before <= datetime.now(UTC),
                ),
            )
            .order_by(RecalculationJob.requested_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if job is None:
            return None
        job.status = "running"
        # A maintenance edit queued during an import must update the current snapshot.
        job.requested_batch_id = job.requested_batch_id or job.batch_id
        job.effective_batch_id = (
            _latest_published_batch(session).id if job.target_mode == "live" else job.batch_id
        )
        job.started_at = datetime.now(UTC)
        requested_at = job.requested_at
        if requested_at.tzinfo is None:
            requested_at = requested_at.replace(tzinfo=UTC)
        queue_ms = (job.started_at - requested_at).total_seconds() * 1000
        session.commit()
        logging.getLogger("allin.worker.performance").info(
            "job=%s type=%s queue_ms=%.2f",
            job.id,
            job.job_type,
            queue_ms,
        )
        job_id = job.id
        batch_id = job.effective_batch_id
        job_type = job.job_type
        trigger = job.trigger_entity_type

    try:
        if job_type == "component_compatibility":
            result = calculate_compatibility(database_url, batch_id)
        elif job_type == "preventive_status":
            result = calculate_preventivos(database_url, batch_id)
        elif job_type == "operational_alerts":
            from allin_worker.operational_alerts import calculate_alerts

            result = calculate_alerts(
                database_url, batch_id, reuse=trigger in ("source_request", "publication")
            )
        elif job_type == "stock_coverage":
            from allin_worker.stock import calculate_stock

            result = calculate_stock(database_url, job_id)
        elif job_type.startswith("alert_sim:"):
            from allin_worker.operational_alerts import calculate_simulation

            result = calculate_simulation(database_url, UUID(job_type.split(":", 1)[1]))
        else:
            raise ValueError("Tipo de trabajo desconocido: " + job_type)
        with session_factory() as session:
            completed_job = session.get(RecalculationJob, job_id)
            if completed_job is not None:
                completed_job.status = "completed"
                completed_job.calculation_run_id = result.calculation_run_id
                completed_job.completed_at = datetime.now(UTC)
                session.commit()
        return result
    except Exception as exc:
        from allin_worker.operational_alerts import AlertDependenciesPending

        if isinstance(exc, AlertDependenciesPending):
            from allin_persistence.job_queue import defer_job

            with session_factory() as session:
                defer_job(session, job_id, str(exc))
                session.commit()
            return None
        with session_factory() as session:
            failed_job = session.get(RecalculationJob, job_id)
            if failed_job is not None:
                failed_job.status = "failed"
                failed_job.completed_at = datetime.now(UTC)
                failed_job.error_message = str(exc)[:4_000]
                session.commit()
        raise
    finally:
        pass
