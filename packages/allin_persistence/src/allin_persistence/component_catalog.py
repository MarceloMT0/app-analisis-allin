"""Project distinct observed ERP identities; never load the complete movements into HTTP."""

from uuid import UUID

from allin_core.component_management import ComponentCodeFamilies, IndependentFrequencyRule
from allin_core.component_management import IndependentComponentPolicy as CoreIndependentPolicy
from allin_core.maintenance_package import PlanSourceRow
from sqlalchemy import select
from sqlalchemy.orm import Session

from allin_persistence import ImportedSourceRow, IndependentComponentPolicy


def observed_erp_codes(session, batch_id):
    from allin_persistence.erp_summary import ready
    from allin_persistence.performance_models import ErpCodeSummary

    if ready(session, batch_id):
        return list(
            session.scalars(select(ErpCodeSummary.code).where(ErpCodeSummary.batch_id == batch_id))
        )
    # Preserve JSON scalar types so core normalization handles numeric Excel codes too.
    return list(
        session.scalars(
            select(ImportedSourceRow.payload["Codigo Producto"])
            .where(
                ImportedSourceRow.batch_id == batch_id, ImportedSourceRow.source_alias == "Salidas"
            )
            .distinct()
        )
    )


def plan_source_rows(session: Session, batch_id: UUID, alias: str) -> list[PlanSourceRow]:
    return [
        PlanSourceRow(row_number, payload)
        for row_number, payload in session.execute(
            select(ImportedSourceRow.source_row_number, ImportedSourceRow.payload)
            .where(
                ImportedSourceRow.batch_id == batch_id,
                ImportedSourceRow.source_alias == alias,
            )
            .order_by(ImportedSourceRow.source_row_number)
        )
    ]


def independent_policy_snapshot(row: IndependentComponentPolicy) -> dict:
    return {
        "id": str(row.id),
        "component": row.component,
        "default_frequency_km": float(row.default_frequency_km),
        "vary_by_code": row.vary_by_code,
        "vary_by_family": row.vary_by_family,
        "restrict_codes_by_family": row.restrict_codes_by_family,
        "frequency_rules": list(row.frequency_rules),
        "code_families": list(row.code_families),
        "reason": row.reason,
        "active": row.is_active,
        "version": row.version,
    }


def active_independent_policies(session: Session) -> list[CoreIndependentPolicy]:
    query = select(IndependentComponentPolicy).where(IndependentComponentPolicy.is_active.is_(True))
    return [
        CoreIndependentPolicy(
            component=row.component,
            default_frequency_km=float(row.default_frequency_km),
            vary_by_code=row.vary_by_code,
            vary_by_family=row.vary_by_family,
            restrict_codes_by_family=row.restrict_codes_by_family,
            frequency_rules=tuple(
                IndependentFrequencyRule(
                    frequency_km=float(value["frequency_km"]),
                    code=value.get("code", ""),
                    family=value.get("family", ""),
                )
                for value in row.frequency_rules
            ),
            code_families=tuple(
                ComponentCodeFamilies(value["code"], tuple(value.get("families", ())))
                for value in row.code_families
            ),
            version=row.version,
        )
        for row in session.scalars(query)
    ]
