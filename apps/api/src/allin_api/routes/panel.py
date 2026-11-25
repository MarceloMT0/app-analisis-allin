"""Paginated presentation queries over published results; no preventive rules."""

from datetime import date, datetime, timedelta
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
    CalculationRun,
    DerivedAlertOccurrence,
    DerivedPreventiveStatus,
    ImportBatch,
    ImportedVehicle,
    RecalculationJob,
)
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.published_queries import projection_query_origin
from allin_persistence.text_search import search_condition
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import load_only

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
    attention_total: int = 0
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
    calculation_id: UUID | None = None,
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
    period_days: Annotated[int | None, Query()] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> PanelRead:
    if calculation_id is not None:
        run = session.get(CalculationRun, calculation_id)
        if not run or run.status != "published" or run.calculation_type != "preventive_status":
            raise HTTPException(404, "La publicación solicitada no está disponible.")
        batch = session.get(ImportBatch, run.batch_id)
    else:
        batch = _latest_batch(session)
        run = _latest_calculation_run(session, batch.id)
    run_id = run.id if run else UUID(int=0)
    if period_days not in (None, 30, 60, 90):
        raise HTTPException(422, "El período debe ser 30, 60 o 90 días.")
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
    projection_run_id = projection_query_origin(session, run_id) if run else run_id
    projection_summary = session.execute(
        select(PublishedQueryData.payload["cutoff_date"].as_string()).where(
            PublishedQueryData.calculation_run_id == projection_run_id,
            PublishedQueryData.kind == "projection-summary",
            PublishedQueryData.identity == "",
        )
    ).one_or_none()
    if period_days is not None:
        if projection_summary is None:
            raise HTTPException(503, "La previsión de esta publicación está pendiente.")
        try:
            cutoff = date.fromisoformat(projection_summary[0])
        except (KeyError, TypeError, ValueError):
            raise HTTPException(
                503, "La previsión de esta publicación no tiene fecha de corte."
            ) from None
        latest = (cutoff + timedelta(days=period_days)).isoformat()
        projected_padrones = select(PublishedQueryData.identity).where(
            PublishedQueryData.calculation_run_id == projection_run_id,
            PublishedQueryData.kind == "projection-vehicle",
            PublishedQueryData.payload["projected_date"].as_string().is_not(None),
            PublishedQueryData.payload["projected_date"].as_string() <= latest,
        )
        statement = statement.where(ImportedVehicle.padron.in_(projected_padrones))
    if query.strip():
        statement = statement.where(
            or_(
                search_condition(ImportedVehicle.padron, query),
                search_condition(ImportedVehicle.plate, query),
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
    total = (
        session.scalar(
            select(func.count()).select_from(
                statement.with_only_columns(
                    ImportedVehicle.id, maintain_column_froms=True
                ).subquery()
            )
        )
        or 0
    )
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
    elif sort == PreventiveSort.PROJECTED_DATE_ASC:
        projected_date = (
            select(PublishedQueryData.payload["projected_date"].as_string())
            .where(
                PublishedQueryData.calculation_run_id == projection_run_id,
                PublishedQueryData.kind == "projection-vehicle",
                PublishedQueryData.identity == ImportedVehicle.padron,
            )
            .scalar_subquery()
        )
        order_by = (projected_date.asc().nullslast(), ImportedVehicle.padron.asc())
    else:
        order_by = (ImportedVehicle.padron.asc(),)
    rows = session.execute(
        statement.options(
            load_only(
                ImportedVehicle.padron,
                ImportedVehicle.plate,
                ImportedVehicle.family,
                ImportedVehicle.operational_status,
                raiseload=True,
            ),
            load_only(
                DerivedPreventiveStatus.display_state,
                DerivedPreventiveStatus.next_maintenance_type,
                DerivedPreventiveStatus.remaining_km,
                DerivedPreventiveStatus.interval_km,
                DerivedPreventiveStatus.current_odometer_km,
                DerivedPreventiveStatus.last_maintenance_odometer_km,
                raiseload=True,
            ),
        )
        .order_by(*order_by)
        .offset(offset)
        .limit(limit)
    )
    items = [_vehicle_summary(vehicle, result) for vehicle, result in rows]
    if projection_summary is not None and items:
        projected_rows = session.execute(
            select(
                PublishedQueryData.identity,
                PublishedQueryData.payload["projected_date"].as_string(),
                PublishedQueryData.payload["issues"],
            ).where(
                PublishedQueryData.calculation_run_id == projection_run_id,
                PublishedQueryData.kind == "projection-vehicle",
                PublishedQueryData.identity.in_([item.padron for item in items]),
            )
        )
        projection_by_padron = {
            identity: {"projected_date": projected_date, "issues": issues or []}
            for identity, projected_date, issues in projected_rows
        }

        def projected_date_for(padron: str) -> date | None:
            value = projection_by_padron.get(padron, {}).get("projected_date")
            if value is None:
                return None
            try:
                return date.fromisoformat(value)
            except (TypeError, ValueError):
                return None

        items = [
            item.model_copy(
                update={
                    "projected_date": projected_date_for(item.padron),
                    "projection_issues": projection_by_padron.get(item.padron, {}).get(
                        "issues", []
                    ),
                }
            )
            for item in items
        ]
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
        attention_total=session.scalar(
            select(func.count())
            .select_from(DerivedPreventiveStatus)
            .where(
                DerivedPreventiveStatus.calculation_run_id == run_id,
                DerivedPreventiveStatus.display_state.in_(
                    matching_display_states(
                        published_states,
                        [
                            PreventiveFilterState.OVERDUE,
                            PreventiveFilterState.UPCOMING,
                            PreventiveFilterState.REVIEW,
                        ],
                    )
                ),
            )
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
