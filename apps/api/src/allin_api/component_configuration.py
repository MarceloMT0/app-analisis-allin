"""One revision-keyed current configuration read for catalog and code detail."""

from copy import deepcopy

from allin_core.component_configuration import current_component_configuration
from allin_core.component_management import (
    ComponentCodeFamilies,
    IndependentFrequencyRule,
)
from allin_core.component_management import (
    IndependentComponentPolicy as CoreIndependentPolicy,
)
from allin_persistence import (
    CompatibilitySubject,
    ComponentWorkspaceSettings,
    IndependentComponentPolicy,
)
from allin_persistence.compatibility import (
    catalog_maps,
    declarations,
    profiles,
    validate_conditions,
)
from allin_persistence.revisions import revision_key
from fastapi import HTTPException
from sqlalchemy import select

from allin_api.compiled_read_cache import CompiledReadCache

DOMAINS = ("catalog", "frequency", "compatibility", "technical")
_cache = CompiledReadCache(capacity=2)


def current_configurations(session, batch, catalog, expected_revision=None):
    revision = revision_key(session, DOMAINS)
    if expected_revision is not None and revision != expected_revision:
        raise HTTPException(409, "La configuración cambió durante la lectura. Vuelve a consultar.")

    def build():
        subjects = {row.id: row for row in session.scalars(select(CompatibilitySubject))}
        settings = {}
        maps = catalog_maps(session)
        for row in session.scalars(select(ComponentWorkspaceSettings)):
            if not (
                row.default_frequency_km
                or row.variant_frequencies
                or row.code_frequencies
                or row.frequency_exceptions
                or row.family_frequencies
            ):
                continue
            config = {
                name: deepcopy(getattr(row, name))
                for name in (
                    "default_frequency_km",
                    "variant_frequencies",
                    "code_frequencies",
                    "frequency_exceptions",
                    "family_frequencies",
                )
            }
            for rules in config["frequency_exceptions"].values():
                for rule in rules:
                    validate_conditions(session, [rule["conditions"]], maps)
            subject = subjects[row.subject_id]
            settings[(subject.component, subject.system)] = config
        policies = {p["code"]: p for p in declarations(session, batch.id, catalog=catalog)}
        fleet = profiles(session, batch.id)
        independent = {
            row.component: CoreIndependentPolicy(
                component=row.component,
                default_frequency_km=float(row.default_frequency_km),
                vary_by_code=row.vary_by_code,
                vary_by_family=row.vary_by_family,
                restrict_codes_by_family=row.restrict_codes_by_family,
                frequency_rules=tuple(
                    IndependentFrequencyRule(**rule) for rule in row.frequency_rules
                ),
                code_families=tuple(ComponentCodeFamilies(**rule) for rule in row.code_families),
                version=row.version,
            )
            for row in session.scalars(
                select(IndependentComponentPolicy).where(
                    IndependentComponentPolicy.is_active.is_(True)
                )
            )
        }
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
