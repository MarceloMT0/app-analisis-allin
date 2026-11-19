"""Small status response used instead of polling entire operational documents."""

from uuid import UUID

from allin_contracts.workspace_reads import PublicationCoverageRead, PublicationStateRead
from allin_persistence import CalculationRun, ExcelImportJob, ImportBatch, RecalculationJob
from allin_persistence.performance_models import CalculationInputSnapshot, PublishedQueryData
from allin_persistence.products import product_run_id
from allin_persistence.published_queries import get_payload
from allin_persistence.revisions import revision_key
from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select

from allin_api.routes.compatibility import _publication
from allin_api.routes.preventivos import DatabaseSession, _latest_batch, _latest_calculation_run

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
                    "tracking",
                    "minimum_quantity",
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


@router.get("/cobertura", response_model=PublicationCoverageRead)
def publication_coverage(session: DatabaseSession, calculation_id: UUID | None = None):
    """Latest record dates in the selected immutable publication, without raw-source scans."""
    stock_metadata = None
    requested_calculation_id = calculation_id
    if calculation_id is not None:
        from allin_persistence.stock import stock_publication

        stock = stock_publication(session, calculation_id)
        if stock:
            stock_metadata = stock[1]
            calculation_id = UUID(stock_metadata["preventive_calculation_id"])
        run = session.get(CalculationRun, calculation_id)
        if (
            not run
            or run.status != "published"
            or run.calculation_type not in ("preventive_status", "operational_alerts")
        ):
            raise HTTPException(404, "La publicación solicitada no está disponible.")
        if run.calculation_type == "operational_alerts":
            snapshot = session.get(CalculationInputSnapshot, run.id)
            try:
                source_id = UUID(str((snapshot.payload if snapshot else {})["preventive_run_id"]))
            except (KeyError, TypeError, ValueError):
                raise HTTPException(
                    404, "La publicación no conserva sus fuentes de cobertura."
                ) from None
            source = session.get(CalculationRun, source_id)
            if (
                not source
                or source.status != "published"
                or source.calculation_type != "preventive_status"
                or source.batch_id != run.batch_id
            ):
                raise HTTPException(404, "La publicación de origen no está disponible.")
            run = source
        batch = session.get(ImportBatch, run.batch_id)
    else:
        batch = _latest_batch(session)
        run = _latest_calculation_run(session, batch.id)
    options = None
    mileage = None
    if run:
        options = get_payload(session, run.id, "analysis-options")
        if options is None:
            options = get_payload(
                session, product_run_id(session, run.id, "analysis"), "analysis-options"
            )
        if get_payload(session, run.id, "ready"):
            mileage = session.scalar(
                select(
                    func.max(PublishedQueryData.payload["sheet"]["last_reading_date"].as_string())
                ).where(
                    PublishedQueryData.calculation_run_id
                    == product_run_id(session, run.id, "ficha_queries"),
                    PublishedQueryData.kind == "ficha-vehicle",
                )
            )
    return PublicationCoverageRead(
        stock_captured_at=stock_metadata.get("captured_at") if stock_metadata else None,
        demand_cutoff=stock_metadata.get("cutoff") if stock_metadata else None,
        stock_scope=stock_metadata.get("scope") if stock_metadata else None,
        calculation_id=requested_calculation_id or (run.id if run else None),
        batch_key=batch.batch_key,
        salidas_through=(options or {}).get("max_date"),
        kilometraje_through=mileage,
    )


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
