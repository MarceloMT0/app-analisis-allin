from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from allin_contracts import (
    AlertActionCreate,
    AlertRead,
    AlertStatus,
    ImportBatchRead,
    MaintenanceExecutionItemRead,
    MaintenanceHistoryItem,
    MaintenancePlanRead,
    MaintenanceRecordCreate,
    MaintenanceRecordRead,
    MaintenanceStatus,
    MaintenanceStatusUpdate,
    PadronDetail,
    PreventiveStatusRead,
    VehicleSummary,
)
from allin_contracts.maintenance_package import CompatiblePartsRead, MaintenancePackageRead
from allin_core import (
    ComponentClassificationOverride as CoreComponentClassification,
)
from allin_core import (
    ComponentFrequencyOverride as CoreComponentFrequency,
)
from allin_core import (
    InvalidMaintenanceChecklist,
    InvalidMaintenanceTransition,
    apply_component_overrides,
    group_maintenance_execution,
    normalize_identifier,
    normalize_maintenance_type,
    validate_initial_maintenance_status,
    validate_maintenance_checklist,
    validate_maintenance_transition,
)
from allin_core.maintenance import allowed_maintenance_transitions
from allin_core.maintenance_package import (
    PACKAGE_RULES_VERSION,
    PlanSourceRow,
    available_maintenance_types,
    build_package_catalog,
    next_maintenance_package,
)
from allin_core.preventive_status import overdue_special_progress
from allin_persistence import (
    Actor,
    AlertAction,
    AlertCase,
    AuditEvent,
    CalculationRun,
    ComponentClassificationOverride,
    ComponentFrequencyOverride,
    DerivedAlertOccurrence,
    DerivedPreventiveStatus,
    ImportBatch,
    ImportedMaintenance,
    ImportedOdometerReading,
    ImportedSourceRow,
    ImportedVehicle,
    MaintenanceExecutionItem,
    MaintenanceRecord,
)
from allin_persistence.erp_summary import preferred_descriptions
from allin_persistence.text_search import search_condition
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from allin_api.compiled_read_cache import CompiledReadCache
from allin_api.config import get_settings
from allin_api.database import get_session

router = APIRouter(prefix="/preventivos", tags=["preventivos"])
DatabaseSession = Annotated[Session, Depends(get_session)]


def _latest_batch(session: Session) -> ImportBatch:
    batch = session.scalar(
        select(ImportBatch)
        .where(ImportBatch.status == "published")
        .order_by(ImportBatch.published_at.desc())
        .limit(1)
    )
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Todavia no existe un lote de fuentes publicado.",
        )
    from allin_persistence.telemetry import annotate

    annotate(batch=str(batch.id))
    return batch


def _ensure_actor(session: Session) -> Actor:
    if actor_id := session.info.get("actor_id"):
        actor = session.get(Actor, actor_id)
        if actor is None:
            raise HTTPException(401, "La cuenta ya no esta disponible.")
        return actor
    settings = get_settings()
    actor = session.get(Actor, settings.allin_local_user_id)
    if actor is None:
        actor = Actor(
            id=settings.allin_local_user_id,
            display_name=settings.allin_local_user_name,
        )
        session.add(actor)
        session.flush()
    return actor


def _vehicle_summary(
    vehicle: ImportedVehicle,
    result: DerivedPreventiveStatus | None = None,
) -> VehicleSummary:
    return VehicleSummary(
        padron=vehicle.padron,
        plate=vehicle.plate,
        operational_status=vehicle.operational_status,
        family=vehicle.family,
        preventive_state=result.display_state if result else None,
        next_maintenance_type=result.next_maintenance_type if result else None,
        remaining_km=_rounded_optional(result.remaining_km) if result else None,
        overdue_special=overdue_special_progress(result) if result else None,
    )


def _latest_calculation_run(session: Session, batch_id: UUID) -> CalculationRun | None:
    run = session.scalar(
        select(CalculationRun)
        .where(
            CalculationRun.batch_id == batch_id,
            CalculationRun.calculation_type == "preventive_status",
            CalculationRun.status == "published",
        )
        .order_by(CalculationRun.published_at.desc())
        .limit(1)
    )
    from allin_persistence.telemetry import publication

    publication("preventive_status", run.id if run else None)
    return run


