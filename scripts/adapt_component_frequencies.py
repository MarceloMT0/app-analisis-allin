"""Idempotent operational adaptation, with a private report and parity before commit."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from allin_api.config import get_settings
from allin_api.routes.components import _active_rules, _cached_component_snapshot, _rows
from allin_api.routes.preventivos import _ensure_actor, _latest_batch, _latest_calculation_run
from allin_core.component_management import (
    ComponentCodeFamilies,
    IndependentFrequencyRule,
    apply_component_overrides,
    resolve_independent_component_frequency,
)
from allin_core.component_management import (
    IndependentComponentPolicy as CoreIndependentPolicy,
)
from allin_core.erp_events import (
    build_family_component_frequency_lookup,
    resolve_component_frequency,
)
from allin_core.interventions import adapt_frequencies
from allin_core.preventive_status import normalize_family
from allin_persistence import (
    AuditEvent,
    CompatibilitySubject,
    ComponentWorkspaceSettings,
    DerivedPreventiveStatus,
    ImportedVehicle,
    IndependentComponentPolicy,
    build_engine,
    build_session_factory,
)
from allin_persistence.compatibility import audit, json_safe, profiles
from allin_persistence.component_workspace import operational_frequencies
from allin_persistence.job_queue import enqueue_job
from sqlalchemy import select


def adapt(session, report):
    batch, actor = _latest_batch(session), _ensure_actor(session)
    session.refresh(actor, with_for_update=True)
    run = _latest_calculation_run(session, batch.id)
    catalog = {r.code: r for r in _cached_component_snapshot(session, batch)[1]}
    classifications, frequencies, _ = _active_rules(session)
    plan, master = apply_component_overrides(
        _rows(session, batch.id, "PlanComponentes"),
        _rows(session, batch.id, "Maestro"),
        classifications,
        frequencies,
    )
    exact, component = build_family_component_frequency_lookup(
        [r.values for r in plan], [r.values for r in master]
    )
    fleet = {
        v.padron: normalize_family(v.family)
        for v in session.scalars(
            select(ImportedVehicle).where(ImportedVehicle.batch_id == batch.id)
        )
    }
    technical = profiles(session, batch.id)
    independent = {
        row.component: CoreIndependentPolicy(
            component=row.component,
            default_frequency_km=float(row.default_frequency_km),
            vary_by_code=row.vary_by_code,
            vary_by_family=row.vary_by_family,
            restrict_codes_by_family=row.restrict_codes_by_family,
            frequency_rules=tuple(
                IndependentFrequencyRule(
                    code=v.get("code", ""),
                    family=v.get("family", ""),
                    frequency_km=float(v["frequency_km"]),
                )
                for v in row.frequency_rules
            ),
            code_families=tuple(
                ComponentCodeFamilies(code=v["code"], families=tuple(v["families"]))
                for v in row.code_families
            ),
        )
        for row in session.scalars(
            select(IndependentComponentPolicy).where(IndependentComponentPolicy.is_active.is_(True))
        )
    }

    def base_frequency(family, code, component_name):
        value = (
            resolve_component_frequency(family, code, component_name, 0, exact, component)[0]
            or None
        )
        if value is None and component_name in independent:
            value = resolve_independent_component_frequency(
                independent[component_name], code=code, family=family
            )[0]
        return value

    before = operational_frequencies(
        session, batch.id, catalog=catalog, technical_profiles=technical
    )
    scopes = defaultdict(set)
    for item in catalog.values():
        for usage in item.plan_usages:
            scopes[(item.effective_component, item.effective_system)].add(
                normalize_family(usage.family)
            )
    if run:
        for row in session.scalars(
            select(DerivedPreventiveStatus).where(
                DerivedPreventiveStatus.calculation_run_id == run.id
            )
        ):
            for item in (row.vehicle_component_sheet or {}).get("components", []):
                scopes[(item["component"], item["system"])].add(fleet.get(row.padron, ""))
    subjects = {(r.component, r.system): r for r in session.scalars(select(CompatibilitySubject))}
    completed = set(
        session.scalars(
            select(AuditEvent.entity_id).where(AuditEvent.action == "frequencies_adapted")
        )
    )
    count = 0
    for target in sorted(
        {
            (r.effective_component, r.effective_system)
            for r in catalog.values()
            if r.effective_component
        }
    ):
        subject = subjects.get(target)
        if subject and str(subject.id) in completed:
            continue
        if subject is None:
            subject = CompatibilitySubject(
                component=target[0], system=target[1], exclusions=[]
            )
            session.add(subject)
            session.flush()
        row = session.get(ComponentWorkspaceSettings, subject.id)
        old = {c.name: getattr(row, c.name) for c in row.__table__.columns} if row else None
        if row is None:
            row = ComponentWorkspaceSettings(subject_id=subject.id, updated_by=actor.id)
            session.add(row)
            session.flush()
        values = {}
        for family in sorted(scopes[target] - {""}):
            values[family] = {}
            for code, item in catalog.items():
                if (item.effective_component, item.effective_system) != target:
                    continue
                base = base_frequency(family, code, target[0])
                values[family][code] = base
        # Explicit operational choices already supersede legacy plans: preserve them.
        if row.default_frequency_km is None:
            general, exceptions = adapt_frequencies(values)
            if exceptions:
                raise ValueError(
                    "La adaptación histórica requeriría excepciones por familia retiradas. "
                    "Define una frecuencia general, por variante o por código."
                )
            if general is None and target[0] in independent:
                general = independent[target[0]].default_frequency_km
            row.default_frequency_km = general
        row.version += 1
        row.updated_by = actor.id
        session.flush()
        new = {c.name: getattr(row, c.name) for c in row.__table__.columns}
        audit(session, actor.id, "component_workspace", subject.id, "frequencies_adapted", old, new)
        report.append(
            json_safe({"subject_id": subject.id, "component": target, "before": old, "after": new})
        )
        count += 1
    after = operational_frequencies(
        session, batch.id, catalog=catalog, technical_profiles=technical
    )
    comparisons = 0
    for padron, family in fleet.items():
        for code, item in catalog.items():
            if family not in scopes[(item.effective_component, item.effective_system)]:
                continue
            fallback = base_frequency(family, code, item.effective_component)
            old = before.get((padron, code), before.get(code, (fallback, "")))[0]
            new = after.get((padron, code), after.get(code, (fallback, "")))[0]
            if old != new:
                raise ValueError(
                    "La adaptación cambia una frecuencia efectiva; se cancela toda la operación."
                )
            comparisons += 1
    if count:
        enqueue_job(
            session, batch.id, actor.id, "preventive_status", "frequency_adaptation", batch.id
        )
    return {"components_adapted": count, "equal_frequencies": comparisons}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    engine = build_engine(get_settings().database_url)
    if engine.url.port != 5434 or engine.url.database != "allin_analisis":
        raise RuntimeError("Esta herramienta está limitada a la copia de análisis.")
    report = []
    try:
        with build_session_factory(engine)() as session:
            result = adapt(session, report)
            output = Path(
                "data/local/frequency-adaptation-20261102"
                + ("-applied" if args.apply else "-preview")
                + ".json"
            )
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(
                json.dumps({**result, "changes": report}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            session.commit() if args.apply else session.rollback()
            print(json.dumps({**result, "applied": args.apply}))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
