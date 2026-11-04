"""Project distinct observed ERP identities; never load the complete movements into HTTP."""

from sqlalchemy import select

from allin_persistence import ImportedSourceRow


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