def _rounded_optional(value: Decimal | None) -> int | None:
    return round(value) if value is not None else None


def _preventive_status_read(
    run: CalculationRun,
    result: DerivedPreventiveStatus,
) -> PreventiveStatusRead:
    return PreventiveStatusRead(
        calculated_at=run.published_at or run.started_at,
        rules_version=run.rules_version,
        current_odometer_km=round(result.current_odometer_km),
        last_odometer_date=result.last_odometer_date,
        last_maintenance_type=result.last_maintenance_type,
        last_maintenance_date=result.last_maintenance_date,
        last_work_order=result.last_work_order,
        last_maintenance_source=result.last_maintenance_source,
        last_maintenance_odometer_km=_rounded_optional(result.last_maintenance_odometer_km),
        odometer_anchor_date=result.odometer_anchor_date,
        odometer_anchor_source=result.odometer_anchor_source,
        next_maintenance_type=result.next_maintenance_type,
        interval_km=_rounded_optional(result.interval_km),
        target_odometer_km=_rounded_optional(result.target_odometer_km),
        remaining_km=_rounded_optional(result.remaining_km),
        state=result.display_state,
        crossing_date=result.crossing_date,
        issues=result.issues,
    )


def _maintenance_snapshot(record: MaintenanceRecord) -> dict[str, object]:
    return {
        "id": str(record.id),
        "padron": record.padron,
        "maintenance_type": record.maintenance_type,
        "performed_on": record.performed_on.isoformat(),
        "odometer_km": record.odometer_km,
        "work_order": record.work_order,
        "notes": record.notes,
        "status": record.status,
        "version": record.version,
        "plan_batch_id": str(record.plan_batch_id) if record.plan_batch_id else None,
        "plan_family": record.plan_family,
        "plan_rules_version": record.plan_rules_version,
    }


def _execution_snapshot(items: list[MaintenanceExecutionItem]) -> list[dict[str, object]]:
    return [
        {
            "plan_source_row": item.plan_source_row,
            "kind": item.item_kind,
            "code": item.code,
            "description": item.description,
            "activity": item.activity,
            "completed": item.completed,
            "observation": item.observation,
        }
        for item in items
    ]


def _execution_items(session: Session, record_id: UUID) -> list[MaintenanceExecutionItem]:
    return list(
        session.scalars(
            select(MaintenanceExecutionItem)
            .where(MaintenanceExecutionItem.maintenance_record_id == record_id)
            .order_by(MaintenanceExecutionItem.plan_source_row)
        )
    )


def _execution_read(items: list[MaintenanceExecutionItem]) -> list[MaintenanceExecutionItemRead]:
    return [MaintenanceExecutionItemRead.model_validate(item) for item in items]


def _record_read(session: Session, record: MaintenanceRecord) -> MaintenanceRecordRead:
    result = MaintenanceRecordRead.model_validate(record)
    execution_items = _execution_read(_execution_items(session, record.id))
    return result.model_copy(update={"execution_items": execution_items})


def _plan_rows(session: Session, batch_id: UUID, alias: str) -> list[PlanSourceRow]:
    rows = session.execute(
        select(ImportedSourceRow.source_row_number, ImportedSourceRow.payload)
        .where(
            ImportedSourceRow.batch_id == batch_id,
            ImportedSourceRow.source_alias == alias,
        )
        .order_by(ImportedSourceRow.source_row_number)
    )
    return [PlanSourceRow(row_number, payload) for row_number, payload in rows]


_maintenance_read_cache = CompiledReadCache()


def _maintenance_catalog(session: Session, batch_id: UUID):
    from allin_persistence.revisions import revision_key

    revision = revision_key(session)
    key = (session.get_bind(), batch_id, revision)

    def build():
        catalog = _build_maintenance_catalog(session, batch_id)
        if revision_key(session) != revision:
            raise HTTPException(409, "El catálogo cambió durante la lectura. Vuelve a consultar.")
        return catalog

    return _maintenance_read_cache.get(key, build)


