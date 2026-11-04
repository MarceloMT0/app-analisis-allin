from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, replace
from datetime import UTC, date, datetime
from decimal import Decimal
from time import perf_counter
from typing import Any
from uuid import UUID

from allin_contracts import VehicleComponentSheetRead
from allin_contracts.historical_life import HistoricalLifeSummaryRead
from allin_contracts.maintenance_package import MaintenancePackageRead
from allin_core import (
    AnalysisMovement,
    MaintenanceEvent,
    OdometerReading,
    PreventiveIssue,
    PreventiveStatus,
    apply_component_overrides,
    build_analysis_movements,
    build_preventive_plan,
    build_preventive_projection,
    build_repeated_output_cases,
    build_vehicle_component_sheet,
    calculate_preventive_status,
    component_upcoming_threshold,
    infer_plan_component_frequencies,
    normalize_identifier,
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
    build_component_context,
    enrich_package,
)
from allin_core.historical_life import (
    HISTORICAL_LIFE_VERSION,
    build_historical_life,
    historical_minimum_intervals,
)
from allin_core.maintenance_package import (
    PlanSourceRow,
    build_package_catalog,
    next_maintenance_package,
)
from allin_core.preventive_status import normalize_family
from allin_imports.source_specs import PREVENTIVOS_SOURCE_SPECS
from allin_persistence import (
    Actor,
    AlertCase,
    AuditEvent,
    CalculationRun,
    ComponentClassificationOverride,
    ComponentFrequencyOverride,
    DerivedAlertOccurrence,
    DerivedAnalysisMovement,
    DerivedHistoricalLifeInterval,
    DerivedHistoricalLifeSnapshot,
    DerivedPreventiveStatus,
    DerivedProjectionSnapshot,
    DerivedRepeatedOutputCase,
    ImportBatch,
    ImportedMaintenance,
    ImportedOdometerReading,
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
from sqlalchemy import insert, or_, select, text
from sqlalchemy.orm import Session

from allin_worker.compatibility import CompatibilityResult, calculate_compatibility
from allin_worker.phase_cache import timed_phase

calculate_preventive_status = timed_phase("state")(calculate_preventive_status)
apply_component_overrides = timed_phase("normalization")(apply_component_overrides)
enrich_package = timed_phase("packages")(enrich_package)
build_vehicle_component_sheet = timed_phase("vehicle_sheets")(build_vehicle_component_sheet)


CALCULATION_TYPE = "preventive_status"
RULES_VERSION = "preventive-status-v2"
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
def _readings_for_vehicle(
    session: Session,
    batch_id: UUID,
    padron: str,
) -> list[OdometerReading]:
    rows = session.execute(
        select(
            ImportedOdometerReading.reading_date,
            ImportedOdometerReading.distance_km,
            ImportedOdometerReading.source_row_number,
        )
        .where(
            ImportedOdometerReading.batch_id == batch_id,
            ImportedOdometerReading.padron == padron,
        )
        .order_by(
            ImportedOdometerReading.reading_date,
            ImportedOdometerReading.source_row_number,
        )
    )
    return [
        OdometerReading(
            reading_date=reading_date,
            distance_km=float(distance_km),
            source_order=source_order,
        )
        for reading_date, distance_km, source_order in rows
    ]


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
                ),
            )
            operations_cutoff_at = datetime.now(UTC)
            run.operations_cutoff_at = operations_cutoff_at
            frozen_operations = {}
            for table in Base.metadata.sorted_tables:
                if (
                    table.name.startswith("operation_")
                    and table.name != "operation_domain_revisions"
                ):
                    frozen_operations[table.name] = [
                        json_safe(dict(row)) for row in session.execute(select(table)).mappings()
                    ]
            input_data = {
                "batch_id": str(batch.id),
                "rules": rules_fingerprint(),
                "revisions": revisions,
                "operations": frozen_operations,
                "operations_cutoff_at": operations_cutoff_at.isoformat(),
            }
            session.add(
                CalculationInputSnapshot(
                    calculation_run_id=run.id,
                    signature=hashlib.sha256(canonical(input_data)).hexdigest(),
                    payload=json_safe(input_data),
                )
            )
            phases = CachedPhases(session, run, force=force_full)
            sequence_overrides = tuple(
                CorePlanSequenceOverride(
                    family=row.family,
                    current_maintenance=row.current_maintenance,
                    next_maintenance=row.next_maintenance,
                    interval_km=float(row.interval_km),
                    version=row.version,
                )
                for row in session.scalars(
                    select(PlanSequenceIntervalOverride).where(
                        PlanSequenceIntervalOverride.is_active.is_(True)
                    )
                )
            )
            plan = build_preventive_plan(
                _source_rows(session, batch.id, "PlanSecuencia"),
                _source_rows(session, batch.id, "PlanEspeciales"),
                sequence_overrides,
            )
            parameter_rows = _source_rows(session, batch.id, "Parametros")
            cutoff = preventive_cutoff_date(parameter_rows, today=date.today())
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
            readings = {
                vehicle.padron: _readings_for_vehicle(session, batch.id, vehicle.padron)
                for vehicle in vehicles
            }
            results = [
                calculate_preventive_status(
                    padron=vehicle.padron,
                    family=vehicle.family or "",
                    operational_status=vehicle.operational_status or "",
                    readings=readings[vehicle.padron],
                    maintenance_events=maintenance_events.get(vehicle.padron, []),
                    plan=plan,
                    cutoff_date=cutoff,
                )
                for vehicle in vehicles
            ]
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
                    select(ComponentClassificationOverride).where(
                        ComponentClassificationOverride.is_active.is_(True)
                    )
                )
            ]
            _seed_current_plan_frequencies(
                session,
                plan_rows,
                master_rows,
                component_classifications,
            )
            component_frequencies = [
                CoreComponentFrequency(
                    component=row.component,
                    family=row.family,
                    frequency_km=float(row.frequency_km),
                    version=row.version,
                )
                for row in session.scalars(
                    select(ComponentFrequencyOverride).where(
                        ComponentFrequencyOverride.is_active.is_(True)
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
            from allin_core.minimum_change import apply_minimum_change_overrides
            from allin_persistence.compatibility import effective_catalog
            from allin_persistence.minimum_change import minimum_change_overrides

            operational_catalog = effective_catalog(session, batch.id)
            master_rows = apply_minimum_change_overrides(
                master_rows, minimum_change_overrides(session, batch.id, operational_catalog)
            )
            catalog = build_package_catalog(plan_rows, master_rows)
            sales_rows = _package_rows(session, batch.id, "Salidas")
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
                for row in session.scalars(
                    select(RepeatedOutputQuotaPolicy).where(
                        RepeatedOutputQuotaPolicy.is_active.is_(True),
                        RepeatedOutputQuotaPolicy.updated_at <= operations_cutoff_at,
                    )
                )
            ]
            consumption_defaults = workspace_consumption(session, operations_cutoff_at)
            output_quota_policies = [
                p for p in output_quota_policies if p.component not in consumption_defaults
            ]
            for component, policy in consumption_defaults.items():
                if policy["policy_type"] == "pieces":
                    continue
                for family in sorted({v.family for v in vehicles if v.family}):
                    output_quota_policies.append(
                        CoreOutputQuotaPolicy(
                            component=component,
                            family=family,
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
            # Imported rows are immutable by contract, but verify actual content too:
            # diagnostics/tests must detect damaged or unexpectedly changed source rows.
            import json

            source_digest = hashlib.sha256()
            for source in sales_rows:
                source_digest.update(
                    json.dumps(
                        (source.row_number, source.values),
                        sort_keys=True,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ).encode()
                )
            for padron in sorted(readings):
                source_digest.update(padron.encode())
                for reading in readings[padron]:
                    source_digest.update(canonical(reading))
            source_signature = source_digest.hexdigest()
            input_data["source_signature"] = source_signature
            snapshot = session.get(CalculationInputSnapshot, run.id)
            snapshot.payload = json_safe(input_data)
            snapshot.signature = hashlib.sha256(canonical(input_data)).hexdigest()
            component_context = phases.call(
                "events",
                (
                    source_signature,
                    plan_rows,
                    master_rows,
                    fleet_identity,
                    cutoff,
                    recorded_changes,
                    independent_policies,
                    liquid_families,
                ),
                build_component_context,
                plan_rows,
                master_rows,
                sales_rows,
                fleet_identity,
                readings,
                cutoff,
                recorded_changes,
                independent_policies,
                output_interval_families=liquid_families,
            )
            from allin_persistence.compatibility import profiles as technical_profiles

            frequency_profiles = (
                technical_profiles(session, batch.id)
                if any(
                    row.get("frequency_exceptions") or row.get("family_frequencies")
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
            component_context = replace(
                component_context,
                operational_frequencies=current_frequencies,
                interventions=[
                    {**r, "odometer_km": float(r["odometer_km"]), "life_km": float(r["life_km"])}
                    for r in frozen_operations.get("operation_component_interventions", [])
                    if r["is_active"]
                ],
            )

            def calculate_analysis():
                movements = build_analysis_movements(
                    plan_rows, master_rows, sales_rows, fleet_identity, component_context.km, cutoff
                )
                return [
                    replace(
                        m,
                        frequency_km=current_frequencies.get(
                            (m.padron, m.code), current_frequencies.get(m.code)
                        )[0],
                    )
                    if (m.padron, m.code) in current_frequencies or m.code in current_frequencies
                    else m
                    for m in movements
                ]

            analysis_movements = phases.call(
                "analysis",
                (phases.metrics["events"]["signature"], current_frequencies),
                calculate_analysis,
                product="analysis",
            )
            repeated_output_cases = phases.call(
                "repeated",
                (phases.metrics["analysis"]["signature"], output_quota_policies),
                build_repeated_output_cases,
                analysis_movements,
                output_quota_policies,
                product="repeated",
                reuse_value=[],
            )
            historical_intervals, historical_snapshots = phases.call(
                "historical",
                (
                    phases.metrics["events"]["signature"],
                    # Historical v5 consumes policy types, not quota/window/tolerance
                    # or current workspace frequencies. Legacy references are in events.
                    sorted((p.component, p.family, p.policy_type) for p in output_quota_policies),
                    historical_minimum_intervals(parameter_rows),
                ),
                build_historical_life,
                component_context,
                {v.padron: [v.padron, v.plate, v.operational_status, v.family] for v in vehicles},
                output_quota_policies,
                historical_minimum_intervals(parameter_rows),
                product="historical",
                reuse_value=([], []),
            )
            for snapshot in historical_snapshots:
                for summary in snapshot["summaries"]:
                    HistoricalLifeSummaryRead.model_validate(summary)
            if not phases.reused("historical"):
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
                for start in range(0, len(historical_intervals), INSERT_CHUNK_SIZE):
                    session.execute(
                        insert(DerivedHistoricalLifeInterval),
                        [
                            {**asdict(interval), "calculation_run_id": run.id, "batch_id": batch.id}
                            for interval in historical_intervals[start : start + INSERT_CHUNK_SIZE]
                        ],
                    )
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
            packages = {}
            vehicle_sheets = {}
            sheet_threshold = component_upcoming_threshold(parameter_rows)
            for result in results:
                package = next_maintenance_package(
                    result.family,
                    result.next_maintenance_type,
                    any(family == normalize_family(result.family) for family, _ in plan.sequence),
                    catalog,
                )
                enriched = enrich_package(
                    {**asdict(package), "sources": package_sources},
                    result.padron,
                    component_context,
                )
                # Validate the published JSON contract before committing any result.
                MaintenancePackageRead.model_validate(
                    {
                        **enriched,
                        "batch_key": batch.batch_key,
                        "calculation_id": run.id,
                        "calculated_at": operations_cutoff_at,
                    }
                )
                packages[result.padron] = enriched
                vehicle_sheet = build_vehicle_component_sheet(
                    padron=result.padron,
                    family=result.family,
                    operational_status=result.operational_status,
                    plan_rows=plan_rows,
                    master_rows=master_rows,
                    context=component_context,
                    upcoming_threshold=sheet_threshold,
                )
                VehicleComponentSheetRead.model_validate(vehicle_sheet)
                vehicle_sheets[result.padron] = vehicle_sheet
            from allin_core.liquid_consumption import VERSION as LIQUID_VERSION
            from allin_core.liquid_consumption import prepare_facts
            from allin_persistence.liquid_consumption import publish_facts

            def calculate_liquid_consumption():
                facts = prepare_facts(
                    component_context,
                    master_rows,
                    fleet_identity,
                    vehicle_sheets,
                    output_quota_policies,
                    sales_rows,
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
                    {
                        p: [(i["component"], i["system"]) for i in s["components"]]
                        for p, s in vehicle_sheets.items()
                    },
                    cutoff,
                ),
                calculate_liquid_consumption,
                product="liquid_consumption",
                reuse_value={},
            )
            projection = phases.call(
                "projection",
                (results, packages, cutoff),
                build_preventive_projection,
                results,
                packages,
                readings,
                master_rows,
                cutoff,
                product="projection",
                reuse_value={},
            )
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
            for start in range(0, len(results), INSERT_CHUNK_SIZE):
                session.execute(
                    insert(DerivedPreventiveStatus),
                    [
                        {
                            **_status_row(result, run.id, batch.id),
                            "next_maintenance_package": packages[result.padron],
                            "vehicle_component_sheet": vehicle_sheets[result.padron],
                        }
                        for result in results[start : start + INSERT_CHUNK_SIZE]
                    ],
                )
            if not phases.reused("analysis"):
                for start in range(0, len(analysis_movements), INSERT_CHUNK_SIZE):
                    session.execute(
                        insert(DerivedAnalysisMovement),
                        [
                            _analysis_row(movement, run.id, batch.id)
                            for movement in analysis_movements[start : start + INSERT_CHUNK_SIZE]
                        ],
                    )
            if not phases.reused("repeated"):
                for start in range(0, len(repeated_output_cases), INSERT_CHUNK_SIZE):
                    session.execute(
                        insert(DerivedRepeatedOutputCase),
                        [
                            _repeated_case_row(case, run.id, batch.id)
                            for case in repeated_output_cases[start : start + INSERT_CHUNK_SIZE]
                        ],
                    )
            from allin_persistence.published_queries import (
                prepare_code_usages,
                prepare_insufficient_outputs,
                prepare_publication,
            )

            prepare_publication(session, run)
            prepare_insufficient_outputs(session, run, component_context.insufficient_outputs)
            from allin_core.component_code_usage import build_component_code_usages

            prepare_code_usages(
                session,
                run,
                build_component_code_usages(component_context, recorded_changes),
                vehicle_sheets,
            )
            phases.metrics["insert_and_read_models"] = {
                "ms": (perf_counter() - insert_started) * 1000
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

            enqueue_alerts(session, batch.id, None, "publication", run.id, pinned=True)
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
        session.commit()
        job_id = job.id
        batch_id = job.effective_batch_id
        job_type = job.job_type

    try:
        if job_type == "component_compatibility":
            result = calculate_compatibility(database_url, batch_id)
        elif job_type == "preventive_status":
            result = calculate_preventivos(database_url, batch_id)
        elif job_type == "operational_alerts":
            from allin_worker.operational_alerts import calculate_alerts

            result = calculate_alerts(database_url, batch_id)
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
