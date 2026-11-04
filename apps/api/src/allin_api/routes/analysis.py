"""Read-only queries over the Analysis snapshot published by the worker."""

from datetime import date
from typing import Annotated, Literal

from allin_contracts import AnalysisComponentRead, AnalysisGeneralRead, RepeatedOutputPanelRead
from allin_core import (
    ANALYSIS_COMPONENT_RULES_VERSION,
    ANALYSIS_RULES_VERSION,
    REPEATED_OUTPUTS_RULES_VERSION,
    normalize_identifier,
)
from allin_persistence import DerivedAnalysisMovement, DerivedRepeatedOutputCase
from allin_persistence.products import product_run_id
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import Field
from sqlalchemy import distinct, func, select

from allin_api.published_cache import cached_publication_read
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
        return prepared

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


@router.get("/general", response_model=AnalysisGeneralRead)
@cached_publication_read
def get_analysis_general(
    session: DatabaseSession,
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
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "La fecha inicial no puede ser posterior a la fecha final.")

    batch = _latest_batch(session)
    run = _latest_calculation_run(session, batch.id)
    if run is None or run.published_at is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Todavía no existe un cálculo publicado para Análisis.",
        )

    filters = [
        DerivedAnalysisMovement.calculation_run_id == product_run_id(session, run.id, "analysis")
    ]
    if date_from:
        filters.append(DerivedAnalysisMovement.movement_date >= date_from)
    if date_to:
        filters.append(DerivedAnalysisMovement.movement_date <= date_to)
    for column, value in (
        (DerivedAnalysisMovement.family, family),
        (DerivedAnalysisMovement.system, system),
        (DerivedAnalysisMovement.component, component),
        (DerivedAnalysisMovement.padron, padron),
    ):
        normalized = [
            normalize_identifier(entry) for entry in value or [] if normalize_identifier(entry)
        ]
        if normalized:
            filters.append(column.in_(normalized))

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

    evolution_rows = session.execute(
        select(
            DerivedAnalysisMovement.movement_month,
            func.count(DerivedAnalysisMovement.id),
            func.coalesce(func.sum(DerivedAnalysisMovement.quantity), 0),
            func.sum(DerivedAnalysisMovement.estimated_cost),
        )
        .where(*filters)
        .group_by(DerivedAnalysisMovement.movement_month)
        .order_by(DerivedAnalysisMovement.movement_month)
    )

    dimension_column = {
        "component": DerivedAnalysisMovement.component,
        "system": DerivedAnalysisMovement.system,
        "family": DerivedAnalysisMovement.family,
        "padron": DerivedAnalysisMovement.padron,
    }[ranking_dimension]
    outputs_expression = func.count(DerivedAnalysisMovement.id)
    quantity_expression = func.coalesce(func.sum(DerivedAnalysisMovement.quantity), 0)
    cost_expression = func.sum(DerivedAnalysisMovement.estimated_cost)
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
            func.count(distinct(DerivedAnalysisMovement.padron)),
            func.max(DerivedAnalysisMovement.movement_date),
        )
        .where(*filters, dimension_column != "")
        .group_by(dimension_column)
        .order_by(order_expression.desc(), dimension_column)
        .limit(10)
    )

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
        evolution=[
            {
                "month": month,
                "outputs": int(outputs),
                "quantity": _number(quantity),
                "estimated_cost": _optional_number(cost),
            }
            for month, outputs, quantity, cost in evolution_rows
        ],
        ranking=[
            {
                "label": label,
                "outputs": int(outputs),
                "quantity": _number(quantity),
                "estimated_cost": _optional_number(cost),
                "affected_vehicles": int(vehicles),
                "latest_movement_date": latest,
            }
            for label, outputs, quantity, cost, vehicles, latest in ranking_rows
        ],
        ranking_dimension=ranking_dimension,
        ranking_metric=ranking_metric,
        ranking_dimensions=RANKING_DIMENSIONS,
        ranking_metrics=RANKING_METRICS,
        options=_options(session, run.id),
        batch_key=batch.batch_key,
        calculation_id=run.id,
        calculated_at=run.published_at,
    )