def _build_maintenance_catalog(session: Session, batch_id: UUID):
    from allin_persistence.component_plan import effective_plan_rows

    classifications = [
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
    frequencies = [
        CoreComponentFrequency(
            component=row.component,
            family=row.family,
            frequency_km=float(row.frequency_km),
            version=row.version,
        )
        for row in session.scalars(
            select(ComponentFrequencyOverride).where(ComponentFrequencyOverride.is_active.is_(True))
        )
    ]
    master_rows = _plan_rows(session, batch_id, "Maestro")
    plan_rows = effective_plan_rows(
        session, _plan_rows(session, batch_id, "PlanComponentes"), master_rows, classifications
    )
    plan_rows, master_rows = apply_component_overrides(
        plan_rows, master_rows, classifications, frequencies
    )
    return build_package_catalog(
        plan_rows,
        master_rows,
    )


@router.get("/importaciones", response_model=list[ImportBatchRead])
def list_import_batches(session: DatabaseSession) -> list[ImportBatch]:
    return list(
        session.scalars(select(ImportBatch).order_by(ImportBatch.started_at.desc()).limit(50))
    )


@router.get("/padrones", response_model=list[VehicleSummary])
def search_padrones(
    session: DatabaseSession,
    query: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[VehicleSummary]:
    batch = _latest_batch(session)
    run = _latest_calculation_run(session, batch.id)
    statement = (
        select(ImportedVehicle, DerivedPreventiveStatus)
        .outerjoin(
            DerivedPreventiveStatus,
            (
                (DerivedPreventiveStatus.padron == ImportedVehicle.padron)
                & (DerivedPreventiveStatus.calculation_run_id == (run.id if run else UUID(int=0)))
            ),
        )
        .where(ImportedVehicle.batch_id == batch.id)
    )
    if query:
        statement = statement.where(
            or_(
                search_condition(ImportedVehicle.padron, query),
                search_condition(ImportedVehicle.plate, query),
            )
        )
    rows = session.execute(statement.order_by(ImportedVehicle.padron).limit(limit))
    return [_vehicle_summary(vehicle, result) for vehicle, result in rows]


@router.get("/padrones/{padron}/plan-mantenimiento", response_model=MaintenancePlanRead)
def get_maintenance_plan(
    padron: str,
    session: DatabaseSession,
    maintenance_type: Annotated[str | None, Query(max_length=50, pattern=r"^MP\s*\d+$")] = None,
) -> MaintenancePlanRead:
    batch = _latest_batch(session)
    normalized_padron = normalize_identifier(padron)
    vehicle = session.scalar(
        select(ImportedVehicle).where(
            ImportedVehicle.batch_id == batch.id,
            ImportedVehicle.padron == normalized_padron,
        )
    )
    if vehicle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Padron no encontrado.")
    catalog = _maintenance_catalog(session, batch.id)
    available_mps = available_maintenance_types(vehicle.family or "", catalog)
    run = _latest_calculation_run(session, batch.id)
    calculated = (
        session.scalar(
            select(DerivedPreventiveStatus).where(
                DerivedPreventiveStatus.calculation_run_id == run.id,
                DerivedPreventiveStatus.padron == normalized_padron,
            )
        )
        if run
        else None
    )
    recommended = normalize_maintenance_type(calculated.next_maintenance_type if calculated else "")
    selected_mp = normalize_maintenance_type(maintenance_type or "")
    if not selected_mp:
        selected_mp = recommended if recommended in available_mps else ""
    if not selected_mp and available_mps:
        selected_mp = available_mps[0]
    package = next_maintenance_package(
        vehicle.family or "",
        selected_mp,
        bool(available_mps),
        catalog,
    )
    items = (*package.changes, *package.pending, *package.tasks)
    part_groups, independent_tasks = group_maintenance_execution(items)
    return MaintenancePlanRead(
        batch_id=batch.id,
        batch_key=batch.batch_key,
        padron=vehicle.padron,
        family=vehicle.family or "",
        maintenance_type=selected_mp,
        available_mps=available_mps,
        status=package.status,
        message=package.message,
        items=[asdict(item) for item in items],
        part_groups=[
            {"activity": group.activity, "items": [asdict(item) for item in group.items]}
            for group in part_groups
        ],
        independent_tasks=[asdict(item) for item in independent_tasks],
    )


@router.get("/padrones/{padron}/repuestos-compatibles", response_model=CompatiblePartsRead)
def get_compatible_parts(
    padron: str,
    session: DatabaseSession,
    calculation_id: UUID,
    component: Annotated[str, Query(min_length=1, max_length=200)],
    system: Annotated[str, Query(max_length=200)] = "",
):
    from allin_api.maintenance_alternatives import compatible_parts

    return compatible_parts(session, calculation_id, padron, component, system)


@router.get("/padrones/{padron}", response_model=PadronDetail)
def get_padron_detail(
    padron: str, session: DatabaseSession, calculation_id: UUID | None = None
) -> PadronDetail:
    normalized_padron = normalize_identifier(padron)
    if calculation_id is not None:
        calculation_run = session.get(CalculationRun, calculation_id)
        if (
            not calculation_run
            or calculation_run.status != "published"
            or calculation_run.calculation_type != "preventive_status"
        ):
            raise HTTPException(
                status_code=404, detail="La publicación solicitada no está disponible."
            )
        batch = session.get(ImportBatch, calculation_run.batch_id)
    else:
        batch = _latest_batch(session)
        calculation_run = _latest_calculation_run(session, batch.id)
    vehicle = session.scalar(
        select(ImportedVehicle).where(
            ImportedVehicle.batch_id == batch.id,
            ImportedVehicle.padron == normalized_padron,
        )
    )
    if vehicle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Padron no encontrado.")
    calculated_status = (
        session.scalar(
            select(DerivedPreventiveStatus).where(
                DerivedPreventiveStatus.calculation_run_id == calculation_run.id,
                DerivedPreventiveStatus.padron == normalized_padron,
            )
        )
        if calculation_run
        else None
    )

    odometer_total, last_odometer_date = session.execute(
        select(
            func.sum(ImportedOdometerReading.distance_km),
            func.max(ImportedOdometerReading.reading_date),
        ).where(
            ImportedOdometerReading.batch_id == batch.id,
            ImportedOdometerReading.padron == normalized_padron,
        )
    ).one()

    imported_history = session.scalars(
        select(ImportedMaintenance)
        .where(
            ImportedMaintenance.batch_id == batch.id,
            ImportedMaintenance.padron == normalized_padron,
        )
        .order_by(ImportedMaintenance.performed_on.desc(), ImportedMaintenance.id.desc())
    )
    operational_history = list(
        session.scalars(
            select(MaintenanceRecord)
            .where(MaintenanceRecord.padron == normalized_padron)
            .order_by(MaintenanceRecord.performed_on.desc(), MaintenanceRecord.created_at.desc())
        )
    )
    execution_by_record = {}
    if operational_history:
        for execution in session.scalars(
            select(MaintenanceExecutionItem)
            .where(
                MaintenanceExecutionItem.maintenance_record_id.in_(
                    [r.id for r in operational_history]
                )
            )
            .order_by(MaintenanceExecutionItem.plan_source_row)
        ):
            execution_by_record.setdefault(execution.maintenance_record_id, []).append(execution)

    history = [
        MaintenanceHistoryItem(
            id=f"excel:{item.id}",
            source="excel",
            performed_on=item.performed_on,
            maintenance_type=item.maintenance_type,
            work_order=item.work_order,
            odometer_km=None,
            notes=item.notes,
            status=MaintenanceStatus.CONFIRMED,
        )
        for item in imported_history
    ]
    history.extend(
        MaintenanceHistoryItem(
            id=str(item.id),
            source="app",
            performed_on=item.performed_on,
            maintenance_type=item.maintenance_type,
            work_order=item.work_order,
            odometer_km=item.odometer_km,
            notes=item.notes,
            status=MaintenanceStatus(item.status),
            version=item.version,
            allowed_statuses=allowed_maintenance_transitions(MaintenanceStatus(item.status)),
            execution_items=_execution_read(execution_by_record.get(item.id, [])),
        )
        for item in operational_history
    )
    history.sort(key=lambda item: (item.performed_on, item.id), reverse=True)

    package = calculated_status.next_maintenance_package if calculated_status else None
    package_items = [
        item for group in ("changes", "pending", "tasks") for item in (package or {}).get(group, [])
    ]
    package_codes = {item["code"] for item in package_items if item.get("code")}
    for item in package_items:
        evidence = (item.get("progress") or {}).get("evidence") or {}
        package_codes.update(evidence.get("codes") or [])
    code_descriptions = (
        preferred_descriptions(session, batch.id, sorted(package_codes)) if package_codes else {}
    )

    return PadronDetail(
        vehicle=_vehicle_summary(vehicle, calculated_status),
        current_odometer_km=_rounded_odometer(odometer_total),
        last_odometer_date=last_odometer_date,
        maintenance_history=history,
        preventive_status=(
            _preventive_status_read(calculation_run, calculated_status)
            if calculation_run and calculated_status
            else None
        ),
        next_maintenance_package=(
            MaintenancePackageRead.model_validate(
                {
                    **calculated_status.next_maintenance_package,
                    "code_descriptions": code_descriptions,
                    "batch_key": batch.batch_key,
                    "calculation_id": calculation_run.id,
                    "calculated_at": calculation_run.published_at or calculation_run.started_at,
                }
            )
            if calculation_run and calculated_status and calculated_status.next_maintenance_package
            else None
        ),
    )


def _rounded_odometer(value: Decimal | None) -> int | None:
    return round(value) if value is not None else None


def _enqueue_preventive_recalculation(
    session: Session,
    batch: ImportBatch,
    actor: Actor,
    record: MaintenanceRecord,
) -> None:
    from allin_persistence.job_queue import enqueue_job

    enqueue_job(session, batch.id, actor.id, "preventive_status", "maintenance_record", record.id)


@router.post(
    "/mantenimientos",
    response_model=MaintenanceRecordRead,
    status_code=status.HTTP_201_CREATED,
)
def create_maintenance(
    request: MaintenanceRecordCreate,
    session: DatabaseSession,
) -> MaintenanceRecordRead:
    try:
        validate_initial_maintenance_status(request.status)
    except InvalidMaintenanceTransition as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    batch = _latest_batch(session)
    padron = normalize_identifier(request.padron)
    vehicle = session.scalar(
        select(ImportedVehicle).where(
            ImportedVehicle.batch_id == batch.id,
            ImportedVehicle.padron == padron,
        )
    )
    if vehicle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Padron no encontrado.")

    maintenance_type = normalize_maintenance_type(request.maintenance_type)
    catalog = _maintenance_catalog(session, batch.id)
    available_mps = available_maintenance_types(vehicle.family or "", catalog)
    package = next_maintenance_package(
        vehicle.family or "",
        maintenance_type,
        bool(available_mps),
        catalog,
    )
    planned_items = [*package.changes, *package.pending, *package.tasks]
    submitted = request.execution_items
    if submitted is None:
        submitted = [
            {"source_row": item.source_row, "completed": True, "observation": None}
            for item in planned_items
        ]
        submitted_by_row = {item["source_row"]: item for item in submitted}
        submitted_values = [
            (item["source_row"], item["completed"], item["observation"]) for item in submitted
        ]
    else:
        submitted_by_row = {item.source_row: item for item in submitted}
        submitted_values = [
            (item.source_row, item.completed, item.observation) for item in submitted
        ]
    try:
        validate_maintenance_checklist(
            (item.source_row for item in planned_items), submitted_values
        )
    except InvalidMaintenanceChecklist as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    actor = _ensure_actor(session)
    record = MaintenanceRecord(
        padron=padron,
        maintenance_type=maintenance_type,
        performed_on=request.performed_on,
        odometer_km=None,
        work_order=request.work_order,
        notes=request.notes,
        plan_batch_id=batch.id,
        plan_family=vehicle.family,
        plan_rules_version=PACKAGE_RULES_VERSION,
        status=request.status.value,
        created_by=actor.id,
        updated_by=actor.id,
    )
    session.add(record)
    session.flush()
    execution_items = []
    for planned in planned_items:
        selection = submitted_by_row[planned.source_row]
        completed = selection["completed"] if isinstance(selection, dict) else selection.completed
        observation = (
            selection["observation"] if isinstance(selection, dict) else selection.observation
        )
        execution = MaintenanceExecutionItem(
            maintenance_record_id=record.id,
            plan_source_row=planned.source_row,
            item_kind=planned.kind,
            code=planned.code,
            description=planned.description,
            component=planned.component,
            system=planned.system,
            activity=planned.activity,
            activity_types=list(planned.activity_types),
            quantity=(Decimal(str(planned.quantity)) if planned.quantity is not None else None),
            unit=planned.unit,
            completed=completed,
            observation=None if completed else observation,
        )
        session.add(execution)
        execution_items.append(execution)
    session.flush()
    snapshot = _maintenance_snapshot(record)
    snapshot["execution_items"] = _execution_snapshot(execution_items)
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="maintenance_record",
            entity_id=str(record.id),
            action="created",
            previous_values=None,
            new_values=snapshot,
        )
    )
    if request.status is MaintenanceStatus.CONFIRMED:
        _enqueue_preventive_recalculation(session, batch, actor, record)
    session.commit()
    session.refresh(record)
    return _record_read(session, record)


