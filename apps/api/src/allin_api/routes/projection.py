"""Read-only projection over the latest worker-published result."""

from typing import Annotated
from uuid import UUID

from allin_contracts import ProjectionPanelRead
from allin_contracts.projection import (
    ProjectionDemandRead,
    ProjectionPageRead,
    ProjectionSummaryRead,
    ProjectionVehicleDetailRead,
    ProjectionVehicleSummaryRead,
)
from allin_persistence import CalculationRun, DerivedProjectionSnapshot, ImportBatch
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.products import product_run_id
from allin_persistence.published_queries import get_payload, query_rows
from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select

from allin_api.routes.preventivos import DatabaseSession, _latest_batch, _latest_calculation_run

router = APIRouter(prefix="/proyeccion", tags=["proyeccion"])


@router.get("/preventiva", response_model=ProjectionPanelRead)
def preventive_projection(session: DatabaseSession) -> ProjectionPanelRead:
    batch = _latest_batch(session)
    run = _latest_calculation_run(session, batch.id)
    if run is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "No hay cálculo publicado.")
    snapshot = session.scalar(
        select(DerivedProjectionSnapshot).where(
            DerivedProjectionSnapshot.calculation_run_id
            == product_run_id(session, run.id, "projection"),
            DerivedProjectionSnapshot.horizon_days == 90,
        )
    )
    if snapshot is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "La proyección está pendiente de cálculo."
        )
    return ProjectionPanelRead.model_validate(
        {
            **snapshot.payload,
            "batch_key": batch.batch_key,
            "calculation_id": run.id,
            "calculated_at": run.published_at or run.started_at,
        }
    )


# Additive contracts keep the original snapshot endpoint available to existing callers.


def _publication(session, calculation_id=None):
    if calculation_id:
        run = session.get(CalculationRun, calculation_id)
        if not run or run.status != "published" or run.calculation_type != "preventive_status":
            raise HTTPException(404, "La publicación solicitada no está disponible.")
        batch = session.get(ImportBatch, run.batch_id)
    else:
        batch = _latest_batch(session)
        run = _latest_calculation_run(session, batch.id)
        if run is None:
            raise HTTPException(503, "No hay cálculo publicado.")
    from allin_persistence.telemetry import publication

    publication("preventive_status", run.id)
    return run, {
        "batch_key": batch.batch_key,
        "calculation_id": run.id,
        "calculated_at": run.published_at or run.started_at,
    }


def _legacy(session, run):
    snapshot = session.scalar(
        select(DerivedProjectionSnapshot).where(
            DerivedProjectionSnapshot.calculation_run_id
            == product_run_id(session, run.id, "projection"),
            DerivedProjectionSnapshot.horizon_days == 90,
        )
    )
    if snapshot is None:
        raise HTTPException(503, "La proyección está pendiente de cálculo.")
    return snapshot.payload


def _page(session, statement, offset, limit, metadata):
    total = session.scalar(select(func.count()).select_from(statement.subquery()))
    rows = session.scalars(
        statement.order_by(PublishedQueryData.identity).offset(offset).limit(limit)
    )
    return {
        "items": [r.payload for r in rows],
        "total": total,
        "offset": offset,
        "limit": limit,
        **metadata,
    }


@router.get("/preventiva/resumen", response_model=ProjectionSummaryRead)
def projection_summary(session: DatabaseSession):
    run, metadata = _publication(session)
    summary = get_payload(session, run.id, "projection-summary")
    if summary is None:
        data = _legacy(session, run)
        summary = {
            **data,
            "families": sorted({v["family"] for v in data["vehicles"]}),
            "upcoming_count": sum(
                v["within_horizon"] and not v["issues"] for v in data["vehicles"]
            ),
            "review_count": sum(bool(v["issues"]) for v in data["vehicles"]),
            "demand_count": len(data["demand"]),
            "known_cost": sum(v["known_cost"] for v in data["demand"]),
            "missing_price_events": sum(v["missing_price_events"] for v in data["demand"]),
            "unresolved_code_events": sum(v["unresolved_code_events"] for v in data["demand"]),
        }
    return {**summary, **metadata}


@router.get(
    "/preventiva/vehiculos", response_model=ProjectionPageRead[ProjectionVehicleSummaryRead]
)
def projection_vehicles(
    session: DatabaseSession,
    calculation_id: UUID,
    view: str = Query("upcoming", pattern="^(upcoming|review)$"),
    family: Annotated[list[str] | None, Query()] = None,
    query: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    run, metadata = _publication(session, calculation_id)
    if get_payload(session, run.id, "projection-summary") is None:
        items = [
            v
            for v in _legacy(session, run)["vehicles"]
            if (bool(v["issues"]) if view == "review" else v["within_horizon"] and not v["issues"])
            and (not family or v["family"] in family)
            and query.strip().casefold() in v["padron"].casefold()
        ]
        return {
            "items": items[offset : offset + limit],
            "total": len(items),
            "offset": offset,
            "limit": limit,
            **metadata,
        }
    statement = query_rows(run.id, "projection-vehicle").where(
        PublishedQueryData.payload["view"].as_string() == view
    )
    if family:
        statement = statement.where(PublishedQueryData.payload["family"].as_string().in_(family))
    if query.strip():
        statement = statement.where(
            func.lower(PublishedQueryData.identity).contains(query.strip().lower(), autoescape=True)
        )
    # Original snapshot order is stored explicitly, with identity as stable tie-breaker.
    statement = statement.order_by(PublishedQueryData.payload["position"].as_integer())
    return _page(session, statement, offset, limit, metadata)


@router.get("/preventiva/demanda", response_model=ProjectionPageRead[ProjectionDemandRead])
def projection_demand(
    session: DatabaseSession,
    calculation_id: UUID,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    run, metadata = _publication(session, calculation_id)
    if get_payload(session, run.id, "projection-summary") is None:
        items = _legacy(session, run)["demand"]
        return {
            "items": items[offset : offset + limit],
            "total": len(items),
            "offset": offset,
            "limit": limit,
            **metadata,
        }
    return _page(session, query_rows(run.id, "projection-demand"), offset, limit, metadata)


@router.get("/preventiva/vehiculos/{padron}", response_model=ProjectionVehicleDetailRead)
def projection_vehicle(
    padron: str,
    session: DatabaseSession,
    calculation_id: UUID,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    run, metadata = _publication(session, calculation_id)
    vehicle = get_payload(session, run.id, "projection-vehicle", padron)
    if vehicle is None:
        if get_payload(session, run.id, "projection-summary") is not None:
            raise HTTPException(404, "Padrón no encontrado en esta proyección.")
        vehicle = next(
            (v for v in _legacy(session, run)["vehicles"] if v["padron"] == padron), None
        )
        if vehicle is None:
            raise HTTPException(404, "Padrón no encontrado en esta proyección.")
        lines = vehicle["lines"]
        return {
            "vehicle": vehicle,
            "items": lines[offset : offset + limit],
            "total": len(lines),
            "offset": offset,
            "limit": limit,
            **metadata,
        }
    statement = query_rows(run.id, "projection-line").where(
        PublishedQueryData.identity >= padron + "|", PublishedQueryData.identity < padron + "~"
    )
    return {"vehicle": vehicle, **_page(session, statement, offset, limit, metadata)}
