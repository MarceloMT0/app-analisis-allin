"""Bounded reads of prepared facts, pinned to a single immutable product."""

from collections import OrderedDict
from datetime import date
from threading import Lock
from typing import Annotated, Literal
from uuid import UUID

from allin_contracts.liquid_consumption import (
    LiquidEvidenceRead,
    LiquidHistoryRead,
    LiquidOptionsRead,
    LiquidRankingRead,
    LiquidRecentRankingRead,
    LiquidRecentRead,
    LiquidRecentVehicle,
)
from allin_core.liquid_consumption import (
    gallons,
    month_periods,
    period_start,
    rank_recent_activity,
)
from allin_core.text_search import text_search
from allin_persistence import CalculationRun
from allin_persistence.liquid_consumption import read_recent_outputs, read_recent_ranking
from allin_persistence.liquid_models import LiquidOutputEvidence as Evidence
from allin_persistence.products import product_run_id
from allin_persistence.published_queries import get_payload
from allin_persistence.sites import select_liquid_windows
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from allin_api.routes.preventivos import DatabaseSession, _latest_batch, _latest_calculation_run

router = APIRouter(prefix="/ficha/consumo-liquidos", tags=["ficha"])
_cache = OrderedDict()
_lock = Lock()


def publication(session, calculation_id):
    run = session.get(CalculationRun, calculation_id)
    if not run or run.status != "published" or run.calculation_type != "preventive_status":
        raise HTTPException(404, "Publicación de Ficha no encontrada.")
    source = product_run_id(session, run.id, "liquid_consumption")
    metadata = get_payload(session, source, "liquid-consumption-ready")
    if not metadata:
        raise HTTPException(503, "Consumo de líquidos pendiente de cálculo.")
    return source, metadata


def selected(session, calculation_id, liquid_id, unit):
    source, metadata = publication(session, calculation_id)
    liquid = next((x for x in metadata["liquids"] if x["id"] == liquid_id), None)
    if not liquid or unit != "GLN":
        raise HTTPException(422, "Líquido o unidad no disponible en esta publicación.")
    if not metadata["coverage_start"] or not metadata["coverage_end"]:
        raise HTTPException(503, "Sin cobertura conjunta de Salidas y Kilometraje.")
    return source, metadata, liquid


def validate_period(start, end, metadata):
    if start > end:
        raise HTTPException(422, "La fecha inicial supera la fecha final.")
    if end > date.fromisoformat(metadata["coverage_end"]):
        raise HTTPException(422, "La fecha supera el último dato disponible.")


from allin_persistence.liquid_windows import window_rows  # noqa: E402


@router.get("/opciones", response_model=LiquidOptionsRead)
def options(session: DatabaseSession, calculation_id: UUID | None = None):
    if calculation_id is not None:
        run = session.get(CalculationRun, calculation_id)
        if not run or run.status != "published" or run.calculation_type != "preventive_status":
            raise HTTPException(404, "Publicación de Ficha no encontrada.")
    else:
        batch = _latest_batch(session)
        run = _latest_calculation_run(session, batch.id)
    if run is None:
        return {"calculation_id": None, "available": False}
    source = product_run_id(session, run.id, "liquid_consumption")
    metadata = get_payload(session, source, "liquid-consumption-ready")
    if not metadata:
        return {"calculation_id": run.id, "available": False}
    return {
        **metadata,
        "calculation_id": run.id,
        "available": True,
        "liquids": [{**item, "units": ["GLN"]} for item in metadata["liquids"]],
        "families": sorted({v["family"] for x in metadata["liquids"] for v in x["vehicles"]}),
    }


@router.get("/ranking", response_model=LiquidRankingRead)
def ranking(
    session: DatabaseSession,
    calculation_id: UUID,
    liquid_id: str,
    date_to: date,
    site: Annotated[list[str] | None, Query()] = None,
    unit: str = "GLN",
    family: Annotated[list[str] | None, Query()] = None,
    view: Literal["comparable", "review"] = "comparable",
    sort: Literal["desc", "asc"] = "desc",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    query: Annotated[str, Query(max_length=100)] = "",
):
    source, metadata, liquid = selected(session, calculation_id, liquid_id, unit)
    validate_period(date_to, date_to, metadata)
    all_rows = window_rows(session, source, metadata, liquid, unit, date_to)
    activity_from, all_rows = rank_recent_activity(all_rows, date_to)
    all_rows = select_liquid_windows(session, calculation_id, source, liquid_id, all_rows, site)
    start = min((r["window_start"] for r in all_rows if r["window_start"]), default=date_to)
    search = text_search(query)
    filtered = [
        r
        for r in all_rows
        if (not family or r["family"] in family)
        and search.matches_fields((r["padron"], r["family"]), joined=True)
    ]
    comparable = sum(r["status"] == "comparable" for r in filtered)
    review = len(filtered) - comparable
    rows = [r for r in filtered if r["status"] == view]
    if sort == "asc" and view == "comparable":
        rows.sort(key=lambda r: (r["rate_per_15000_km"], r["padron"]))
    return {
        "calculation_id": calculation_id,
        "date_from": start,
        "date_to": date_to,
        "activity_from": activity_from,
        "items": rows[offset : offset + limit],
        "total": len(rows),
        "offset": offset,
        "limit": limit,
        "comparable_count": comparable,
        "review_count": review,
    }