@router.patch("/mantenimientos/{record_id}/estado", response_model=MaintenanceRecordRead)
def update_maintenance_status(
    record_id: UUID,
    request: MaintenanceStatusUpdate,
    session: DatabaseSession,
) -> MaintenanceRecordRead:
    record = session.scalar(
        select(MaintenanceRecord).where(MaintenanceRecord.id == record_id).with_for_update()
    )
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="MP no encontrado.")
    if record.version != request.expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "El MP fue modificado por otro proceso. Actualiza los datos y vuelve a intentar."
            ),
        )

    execution_items = _execution_items(session, record.id)
    previous = _maintenance_snapshot(record)
    previous["execution_items"] = _execution_snapshot(execution_items)
    previous_status = MaintenanceStatus(record.status)
    try:
        validate_maintenance_transition(MaintenanceStatus(record.status), request.status)
    except InvalidMaintenanceTransition as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    actor = _ensure_actor(session)
    record.status = request.status.value
    record.version += 1
    record.updated_by = actor.id
    session.flush()
    new_values = _maintenance_snapshot(record)
    new_values["execution_items"] = _execution_snapshot(execution_items)
    if request.reason:
        new_values["change_reason"] = request.reason
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="maintenance_record",
            entity_id=str(record.id),
            action="status_changed",
            previous_values=previous,
            new_values=new_values,
        )
    )
    if request.status is not previous_status and request.status in {
        MaintenanceStatus.CONFIRMED,
        MaintenanceStatus.VOIDED,
    }:
        _enqueue_preventive_recalculation(session, _latest_batch(session), actor, record)
    session.commit()
    session.refresh(record)
    return _record_read(session, record)


