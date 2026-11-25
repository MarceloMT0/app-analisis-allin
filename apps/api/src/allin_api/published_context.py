"""Resolve an explicit immutable preventive publication without silently upgrading it."""

from allin_persistence import ImportBatch
from allin_persistence.publications import latest_batch, latest_run, published_run
from allin_persistence.telemetry import publication
from fastapi import HTTPException


def preventive_publication(session, calculation_id=None):
    if calculation_id is not None:
        run = published_run(session, calculation_id, "preventive_status")
        if run is None:
            raise HTTPException(404, "La publicación solicitada no está disponible.")
        batch = session.get(ImportBatch, run.batch_id)
    else:
        batch = latest_batch(session)
        if batch is None:
            raise HTTPException(503, "Todavía no existe un lote publicado.")
        run = latest_run(session, "preventive_status", batch.id)
        if run is None:
            raise HTTPException(503, "Todavía no existe un cálculo publicado.")
    publication("preventive_status", run.id)
    return batch, run
