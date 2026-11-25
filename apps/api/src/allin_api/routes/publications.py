"""Small status response used instead of polling entire operational documents."""

from uuid import UUID

from allin_contracts.workspace_reads import PublicationCoverageRead, PublicationStateRead
from allin_persistence import CalculationRun, ExcelImportJob, ImportBatch, RecalculationJob
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CalculationProductReference,
    PublishedQueryData,
)
from allin_persistence.products import product_run_id
from allin_persistence.publications import published_run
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


def _alert_coverage_source(session, run):
    snapshot = session.get(CalculationInputSnapshot, run.id)
    try:
        source_id = UUID(str((snapshot.payload if snapshot else {})["preventive_run_id"]))
    except (KeyError, TypeError, ValueError):
        raise HTTPException(404, "La publicación no conserva sus fuentes de cobertura.") from None
    source = published_run(session, source_id, "preventive_status")
    if source is None or source.batch_id != run.batch_id:
        raise HTTPException(404, "La publicación de origen no está disponible.")
    return source


def _coverage_publication(session, requested_id):
    if requested_id is None:
        batch = _latest_batch(session)
        return batch, _latest_calculation_run(session, batch.id), {}

    from allin_persistence.stock import stock_publication

    stock = stock_publication(session, requested_id)
    metadata = stock[1] if stock else {}
    effective_id = UUID(metadata["preventive_calculation_id"]) if stock else requested_id
    run = published_run(session, effective_id, "preventive_status", "operational_alerts")
    if run is None:
        raise HTTPException(404, "La publicación solicitada no está disponible.")
    if run.calculation_type == "operational_alerts":
        run = _alert_coverage_source(session, run)
    return session.get(ImportBatch, run.batch_id), run, metadata


def _published_output_through(session, run):
    options = get_payload(session, run.id, "analysis-options")
    if options is None:
        origin = product_run_id(session, run.id, "analysis")
        options = get_payload(session, origin, "analysis-options")
    return (options or {}).get("max_date")


def _published_mileage_through(session, run):
    if not get_payload(session, run.id, "ready"):
        return None
    source = product_run_id(session, run.id, "ficha_queries")
    return session.scalar(
        select(
            func.max(PublishedQueryData.payload["sheet"]["last_reading_date"].as_string())
        ).where(
            PublishedQueryData.calculation_run_id == source,
            PublishedQueryData.kind == "ficha-vehicle",
        )
    )


@router.get("/cobertura", response_model=PublicationCoverageRead)
def publication_coverage(session: DatabaseSession, calculation_id: UUID | None = None):
    """Latest record dates in the selected immutable publication, without raw-source scans."""
    batch, run, stock = _coverage_publication(session, calculation_id)
    return PublicationCoverageRead(
        stock_captured_at=stock.get("captured_at"),
        demand_cutoff=stock.get("cutoff"),
        stock_scope=stock.get("scope"),
        calculation_id=calculation_id or (run.id if run else None),
        batch_key=batch.batch_key,
        salidas_through=_published_output_through(session, run) if run else None,
        kilometraje_through=_published_mileage_through(session, run) if run else None,
    )


@router.get("/{calculation_id}/productos")
def publication_products(calculation_id: str, session: DatabaseSession):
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
