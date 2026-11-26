from __future__ import annotations

import hashlib
import logging
from collections import defaultdict
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import cache
from pathlib import Path
from time import perf_counter
from typing import TYPE_CHECKING, Any, NamedTuple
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
    normalize_identifier,
    preventive_cutoff_date,
)
from allin_core import (
    ComponentClassificationOverride as CoreComponentClassification,
)
from allin_core import (
    ComponentFrequencyOverride as CoreComponentFrequency,
)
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
from allin_core.source_fingerprints import VERSION as SOURCE_VERSION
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
    MaintenanceExecutionItem,
    MaintenanceRecord,
    PlanSequenceIntervalOverride,
    RecalculationJob,
    RepeatedOutputQuotaPolicy,
    build_engine,
    build_session_factory,
)
from allin_persistence.component_catalog import active_independent_policies, plan_source_rows
from allin_persistence.component_workspace import operational_frequencies, workspace_consumption
from allin_persistence.job_queue import complete_job
from allin_persistence.publications import latest_batch
from pydantic import BaseModel
from sqlalchemy import insert, or_, select
from sqlalchemy.orm import Session

from allin_worker.analysis_artifacts import AnalysisArtifacts
from allin_worker.analysis_incremental import reconcile_analysis
from allin_worker.compatibility import CompatibilityResult, calculate_compatibility
from allin_worker.event_artifacts import EventArtifacts
from allin_worker.event_context import build_scoped_context
from allin_worker.order_reconciliation import OrderReconciliation
from allin_worker.phase_cache import CachedPhases, canonical, timed_phase
from allin_worker.preventive_inputs import (
    freeze_operational_inputs,
    frozen_subject_values,
    selected_cutoff,
    source_fingerprints,
)
from allin_worker.replacement_choices import ReplacementChoices
from allin_worker.vehicle_sales import prepare_vehicle_sales
from allin_worker.worker_lock import worker_lock

if TYPE_CHECKING:
    from allin_contracts.alerts import OperationalAlertResult

    from allin_worker.stock import StockCalculationResult

    type WorkerCalculationResult = (
        PreventiveCalculationResult
        | CompatibilityResult
        | OperationalAlertResult
        | StockCalculationResult
    )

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
    batch = latest_batch(session)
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
    return plan_source_rows(session, batch_id, alias)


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
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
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


def _output_quota_policies(session, cutoff, vehicles):
    defaults = workspace_consumption(session, cutoff)
    query = select(RepeatedOutputQuotaPolicy).where(
        RepeatedOutputQuotaPolicy.is_active.is_(True),
        RepeatedOutputQuotaPolicy.updated_at <= cutoff,
    )
    if defaults:
        query = query.where(RepeatedOutputQuotaPolicy.component.not_in(list(defaults)))
    policies = [
        CoreOutputQuotaPolicy(
            component=row.component,
            family=row.family,
            policy_type=row.policy_type,
            unit=row.unit,
            quota_quantity=float(row.quota_quantity) if row.quota_quantity is not None else None,
            window_km=float(row.window_km),
            tolerance_percent=float(row.tolerance_percent),
            minimum_samples=row.minimum_samples,
            version=row.version,
        )
        for row in session.scalars(query)
    ]
    volume_defaults = {
        c: policy for c, policy in defaults.items() if policy["policy_type"] != "pieces"
    }
    if not volume_defaults:
        return policies
    families = sorted({vehicle.family for vehicle in vehicles if vehicle.family})
    fields = {
        "policy_type",
        "unit",
        "quota_quantity",
        "window_km",
        "tolerance_percent",
        "minimum_samples",
        "version",
    }
    for component, policy in volume_defaults.items():
        payload = {key: value for key, value in policy.items() if key in fields}
        policies.extend(
            CoreOutputQuotaPolicy(
                component=component,
                family=family,
                convert_volume_units=policy["policy_type"] == "liquid",
                **payload,
            )
            for family in families
        )
    return policies