def _alert_read(
    session: Session,
    alert: AlertCase,
    occurrence: DerivedAlertOccurrence,
    last_actions: dict[UUID, AlertAction] | None = None,
) -> AlertRead:
    last_action = (
        last_actions.get(alert.id)
        if last_actions is not None
        else session.scalar(
            select(AlertAction)
            .where(AlertAction.alert_case_id == alert.id)
            .order_by(AlertAction.occurred_at.desc(), AlertAction.id.desc())
            .limit(1)
        )
    )
    return AlertRead(
        id=alert.id,
        padron=alert.padron,
        alert_code=alert.alert_code,
        title=occurrence.title,
        detail=occurrence.detail,
        severity=occurrence.severity,
        current_status=AlertStatus(last_action.status) if last_action else AlertStatus.PENDING,
        last_action_at=last_action.occurred_at if last_action else None,
    )


def _alert_reads(session: Session, rows) -> list[AlertRead]:
    rows = list(rows)
    if not rows:
        return []
    ranked = (
        select(
            AlertAction.id,
            func.row_number()
            .over(
                partition_by=AlertAction.alert_case_id,
                order_by=(AlertAction.occurred_at.desc(), AlertAction.id.desc()),
            )
            .label("rank"),
        )
        .where(AlertAction.alert_case_id.in_([alert.id for alert, _ in rows]))
        .subquery()
    )
    actions = session.scalars(
        select(AlertAction).where(AlertAction.id.in_(select(ranked.c.id).where(ranked.c.rank == 1)))
    )
    latest = {action.alert_case_id: action for action in actions}
    return [_alert_read(session, alert, occurrence, latest) for alert, occurrence in rows]


