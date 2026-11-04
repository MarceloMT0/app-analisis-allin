"""Suggestion reads project only distinct descriptions of active unclassified codes."""

from allin_core.variant_keywords import keyword_suggestions
from sqlalchemy import func, select

from allin_persistence import (
    CompatibilityPolicy,
    ComponentVariant,
    ImportedSourceRow,
    VariantKeywords,
)
from allin_persistence.code_activity import inactive_codes
from allin_persistence.compatibility import effective_catalog


def suggestions(session, batch_id, overrides=None, catalog=None):
    configurations = {
        str(row.variant_id): row.patterns for row in session.scalars(select(VariantKeywords))
    }
    configurations.update(overrides or {})
    if not any(configurations.values()):
        return {identity: [] for identity in configurations}
    catalog = catalog if catalog is not None else effective_catalog(session, batch_id)
    inactive = inactive_codes(session)
    candidates = {
        code: {
            "code": code,
            "classification_version": item.classification_version,
            "policy_version": None,
            "descriptions": [],
        }
        for code, item in catalog.items()
        if item.status == "unclassified" and not item.effective_component and code not in inactive
    }
    if not candidates:
        return {identity: [] for identity in configurations}
    for code in candidates:
        if catalog[code].erp_name:
            candidates[code]["descriptions"].append(
                {"description": catalog[code].erp_name, "source": "Maestro/Plan"}
            )
    from allin_persistence.erp_summary import raw_descriptions

    prepared = raw_descriptions(session, batch_id, candidates)
    if prepared is not None:
        for code, labels in prepared.items():
            for label in labels:
                if label.strip():
                    candidates[code]["descriptions"].append(
                        {"description": label.strip(), "source": "Salidas ERP"}
                    )
    else:
        code_column = func.upper(
            func.trim(ImportedSourceRow.payload["Codigo Producto"].as_string())
        )
        description = ImportedSourceRow.payload["Descripcion"].as_string()
        for code, label in session.execute(
            select(code_column, description)
            .where(
                ImportedSourceRow.batch_id == batch_id,
                ImportedSourceRow.source_alias == "Salidas",
                code_column.in_(candidates),
            )
            .distinct()
            .order_by(code_column, description)
        ):
            if label and str(label).strip():
                candidates[code]["descriptions"].append(
                    {"description": str(label).strip(), "source": "Salidas ERP"}
                )
    for code, version in session.execute(
        select(CompatibilityPolicy.code, CompatibilityPolicy.version).where(
            CompatibilityPolicy.code.in_(candidates)
        )
    ):
        candidates[code]["policy_version"] = version
    result = keyword_suggestions([candidates[key] for key in sorted(candidates)], configurations)
    names = {
        str(row.id): {"id": str(row.id), "name": row.name}
        for row in session.scalars(select(ComponentVariant))
    }
    for items in result.values():
        for item in items:
            item["also_variants"] = [names[key] for key in item["also_variants"] if key in names]
    return result
