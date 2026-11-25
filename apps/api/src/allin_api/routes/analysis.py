"""Read-only queries over the Analysis snapshot published by the worker."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from allin_contracts import AnalysisComponentRead, AnalysisGeneralRead, RepeatedOutputPanelRead
from allin_contracts.analysis import (
    AnalysisOutputDetailRead,
    AnalysisOutputPageRead,
    RepeatedOutputCaseRead,
    RepeatedOutputDetailRead,
)
from allin_core import (
    ANALYSIS_COMPONENT_RULES_VERSION,
    ANALYSIS_RULES_VERSION,
    REPEATED_OUTPUTS_RULES_VERSION,
    normalize_identifier,
)
from allin_core.repeated_outputs import REPEATED_OUTPUT_SEVERITY_ORDER
from allin_core.text_search import text_search
from allin_persistence import DerivedAnalysisMovement, DerivedRepeatedOutputCase
from allin_persistence.products import product_run_id
from allin_persistence.sites import (
    evidence_map,
    movement_model,
    output_sites,
    participation,
    publication_sites,
)
from allin_persistence.text_search import (
    search_array_condition,
    search_fields_condition,
    search_json_values_condition,
)
from fastapi import APIRouter, HTTPException, Path, Query, status
from pydantic import Field
from sqlalchemy import Text, case, cast, distinct, func, select
from sqlalchemy.orm import defer

from allin_api.published_cache import cached_publication_read
from allin_api.published_context import preventive_publication
from allin_api.routes.preventivos import DatabaseSession, _latest_batch, _latest_calculation_run

router = APIRouter(prefix="/analisis", tags=["analisis"])

RankingDimension = Literal["component", "system", "family", "padron"]
RankingMetric = Literal["outputs", "quantity", "cost"]
ComponentRankingDimension = Literal["padron", "family", "code"]
ComponentRankingMetric = Literal["outputs", "cost"]

RANKING_DIMENSIONS = [
    {"value": "component", "label": "Componentes"},
    {"value": "system", "label": "Sistemas"},
    {"value": "family", "label": "Familias"},
    {"value": "padron", "label": "Padrones"},
]
RANKING_METRICS = [
    {"value": "outputs", "label": "Número de salidas"},
    {"value": "quantity", "label": "Cantidad entregada"},
    {"value": "cost", "label": "Costo estimado"},
]
COMPONENT_RANKING_DIMENSIONS = [
    {"value": "padron", "label": "Padrones"},
    {"value": "family", "label": "Familias"},
    {"value": "code", "label": "Códigos ERP"},
]
COMPONENT_RANKING_METRICS = [
    {"value": "outputs", "label": "Número de salidas"},
    {"value": "cost", "label": "Costo estimado"},
]
COMPONENT_CONDITIONS = [
    {"value": "NUEVO", "label": "Nuevo"},
    {"value": "REPARADO", "label": "Reparado"},
    {"value": "NO RESUELTA", "label": "No resuelta"},
]
CASE_TYPES = [
    {"value": "REPEATED", "label": "Salida repetida"},
    {"value": "CLOSE_OUTPUT", "label": "Salida cercana"},
    {"value": "QUOTA_EXCEEDED", "label": "Cupo excedido"},
    {"value": "LIQUID_OVERUSE", "label": "Líquido sobre lo habitual"},
    {"value": "REVIEW", "label": "Revisar datos"},
    {"value": "MULTIPLE_CODES", "label": "Múltiples códigos"},
    {"value": "CONDITION_UNRESOLVED", "label": "Condición no resuelta"},
]
SEVERITIES = [
    {"value": "critical", "label": "Crítico"},
    {"value": "high", "label": "Alto"},
    {"value": "medium", "label": "Medio"},
    {"value": "review", "label": "Revisar"},
]


def _number(value) -> float:
    return float(value or 0)


def _optional_number(value) -> float | None:
    return float(value) if value is not None else None


def _options(session: DatabaseSession, run_id) -> dict:
    from allin_persistence.published_queries import get_payload

    prepared = get_payload(session, run_id, "analysis-options")
    if prepared is not None:
        return {
            **prepared,
            **{
                k: v
                for k, v in publication_sites(session, run_id).items()
                if k in ("sites", "sites_available")
            },
        }

    site_meta = publication_sites(session, run_id)

    def values(column) -> list[str]:
        return list(
            session.scalars(
                select(column)
                .where(
                    DerivedAnalysisMovement.calculation_run_id
                    == product_run_id(session, run_id, "analysis"),
                    column != "",
                )
                .distinct()
                .order_by(column)
            )
        )

    min_date, max_date = session.execute(
        select(
            func.min(DerivedAnalysisMovement.movement_date),
            func.max(DerivedAnalysisMovement.movement_date),
        ).where(
            DerivedAnalysisMovement.calculation_run_id
            == product_run_id(session, run_id, "analysis")
        )
    ).one()
    return {
        **{k: v for k, v in site_meta.items() if k in ("sites", "sites_available")},
        "families": values(DerivedAnalysisMovement.family),
        "systems": values(DerivedAnalysisMovement.system),
        "components": values(DerivedAnalysisMovement.component),
        "padrones": values(DerivedAnalysisMovement.padron),
        "min_date": min_date,
        "max_date": max_date,
    }


def _component_options(session: DatabaseSession, run_id) -> list[dict[str, str]]:
    from allin_persistence.published_queries import get_payload

    prepared = get_payload(session, run_id, "analysis-components")
    if prepared is not None:
        return prepared["items"]
    rows = session.execute(
        select(DerivedAnalysisMovement.component, DerivedAnalysisMovement.system)
        .where(
            DerivedAnalysisMovement.calculation_run_id
            == product_run_id(session, run_id, "analysis"),
            DerivedAnalysisMovement.component != "",
            DerivedAnalysisMovement.system != "",
        )
        .distinct()
        .order_by(DerivedAnalysisMovement.component, DerivedAnalysisMovement.system)
    )
    return [{"component": component, "system": system} for component, system in rows]


def _output_read(row, sites=()):
    return {
        **{
            key: getattr(row, key)
            for key in (
                "id",
                "movement_date",
                "work_order",
                "padron",
                "family",
                "code",
                "description",
                "unit",
                "component",
                "system",
                "condition",
            )
        },
        "sites": list(sites),
        "quantity": float(row.quantity),
        "odometer_km": _optional_number(row.odometer_km),
    }


def _output_context(session, calculation_id):
    batch, run = preventive_publication(session, calculation_id)
    source = product_run_id(session, run.id, "analysis")
    return run, {
        "batch_key": batch.batch_key,
        "calculation_id": run.id,
        "source_calculation_id": source,
        "calculated_at": run.published_at,
    }


def _movement_criteria(statement, model, condition, exact_system, component_scope, query):
    if condition:
        statement = statement.where(model.condition == condition)
    if exact_system is not None:
        statement = statement.where(model.system == exact_system)
    if component_scope is not None:
        from allin_api.analysis_panel import scope_filter

        statement = statement.where(*scope_filter(model, component_scope))
    if query.strip():
        statement = statement.where(
            search_fields_condition(
                (
                    model.description,
                    model.code,
                    model.component,
                    model.system,
                    model.padron,
                    model.work_order,
                ),
                query,
                joined=True,
            )
        )
    return statement


def _movement_list_scope(statement, model, date_from, date_to, component, padron, family, system):
    if date_from:
        statement = statement.where(model.movement_date >= date_from)
    if date_to:
        statement = statement.where(model.movement_date <= date_to)
    for column, values in (
        (model.component, component),
        (model.padron, padron),
        (model.family, family),
        (model.system, system),
    ):
        normalized = [normalize_identifier(value) for value in values or [] if value.strip()]
        if normalized:
            statement = statement.where(column.in_(normalized))
    return statement


@router.get("/movimientos", response_model=AnalysisOutputPageRead)
def list_analysis_outputs(
    session: DatabaseSession,
    site: Annotated[list[str] | None, Query()] = None,
    component_scope: str | None = None,
    condition: str | None = None,
    exact_system: str | None = None,
    calculation_id: UUID | None = None,
    query: str = Query("", max_length=200),
    date_from: date | None = None,
    date_to: date | None = None,
    component: Annotated[
        list[Annotated[str, Field(max_length=300)]] | None, Query(max_length=500)
    ] = None,
    padron: Annotated[
        list[Annotated[str, Field(max_length=50)]] | None, Query(max_length=500)
    ] = None,
    family: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None, Query(max_length=500)
    ] = None,
    system: Annotated[
        list[Annotated[str, Field(max_length=300)]] | None, Query(max_length=500)
    ] = None,
    sort: Literal["date_desc", "date_asc"] = "date_desc",
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "La fecha inicial no puede ser posterior a la fecha final.")
    run, context = _output_context(session, calculation_id)
    DerivedAnalysisMovement = movement_model(session, run.id, site)
    statement = select(DerivedAnalysisMovement).where(
        DerivedAnalysisMovement.calculation_run_id == context["source_calculation_id"]
    )
    statement = _movement_criteria(
        statement, DerivedAnalysisMovement, condition, exact_system, component_scope, query
    )
    statement = _movement_list_scope(
        statement, DerivedAnalysisMovement, date_from, date_to, component, padron, family, system
    )
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    order = (DerivedAnalysisMovement.movement_date, DerivedAnalysisMovement.id)
    rows = session.scalars(
        statement.order_by(
            *[value.desc() if sort == "date_desc" else value.asc() for value in order]
        )
        .offset(offset)
        .limit(limit)
    )
    rows = list(rows)
    site_map = output_sites(session, [row.id for row in rows])
    return AnalysisOutputPageRead(
        items=[_output_read(row, site_map[row.id]) for row in rows],
        total=total,
        offset=offset,
        limit=limit,
        options=_options(session, run.id),
        **context,
    )


@router.get("/movimientos/{identity}", response_model=AnalysisOutputDetailRead)
def get_analysis_output(
    identity: Annotated[int, Path(ge=1)],
    session: DatabaseSession,
    calculation_id: UUID,
):
    _, context = _output_context(session, calculation_id)
    row = session.scalar(
        select(DerivedAnalysisMovement).where(
            DerivedAnalysisMovement.id == identity,
            DerivedAnalysisMovement.calculation_run_id == context["source_calculation_id"],
        )
    )
    if row is None:
        raise HTTPException(404, "La salida no pertenece a esta publicación.")
    from allin_persistence.models import DerivedAnalysisSite

    attributions = list(
        session.scalars(
            select(DerivedAnalysisSite)
            .where(DerivedAnalysisSite.movement_id == row.id)
            .order_by(DerivedAnalysisSite.site)
        )
    )
    item = _output_read(row, output_sites(session, [row.id])[row.id])
    item["site_attributions"] = [
        dict(site=a.site, quantity=str(a.quantity), source_rows=a.source_rows) for a in attributions
    ]
    return AnalysisOutputDetailRead(item=item, **context)


def _analysis_publication(session, calculation_id):
    if calculation_id is not None:
        batch, run = preventive_publication(session, calculation_id)
    else:
        batch = _latest_batch(session)
        run = _latest_calculation_run(session, batch.id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Todavía no existe un cálculo publicado para Análisis.",
        )

    return batch, run


def _check_date_range(date_from, date_to):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "La fecha inicial no puede ser posterior a la fecha final.")


def _monthly_movements(session, movement, filters):
    evolution_rows = session.execute(
        select(
            movement.movement_month,
            func.count(movement.id),
            func.coalesce(func.sum(movement.quantity), 0),
            func.sum(movement.estimated_cost),
        )
        .where(*filters)
        .group_by(movement.movement_month)
        .order_by(movement.movement_month)
    )

    return [
        {
            "month": month,
            "outputs": int(outputs),
            "quantity": _number(quantity),
            "estimated_cost": _optional_number(cost),
        }
        for month, outputs, quantity, cost in evolution_rows
    ]


def _movement_ranking(session, movement, filters, dimension, ranking_metric):
    dimension_column = getattr(movement, dimension)
    outputs_expression = func.count(movement.id)
    quantity_expression = func.coalesce(func.sum(movement.quantity), 0)
    cost_expression = func.sum(movement.estimated_cost)
    order_expression = {
        "outputs": outputs_expression,
        "quantity": quantity_expression,
        "cost": func.coalesce(cost_expression, 0),
    }[ranking_metric]
    ranking_rows = session.execute(
        select(
            dimension_column,
            outputs_expression,
            quantity_expression,
            cost_expression,
            func.count(distinct(movement.padron)),
            func.max(movement.movement_date),
        )
        .where(*filters, dimension_column != "")
        .group_by(dimension_column)
        .order_by(order_expression.desc(), dimension_column)
        .limit(10)
    )

    return [
        {
            "label": label,
            "outputs": int(outputs),
            "quantity": _number(quantity),
            "estimated_cost": _optional_number(cost),
            "affected_vehicles": int(vehicles),
            "latest_movement_date": latest,
        }
        for label, outputs, quantity, cost, vehicles, latest in ranking_rows
    ]


def _movement_filters(movement, date_from, date_to, choices, *, uppercase=()):
    filters = []
    if date_from:
        filters.append(movement.movement_date >= date_from)
    if date_to:
        filters.append(movement.movement_date <= date_to)
    for field, selected in choices.items():
        values = [text for item in selected or [] if (text := normalize_identifier(item))]
        if values:
            if field in uppercase:
                values = [value.upper() for value in values]
            filters.append(getattr(movement, field).in_(values))
    return filters


@router.get("/general", response_model=AnalysisGeneralRead)
@cached_publication_read
def get_analysis_general(
    session: DatabaseSession,
    site: Annotated[list[str] | None, Query()] = None,
    calculation_id: UUID | None = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    family: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None, Query(max_length=500)
    ] = None,
    system: Annotated[
        list[Annotated[str, Field(max_length=300)]] | None, Query(max_length=500)
    ] = None,
    component: Annotated[
        list[Annotated[str, Field(max_length=300)]] | None, Query(max_length=500)
    ] = None,
    padron: Annotated[
        list[Annotated[str, Field(max_length=50)]] | None, Query(max_length=500)
    ] = None,
    ranking_dimension: RankingDimension = "component",
    ranking_metric: RankingMetric = "outputs",
) -> AnalysisGeneralRead:
    _check_date_range(date_from, date_to)
    batch, run = _analysis_publication(session, calculation_id)
    DerivedAnalysisMovement = movement_model(session, run.id, site)
    filters = [
        DerivedAnalysisMovement.calculation_run_id == product_run_id(session, run.id, "analysis")
    ]
    filters.extend(
        _movement_filters(
            DerivedAnalysisMovement,
            date_from,
            date_to,
            {"family": family, "system": system, "component": component, "padron": padron},
        )
    )
    kpi = session.execute(
        select(
            func.count(DerivedAnalysisMovement.id),
            func.coalesce(func.sum(DerivedAnalysisMovement.quantity), 0),
            func.sum(DerivedAnalysisMovement.estimated_cost),
            func.count(DerivedAnalysisMovement.estimated_cost),
            func.count(distinct(DerivedAnalysisMovement.padron)),
            func.count(distinct(DerivedAnalysisMovement.family)),
            func.count(distinct(DerivedAnalysisMovement.system)),
            func.count(distinct(DerivedAnalysisMovement.component)),
            func.count(distinct(DerivedAnalysisMovement.code)),
            func.max(DerivedAnalysisMovement.movement_date),
        ).where(*filters)
    ).one()
    output_count = int(kpi[0] or 0)
    priced_count = int(kpi[3] or 0)

    return AnalysisGeneralRead(
        rules_version=ANALYSIS_RULES_VERSION,
        kpis={
            "outputs": output_count,
            "quantity": _number(kpi[1]),
            "estimated_cost": _optional_number(kpi[2]),
            "priced_outputs": priced_count,
            "unpriced_outputs": output_count - priced_count,
            "affected_vehicles": int(kpi[4] or 0),
            "affected_families": int(kpi[5] or 0),
            "affected_systems": int(kpi[6] or 0),
            "affected_components": int(kpi[7] or 0),
            "erp_codes": int(kpi[8] or 0),
            "latest_movement_date": kpi[9],
        },
        evolution=_monthly_movements(session, DerivedAnalysisMovement, filters),
        ranking=_movement_ranking(
            session, DerivedAnalysisMovement, filters, ranking_dimension, ranking_metric
        ),
        ranking_dimension=ranking_dimension,
        ranking_metric=ranking_metric,
        ranking_dimensions=RANKING_DIMENSIONS,
        ranking_metrics=RANKING_METRICS,
        options=_options(session, run.id),
        batch_key=batch.batch_key,
        calculation_id=run.id,
        calculated_at=run.published_at,
    )


def _component_scope(session, movement, origin, component, system):
    component_value = normalize_identifier(component)
    system_value = normalize_identifier(system)
    if component_value and not system_value:
        systems = list(
            session.scalars(
                select(movement.system)
                .where(
                    movement.calculation_run_id == origin,
                    movement.component == component_value,
                    movement.system != "",
                )
                .distinct()
                .order_by(movement.system)
            )
        )
        if len(systems) > 1:
            raise HTTPException(422, "El componente pertenece a varios sistemas; selecciona uno.")
        if systems:
            system_value = systems[0]

    identity_filters = [movement.calculation_run_id == origin]
    if component_value:
        identity_filters.extend(
            [
                movement.component == component_value,
                movement.system == system_value,
            ]
        )

    return component_value, system_value, identity_filters


def _component_kpis(session, movement, filters):
    kpi = session.execute(
        select(
            func.count(movement.id),
            func.sum(movement.estimated_cost),
            func.count(movement.estimated_cost),
            func.count(distinct(movement.padron)),
            func.count(distinct(movement.family)),
            func.count(distinct(movement.code)),
            func.max(movement.movement_date),
        ).where(*filters)
    ).one()
    output_count = int(kpi[0] or 0)
    priced_count = int(kpi[2] or 0)

    return {
        "outputs": output_count,
        "estimated_cost": _optional_number(kpi[1]),
        "priced_outputs": priced_count,
        "unpriced_outputs": output_count - priced_count,
        "affected_vehicles": int(kpi[3] or 0),
        "affected_families": int(kpi[4] or 0),
        "erp_codes": int(kpi[5] or 0),
        "latest_movement_date": kpi[6],
    }


@router.get("/componentes", response_model=AnalysisComponentRead)
@cached_publication_read
def get_analysis_component(
    session: DatabaseSession,
    site: Annotated[list[str] | None, Query()] = None,
    calculation_id: UUID | None = None,
    component: Annotated[str, Query(max_length=300)] = "",
    system: Annotated[str, Query(max_length=300)] = "",
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    family: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None, Query(max_length=500)
    ] = None,
    padron: Annotated[
        list[Annotated[str, Field(max_length=50)]] | None, Query(max_length=500)
    ] = None,
    condition: Annotated[
        list[Annotated[str, Field(max_length=30)]] | None, Query(max_length=500)
    ] = None,
    unit: Annotated[
        list[Annotated[str, Field(max_length=50)]] | None, Query(max_length=500)
    ] = None,
    ranking_dimension: ComponentRankingDimension = "padron",
    ranking_metric: ComponentRankingMetric = "outputs",
) -> AnalysisComponentRead:
    _check_date_range(date_from, date_to)
    if system and not component:
        raise HTTPException(422, "Selecciona primero un componente.")

    batch, run = _analysis_publication(session, calculation_id)
    DerivedAnalysisMovement = movement_model(session, run.id, site)
    component_value, system_value, identity_filters = _component_scope(
        session,
        DerivedAnalysisMovement,
        product_run_id(session, run.id, "analysis"),
        component,
        system,
    )

    def scoped_values(column) -> list[str]:
        return list(
            session.scalars(
                select(column).where(*identity_filters, column != "").distinct().order_by(column)
            )
        )

    min_date, max_date = session.execute(
        select(
            func.min(DerivedAnalysisMovement.movement_date),
            func.max(DerivedAnalysisMovement.movement_date),
        ).where(*identity_filters)
    ).one()
    common = {
        "rules_version": ANALYSIS_COMPONENT_RULES_VERSION,
        "selection_required": not bool(component_value and system_value),
        "component": component_value,
        "system": system_value,
        "ranking_dimension": ranking_dimension,
        "ranking_metric": ranking_metric,
        "ranking_dimensions": COMPONENT_RANKING_DIMENSIONS,
        "ranking_metrics": COMPONENT_RANKING_METRICS,
        "component_options": _component_options(session, run.id),
        "families": scoped_values(DerivedAnalysisMovement.family),
        "padrones": scoped_values(DerivedAnalysisMovement.padron),
        "conditions": COMPONENT_CONDITIONS,
        "units": scoped_values(DerivedAnalysisMovement.unit),
        "min_date": min_date,
        "max_date": max_date,
        "batch_key": batch.batch_key,
        "calculation_id": run.id,
        "calculated_at": run.published_at,
    }
    if common["selection_required"]:
        return AnalysisComponentRead(
            **common,
            kpis={
                "outputs": 0,
                "estimated_cost": None,
                "priced_outputs": 0,
                "unpriced_outputs": 0,
                "affected_vehicles": 0,
                "affected_families": 0,
                "erp_codes": 0,
                "latest_movement_date": None,
            },
            quantities_by_unit=[],
            evolution=[],
            ranking=[],
            recent_movements=[],
            recent_total=0,
        )

    filters = identity_filters + _movement_filters(
        DerivedAnalysisMovement,
        date_from,
        date_to,
        {"family": family, "padron": padron, "condition": condition, "unit": unit},
        uppercase=("condition", "unit"),
    )
    kpis = _component_kpis(session, DerivedAnalysisMovement, filters)
    quantity_rows = session.execute(
        select(
            DerivedAnalysisMovement.unit,
            func.coalesce(func.sum(DerivedAnalysisMovement.quantity), 0),
            func.count(DerivedAnalysisMovement.id),
        )
        .where(*filters)
        .group_by(DerivedAnalysisMovement.unit)
        .order_by(DerivedAnalysisMovement.unit)
    )
    recent_rows = session.scalars(
        select(DerivedAnalysisMovement)
        .where(*filters)
        .order_by(
            DerivedAnalysisMovement.movement_date.desc(),
            DerivedAnalysisMovement.id.desc(),
        )
        .limit(40)
    ).all()

    return AnalysisComponentRead(
        **common,
        kpis=kpis,
        quantities_by_unit=[
            {
                "unit": current_unit or "SIN UNIDAD",
                "quantity": _number(quantity),
                "outputs": int(outputs),
            }
            for current_unit, quantity, outputs in quantity_rows
        ],
        evolution=_monthly_movements(session, DerivedAnalysisMovement, filters),
        ranking=_movement_ranking(
            session, DerivedAnalysisMovement, filters, ranking_dimension, ranking_metric
        ),
        recent_movements=[
            {
                "id": row.id,
                "movement_date": row.movement_date,
                "work_order": row.work_order,
                "padron": row.padron,
                "family": row.family,
                "code": row.code,
                "description": row.description,
                "quantity": _number(row.quantity),
                "unit": row.unit or "SIN UNIDAD",
                "condition": row.condition,
                "estimated_cost": _optional_number(row.estimated_cost),
                "odometer_km": _optional_number(row.odometer_km),
            }
            for row in recent_rows
        ],
        recent_total=kpis["outputs"],
    )


def _repeated_search_condition(query, session):
    case_row = DerivedRepeatedOutputCase
    fields = (case_row.component, case_row.system, case_row.padron, case_row.family)
    if text_search(query).wildcard:
        return (
            search_fields_condition(fields, query)
            | search_array_condition(case_row.codes, query, session)
            | search_json_values_condition(case_row.events, query, session)
        )
    return search_fields_condition(
        (*fields, cast(case_row.codes, Text), cast(case_row.events, Text)), query, joined=True
    )


def _repeated_scope_filters(
    session, run_id, *, system, component_scope, query, date_from, date_to, site
):
    filters = []
    if system is not None:
        filters.append(DerivedRepeatedOutputCase.system == system)
    if component_scope is not None:
        from allin_api.analysis_panel import scope_filter

        filters.extend(scope_filter(DerivedRepeatedOutputCase, component_scope))
    if not text_search(query).unrestricted:
        filters.append(_repeated_search_condition(query, session))
    if date_from:
        filters.append(DerivedRepeatedOutputCase.end_date >= date_from)
    if date_to:
        filters.append(DerivedRepeatedOutputCase.start_date <= date_to)
    if site:
        filters.append(
            participation(session, run_id, "repeated", DerivedRepeatedOutputCase.id, site)
        )
    return filters


def _repeated_selection_filters(selections):
    for column, values in selections:
        names = map(normalize_identifier, values or ())
        normalized = [name.upper() for name in names if name]
        if normalized:
            yield func.upper(column).in_(normalized)


def _repeated_publication(session, calculation_id):
    if calculation_id is not None:
        return preventive_publication(session, calculation_id)
    batch = _latest_batch(session)
    run = _latest_calculation_run(session, batch.id)
    if run is None or run.published_at is None:
        raise HTTPException(503, "Todavía no existe un cálculo publicado para Análisis.")
    return batch, run


@router.get("/salidas-repetidas", response_model=RepeatedOutputPanelRead)
@cached_publication_read
def get_repeated_outputs(
    session: DatabaseSession,
    site: Annotated[list[str] | None, Query()] = None,
    component_scope: str | None = None,
    system: str | None = None,
    calculation_id: UUID | None = None,
    query: str = Query("", max_length=200),
    sort: Literal["priority", "date_desc"] = "date_desc",
    include_events: bool = True,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    family: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None, Query(max_length=500)
    ] = None,
    component: Annotated[
        list[Annotated[str, Field(max_length=300)]] | None, Query(max_length=500)
    ] = None,
    padron: Annotated[
        list[Annotated[str, Field(max_length=50)]] | None, Query(max_length=500)
    ] = None,
    case_type: Annotated[
        list[Annotated[str, Field(max_length=50)]] | None, Query(max_length=500)
    ] = None,
    severity: Annotated[
        list[Annotated[str, Field(max_length=30)]] | None, Query(max_length=500)
    ] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> RepeatedOutputPanelRead:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "La fecha inicial no puede ser posterior a la fecha final.")
    batch, run = _repeated_publication(session, calculation_id)
    source_run_id = product_run_id(session, run.id, "repeated")
    base = DerivedRepeatedOutputCase.calculation_run_id == source_run_id
    selections = (
        (DerivedRepeatedOutputCase.family, family),
        (DerivedRepeatedOutputCase.component, component),
        (DerivedRepeatedOutputCase.padron, padron),
        (DerivedRepeatedOutputCase.case_type, case_type),
        (DerivedRepeatedOutputCase.severity, severity),
    )
    scope = _repeated_scope_filters(
        session,
        run.id,
        system=system,
        component_scope=component_scope,
        query=query,
        date_from=date_from,
        date_to=date_to,
        site=site,
    )
    filters = [base, *scope, *_repeated_selection_filters(selections)]

    def options(column) -> list[str]:
        return list(
            session.scalars(select(column).where(base, column != "").distinct().order_by(column))
        )

    count_rows = session.execute(
        select(DerivedRepeatedOutputCase.case_type, func.count())
        .where(*filters)
        .group_by(DerivedRepeatedOutputCase.case_type)
    ).all()
    counts = {key: int(count) for key, count in count_rows}
    ordering = [DerivedRepeatedOutputCase.end_date.desc(), DerivedRepeatedOutputCase.id.desc()]
    if sort == "priority":
        ordering.insert(
            0,
            case(
                {key: rank for rank, key in enumerate(REPEATED_OUTPUT_SEVERITY_ORDER)},
                value=func.lower(DerivedRepeatedOutputCase.severity),
                else_=len(REPEATED_OUTPUT_SEVERITY_ORDER),
            ),
        )
    statement = select(DerivedRepeatedOutputCase)
    if not include_events:
        statement = statement.options(defer(DerivedRepeatedOutputCase.events))
    rows = session.scalars(
        statement.where(*filters).order_by(*ordering).offset(offset).limit(limit)
    ).all()

    site_evidence = evidence_map(session, run.id, "repeated", [r.id for r in rows])
    return RepeatedOutputPanelRead(
        **{
            k: v
            for k, v in publication_sites(session, run.id).items()
            if k in ("sites", "sites_available")
        },
        rules_version=REPEATED_OUTPUTS_RULES_VERSION,
        items=[
            _repeated_case_read(
                row, include_events=include_events, site_evidence=site_evidence.get(str(row.id), {})
            )
            for row in rows
        ],
        total=sum(counts.values()),
        offset=offset,
        limit=limit,
        counts=counts,
        families=options(DerivedRepeatedOutputCase.family),
        components=options(DerivedRepeatedOutputCase.component),
        padrones=options(DerivedRepeatedOutputCase.padron),
        case_types=CASE_TYPES,
        severities=SEVERITIES,
        batch_key=batch.batch_key,
        calculation_id=run.id,
        calculated_at=run.published_at,
        source_calculation_id=source_run_id,
    )


def _repeated_case_read(row, *, include_events=True, site_evidence=None):
    site_evidence = site_evidence or {}
    return RepeatedOutputCaseRead.model_validate(
        {
            **{
                key: getattr(row, key)
                for key in RepeatedOutputCaseRead.model_fields
                if key not in ("events", "sites")
            },
            "sites": site_evidence.get("sites", []),
            "events": site_evidence.get("events", row.events) if include_events else [],
        }
    )


@router.get("/salidas-repetidas/{identity}", response_model=RepeatedOutputDetailRead)
def get_repeated_output_detail(
    identity: Annotated[int, Path(ge=1)], session: DatabaseSession, calculation_id: UUID
):
    batch, run = preventive_publication(session, calculation_id)
    source = product_run_id(session, run.id, "repeated")
    row = session.scalar(
        select(DerivedRepeatedOutputCase).where(
            DerivedRepeatedOutputCase.id == identity,
            DerivedRepeatedOutputCase.calculation_run_id == source,
        )
    )
    if row is None:
        raise HTTPException(404, "El caso no pertenece a esta publicación.")
    return RepeatedOutputDetailRead(
        item=_repeated_case_read(
            row,
            site_evidence=evidence_map(session, run.id, "repeated", [row.id]).get(str(row.id), {}),
        ),
        calculation_id=run.id,
        source_calculation_id=source,
        batch_key=batch.batch_key,
        calculated_at=run.published_at,
    )


@router.get("/sedes")
@cached_publication_read
def site_options(session: DatabaseSession, calculation_id: UUID):
    _, run = preventive_publication(session, calculation_id)
    return {"calculation_id": run.id, **publication_sites(session, run.id)}