@router.get("/padrones/{padron}", response_model=LiquidHistoryRead)
def history(
    padron: str,
    session: DatabaseSession,
    calculation_id: UUID,
    liquid_id: str,
    date_to: date,
    site: Annotated[list[str] | None, Query()] = None,
    unit: str = "GLN",
    months: Annotated[int, Query(ge=3, le=12)] = 6,
):
    if months not in (3, 6, 12):
        raise HTTPException(422, "El histórico admite 3, 6 o 12 meses.")
    source, metadata, liquid = selected(session, calculation_id, liquid_id, unit)
    validate_period(date_to, date_to, metadata)
    if not any(v["padron"] == padron for v in liquid["vehicles"]):
        raise HTTPException(404, "Padrón no relacionado con este líquido y unidad.")
    items = []
    coverage_start = date.fromisoformat(metadata["coverage_start"])
    import calendar

    for start, end in month_periods(date_to, months):
        rows = window_rows(session, source, metadata, liquid, unit, end, only_padron=padron)
        rows = select_liquid_windows(session, calculation_id, source, liquid_id, rows, site)
        if not rows:
            continue
        row = rows[0]
        items.append(
            {
                "date_from": start,
                "date_to": end,
                "partial": end.day < calendar.monthrange(end.year, end.month)[1],
                "no_distance_in_month": start >= coverage_start and row["no_distance_in_month"],
                "consumption": row,
            }
        )
    return {"calculation_id": calculation_id, "padron": padron, "items": items}


@router.get("/recientes/padrones", response_model=list[LiquidRecentVehicle])
def recent_vehicles(session: DatabaseSession, calculation_id: UUID, liquid_id: str):
    _, _, liquid = selected(session, calculation_id, liquid_id, "GLN")
    return sorted(liquid["vehicles"], key=lambda v: v["padron"])


def _recent_period(metadata, days):
    end = date.fromisoformat(metadata["coverage_end"])
    return max(date.fromisoformat(metadata["coverage_start"]), period_start(end, int(days))), end


@router.get("/recientes/ranking", response_model=LiquidRecentRankingRead)
def recent_ranking(
    session: DatabaseSession,
    calculation_id: UUID,
    liquid_id: str,
    days: Literal["7", "14"] = "14",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    query: Annotated[str, Query(max_length=100)] = "",
):
    source, metadata, liquid = selected(session, calculation_id, liquid_id, "GLN")
    start, end = _recent_period(metadata, days)
    search = text_search(query)
    rows = [
        row
        for row in read_recent_ranking(session, source, liquid, start, end)
        if search.matches(row["padron"])
    ]
    return {
        "calculation_id": calculation_id,
        "date_from": start,
        "date_to": end,
        "items": rows[offset : offset + limit],
        "total": len(rows),
        "offset": offset,
        "limit": limit,
    }


@router.get("/recientes/padrones/{padron}", response_model=LiquidRecentRead)
def recent_outputs(
    padron: str,
    session: DatabaseSession,
    calculation_id: UUID,
    liquid_id: str,
    days: Literal["7", "14"] = "14",
):
    source, metadata, liquid = selected(session, calculation_id, liquid_id, "GLN")
    if not any(v["padron"] == padron for v in liquid["vehicles"]):
        raise HTTPException(404, "Padrón no relacionado con este líquido y unidad.")
    start, end = _recent_period(metadata, days)
    return {
        "calculation_id": calculation_id,
        **read_recent_outputs(session, source, liquid, padron, start, end),
    }


@router.get("/padrones/{padron}/salidas", response_model=LiquidEvidenceRead)
def evidence(
    padron: str,
    session: DatabaseSession,
    calculation_id: UUID,
    liquid_id: str,
    date_from: date,
    date_to: date,
    site: Annotated[list[str] | None, Query()] = None,
    unit: str = "GLN",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    source, metadata, liquid = selected(session, calculation_id, liquid_id, unit)
    validate_period(date_from, date_to, metadata)
    if not any(v["padron"] == padron for v in liquid["vehicles"]):
        raise HTTPException(404, "Padrón no relacionado con este líquido y unidad.")
    statement = select(Evidence).where(
        Evidence.calculation_run_id == source,
        Evidence.liquid_id == liquid_id,
        Evidence.padron == padron,
        Evidence.day.between(date_from, date_to),
    )
    total = session.scalar(select(func.count()).select_from(statement.subquery()))
    rows = session.scalars(
        statement.order_by(Evidence.day.desc(), Evidence.source_row.desc())
        .offset(offset)
        .limit(limit)
    )
    return {
        "calculation_id": calculation_id,
        "items": [
            {
                "day": r.day,
                "source_row": r.source_row,
                **r.payload,
                "unit": "GLN",
                "quantity": gallons(r.quantity, r.unit),
                "original_quantity": float(r.quantity),
                "original_unit": r.payload.get("original_unit", r.unit),
                "issue": r.payload.get("issue", "")
                or (
                    "Unidad no convertible a galones" if gallons(r.quantity, r.unit) is None else ""
                ),
            }
            for r in rows
        ],
        "total": total,
        "offset": offset,
        "limit": limit,
    }
