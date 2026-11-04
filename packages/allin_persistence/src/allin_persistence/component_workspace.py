"""Freeze current frequency settings against exact current classification identities."""

from copy import deepcopy

from allin_core.component_workspace import resolve_frequency, resolve_vehicle_frequency
from sqlalchemy import select

from allin_persistence import CompatibilityPolicy, CompatibilitySubject, ComponentWorkspaceSettings
from allin_persistence.compatibility import (
    catalog_maps,
    effective_catalog,
    profiles,
    validate_conditions,
)


def operational_frequencies(session, batch_id, cutoff=None, catalog=None, technical_profiles=None):
    query = select(ComponentWorkspaceSettings)
    if cutoff is not None:
        query = query.where(ComponentWorkspaceSettings.updated_at <= cutoff)
    settings = {
        row.subject_id: row
        for row in session.scalars(query)
        if row.default_frequency_km is not None
        or row.variant_frequencies
        or row.code_frequencies
        or row.frequency_exceptions
        or row.family_frequencies
    }
    if not settings:
        return {}
    subjects = {
        (s.component, s.system): s.id for s in session.scalars(select(CompatibilitySubject))
    }
    policies = {p.code: p for p in session.scalars(select(CompatibilityPolicy))}
    exception_rules = {
        identity: deepcopy(row.frequency_exceptions) for identity, row in settings.items()
    }
    if any(exception_rules.values()) and technical_profiles != {}:
        maps = catalog_maps(session)
        for values in exception_rules.values():
            for rules in values.values():
                for rule in rules:
                    validate_conditions(session, [rule["conditions"]], maps)
    fleet = (
        technical_profiles
        if technical_profiles is not None
        else (
            profiles(session, batch_id)
            if any(r.frequency_exceptions or r.family_frequencies for r in settings.values())
            else {}
        )
    )
    result = {}
    catalog = catalog if catalog is not None else effective_catalog(session, batch_id)
    for code, item in catalog.items():
        subject_id = subjects.get((item.effective_component, item.effective_system))
        row = settings.get(subject_id)
        if row is None:
            continue
        policy = policies.get(code)
        variant = (
            str(policy.variant_id)
            if policy and policy.subject_id == subject_id and policy.variant_id
            else None
        )
        config = {
            "default_frequency_km": row.default_frequency_km,
            "variant_frequencies": row.variant_frequencies,
            "code_frequencies": row.code_frequencies,
            "frequency_exceptions": exception_rules[subject_id],
            "family_frequencies": row.family_frequencies,
        }
        value, origin = resolve_frequency(
            config,
            code,
            variant,
        )
        if value is not None:
            result[code] = (
                value,
                {
                    "component": "Frecuencia del componente",
                    "variant": "Frecuencia de la variante",
                    "code": "Frecuencia del código",
                }[origin],
            )
        if config["frequency_exceptions"].get(str(variant)) or row.family_frequencies:
            for padron, profile in fleet.items():
                resolved = resolve_vehicle_frequency(config, code, variant, profile["fields"])
                if resolved["origin"] in {
                    "exception",
                    "family_exception",
                    "missing_data",
                    "conflict",
                }:
                    result[(padron, code)] = (resolved["km"], resolved["reason"])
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
