"""Read-only panel aggregations over immutable analysis products."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from allin_contracts.analysis import (
    AnalysisComponentScope,
    AnalysisPanelOptions,
    AnalysisPanelRanking,
    AnalysisPanelSummary,
)
from allin_core.preventive_filters import PreventiveFilterState
from allin_persistence import DerivedAnalysisMovement as Movement
from allin_persistence import DerivedHistoricalLifeInterval as Interval
from allin_persistence import DerivedPreventiveStatus as Preventive
from allin_persistence import DerivedRepeatedOutputCase as Repeated
from allin_persistence import ImportedMaintenance
from allin_persistence.performance_models import PublishedQueryData as Published
from allin_persistence.products import product_run_id
from allin_persistence.published_queries import projection_query_origin
from allin_persistence.sites import movement_model, publication_sites
from fastapi import APIRouter, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy import func, select

from allin_api.published_cache import cached_publication_read
from allin_api.published_context import preventive_publication
from allin_api.routes.preventivos import DatabaseSession

router = APIRouter(prefix="/analisis/panel", tags=["analisis"])


def scope_filter(model, raw):
    if raw is None:
        return []
    try:
        pair = AnalysisComponentScope.model_validate_json(raw).root
    except (ValidationError, ValueError, TypeError):
        raise HTTPException(422, "Componente y sistema inválidos.") from None
    return [model.component == pair[0], model.system == pair[1]]


def context(session, calculation_id):
    batch, run = preventive_publication(session, calculation_id)
    return run, dict(calculation_id=run.id, batch_key=batch.batch_key)


def _validate_date_range(date_from, date_to):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "La fecha inicial no puede ser posterior a la final.")


def _date_conditions(model, date_from, date_to):
    _validate_date_range(date_from, date_to)
    if date_from is not None:
        yield model.movement_date >= date_from
    if date_to is not None:
        yield model.movement_date <= date_to


def filters(
    session,
    run,
    date_from,
    date_to,
    family,
    component_scope,
    padron=None,
    system=None,
    condition=None,
    model=Movement,
):
    dates = list(_date_conditions(model, date_from, date_to))
    result = [model.calculation_run_id == product_run_id(session, run.id, "analysis"), *dates]
    if family:
        result.append(model.family.in_(family))
    if padron:
        result.append(model.padron.in_(padron))
    if system is not None:
        result.append(model.system == system)
    if condition:
        result.append(model.condition == condition)
    return result + scope_filter(model, component_scope)


def cost_fields(outputs, cost, priced):
    return dict(
        outputs=int(outputs),
        estimated_cost=float(cost) if cost is not None else None,
        priced_outputs=int(priced),
        unpriced_outputs=int(outputs - priced),
    )


def _monthly_evolution(first, last, date_from, date_to, points):
    if first is None or last is None:
        return []
    start = max(first, date_from or first)
    end = min(last, date_to or last)
    if start > end:
        return []
    first_month = start.year * 12 + start.month - 1
    last_month = end.year * 12 + end.month - 1
    evolution = []
    for index in range(first_month, last_month + 1):
        year, month = divmod(index, 12)
        key = f"{year:04d}-{month + 1:02d}"
        point = points.get(key)
        evolution.append(point if point is not None else dict(month=key, **cost_fields(0, 0, 0)))
    return evolution


def _ranked_group(row, dimension):
    if dimension == "component":
        return dict(component=row[0], system=row[1], **cost_fields(*row[2:5]))
    identity = dict(padron=row[0], family=row[-1]) if dimension == "padron" else {dimension: row[0]}
    return dict(**identity, **cost_fields(*row[1:4]))


@router.get("/opciones", response_model=AnalysisPanelOptions)
@cached_publication_read
def options(session: DatabaseSession, calculation_id: UUID | None = None):
    run, meta = context(session, calculation_id)
    base = Movement.calculation_run_id == product_run_id(session, run.id, "analysis")
    minimum, maximum = session.execute(
        select(func.min(Movement.movement_date), func.max(Movement.movement_date)).where(base)
    ).one()
    families = list(
        session.scalars(
            select(Movement.family)
            .where(base, Movement.family != "")
            .distinct()
            .order_by(Movement.family)
        )
    )
    history_base = Interval.calculation_run_id == product_run_id(session, run.id, "historical")
    part = Published.payload["sheet"]["components"][0]
    scopes = sorted(
        set(
            session.execute(
                select(Movement.component, Movement.system)
                .where(base, Movement.component != "")
                .union(
                    select(Interval.component, Interval.system).where(history_base),
                    select(part["component"].as_string(), part["system"].as_string()).where(
                        Published.calculation_run_id
                        == product_run_id(session, run.id, "ficha_queries"),
                        Published.kind == "ficha-source",
                    ),
                    select(
                        Published.payload["component"].as_string(),
                        Published.payload["system"].as_string(),
                    ).where(
                        Published.calculation_run_id == projection_query_origin(session, run.id),
                        Published.kind == "projection-need",
                    ),
                )
            ).all()
        )
    )
    vehicles = (
        select(Preventive.padron, Preventive.family)
        .where(Preventive.calculation_run_id == run.id)
        .union(
            select(Movement.padron, Movement.family).where(base, Movement.padron != ""),
            select(Interval.padron, Interval.family).where(history_base),
        )
    )
    padrones = sorted(set(session.execute(vehicles).all()))
    part_state = part["state"].as_string()
    projection_unit = Published.payload["unit"].as_string()
    return AnalysisPanelOptions(
        **meta,
        **{
            k: v
            for k, v in publication_sites(session, run.id).items()
            if k in ("sites", "sites_available")
        },
        min_date=minimum,
        max_date=maximum,
        families=sorted(set(families) | {f for _, f in padrones if f}),
        components=[dict(component=c, system=s) for c, s in scopes],
        padrones=[dict(padron=p, family=f) for p, f in padrones],
        systems=sorted({s for _, s in scopes}),
        part_states=list(
            session.scalars(
                select(part_state)
                .where(
                    Published.calculation_run_id
                    == product_run_id(session, run.id, "ficha_queries"),
                    Published.kind == "ficha-source",
                )
                .distinct()
                .order_by(part_state)
            )
        ),
        projection_units=list(
            session.scalars(
                select(projection_unit)
                .where(
                    Published.calculation_run_id == projection_query_origin(session, run.id),
                    Published.kind == "projection-need",
                )
                .distinct()
                .order_by(projection_unit)
            )
        ),
        output_units=list(
            session.scalars(select(Movement.unit).where(base).distinct().order_by(Movement.unit))
        ),
        case_units=list(
            session.scalars(
                select(Repeated.unit)
                .where(Repeated.calculation_run_id == product_run_id(session, run.id, "repeated"))
                .distinct()
                .order_by(Repeated.unit)
            )
        ),
        maintenance_types=sorted(
            set(
                session.scalars(
                    select(Preventive.next_maintenance_type)
                    .where(
                        Preventive.calculation_run_id == run.id,
                        Preventive.next_maintenance_type.is_not(None),
                        Preventive.next_maintenance_type != "",
                    )
                    .union(
                        select(ImportedMaintenance.maintenance_type).where(
                            ImportedMaintenance.batch_id == run.batch_id,
                            ImportedMaintenance.maintenance_type != "",
                        )
                    )
                )
            )
        ),
        case_types=list(
            session.scalars(
                select(Repeated.case_type)
                .where(Repeated.calculation_run_id == product_run_id(session, run.id, "repeated"))
                .distinct()
                .order_by(Repeated.case_type)
            )
        ),
        severities=list(
            session.scalars(
                select(Repeated.severity)
                .where(Repeated.calculation_run_id == product_run_id(session, run.id, "repeated"))
                .distinct()
                .order_by(Repeated.severity)
            )
        ),
        conditions=list(
            session.scalars(
                select(Movement.condition).where(base).distinct().order_by(Movement.condition)
            )
        ),
    )


@router.get("/resumen", response_model=AnalysisPanelSummary)
@cached_publication_read
def summary(
    session: DatabaseSession,
    calculation_id: UUID,
    site: Annotated[list[str] | None, Query()] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    family: Annotated[list[str] | None, Query()] = None,
    component_scope: str | None = None,
    padron: Annotated[list[str] | None, Query()] = None,
    system: str | None = None,
    condition: str | None = None,
):
    run, meta = context(session, calculation_id)
    Movement = movement_model(session, run.id, site)
    base = filters(
        session,
        run,
        date_from,
        date_to,
        family,
        component_scope,
        padron,
        system,
        condition,
        model=Movement,
    )
    fields = [
        func.count(Movement.id),
        func.sum(Movement.estimated_cost),
        func.count(Movement.estimated_cost),
    ]
    kpi = cost_fields(*session.execute(select(*fields).where(*base)).one())
    rows = session.execute(
        select(Movement.movement_month, *fields)
        .where(*base)
        .group_by(Movement.movement_month)
        .order_by(Movement.movement_month)
    ).all()
    points = {month: dict(month=month, **cost_fields(n, c, p)) for month, n, c, p in rows}
    source_base = Movement.calculation_run_id == product_run_id(session, run.id, "analysis")
    first, last = session.execute(
        select(func.min(Movement.movement_date), func.max(Movement.movement_date)).where(
            source_base
        )
    ).one()
    evolution = _monthly_evolution(first, last, date_from, date_to, points)
    vehicles, codes, orders, latest = session.execute(
        select(
            func.count(func.distinct(func.nullif(Movement.padron, ""))),
            func.count(func.distinct(func.nullif(Movement.code, ""))),
            func.count(func.distinct(func.nullif(Movement.work_order, ""))),
            func.max(Movement.movement_date),
        ).where(*base)
    ).one()
    components = session.scalar(
        select(func.count()).select_from(
            select(Movement.component, Movement.system)
            .where(*base, Movement.component != "")
            .distinct()
            .subquery()
        )
    )
    return AnalysisPanelSummary(
        **meta,
        kpis=kpi,
        evolution=evolution,
        details=dict(
            buses=vehicles,
            codes=codes,
            orders=orders,
            components=components,
            latest=latest.isoformat() if latest else None,
        ),
    )


@router.get("/ranking", response_model=AnalysisPanelRanking)
@cached_publication_read
def ranking(
    session: DatabaseSession,
    calculation_id: UUID,
    site: Annotated[list[str] | None, Query()] = None,
    dimension: Literal["component", "padron", "family", "system"] = "component",
    metric: Literal["outputs", "cost"] = "outputs",
    date_from: date | None = None,
    date_to: date | None = None,
    family: Annotated[list[str] | None, Query()] = None,
    component_scope: str | None = None,
    padron: Annotated[list[str] | None, Query()] = None,
    system: str | None = None,
    condition: str | None = None,
):
    run, meta = context(session, calculation_id)
    Movement = movement_model(session, run.id, site)
    base = filters(
        session,
        run,
        date_from,
        date_to,
        family,
        component_scope,
        padron,
        system,
        condition,
        model=Movement,
    )
    columns = (
        [Movement.component, Movement.system]
        if dimension == "component"
        else [getattr(Movement, dimension)]
    )
    if dimension != "system":
        base.append(columns[0] != "")
    n = func.count(Movement.id)
    cost = func.sum(Movement.estimated_cost)
    priced = func.count(Movement.estimated_cost)
    grouped = (
        select(
            *columns,
            n.label("outputs"),
            cost.label("cost"),
            priced.label("priced"),
            func.min(Movement.family).label("family"),
        )
        .where(*base)
        .group_by(*columns)
    )
    missing = (
        session.scalar(select(func.count()).select_from(grouped.having(priced == 0).subquery()))
        or 0
    )
    if metric == "cost":
        grouped = grouped.having(priced > 0)
    rows = session.execute(
        grouped.order_by((cost if metric == "cost" else n).desc(), *columns).limit(10)
    ).all()
    return AnalysisPanelRanking(
        **meta,
        items=[_ranked_group(row, dimension) for row in rows],
        unpriced_groups=missing,
        dimension=dimension,
        metric=metric,
    )


def _validate_card_scope(domain, component_scope, system):
    scope_filter(Movement, component_scope)
    if domain in ("preventive", "composition") and (component_scope or system is not None):
        raise HTTPException(
            422, "Esta tarjeta no admite filtros de componente, sistema o condición."
        )


@router.get("/tarjeta")
@cached_publication_read
def card(
    session: DatabaseSession,
    calculation_id: UUID,
    domain: Literal["historical", "preventive", "composition", "parts", "projection"],
    site: Annotated[list[str] | None, Query()] = None,
    family: Annotated[list[str] | None, Query()] = None,
    padron: Annotated[list[str] | None, Query()] = None,
    component_scope: str | None = None,
    system: str | None = None,
    condition: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    states: Annotated[list[str] | None, Query()] = None,
    unit: str | None = None,
    origin: Literal["padron", "flota", "unresolved"] | None = None,
    horizon: int = Query(90, ge=30, le=90),
):
    from allin_api.analysis_panel_cards import aggregate_card

    run, meta = context(session, calculation_id)
    if horizon not in (30, 60, 90):
        raise HTTPException(422, "El horizonte debe ser 30, 60 o 90 días.")
    if states and domain == "preventive" and not set(states).issubset(PreventiveFilterState):
        raise HTTPException(422, "Estado preventivo inválido.")
    if condition and domain != "historical":
        raise HTTPException(422, "Esta tarjeta no admite condición.")
    _validate_date_range(date_from, date_to)
    _validate_card_scope(domain, component_scope, system)
    return {
        **meta,
        **aggregate_card(
            session,
            run,
            domain,
            family,
            padron,
            component_scope,
            system,
            condition,
            date_from,
            date_to,
            states,
            horizon,
            unit,
            origin,
            site,
        ),
    }