def _prepare_historical(phases, context, fleet, quotas, parameter_rows, cutoff):
    from allin_worker.historical_publication import calculate_incremental_history
    from allin_worker.historical_rows import HistoricalPublicationBlocks, publish_historical_rows

    inputs = timed_phase("historical_inputs")(prepare_historical_life_inputs)(
        context, fleet, quotas, historical_minimum_intervals(parameter_rows)
    )
    blocks = HistoricalPublicationBlocks()
    intervals, snapshots = calculate_incremental_history(phases, inputs, publication_blocks=blocks)
    for snapshot in snapshots:
        for summary in snapshot["summaries"]:
            HistoricalLifeSummaryRead.model_validate(summary)
    if phases.reused("historical"):
        return
    session, run = phases.session, phases.run
    started = perf_counter()
    # The empty identity marks a publication even when it has no events.
    session.add(
        DerivedHistoricalLifeSnapshot(
            calculation_run_id=run.id,
            batch_id=run.batch_id,
            component="",
            system="",
            payload={
                "rules_version": HISTORICAL_LIFE_VERSION,
                "cutoff_date": cutoff.isoformat(),
            },
        )
    )
    for start in range(0, len(snapshots), INSERT_CHUNK_SIZE):
        session.execute(
            insert(DerivedHistoricalLifeSnapshot),
            [
                {
                    "calculation_run_id": run.id,
                    "batch_id": run.batch_id,
                    "component": snapshot["component"],
                    "system": snapshot["system"],
                    "payload": snapshot,
                }
                for snapshot in snapshots[start : start + INSERT_CHUNK_SIZE]
            ],
        )
    written = publish_historical_rows(session, run, intervals, blocks, INSERT_CHUNK_SIZE)
    phases.metrics["write_historical"] = {
        "ms": (perf_counter() - started) * 1000,
        "summaries": len(snapshots),
        **written,
    }


def _tracked_sheets(phases, results, sheets, master_rows, tracking, build_sheet):
    # Tracking changes only the published Ficha. Analytical products keep their scopes.
    if not tracking:
        return sheets
    if phases.force:
        return {r.padron: build_sheet(r, master_rows, tracking) for r in results}
    inherited = tracked_scopes(r.values for r in master_rows)
    followed = tracked_scopes((r.values for r in master_rows), tracking)
    hidden, enabled = inherited - followed, followed - inherited
    if not hidden and not enabled:
        return sheets
    add_master = [r for r in master_rows if component_scope(r.values) in enabled]
    return {
        r.padron: update_vehicle_sheet_tracking(
            sheets[r.padron],
            hidden,
            build_sheet(r, add_master, tracking)["components"] if add_master else [],
        )
        for r in results
    }


def _write_vehicle_status(phases, results, packages, sheets):
    session, run = phases.session, phases.run
    started = perf_counter()
    for start in range(0, len(results), INSERT_CHUNK_SIZE):
        session.execute(
            insert(DerivedPreventiveStatus),
            [
                {
                    **_status_row(result, run.id, run.batch_id),
                    "next_maintenance_package": packages[result.padron],
                    "vehicle_component_sheet": sheets[result.padron],
                }
                for result in results[start : start + INSERT_CHUNK_SIZE]
            ],
        )
    phases.metrics["write_states_and_sheets"] = {
        "ms": (perf_counter() - started) * 1000,
        "rows": len(results),
    }


def _publish_analytic_rows(phases, movements, movement_signatures, repeated_blocks):
    from allin_persistence.sites import prepare_sites

    from allin_worker.movement_publication import publish_movements
    from allin_worker.repeated_publication import publish_repeated_blocks

    session, run = phases.session, phases.run
    index = None
    site_blocks = {}
    if not phases.reused("analysis"):
        index, metrics = timed_phase("write_movements_and_attributions")(publish_movements)(
            session,
            run,
            movements,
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
            session, run, repeated_blocks, _repeated_case_row, INSERT_CHUNK_SIZE
        )
        phases.metrics["write_repeated"].update(written)
    evidence = timed_phase("prepare_sites")(prepare_sites)(
        session, run, index=index, copied_blocks=site_blocks
    )
    phases.metrics["prepare_sites"].update(evidence)


def _prepare_published_queries(phases, fleet, sheets, analysis_net_signature, historical_demand):
    from allin_persistence.historical_demand import prepare_historical_demand
    from allin_persistence.published_queries import (
        GROUP_DEPENDENCIES,
        GROUPS,
        identity,
        mark_prepared,
        mark_projection_queries,
        prepare_group,
    )

    session, run = phases.session, phases.run
    for group, dependencies in (
        ("ficha", (fleet, sheets)),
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
            rule_functions=(GROUPS[group], *GROUP_DEPENDENCIES.get(group, ()), identity),
            across_batches=group == "projection",
        )
        phases.metrics[product]["rows_written"] = count
    if not phases.reused("projection_queries"):
        mark_projection_queries(session, run.id, phases.metrics["projection_queries"]["signature"])
    mark_prepared(session, run)
    if not phases.reused("historical_demand"):
        prepare_historical_demand(session, run.id, historical_demand)


