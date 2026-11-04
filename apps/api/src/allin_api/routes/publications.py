"""Small status response used instead of polling entire operational documents."""

from allin_contracts.workspace_reads import PublicationStateRead
from allin_persistence import ExcelImportJob, RecalculationJob
from allin_persistence.revisions import revision_key
from fastapi import APIRouter
from sqlalchemy import select

from allin_api.routes.compatibility import _publication
from allin_api.routes.preventivos import DatabaseSession, _latest_batch

router = APIRouter(prefix="/preventivos/publicaciones", tags=["publicaciones"])


@router.get("/estado", response_model=PublicationStateRead)
def publication_state(session: DatabaseSession):
    batch = _latest_batch(session)
    publications = {
        kind: _publication(session, batch, kind)[1]
        for kind in ("preventive_status", "component_compatibility", "operational_alerts")
    }
    job = session.scalar(select(ExcelImportJob).order_by(ExcelImportJob.created_at.desc()).limit(1))
    importing = bool(job and job.status in ("queued", "validating", "approved", "importing"))
    return {
        "batch_key": batch.batch_key,
        "publications": publications,
        "revisions": dict(
            revision_key(
                session,
                (
                    "catalog",
                    "frequency",
                    "compatibility",
                    "technical",
                    "keywords",
                    "plan",
                    "maintenance",
                    "alerts",
                    "consumption",
                    "alert_policy",
                ),
            )
        ),
        "import": {"id": str(job.id), "status": job.status} if job else None,
        "active": importing
        or bool(
            session.scalar(
                select(RecalculationJob.id)
                .where(RecalculationJob.status.in_(["pending", "running"]))
                .limit(1)
            )
        ),
    }


@router.get("/{calculation_id}/productos")
def publication_products(calculation_id: str, session: DatabaseSession):
    from uuid import UUID

    from allin_persistence import CalculationRun
    from allin_persistence.performance_models import (
        CalculationInputSnapshot,
        CalculationProductReference,
    )
    from fastapi import HTTPException

    try:
        identity = UUID(calculation_id)
    except ValueError:
        raise HTTPException(422, "Identificador de cálculo inválido.") from None
    run = session.get(CalculationRun, identity)
    if run is None:
        raise HTTPException(404, "Publicación no encontrada.")
    inputs = session.get(CalculationInputSnapshot, identity)
    references = list(
        session.scalars(
            select(CalculationProductReference).where(
                CalculationProductReference.calculation_run_id == identity
            )
        )
    )
    return {
        "calculation_id": str(identity),
        "rules_version": run.rules_version,
        "input_signature": inputs.signature if inputs else None,
        "products": [
            {
                "product": row.product,
                "source_calculation_id": str(row.source_run_id),
                "signature": row.signature,
            }
            for row in references
        ],
    }
