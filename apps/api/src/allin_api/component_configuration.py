"""One revision-keyed current configuration read for catalog and code detail."""

from copy import deepcopy

from allin_core.component_configuration import current_component_configuration
from allin_persistence import (
    CompatibilitySubject,
    ComponentWorkspaceSettings,
)
from allin_persistence.compatibility import (
    catalog_maps,
    declarations,
    profiles,
    validate_conditions,
)
from allin_persistence.component_catalog import active_independent_policies
from allin_persistence.revisions import revision_key
from fastapi import HTTPException
from sqlalchemy import select

from allin_api.compiled_read_cache import CompiledReadCache

DOMAINS = ("catalog", "frequency", "compatibility", "technical")
_cache = CompiledReadCache(capacity=2)


def _workspace_settings(session, maps):
    subjects = {row.id: row for row in session.scalars(select(CompatibilitySubject))}
    settings = {}
    for row in session.scalars(select(ComponentWorkspaceSettings)):
        if not (
            row.default_frequency_km
            or row.variant_frequencies
            or row.code_frequencies
            or row.frequency_exceptions
        ):
            continue
        config = {
            name: deepcopy(getattr(row, name))
            for name in (
                "default_frequency_km",
                "variant_frequencies",
                "code_frequencies",
                "frequency_exceptions",
            )
        }
        for rules in config["frequency_exceptions"].values():
            for rule in rules:
                validate_conditions(session, [rule["conditions"]], maps)
        subject = subjects[row.subject_id]
        settings[(subject.component, subject.system)] = config
    return settings


def current_configurations(session, batch, catalog, expected_revision=None):
    revision = revision_key(session, DOMAINS)
    if expected_revision is not None and revision != expected_revision:
        raise HTTPException(409, "La configuración cambió durante la lectura. Vuelve a consultar.")

    def build():
        maps = catalog_maps(session)
        settings = _workspace_settings(session, maps)
        policies = {
            p["code"]: p for p in declarations(session, batch.id, catalog=catalog, maps=maps)
        }
        fleet = profiles(session, batch.id, maps=maps)
        independent = {policy.component: policy for policy in active_independent_policies(session)}
        labels = {key: value["label"] for key, value in maps[0].items()}
        result = {
            code: current_component_configuration(
                item,
                settings.get((item.effective_component, item.effective_system), {}),
                policies.get(code),
                fleet,
                labels,
                independent.get(item.effective_component),
            )
            for code, item in catalog.items()
        }
        if revision_key(session, DOMAINS) != revision:
            raise HTTPException(
                409, "La configuración cambió durante la lectura. Vuelve a consultar."
            )
        for review in result.values():
            review["configuration"].update(batch_key=batch.batch_key, revisions=dict(revision))
        return result

    return _cache.get((session.get_bind(), batch.id, revision), build)