def _state_payload(vehicles, km_signatures, maintenance_events, plan, cutoff, readings, rules, old):
    index = {}
    conserved = 0
    for vehicle in vehicles:
        padron = vehicle.padron
        maintenance = maintenance_events.get(padron, [])
        key = hashlib.sha256(
            canonical(
                (
                    rules,
                    km_signatures[padron],
                    maintenance,
                    vehicle.family,
                    vehicle.operational_status,
                )
            )
        ).hexdigest()
        previous = old.get(padron)
        if previous and previous[0] == key:
            result = previous[1]
            conserved += 1
        else:
            result = calculate_preventive_status(
                padron=padron,
                family=vehicle.family or "",
                operational_status=vehicle.operational_status or "",
                readings=readings()[padron],
                maintenance_events=maintenance,
                plan=plan,
                cutoff_date=cutoff,
            )
        index[padron] = key, result
    return [result for _, result in index.values()], index, conserved


def _prepare_states(phases, vehicles, km_signatures, maintenance_events, plan, cutoff, readings):
    counts = {}

    def build_states():
        previous = phases.previous_payload("state", entry=1) or {}
        rules = hashlib.sha256(
            canonical((phases.rules("state", build_states, _state_payload), plan, cutoff))
        ).hexdigest()
        results, index, kept = _state_payload(
            vehicles, km_signatures, maintenance_events, plan, cutoff, readings, rules, previous
        )
        counts.update(conserved=kept, rebuilt=len(index) - kept)
        return results, index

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
        rule_functions=(_state_payload,),
    )
    phases.metrics["state"].update(counts)
    if counts.get("conserved"):
        phases.metrics["state"].update(status="partial", reason="matching vehicle inputs")
    return results


def _effective_frequency_signatures(frequencies):
    globals_by_code = {}
    by_vehicle = defaultdict(dict)
    for key, value in frequencies.items():
        if isinstance(key, str):
            globals_by_code[key] = value
        elif isinstance(key, tuple):
            padron, code = key
            by_vehicle[padron][code] = value
    shared = hashlib.sha256(canonical(globals_by_code)).hexdigest()
    specific = {
        padron: hashlib.sha256(canonical(globals_by_code | overrides)).hexdigest()
        for padron, overrides in by_vehicle.items()
    }
    return shared, specific


def _prepare_component_views(
    phases, results, sequence, context, threshold, sources, master_rows, build_package, build_sheet
):
    counts = {}
    rules = (build_package, build_sheet, _effective_frequency_signatures)

    def build_component_views():
        previous = phases.previous_payload("component_views")
        previous_keys = previous[2] if previous and len(previous) == 3 else {}
        packages, sheets, keys = {}, {}, {}
        shared, specific = _effective_frequency_signatures(context.operational_frequencies)
        families = {family for family, _ in sequence}
        common = hashlib.sha256(
            canonical(
                (
                    phases.rules("component_views", build_component_views, *rules),
                    phases.metrics["events"]["signature"],
                    sequence,
                    context.interventions,
                    threshold,
                )
            )
        ).hexdigest()
        conserved = 0
        for result in results:
            padron = result.padron
            key = hashlib.sha256(
                canonical((common, result, specific.get(padron, shared)))
            ).hexdigest()
            keys[padron] = key
            if previous_keys.get(padron) == key:
                packages[padron] = {**previous[0][padron], "sources": sources}
                sheets[padron] = previous[1][padron]
                conserved += 1
                continue
            packages[padron] = build_package(result, families)
            sheets[padron] = build_sheet(result, master_rows)
        counts.update(conserved=conserved, rebuilt=len(results) - conserved)
        return packages, sheets, keys

    packages, sheets, _ = phases.call(
        "component_views",
        (
            phases.metrics["events"]["signature"],
            results,
            sequence,
            context.operational_frequencies,
            context.interventions,
            threshold,
            sources,
        ),
        build_component_views,
        rule_functions=rules,
    )
    phases.metrics["component_views"].update(counts)
    if counts.get("conserved"):
        phases.metrics["component_views"].update(
            status="partial", reason="matching effective vehicle frequencies"
        )
    return packages, sheets