@router.get("/componentes", response_model=AnalysisComponentRead)
@cached_publication_read
def get_analysis_component(
    session: DatabaseSession,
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
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "La fecha inicial no puede ser posterior a la fecha final.")
    if system and not component:
        raise HTTPException(422, "Selecciona primero un componente.")

    batch = _latest_batch(session)
    run = _latest_calculation_run(session, batch.id)
    if run is None or run.published_at is None:
        raise HTTPException(503, "Todavía no existe un cálculo publicado para Análisis.")

    component_value = normalize_identifier(component)
    system_value = normalize_identifier(system)
    if component_value and not system_value:
        systems = list(
            session.scalars(
                select(DerivedAnalysisMovement.system)
                .where(
                    DerivedAnalysisMovement.calculation_run_id
                    == product_run_id(session, run.id, "analysis"),
                    DerivedAnalysisMovement.component == component_value,
                    DerivedAnalysisMovement.system != "",
                )
                .distinct()
                .order_by(DerivedAnalysisMovement.system)
            )
        )
        if len(systems) > 1:
            raise HTTPException(422, "El componente pertenece a varios sistemas; selecciona uno.")
        if systems:
            system_value = systems[0]

    identity_filters = [
        DerivedAnalysisMovement.calculation_run_id == product_run_id(session, run.id, "analysis")
    ]
    if component_value:
        identity_filters.extend(
            [
                DerivedAnalysisMovement.component == component_value,
                DerivedAnalysisMovement.system == system_value,
            ]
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

    filters = list(identity_filters)
    if date_from:
        filters.append(DerivedAnalysisMovement.movement_date >= date_from)
    if date_to:
        filters.append(DerivedAnalysisMovement.movement_date <= date_to)
    for column, value in (
        (DerivedAnalysisMovement.family, family),
        (DerivedAnalysisMovement.padron, padron),
        (DerivedAnalysisMovement.condition, condition),
        (DerivedAnalysisMovement.unit, unit),
    ):
        normalized = [
            normalize_identifier(entry) for entry in value or [] if normalize_identifier(entry)
        ]
        if normalized:
            uppercase_columns = {
                DerivedAnalysisMovement.condition,
                DerivedAnalysisMovement.unit,
            }
            filters.append(
                column.in_(
                    [
                        entry.upper() if column in uppercase_columns else entry
                        for entry in normalized
                    ]
                )
            )

    kpi = session.execute(
        select(
            func.count(DerivedAnalysisMovement.id),
            func.sum(DerivedAnalysisMovement.estimated_cost),
            func.count(DerivedAnalysisMovement.estimated_cost),
            func.count(distinct(DerivedAnalysisMovement.padron)),
            func.count(distinct(DerivedAnalysisMovement.family)),
            func.count(distinct(DerivedAnalysisMovement.code)),
            func.max(DerivedAnalysisMovement.movement_date),
        ).where(*filters)
    ).one()
    output_count = int(kpi[0] or 0)
    priced_count = int(kpi[2] or 0)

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
    evolution_rows = session.execute(
        select(
            DerivedAnalysisMovement.movement_month,
            func.count(DerivedAnalysisMovement.id),
            func.coalesce(func.sum(DerivedAnalysisMovement.quantity), 0),
            func.sum(DerivedAnalysisMovement.estimated_cost),
        )
        .where(*filters)
        .group_by(DerivedAnalysisMovement.movement_month)
        .order_by(DerivedAnalysisMovement.movement_month)
    )

    dimension_column = {
        "padron": DerivedAnalysisMovement.padron,
        "family": DerivedAnalysisMovement.family,
        "code": DerivedAnalysisMovement.code,
    }[ranking_dimension]
    outputs_expression = func.count(DerivedAnalysisMovement.id)
    cost_expression = func.sum(DerivedAnalysisMovement.estimated_cost)
    order_expression = (
        outputs_expression if ranking_metric == "outputs" else func.coalesce(cost_expression, 0)
    )
    ranking_rows = session.execute(
        select(
            dimension_column,
            outputs_expression,
            func.coalesce(func.sum(DerivedAnalysisMovement.quantity), 0),
            cost_expression,
            func.count(distinct(DerivedAnalysisMovement.padron)),
            func.max(DerivedAnalysisMovement.movement_date),
        )
        .where(*filters, dimension_column != "")
        .group_by(dimension_column)
        .order_by(order_expression.desc(), dimension_column)
        .limit(10)
    )
    recent_total = int(
        session.scalar(select(func.count()).select_from(DerivedAnalysisMovement).where(*filters))
        or 0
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
        kpis={
            "outputs": output_count,
            "estimated_cost": _optional_number(kpi[1]),
            "priced_outputs": priced_count,
            "unpriced_outputs": output_count - priced_count,
            "affected_vehicles": int(kpi[3] or 0),
            "affected_families": int(kpi[4] or 0),
            "erp_codes": int(kpi[5] or 0),
            "latest_movement_date": kpi[6],
        },
        quantities_by_unit=[
            {
                "unit": current_unit or "SIN UNIDAD",
                "quantity": _number(quantity),
                "outputs": int(outputs),
            }
            for current_unit, quantity, outputs in quantity_rows
        ],
        evolution=[
            {
                "month": month,
                "outputs": int(outputs),
                "quantity": _number(quantity),
                "estimated_cost": _optional_number(cost),
            }
            for month, outputs, quantity, cost in evolution_rows
        ],
        ranking=[
            {
                "label": label,
                "outputs": int(outputs),
                "quantity": _number(quantity),
                "estimated_cost": _optional_number(cost),
                "affected_vehicles": int(vehicles),
                "latest_movement_date": latest,
            }
            for label, outputs, quantity, cost, vehicles, latest in ranking_rows
        ],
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
        recent_total=recent_total,
    )


@router.get("/salidas-repetidas", response_model=RepeatedOutputPanelRead)
@cached_publication_read
def get_repeated_outputs(
    session: DatabaseSession,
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
    batch = _latest_batch(session)
    run = _latest_calculation_run(session, batch.id)
    if run is None or run.published_at is None:
        raise HTTPException(503, "Todavía no existe un cálculo publicado para Análisis.")

    base = [
        DerivedRepeatedOutputCase.calculation_run_id == product_run_id(session, run.id, "repeated")
    ]
    filters = list(base)
    if date_from:
        filters.append(DerivedRepeatedOutputCase.end_date >= date_from)
    if date_to:
        filters.append(DerivedRepeatedOutputCase.start_date <= date_to)
    for column, value in (
        (DerivedRepeatedOutputCase.family, family),
        (DerivedRepeatedOutputCase.component, component),
        (DerivedRepeatedOutputCase.padron, padron),
        (DerivedRepeatedOutputCase.case_type, case_type),
        (DerivedRepeatedOutputCase.severity, severity),
    ):
        normalized = [
            normalize_identifier(entry).upper()
            for entry in value or []
            if normalize_identifier(entry)
        ]
        if normalized:
            filters.append(func.upper(column).in_(normalized))

    def options(column) -> list[str]:
        return list(
            session.scalars(select(column).where(*base, column != "").distinct().order_by(column))
        )

    count_rows = session.execute(
        select(DerivedRepeatedOutputCase.case_type, func.count())
        .where(*filters)
        .group_by(DerivedRepeatedOutputCase.case_type)
    ).all()
    total = int(
        session.scalar(select(func.count()).select_from(DerivedRepeatedOutputCase).where(*filters))
        or 0
    )
    rows = session.scalars(
        select(DerivedRepeatedOutputCase)
        .where(*filters)
        .order_by(DerivedRepeatedOutputCase.end_date.desc(), DerivedRepeatedOutputCase.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    def value(number) -> float | None:
        return float(number) if number is not None else None

    return RepeatedOutputPanelRead(
        rules_version=REPEATED_OUTPUTS_RULES_VERSION,
        items=[
            {
                "id": row.id,
                "case_type": row.case_type,
                "reason_code": row.reason_code,
                "severity": row.severity,
                "padron": row.padron,
                "family": row.family,
                "component": row.component,
                "system": row.system,
                "start_date": row.start_date,
                "end_date": row.end_date,
                "start_km": value(row.start_km),
                "end_km": value(row.end_km),
                "quantity_total": value(row.quantity_total),
                "unit": row.unit,
                "event_count": row.event_count,
                "codes": row.codes,
                "median_quantity": value(row.median_quantity),
                "median_scope": row.median_scope,
                "median_sample_count": row.median_sample_count,
                "days_between": row.days_between,
                "km_between": value(row.km_between),
                "frequency_km": value(row.frequency_km),
                "life_percent": value(row.life_percent),
                "quota_quantity": value(row.quota_quantity),
                "tolerance_percent": value(row.tolerance_percent),
                "effective_limit": value(row.effective_limit),
                "window_km": value(row.window_km),
                "excess_quantity": value(row.excess_quantity),
                "usage_percent": value(row.usage_percent),
                "incomplete": row.incomplete,
                "issues": row.issues,
                "events": row.events,
            }
            for row in rows
        ],
        total=total,
        offset=offset,
        limit=limit,
        counts={key: int(count) for key, count in count_rows},
        families=options(DerivedRepeatedOutputCase.family),
        components=options(DerivedRepeatedOutputCase.component),
        padrones=options(DerivedRepeatedOutputCase.padron),
        case_types=CASE_TYPES,
        severities=SEVERITIES,
        batch_key=batch.batch_key,
        calculation_id=run.id,
        calculated_at=run.published_at,
    )
