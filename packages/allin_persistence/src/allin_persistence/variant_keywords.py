"""Suggestion reads project only distinct descriptions of active unclassified codes."""

from uuid import UUID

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


def _suggestion_candidates(catalog, inactive):
    return {
        code: {
            "code": code,
            "classification_version": item.classification_version,
            "policy_version": None,
            "descriptions": [{"description": item.erp_name, "source": "Maestro/Plan"}]
            if item.erp_name
            else [],
        }
        for code, item in catalog.items()
        if item.status == "unclassified" and not item.effective_component and code not in inactive
    }


def _erp_description_rows(session, batch_id, codes):
    from allin_persistence.erp_summary import raw_descriptions

    prepared = raw_descriptions(session, batch_id, codes)
    if prepared is not None:
        return ((code, label) for code, labels in prepared.items() for label in labels)
    code_column = func.upper(func.trim(ImportedSourceRow.payload["Codigo Producto"].as_string()))
    description = ImportedSourceRow.payload["Descripcion"].as_string()
    return session.execute(
        select(code_column, description)
        .where(
            ImportedSourceRow.batch_id == batch_id,
            ImportedSourceRow.source_alias == "Salidas",
            code_column.in_(codes),
        )
        .distinct()
        .order_by(code_column, description)
    )


def _overlapping_variant_names(session, keys):
    identities = set()
    for key in keys:
        try:
            identities.add(UUID(key))
        except (ValueError, TypeError, AttributeError):
            # Preview configurations can have a synthetic key without a saved variant.
            continue
    if not identities:
        return {}
    return {
        str(identity): {"id": str(identity), "name": name}
        for identity, name in session.execute(
            select(ComponentVariant.id, ComponentVariant.name).where(
                ComponentVariant.id.in_(identities)
            )
        )
    }


def _attach_suggestion_details(session, result):
    codes, overlaps = set(), set()
    for items in result.values():
        for item in items:
            codes.add(item["code"])
            overlaps.update(item["also_variants"])
    if not codes:
        return
    versions = {
        code: version
        for code, version in session.execute(
            select(CompatibilityPolicy.code, CompatibilityPolicy.version).where(
                CompatibilityPolicy.code.in_(codes)
            )
        )
    }
    names = _overlapping_variant_names(session, overlaps)
    for items in result.values():
        for item in items:
            item["policy_version"] = versions.get(item["code"])
            item["also_variants"] = [names[key] for key in item["also_variants"] if key in names]


def suggestions(session, batch_id, overrides=None, catalog=None):
    configurations = {
        str(row.variant_id): row.patterns for row in session.scalars(select(VariantKeywords))
    }
    configurations.update(overrides or {})
    if not any(configurations.values()):
        return {identity: [] for identity in configurations}
    catalog = catalog if catalog is not None else effective_catalog(session, batch_id)
    candidates = _suggestion_candidates(catalog, inactive_codes(session))
    if not candidates:
        return {identity: [] for identity in configurations}
    for code, label in _erp_description_rows(session, batch_id, candidates):
        label = str(label).strip() if label else ""
        if label:
            candidates[code]["descriptions"].append({"description": label, "source": "Salidas ERP"})
    result = keyword_suggestions([candidates[key] for key in sorted(candidates)], configurations)
    _attach_suggestion_details(session, result)
    return result
