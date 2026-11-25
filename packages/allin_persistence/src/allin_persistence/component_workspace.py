"""Freeze current frequency settings against exact current classification identities."""

from copy import deepcopy

from allin_core.component_workspace import (
    frequency_exception_levels,
    resolve_frequency,
    resolve_vehicle_frequency,
)
from sqlalchemy import select

from allin_persistence import CompatibilityPolicy, CompatibilitySubject, ComponentWorkspaceSettings
from allin_persistence.compatibility import (
    catalog_maps,
    effective_catalog,
    profiles,
    validate_conditions,
)

FREQUENCY_LABELS = {
    "component": "Frecuencia del componente",
    "variant": "Frecuencia de la variante",
    "code": "Frecuencia del código",
}


def _frequency_settings(session, cutoff):
    query = select(
        ComponentWorkspaceSettings, CompatibilitySubject.component, CompatibilitySubject.system
    ).join(CompatibilitySubject, CompatibilitySubject.id == ComponentWorkspaceSettings.subject_id)
    if cutoff is not None:
        query = query.where(ComponentWorkspaceSettings.updated_at <= cutoff)
    return {
        (component, system): row
        for row, component, system in session.execute(query)
        if row.default_frequency_km is not None
        or row.variant_frequencies
        or row.code_frequencies
        or row.frequency_exceptions
    }


def _frequency_variants(session, settings):
    subjects = {
        row.subject_id
        for row in settings
        if row.variant_frequencies
        or any(level != "component" for level in row.frequency_exceptions)
    }
    if not subjects:
        return {}
    query = select(
        CompatibilityPolicy.code, CompatibilityPolicy.subject_id, CompatibilityPolicy.variant_id
    ).where(
        CompatibilityPolicy.subject_id.in_(subjects), CompatibilityPolicy.variant_id.is_not(None)
    )
    return {(code, subject): str(variant) for code, subject, variant in session.execute(query)}


def _frequency_fleet(session, batch_id, exceptions, technical_profiles):
    if not any(exceptions.values()) or technical_profiles == {}:
        return technical_profiles or {}
    maps = catalog_maps(session)
    for groups in exceptions.values():
        for rules in groups.values():
            for rule in rules:
                validate_conditions(session, [rule["conditions"]], maps)
    return technical_profiles if technical_profiles is not None else profiles(session, batch_id)


def _add_code_frequencies(result, code, variant, config, fleet):
    value, origin = resolve_frequency(config, code, variant)
    if value is not None:
        result[code] = (value, FREQUENCY_LABELS[origin])
    if not fleet or not any(frequency_exception_levels(config, variant, origin)):
        return
    for padron, profile in fleet.items():
        resolved = resolve_vehicle_frequency(config, code, variant, profile["fields"])
        if resolved["origin"] in {"exception", "missing_data", "conflict"}:
            result[(padron, code)] = (resolved["km"], resolved["reason"])


def operational_frequencies(session, batch_id, cutoff=None, catalog=None, technical_profiles=None):
    settings = _frequency_settings(session, cutoff)
    if not settings:
        return {}
    variants = _frequency_variants(session, settings.values())
    exception_rules = {
        row.subject_id: deepcopy(row.frequency_exceptions) for row in settings.values()
    }
    fleet = _frequency_fleet(session, batch_id, exception_rules, technical_profiles)
    result = {}
    catalog = catalog if catalog is not None else effective_catalog(session, batch_id)
    for code, item in catalog.items():
        row = settings.get((item.effective_component, item.effective_system))
        if row is None:
            continue
        config = {
            "default_frequency_km": row.default_frequency_km,
            "variant_frequencies": row.variant_frequencies,
            "code_frequencies": row.code_frequencies,
            "frequency_exceptions": exception_rules[row.subject_id],
        }
        _add_code_frequencies(result, code, variants.get((code, row.subject_id)), config, fleet)
    return result


def workspace_consumption(session, cutoff=None):
    query = select(ComponentWorkspaceSettings, CompatibilitySubject.component).join(
        CompatibilitySubject, CompatibilitySubject.id == ComponentWorkspaceSettings.subject_id
    )
    if cutoff is not None:
        query = query.where(ComponentWorkspaceSettings.updated_at <= cutoff)
    return {
        component: {**row.consumption_policy, "version": row.version}
        for row, component in session.execute(query)
        if row.consumption_policy
    }
