"""Read-only projection over the latest worker-published result."""

from allin_contracts import ProjectionPanelRead
from allin_persistence import DerivedProjectionSnapshot
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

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
            DerivedProjectionSnapshot.calculation_run_id == run.id,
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