@router.get("/padrones/{padron}/alertas", response_model=list[AlertRead])
def list_padron_alerts(padron: str, session: DatabaseSession) -> list[AlertRead]:
    batch = _latest_batch(session)
    run = _latest_calculation_run(session, batch.id)
    if run is None:
        return []
    alerts = session.execute(
        select(AlertCase, DerivedAlertOccurrence)
        .join(
            DerivedAlertOccurrence,
            DerivedAlertOccurrence.alert_case_id == AlertCase.id,
        )
        .where(
            DerivedAlertOccurrence.calculation_run_id == run.id,
            AlertCase.padron == normalize_identifier(padron),
        )
        .order_by(DerivedAlertOccurrence.created_at.desc())
    )
    return _alert_reads(session, alerts)


@router.get("/alertas", response_model=list[AlertRead])
def list_all_alerts(session: DatabaseSession) -> list[AlertRead]:
    batch = _latest_batch(session)
    run = _latest_calculation_run(session, batch.id)
    if run is None:
        return []
    rows = session.execute(
        select(AlertCase, DerivedAlertOccurrence)
        .join(DerivedAlertOccurrence, DerivedAlertOccurrence.alert_case_id == AlertCase.id)
        .where(DerivedAlertOccurrence.calculation_run_id == run.id)
        .order_by(AlertCase.padron, AlertCase.alert_code)
    )
    return _alert_reads(session, rows)


