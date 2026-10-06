"""Initialize outside-plan component controls from the published Maestro snapshot.

The command is read-only unless ``--apply`` is supplied. It never changes an
imported row or workbook and never overwrites an existing operational policy.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import asdict
from decimal import Decimal

from allin_api.config import get_settings
from allin_core import (
    ComponentClassificationOverride,
    ComponentFrequencyOverride,
    apply_component_overrides,
    build_component_catalog,
    build_controlled_component_groups,
    infer_independent_policy_from_master,
    normalize_identifier,
    parse_decimal,
)
from allin_core.component_management import normalized_code, normalized_component
from allin_core.maintenance_package import PlanSourceRow
from allin_core.preventive_status import is_active
from allin_persistence import (
    Actor,
    AuditEvent,
    ImportBatch,
    ImportedSourceRow,
    IndependentComponentPolicy,
    RecalculationJob,
    build_engine,
    build_session_factory,
)
from allin_persistence import (
    ComponentClassificationOverride as StoredClassification,
)
from allin_persistence import (
    ComponentFrequencyOverride as StoredFrequency,
)
from sqlalchemy import select
from sqlalchemy.orm import Session


def _source_rows(session: Session, batch_id, alias: str) -> list[PlanSourceRow]:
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


def _effective_rules(
    session: Session,
) -> tuple[list[ComponentClassificationOverride], list[ComponentFrequencyOverride]]:
    classifications = [
        ComponentClassificationOverride(
            code=row.code,
            component=row.component,
            system=row.system,
            equivalent_codes=tuple(row.equivalent_codes),
            version=row.version,
        )
        for row in session.scalars(
            select(StoredClassification).where(StoredClassification.is_active.is_(True))
        )
    ]
    frequencies = [
        ComponentFrequencyOverride(
            component=row.component,
            family=row.family,
            frequency_km=float(row.frequency_km),
            version=row.version,
        )
        for row in session.scalars(
            select(StoredFrequency).where(StoredFrequency.is_active.is_(True))
        )
    ]
    return classifications, frequencies


def _policy_proposals(session: Session, batch: ImportBatch):
    plan_rows = _source_rows(session, batch.id, "PlanComponentes")
    master_rows = _source_rows(session, batch.id, "Maestro")
    classifications, frequencies = _effective_rules(session)
    catalog = build_component_catalog(
        plan_rows,
        master_rows,
        classifications,
        frequencies,
    )
    outside_groups = [
        group for group in build_controlled_component_groups(catalog) if not group.families
    ]
    _, effective_master = apply_component_overrides(
        plan_rows,
        master_rows,
        classifications,
        frequencies,
    )
    master_frequencies: dict[str, dict[str, list[float | None]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for source in effective_master:
        row = source.values
        if not is_active(row.get("Activo en Ficha")):
            continue
        component = normalized_component(row.get("Componente Controlado"))
        code = normalized_code(row.get("Codigo Producto"))
        if not component or not code:
            continue
        parsed = parse_decimal(row.get("Frecuencia Km"))
        master_frequencies[component][code].append(float(parsed) if parsed is not None else None)

    existing = set(session.scalars(select(IndependentComponentPolicy.component)))
    proposals = []
    skipped_without_frequency = 0
    skipped_existing = 0
    for group in outside_groups:
        if group.component in existing:
            skipped_existing += 1
            continue
        policy = infer_independent_policy_from_master(
            group.component,
            group.codes,
            master_frequencies.get(group.component, {}),
        )
        if policy is None:
            skipped_without_frequency += 1
            continue
        proposals.append(policy)
    return proposals, len(outside_groups), skipped_without_frequency, skipped_existing


def _snapshot(row: IndependentComponentPolicy) -> dict:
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


def run(*, apply: bool) -> dict:
    settings = get_settings()
    engine = build_engine(settings.database_url)
    try:
        with build_session_factory(engine)() as session:
            batch = session.scalar(
                select(ImportBatch)
                .where(ImportBatch.status == "published")
                .order_by(ImportBatch.published_at.desc())
                .limit(1)
            )
            if batch is None:
                raise RuntimeError("No existe un lote publicado.")
            proposals, outside_count, skipped_missing, skipped_existing = _policy_proposals(
                session, batch
            )
            summary = {
                "mode": "apply" if apply else "preview",
                "batch_key": batch.batch_key,
                "outside_plan_components": outside_count,
                "eligible_from_master": len(proposals),
                "uniform_base": sum(not policy.vary_by_code for policy in proposals),
                "vary_by_code": sum(policy.vary_by_code for policy in proposals),
                "skipped_without_complete_frequency": skipped_missing,
                "skipped_existing_policy": skipped_existing,
                "created": 0,
            }
            if not apply or not proposals:
                return summary

            actor = session.get(Actor, settings.allin_local_user_id)
            if actor is None:
                actor = Actor(
                    id=settings.allin_local_user_id,
                    display_name=settings.allin_local_user_name,
                )
                session.add(actor)
                session.flush()
            reason = normalize_identifier(
                f"Inicialización desde Frecuencia Km del Maestro, lote {batch.batch_key}."
            )
            for policy in proposals:
                rules = [asdict(rule) for rule in policy.frequency_rules]
                record = IndependentComponentPolicy(
                    component=policy.component,
                    default_frequency_km=Decimal(str(policy.default_frequency_km)),
                    vary_by_code=policy.vary_by_code,
                    vary_by_family=False,
                    restrict_codes_by_family=False,
                    frequency_rules=rules,
                    code_families=[],
                    reason=reason,
                    created_by=actor.id,
                    updated_by=actor.id,
                )
                session.add(record)
                session.flush()
                session.add(
                    AuditEvent(
                        actor_id=actor.id,
                        entity_type="independent_component_policy",
                        entity_id=str(record.id),
                        action="independent_policy_seeded_from_master",
                        previous_values=None,
                        new_values=_snapshot(record),
                    )
                )
            session.add(
                RecalculationJob(
                    batch_id=batch.id,
                    job_type="preventive_status",
                    status="pending",
                    trigger_entity_type="independent_component_policy_seed",
                    trigger_entity_id=batch.batch_key,
                    requested_by=actor.id,
                )
            )
            session.commit()
            summary["created"] = len(proposals)
            return summary
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inicializa controles fuera del plan usando Frecuencia Km del Maestro."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Guarda las propuestas, audita y solicita un solo recalculo.",
    )
    args = parser.parse_args()
    print(json.dumps(run(apply=args.apply), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