def _component_planning_inputs(session, batch_id, plan_settings, subjects):
    from allin_core.component_plan import ComponentPlanSetting, apply_component_plan_settings

    plan_rows = _package_rows(session, batch_id, "PlanComponentes")
    master_rows = _package_rows(session, batch_id, "Maestro")
    classifications = [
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
    _seed_current_plan_frequencies(session, plan_rows, master_rows, classifications)
    plan_rows = apply_component_plan_settings(
        plan_rows,
        master_rows,
        classifications,
        (
            ComponentPlanSetting(
                row["id"],
                *subjects[str(row["subject_id"])],
                row["family"],
                row["maintenance_type"],
                row["mode"],
                row["items"],
            )
            for row in plan_settings
        ),
    )
    frequencies = [
        CoreComponentFrequency(
            component=row.component,
            family=row.family,
            frequency_km=float(row.frequency_km),
            version=row.version,
        )
        for row in session.scalars(
            select(ComponentFrequencyOverride)
            .where(ComponentFrequencyOverride.is_active.is_(True))
            .order_by(ComponentFrequencyOverride.component, ComponentFrequencyOverride.family)
        )
    ]
    policies = active_independent_policies(session)
    plan_rows, master_rows = apply_component_overrides(
        plan_rows, master_rows, classifications, frequencies, require_current_frequencies=True
    )
    return plan_rows, master_rows, policies


def _projection_catalog_inputs(session, batch_id):
    from allin_core.component_management import apply_code_activity
    from allin_persistence.code_activity import inactive_codes
    from allin_persistence.compatibility import declarations, effective_catalog, profiles

    catalog = effective_catalog(session, batch_id)
    # Code lifecycle and Ficha tracking are separate controls.
    active = apply_code_activity(
        list(catalog.values()), {code: (False, 0) for code in inactive_codes(session)}
    )
    return catalog, {
        "catalog": {item.code: item for item in active},
        "technical_profiles": profiles(session, batch_id),
        "policies": declarations(session, batch_id, catalog=catalog),
    }


def _freeze_frequency_context(phases, context, inputs, catalog, profiles):
    from allin_persistence.compatibility import json_safe
    from allin_persistence.performance_models import CalculationInputSnapshot

    session, run = phases.session, phases.run
    operations = inputs["operations"]
    frequency_profiles = (
        profiles
        if any(
            row.get("frequency_exceptions")
            for row in operations.get("operation_component_workspace", [])
        )
        else {}
    )
    frequencies = operational_frequencies(
        session,
        run.batch_id,
        run.operations_cutoff_at,
        catalog=catalog,
        technical_profiles=frequency_profiles,
    )
    inputs["frequency_profiles"] = frequency_profiles
    inputs["operational_frequencies"] = [
        {"key": list(key) if isinstance(key, tuple) else key, "value": value}
        for key, value in frequencies.items()
    ]
    payload = json_safe(inputs)
    session.add(
        CalculationInputSnapshot(
            calculation_run_id=run.id,
            signature=hashlib.sha256(canonical(inputs)).hexdigest(),
            payload=payload,
        )
    )
    interventions = [
        {**row, "odometer_km": float(row["odometer_km"]), "life_km": float(row["life_km"])}
        for row in operations.get("operation_component_interventions", [])
        if row["is_active"]
    ]
    return replace(
        context, operational_frequencies=frequencies, interventions=interventions
    ), payload


class _EventSource(NamedTuple):
    operative_sales: str
    km_signatures: dict[str, str]
    plan_rows: list[PlanSourceRow]
    fleet: dict[str, list[str | None]]
    cutoff: date


def _prepare_component_events(
    phases,
    source,
    imported_master,
    effective_master,
    *,
    has_minimum_overrides,
    recorded_changes,
    independent_policies,
    liquid_families,
    get_sales,
    get_readings,
    sales_index,
    reconcile,
):
    from allin_core.minimum_change import apply_component_minimums

    counts = {}
    archive = EventArtifacts(phases)
    storage = {
        "artifact_value": archive.store,
        "artifact_restore": archive.restore,
        "artifact_compression": 1,
    }

    def event_inputs(rows):
        return source, rows, recorded_changes, independent_policies, liquid_families

    def build_events(rows, *, previous_phase="events"):
        return build_scoped_context(
            phases,
            source.plan_rows,
            rows,
            get_sales(),
            source.fleet,
            get_readings(),
            source.km_signatures,
            source.cutoff,
            recorded_changes,
            independent_policies,
            liquid_families,
            reconcile,
            counts,
            sales_index=sales_index,
            archive=archive,
            previous_phase=previous_phase,
        )

    def build_effective_events():
        if phases.force or not has_minimum_overrides:
            return build_events(effective_master)
        imported_minimums = apply_component_minimums(imported_master, {})
        if effective_master == imported_minimums:
            return build_events(effective_master)
        baseline, _, _ = phases.call(
            "events_base",
            event_inputs(imported_minimums),
            build_events,
            imported_minimums,
            across_batches=True,
            rule_functions=(build_scoped_context, EventArtifacts.store),
            previous_phase="events_base",
            **storage,
        )
        phases.metrics["events_base"].update(archive.timings)
        effective = apply_change_minimums_to_context(
            baseline,
            source.plan_rows,
            imported_minimums,
            effective_master,
            get_sales(),
            source.fleet,
            get_readings(),
        )
        archive.preserve_minimums(phases.metrics["events_base"]["signature"], baseline, effective)
        return effective, {}, {}

    context, _, _ = phases.call(
        "events",
        event_inputs(effective_master),
        build_effective_events,
        rule_functions=(build_events, build_scoped_context, EventArtifacts.store),
        across_batches=True,
        **storage,
    )
    phases.metrics["events"].update(counts)
    phases.metrics["events"].update(archive.timings)
    if counts.get("conserved"):
        phases.metrics["events"].update(status="partial", reason="matching vehicle inputs")
    return context


def _analysis_frequency_inputs(frequencies):
    return {
        key: value[0]
        for key, value in frequencies.items()
        if isinstance(key, str) or key[1] not in frequencies or frequencies[key[1]][0] != value[0]
    }


@dataclass
class _AnalysisCalculation:
    movements: list[AnalysisMovement] | None
    rebuild: Callable[[], list[AnalysisMovement]]
    net_signature: str
    analytical_inputs: str
    effective_frequencies: dict[str | tuple[str, str], float | None]
    movement_signatures: dict[str, str]

    def get_movements(self):
        if self.movements is None:
            self.movements = self.rebuild()
        return self.movements


def _prepare_analysis(
    phases, source, master_rows, context, source_signature, *, get_sales, sales_index, reconcile
):
    from allin_contracts.sites import VERSION as SITE_VERSION

    from allin_worker.movement_publication import movement_block_signatures

    counts, block_keys = {}, {}
    archive = AnalysisArtifacts(phases)
    frequencies = context.operational_frequencies

    def build_net_movements():
        return reconcile_analysis(
            phases,
            source.plan_rows,
            master_rows,
            get_sales(),
            source.fleet,
            context.km,
            source.cutoff,
            reconcile,
            counts,
            sales_index=sales_index,
            archive=archive,
        )

    def movement_frequency(movement):
        override = frequencies.get((movement.padron, movement.code), frequencies.get(movement.code))
        return override[0] if override is not None else movement.frequency_km

    net_inputs = source_signature, source, master_rows, SITE_VERSION
    net_rules = phases.rules(
        "analysis_net", build_net_movements, cumulative_readings, reconcile_analysis
    )
    net_signature = phases.signature("analysis_net", net_inputs, rules=net_rules)
    analytical_inputs = hashlib.sha256(canonical((net_rules, source, master_rows))).hexdigest()

    def calculate_analysis():
        movements, keys = phases.call(
            "analysis_net",
            net_inputs,
            build_net_movements,
            artifact_value=archive.store,
            artifact_restore=archive.restore,
            artifact_compression=1,
            precomputed_signature=net_signature,
        )
        block_keys.update(keys)
        phases.metrics["analysis_net"].update(counts)
        phases.metrics["analysis_net"].update(archive.timings)
        if counts.get("conserved"):
            phases.metrics["analysis_net"].update(
                status="partial", reason="matching movement and mileage inputs"
            )
        return [
            replace(m, frequency_km=effective)
            if (effective := movement_frequency(m)) != m.frequency_km
            else m
            for m in movements
        ]

    effective_frequencies = _analysis_frequency_inputs(frequencies)
    movements = phases.call(
        "analysis",
        (net_signature, effective_frequencies),
        calculate_analysis,
        product="analysis",
        reuse_value=None,
        artifact_value=lambda _: None,
        rule_functions=(movement_frequency, _analysis_row),
    )
    return _AnalysisCalculation(
        movements=movements,
        rebuild=calculate_analysis,
        net_signature=net_signature,
        analytical_inputs=analytical_inputs,
        effective_frequencies=effective_frequencies,
        movement_signatures=movement_block_signatures(
            movements or (), block_keys, effective_frequencies, _analysis_row
        ),
    )


def _prepare_repeated(phases, analysis, quotas):
    from allin_worker.repeated_publication import calculate_repeated_blocks

    repeated_policies = [replace(policy, version=None) for policy in quotas]

    def calculate_repeated():
        return calculate_repeated_blocks(
            phases,
            analysis.get_movements(),
            analysis.movement_signatures,
            quotas,
            repeated_policies,
            _repeated_case_row,
        )

    blocks = phases.call(
        "repeated",
        (analysis.analytical_inputs, analysis.effective_frequencies, repeated_policies),
        calculate_repeated,
        product="repeated",
        reuse_value=None,
        artifact_value=lambda _: None,
        rule_functions=(calculate_repeated_blocks, _repeated_case_row),
        across_batches=True,
    )
    if blocks and blocks.kept:
        phases.metrics["repeated"].update(
            status="partial",
            reason="matching vehicle inputs",
            vehicles_reused=len(blocks.kept),
            cases_rebuilt=len(blocks.cases),
        )
    return blocks


def _liquid_inputs(version, source_signature, master_rows, quotas, fleet, cutoff):
    master = [
        (
            row.values.get("Codigo Producto"),
            row.values.get("Componente Controlado"),
            row.values.get("Sistema"),
            row.values.get("Activo en Ficha"),
        )
        for row in master_rows
    ]
    policies = sorted(
        (policy.component, policy.family, policy.policy_type, policy.unit, policy.minimum_samples)
        for policy in quotas
    )
    return version, source_signature, master, policies, fleet, cutoff


def _projection_packages(packages):
    # Projection needs warnings and planned fields. Ficha also needs progress.
    return {
        padron: {
            "status": package["status"],
            "changes": [
                {key: value for key, value in item.items() if key != "progress"}
                for item in package["changes"]
            ],
        }
        for padron, package in packages.items()
    }


def _selection_policies(compatibility_policies):
    keys = ("code", "component", "system", "active", "alternatives", "exclusions")
    return [{key: row[key] for key in keys if key in row} for row in compatibility_policies]


def _demand_plan(phases, projection, rebuild):
    if projection is not None:
        return demand_projection(projection)
    return phases.load("projection", rebuild=lambda: demand_projection(rebuild()))


def _calculation_batch(session, batch_id):
    batch = session.get(ImportBatch, batch_id) if batch_id else _latest_published_batch(session)
    if batch is None or batch.status not in {"published", "staged"}:
        raise ValueError("El lote solicitado no existe o no esta publicado.")
    return batch


def _load_order_review_index(batch):
    from allin_imports.prepared_rows import read_source_index

    entry = batch.manifest.get("review_indexes", {}).get("Salidas")
    if entry is None:
        return {}
    spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Salidas")
    return read_source_index(Path(batch.source_path), spec, *entry).get("scopes", {})


def _record_calculation_failure(session, run, error):
    session.rollback()
    failed_run = session.get(CalculationRun, run.id)
    if failed_run is not None and failed_run.status == "calculating":
        failed_run.status = "failed"
        failed_run.failed_at = datetime.now(UTC)
        failed_run.error_message = str(error)[:4_000]
        session.commit()


@contextmanager
def _calculation_session(engine):
    try:
        with build_session_factory(engine)() as session:
            yield session
    finally:
        engine.dispose()


def calculate_preventivos(
    database_url: str,
    batch_id: UUID | None = None,
    *,
    force_full: bool = False,
    job_id: UUID | None = None,
) -> PreventiveCalculationResult:
    engine = build_engine(database_url)
    operations_cutoff_at = datetime.now(UTC)

    with _calculation_session(engine) as session:
        batch = _calculation_batch(session, batch_id)
        run = CalculationRun(
            batch_id=batch.id,
            calculation_type=CALCULATION_TYPE,
            status="calculating",
            rules_version=RULES_VERSION,
            operations_cutoff_at=operations_cutoff_at,
        )
        session.add(run)
        session.commit()

        phases = None
        try:
            from allin_core.minimum_change import apply_component_minimums

            operations_cutoff_at, input_data = freeze_operational_inputs(
                session, run, postgres=engine.dialect.name == "postgresql"
            )
            frozen_operations = input_data["operations"]
            operation_subjects = {
                str(row["id"]): (row["component"], row["system"])
                for row in frozen_operations.get("operation_compatibility_subjects", [])
            }
            ficha_tracking = frozen_subject_values(
                frozen_operations.get("operation_component_workspace", []),
                operation_subjects,
                "ficha_tracking",
            )
            phases = CachedPhases(session, run, force=force_full)

            reconciliation = OrderReconciliation(phases, lambda: _load_order_review_index(batch))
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
            from allin_persistence.odometer import read_odometer_batch

            @cache
            def get_sales():
                return _package_rows(session, batch.id, "Salidas")

            @cache
            def get_odometer():
                return timed_phase("read_odometer")(read_odometer_batch)(
                    session, batch.id, (vehicle.padron for vehicle in vehicles)
                )

            def get_readings():
                return get_odometer()[0]

            (
                km_signatures,
                sales_signature,
                operative_sales,
                output_date_counts,
                odometer_date_counts,
            ) = source_fingerprints(phases, batch, get_sales, get_odometer)
            cutoff, input_data["preventive_cutoff"] = selected_cutoff(
                requested_cutoff, output_date_counts, odometer_date_counts
            )

            results = _prepare_states(
                phases, vehicles, km_signatures, maintenance_events, plan, cutoff, get_readings
            )
            plan_rows, master_rows, independent_policies = _component_planning_inputs(
                session,
                batch.id,
                frozen_operations.get("operation_component_plan_settings", []),
                operation_subjects,
            )
            operational_catalog, projection_inputs = _projection_catalog_inputs(session, batch.id)
            input_data["projection_selection_inputs"] = projection_inputs
            compatibility_catalog = projection_inputs["catalog"]
            technical_profiles_for_projection = projection_inputs["technical_profiles"]
            compatibility_policies = projection_inputs["policies"]
            configured_minimums = frozen_subject_values(
                frozen_operations.get("operation_component_minimum_settings", []),
                operation_subjects,
                "default_quantity",
            )
            change_master_rows = apply_component_minimums(master_rows, configured_minimums)
            catalog = build_package_catalog(plan_rows, change_master_rows)
            output_quota_policies = _output_quota_policies(session, operations_cutoff_at, vehicles)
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
            event_source = _EventSource(
                operative_sales,
                km_signatures,
                plan_rows,
                fleet_identity,
                cutoff,
            )

            @cache
            def get_vehicle_sales():
                return timed_phase("prepare_vehicle_sales")(prepare_vehicle_sales)(
                    get_sales(), fleet_identity, cutoff
                )

            component_context = _prepare_component_events(
                phases,
                event_source,
                master_rows,
                change_master_rows,
                has_minimum_overrides=bool(configured_minimums),
                recorded_changes=recorded_changes,
                independent_policies=independent_policies,
                liquid_families=liquid_families,
                get_sales=get_sales,
                get_readings=get_readings,
                sales_index=get_vehicle_sales,
                reconcile=reconciliation.reconcile,
            )
            component_context, frozen_input_payload = _freeze_frequency_context(
                phases,
                component_context,
                input_data,
                operational_catalog,
                technical_profiles_for_projection,
            )
            from allin_core.liquid_consumption import LITERS_PER_GALLON, gallon_factor

            analysis = _prepare_analysis(
                phases,
                event_source,
                master_rows,
                component_context,
                source_signature,
                get_sales=get_sales,
                sales_index=get_vehicle_sales,
                reconcile=reconciliation.reconcile,
            )
            get_analysis_movements = analysis.get_movements
            repeated_blocks = _prepare_repeated(phases, analysis, output_quota_policies)
            _prepare_historical(
                phases,
                component_context,
                fleet_identity,
                output_quota_policies,
                parameter_rows,
                cutoff,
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

            def build_package(result, plan_families):
                package = next_maintenance_package(
                    result.family,
                    result.next_maintenance_type,
                    normalize_family(result.family) in plan_families,
                    catalog,
                )
                enriched = enrich_package(
                    {**asdict(package), "sources": package_sources},
                    result.padron,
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
                return enriched

            packages, vehicle_sheets = _prepare_component_views(
                phases,
                results,
                plan.sequence,
                component_context,
                sheet_threshold,
                package_sources,
                change_master_rows,
                build_package,
                build_sheet,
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
                _liquid_inputs(
                    LIQUID_VERSION,
                    source_signature,
                    master_rows,
                    output_quota_policies,
                    fleet_identity,
                    cutoff,
                ),
                calculate_liquid_consumption,
                product="liquid_consumption",
                reuse_value={},
                rule_functions=(prepare_facts,),
            )
            projection_packages = _projection_packages(packages)
            selection_policies = _selection_policies(compatibility_policies)
            selection_inputs = (
                results,
                cutoff,
                analysis.analytical_inputs,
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
            demand_plan = _demand_plan(phases, projection, calculate_projection)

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
            published_sheets = _tracked_sheets(
                phases, results, vehicle_sheets, change_master_rows, ficha_tracking, build_sheet
            )
            _write_vehicle_status(phases, results, packages, published_sheets)
            _publish_analytic_rows(
                phases, analysis.movements, analysis.movement_signatures, repeated_blocks
            )
            _prepare_published_queries(
                phases, fleet_identity, published_sheets, analysis.net_signature, historical_demand
            )
            from allin_core.component_code_usage import build_component_code_usages
            from allin_persistence.published_queries import (
                code_usage_identity,
                identity,
                prepare_code_usages,
                prepare_insufficient_outputs,
            )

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
                frozen_input_payload["projection_selection_inputs"],
                movements=analysis.movements,
                projection=projection,
                historical=historical_demand,
            )
            enqueue_alerts(session, batch.id, None, "publication", run.id, pinned=True)
            enqueue_stock(session, preventive=run)
            complete_job(session, job_id, run.id)
            session.commit()
            phases.metrics["publication"] = {"ms": (perf_counter() - publish_started) * 1000}
            phases.report()
        except Exception as exc:
            _record_calculation_failure(session, run, exc)
            raise
        finally:
            if phases is not None:
                phases.close()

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


def run_next_job(database_url: str) -> WorkerCalculationResult | None:
    """Serialize local workers and recover jobs interrupted by a process exit.

    The advisory lock is held on a dedicated connection for the entire job.
    It is released by PostgreSQL even when Windows terminates the worker.
    """
    engine, factory = worker_resources(database_url)
    with worker_lock(engine) as acquired:
        if not acquired:
            return None
        from allin_persistence.job_queue import recover_interrupted_jobs

        with factory.begin() as recovery:
            recover_interrupted_jobs(recovery)
        return _run_next_job(database_url, factory)


def _claim_job(session: Session) -> RecalculationJob | None:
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
    return job


def _log_queue_wait(job: RecalculationJob):
    requested_at = job.requested_at
    if requested_at.tzinfo is None:
        requested_at = requested_at.replace(tzinfo=UTC)
    queue_ms = (job.started_at - requested_at).total_seconds() * 1000
    logging.getLogger("allin.worker.performance").info(
        "job=%s type=%s queue_ms=%.2f", job.id, job.job_type, queue_ms
    )


def _calculate_claimed_job(database_url: str, job: RecalculationJob) -> WorkerCalculationResult:
    batch_id = job.effective_batch_id
    job_type = job.job_type
    if job_type == "component_compatibility":
        return calculate_compatibility(database_url, batch_id, job_id=job.id)
    if job_type == "preventive_status":
        return calculate_preventivos(database_url, batch_id, job_id=job.id)
    if job_type == "operational_alerts":
        from allin_worker.operational_alerts import calculate_alerts

        return calculate_alerts(
            database_url,
            batch_id,
            reuse=job.trigger_entity_type in ("source_request", "publication"),
            job_id=job.id,
        )
    if job_type == "stock_coverage":
        from allin_worker.stock import calculate_stock

        return calculate_stock(database_url, job.id)
    if job_type.startswith("alert_sim:"):
        from allin_worker.operational_alerts import calculate_simulation

        return calculate_simulation(database_url, UUID(job_type.split(":", 1)[1]), job_id=job.id)
    raise ValueError("Tipo de trabajo desconocido: " + job_type)


def _run_next_job(database_url: str, session_factory) -> WorkerCalculationResult | None:
    with session_factory() as session:
        job = _claim_job(session)
        if job is None:
            return None
        session.commit()
    _log_queue_wait(job)
    try:
        return _calculate_claimed_job(database_url, job)
    except Exception as exc:
        from allin_worker.operational_alerts import AlertDependenciesPending

        if isinstance(exc, AlertDependenciesPending):
            from allin_persistence.job_queue import defer_job

            with session_factory() as session:
                defer_job(session, job.id, str(exc))
                session.commit()
            return None
        with session_factory() as session:
            failed_job = session.get(RecalculationJob, job.id)
            if failed_job is not None and failed_job.status == "running":
                failed_job.status = "failed"
                failed_job.completed_at = datetime.now(UTC)
                failed_job.error_message = str(exc)[:4_000]
                session.commit()
        raise