@router.post("/alertas/{alert_id}/acciones", response_model=AlertRead)
def create_alert_action(
    alert_id: UUID,
    request: AlertActionCreate,
    session: DatabaseSession,
) -> AlertRead:
    alert = session.get(AlertCase, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alerta no encontrada.")
    previous_action = session.scalar(
        select(AlertAction)
        .where(AlertAction.alert_case_id == alert.id)
        .order_by(AlertAction.occurred_at.desc(), AlertAction.id.desc())
        .limit(1)
    )
    actor = _ensure_actor(session)
    action = AlertAction(
        alert_case_id=alert.id,
        status=request.status.value,
        comment=request.comment,
        dismissal_reason=request.dismissal_reason,
        actor_id=actor.id,
    )
    session.add(action)
    session.flush()
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="alert",
            entity_id=str(alert.id),
            action="status_changed",
            previous_values={
                "status": previous_action.status if previous_action else AlertStatus.PENDING.value
            },
            new_values={
                "status": request.status.value,
                "comment": request.comment,
                "dismissal_reason": request.dismissal_reason,
            },
        )
    )
    session.commit()
    session.refresh(action)
    occurrence = session.scalar(
        select(DerivedAlertOccurrence)
        .where(DerivedAlertOccurrence.alert_case_id == alert.id)
        .order_by(DerivedAlertOccurrence.created_at.desc())
        .limit(1)
    )
    if occurrence is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Alerta sin ocurrencia.")
    return _alert_read(session, alert, occurrence)
