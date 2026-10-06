"""Paginated presentation queries over published results; no preventive rules."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from allin_contracts import VehicleSummary
from allin_core.preventive_filters import (
    SORT_LABELS,
    SORT_PRIORITY,
    STATE_FILTER_LABELS,
    PreventiveFilterState,
    PreventiveSort,
    available_next_mps,
    matching_display_states,
)
from allin_persistence import (
    DerivedAlertOccurrence,
    DerivedPreventiveStatus,
    ImportedVehicle,
    RecalculationJob,
)
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, select

from allin_api.routes.preventivos import (
    DatabaseSession,
    _latest_batch,
    _latest_calculation_run,
    _vehicle_summary,
)

router = APIRouter(prefix="/preventivos", tags=["preventivos"])


class PanelRead(BaseModel):
    items: list[VehicleSummary]
    total: int
    fleet_total: int
    alert_total: int
    offset: int
    limit: int
    families: list[str]
    states: list[str]
    state_options: list[dict[str, str]]
    next_mps: list[str]
    sort_options: list[dict[str, str]]
    batch_key: str
    calculated_at: datetime | None
    calculation_id: UUID | None
    pending_jobs: int
    running_jobs: int
    latest_job_status: str | None


@router.get("/panel", response_model=PanelRead)
def panel(
    session: DatabaseSession,
    query: Annotated[str, Query(max_length=100)] = "",
    family: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None, Query(max_length=500)
    ] = None,
    state: Annotated[str, Query(max_length=100)] = "",
    states: Annotated[list[PreventiveFilterState] | None, Query(max_length=6)] = None,
    next_mp: Annotated[
        list[Annotated[str, Query(pattern=r"^MP\d+$", max_length=20)]] | None,
        Query(max_length=100),
    ] = None,
    sort: PreventiveSort = PreventiveSort.PADRON_ASC,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> PanelRead:
    batch = _latest_batch(session)
    run = _latest_calculation_run(session, batch.id)
    run_id = run.id if run else UUID(int=0)
    if state and states:
        raise HTTPException(422, "Usa states o el filtro antiguo state, no ambos.")
    published_states = list(
        session.scalars(
            select(DerivedPreventiveStatus.display_state)
            .where(DerivedPreventiveStatus.calculation_run_id == run_id)
            .distinct()
            .order_by(DerivedPreventiveStatus.display_state)
        )
    )
    published_mps = list(
        session.scalars(
            select(DerivedPreventiveStatus.next_maintenance_type)
            .where(DerivedPreventiveStatus.calculation_run_id == run_id)
            .distinct()
        )
    )
    statement = (
        select(ImportedVehicle, DerivedPreventiveStatus)
        .outerjoin(
            DerivedPreventiveStatus,
            (DerivedPreventiveStatus.padron == ImportedVehicle.padron)
            & (DerivedPreventiveStatus.calculation_run_id == run_id),
        )
        .where(ImportedVehicle.batch_id == batch.id)
    )
    if query.strip():
        statement = statement.where(
            or_(
                ImportedVehicle.padron.icontains(query.strip(), autoescape=True),
                ImportedVehicle.plate.icontains(query.strip(), autoescape=True),
            )
        )
    if family and any(family):
        statement = statement.where(ImportedVehicle.family.in_(family))
    if state:
        statement = statement.where(DerivedPreventiveStatus.display_state == state)
    if states:
        statement = statement.where(
            DerivedPreventiveStatus.display_state.in_(
                matching_display_states(published_states, states)
            )
        )
    if next_mp:
        statement = statement.where(DerivedPreventiveStatus.next_maintenance_type.in_(next_mp))
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    if sort == PreventiveSort.PRIORITY:
        priority_cases = []
        for filter_group, priority in SORT_PRIORITY.items():
            display_states = matching_display_states(published_states, [filter_group])
            if display_states:
                priority_cases.append(
                    (DerivedPreventiveStatus.display_state.in_(display_states), priority)
                )
        priority_order = case(*priority_cases, else_=len(SORT_PRIORITY) + 1)
        order_by = (
            priority_order.asc(),
            DerivedPreventiveStatus.remaining_km.asc().nullslast(),
            ImportedVehicle.padron.asc(),
        )
    elif sort == PreventiveSort.PADRON_DESC:
        order_by = (ImportedVehicle.padron.desc(),)
    elif sort == PreventiveSort.REMAINING_ASC:
        order_by = (
            DerivedPreventiveStatus.remaining_km.asc().nullslast(),
            ImportedVehicle.padron.asc(),
        )
    elif sort == PreventiveSort.REMAINING_DESC:
        order_by = (
            DerivedPreventiveStatus.remaining_km.desc().nullslast(),
            ImportedVehicle.padron.asc(),
        )
    else:
        order_by = (ImportedVehicle.padron.asc(),)
    rows = session.execute(statement.order_by(*order_by).offset(offset).limit(limit))
    items = [_vehicle_summary(vehicle, result) for vehicle, result in rows]
    job_counts = dict(
        session.execute(
            select(RecalculationJob.status, func.count())
            .where(RecalculationJob.batch_id == batch.id)
            .group_by(RecalculationJob.status)
        ).all()
    )
    return PanelRead(
        items=items,
        total=total,
        fleet_total=session.scalar(
            select(func.count())
            .select_from(ImportedVehicle)
            .where(ImportedVehicle.batch_id == batch.id)
        )
        or 0,
        alert_total=session.scalar(
            select(func.count())
            .select_from(DerivedAlertOccurrence)
            .where(DerivedAlertOccurrence.calculation_run_id == run_id)
        )
        or 0,
        offset=offset,
        limit=limit,
        families=list(
            session.scalars(
                select(ImportedVehicle.family)
                .where(
                    ImportedVehicle.batch_id == batch.id,
                    ImportedVehicle.family.is_not(None),
                    ImportedVehicle.family != "",
                )
                .distinct()
                .order_by(ImportedVehicle.family)
            )
        ),
        states=published_states,
        state_options=[
            {"value": value, "label": label} for value, label in STATE_FILTER_LABELS.items()
        ],
        next_mps=available_next_mps(published_mps),
        sort_options=[{"value": value, "label": label} for value, label in SORT_LABELS.items()],
        batch_key=batch.batch_key,
        calculated_at=run.published_at if run else None,
        calculation_id=run.id if run else None,
        pending_jobs=job_counts.get("pending", 0),
        running_jobs=job_counts.get("running", 0),
        latest_job_status=session.scalar(
            select(RecalculationJob.status)
            .where(RecalculationJob.batch_id == batch.id)
            .order_by(RecalculationJob.requested_at.desc())
            .limit(1)
        ),
    )
