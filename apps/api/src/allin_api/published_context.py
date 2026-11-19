"""Resolve an explicit immutable preventive publication without silently upgrading it."""

from allin_persistence import CalculationRun, ImportBatch
from allin_persistence.telemetry import publication
from fastapi import HTTPException
from sqlalchemy import select


def preventive_publication(session, calculation_id=None):
    if calculation_id is not None:
        run = session.get(CalculationRun, calculation_id)
        if (
            run is None
            or run.status != "published"
            or run.calculation_type != "preventive_status"
            or run.published_at is None
        ):
            raise HTTPException(404, "La publicación solicitada no está disponible.")
        batch = session.get(ImportBatch, run.batch_id)
    else:
        batch = session.scalar(
            select(ImportBatch)
            .where(ImportBatch.status == "published")
            .order_by(ImportBatch.published_at.desc(), ImportBatch.id)
            .limit(1)
        )
        if batch is None:
            raise HTTPException(503, "Todavía no existe un lote publicado.")
        run = session.scalar(
            select(CalculationRun)
            .where(
                CalculationRun.batch_id == batch.id,
                CalculationRun.status == "published",
                CalculationRun.calculation_type == "preventive_status",
                CalculationRun.published_at.is_not(None),
            )
            .order_by(CalculationRun.published_at.desc(), CalculationRun.id)
            .limit(1)
        )
        if run is None:
            raise HTTPException(503, "Todavía no existe un cálculo publicado.")
    publication("preventive_status", run.id)
    return batch, run
