"""Read published compatible alternatives for one bus; never infer from MP membership."""

from uuid import UUID

from allin_contracts.maintenance_package import CompatiblePartsRead
from allin_core.compatibility import normalized
from allin_persistence import DerivedCompatibility, ImportBatch, ImportedVehicle
from allin_persistence.code_activity import inactive_codes
from allin_persistence.compatibility import effective_catalog
from allin_persistence.erp_summary import preferred_descriptions
from allin_persistence.performance_models import CalculationInputSnapshot
from allin_persistence.publications import latest_run, published_run
from allin_persistence.revisions import revision_key
from fastapi import HTTPException
from sqlalchemy import select


def _published_compatible_rows(session, run, batch, padron, component, system):
    return list(
        session.scalars(
            select(DerivedCompatibility)
            .where(
                DerivedCompatibility.calculation_run_id == run.id,
                DerivedCompatibility.batch_id == batch.id,
                DerivedCompatibility.padron == padron,
                DerivedCompatibility.component == component,
                DerivedCompatibility.system == system,
                DerivedCompatibility.state == "compatible",
            )
            .order_by(DerivedCompatibility.code)
        )
    )


def _current_compatible_codes(rows, catalog, inactive, component, system):
    return [
        row.code
        for row in rows
        if row.code not in inactive
        and (item := catalog.get(row.code)) is not None
        and (normalized(item.effective_component), normalized(item.effective_system))
        == (component, system)
    ]


def _compatible_catalog_selection(session, batch, rows, component, system):
    if not rows:
        return {}, []
    catalog = effective_catalog(session, batch.id)
    codes = _current_compatible_codes(rows, catalog, inactive_codes(session), component, system)
    return catalog, codes


def _publication_matches_revision(session, run, revision):
    snapshot = session.get(CalculationInputSnapshot, run.id)
    captured = dict(snapshot.payload.get("revisions", [])) if snapshot else {}
    return all(captured.get(domain) == value for domain, value in revision)


def compatible_parts(session, calculation_id: UUID, padron: str, component: str, system: str):
    padron, component, system = map(normalized, (padron, component, system))
    schedule = published_run(session, calculation_id, "preventive_status")
    if schedule is None:
        raise HTTPException(404, "La publicación solicitada no está disponible.")
    batch = session.get(ImportBatch, schedule.batch_id)
    if not session.scalar(
        select(ImportedVehicle.id).where(
            ImportedVehicle.batch_id == batch.id,
            ImportedVehicle.padron == padron,
        )
    ):
        raise HTTPException(404, "Padrón no encontrado en esta publicación.")
    run = latest_run(session, "component_compatibility", batch.id)
    pending = CompatiblePartsRead(
        calculation_id=schedule.id,
        compatibility_calculation_id=run.id if run else None,
        status="pending",
        message="Compatibilidad pendiente de actualización para este bus.",
    )
    if not run:
        return pending
    domains = ("classification", "compatibility", "technical")
    revision = revision_key(session, domains)
    if not _publication_matches_revision(session, run, revision):
        return pending
    rows = _published_compatible_rows(session, run, batch, padron, component, system)
    catalog, codes = _compatible_catalog_selection(session, batch, rows, component, system)
    descriptions = preferred_descriptions(session, batch.id, codes) if codes else {}
    if revision_key(session, domains) != revision:
        raise HTTPException(409, "La configuración cambió. Reintenta la consulta.")
    return CompatiblePartsRead(
        calculation_id=schedule.id,
        compatibility_calculation_id=run.id,
        status="ready",
        items=[
            {"code": code, "description": descriptions.get(code) or catalog[code].erp_name}
            for code in codes
        ],
    )
