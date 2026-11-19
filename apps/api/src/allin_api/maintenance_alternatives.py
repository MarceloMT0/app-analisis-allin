"""Read published compatible alternatives for one bus; never infer from MP membership."""

from uuid import UUID

from allin_contracts.maintenance_package import CompatiblePartsRead
from allin_core.compatibility import normalized
from allin_persistence import CalculationRun, DerivedCompatibility, ImportBatch, ImportedVehicle
from allin_persistence.code_activity import inactive_codes
from allin_persistence.compatibility import effective_catalog
from allin_persistence.erp_summary import preferred_descriptions
from allin_persistence.performance_models import CalculationInputSnapshot
from allin_persistence.revisions import revision_key
from fastapi import HTTPException
from sqlalchemy import select


def compatible_parts(session, calculation_id: UUID, padron: str, component: str, system: str):
    schedule = session.get(CalculationRun, calculation_id)
    if (
        not schedule
        or schedule.status != "published"
        or schedule.calculation_type != "preventive_status"
    ):
        raise HTTPException(404, "La publicación solicitada no está disponible.")
    batch = session.get(ImportBatch, schedule.batch_id)
    if not session.scalar(
        select(ImportedVehicle.id).where(
            ImportedVehicle.batch_id == batch.id,
            ImportedVehicle.padron == normalized(padron),
        )
    ):
        raise HTTPException(404, "Padrón no encontrado en esta publicación.")
    run = session.scalar(
        select(CalculationRun)
        .where(
            CalculationRun.batch_id == batch.id,
            CalculationRun.status == "published",
            CalculationRun.calculation_type == "component_compatibility",
        )
        .order_by(CalculationRun.published_at.desc(), CalculationRun.id.desc())
        .limit(1)
    )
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
    snapshot = session.get(CalculationInputSnapshot, run.id)
    captured = dict(snapshot.payload.get("revisions", [])) if snapshot else {}
    if any(captured.get(domain) != value for domain, value in revision):
        return pending
    rows = list(
        session.scalars(
            select(DerivedCompatibility)
            .where(
                DerivedCompatibility.calculation_run_id == run.id,
                DerivedCompatibility.batch_id == batch.id,
                DerivedCompatibility.padron == normalized(padron),
                DerivedCompatibility.component == normalized(component),
                DerivedCompatibility.system == normalized(system),
                DerivedCompatibility.state == "compatible",
            )
            .order_by(DerivedCompatibility.code)
        )
    )
    catalog = effective_catalog(session, batch.id) if rows else {}
    inactive = inactive_codes(session) if rows else set()
    codes = [
        row.code
        for row in rows
        if row.code not in inactive
        and (item := catalog.get(row.code)) is not None
        and (normalized(item.effective_component), normalized(item.effective_system))
        == (normalized(component), normalized(system))
    ]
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
