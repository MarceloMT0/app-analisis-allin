"""Initialize automatic liquid analysis policies for confirmed liquid components.

The command previews by default. ``--apply`` writes only operational policies,
audits every new row and requests one worker recalculation. Imported Excel rows
remain untouched.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict

from allin_api.config import get_settings
from allin_persistence import (
    Actor,
    AuditEvent,
    DerivedAnalysisMovement,
    ImportBatch,
    RepeatedOutputQuotaPolicy,
    build_engine,
    build_session_factory,
)
from allin_persistence.component_workspace import workspace_consumption
from allin_persistence.job_queue import enqueue_job
from allin_persistence.products import product_run_id
from allin_persistence.publications import latest_run
from sqlalchemy import func, select

LIQUID_COMPONENTS = {
    "ACEITE CAJA",
    "ACEITE CORONA",
    "ACEITE MOTOR",
    "HIDROLINA",
    "REFRIGERANTE",
}
LIQUID_UNITS = {"GLN", "LTR"}


def run(*, apply: bool) -> dict:
    settings = get_settings()
    engine = build_engine(settings.database_url)
    try:
        with build_session_factory(engine)() as session:
            run_row = latest_run(session, "preventive_status")
            if run_row is None:
                raise RuntimeError("No existe un cálculo publicado.")
            batch = session.get(ImportBatch, run_row.batch_id)
            if batch is None:
                raise RuntimeError("El cálculo publicado no tiene un lote válido.")

            counts = session.execute(
                select(
                    DerivedAnalysisMovement.component,
                    DerivedAnalysisMovement.family,
                    DerivedAnalysisMovement.unit,
                    func.count(),
                )
                .where(
                    DerivedAnalysisMovement.calculation_run_id
                    == product_run_id(session, run_row.id, "analysis"),
                    DerivedAnalysisMovement.component.in_(LIQUID_COMPONENTS),
                    DerivedAnalysisMovement.unit.in_(LIQUID_UNITS),
                )
                .group_by(
                    DerivedAnalysisMovement.component,
                    DerivedAnalysisMovement.family,
                    DerivedAnalysisMovement.unit,
                )
            ).all()
            candidates: dict[tuple[str, str], list[tuple[str, int]]] = defaultdict(list)
            for component, family, unit, count in counts:
                candidates[(component, family)].append((unit, int(count)))

            existing = {
                (row.component, row.family)
                for row in session.scalars(select(RepeatedOutputQuotaPolicy))
            }
            general_controls = workspace_consumption(session)
            proposals = [
                {
                    "component": component,
                    "family": family,
                    "unit": sorted(values, key=lambda value: (-value[1], value[0]))[0][0],
                    "evidence_count": sum(value[1] for value in values),
                }
                for (component, family), values in sorted(candidates.items())
                if component not in general_controls and (component, family) not in existing
            ]
            summary = {
                "mode": "apply" if apply else "preview",
                "batch_key": batch.batch_key,
                "confirmed_liquid_components": sorted(LIQUID_COMPONENTS),
                "proposals": len(proposals),
                "skipped_existing": len(candidates) - len(proposals),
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
            reason = (
                "Inicialización del análisis automático de líquidos: mediana de otros "
                "buses de la familia o flota, ventana de 15.000 km, margen de 20 % "
                "y mínimo de 10 buses."
            )
            for proposal in proposals:
                record = RepeatedOutputQuotaPolicy(
                    component=proposal["component"],
                    family=proposal["family"],
                    policy_type="liquid",
                    unit=proposal["unit"],
                    quota_quantity=None,
                    window_km=15_000,
                    tolerance_percent=20,
                    minimum_samples=10,
                    reason=reason,
                    created_by=actor.id,
                    updated_by=actor.id,
                )
                session.add(record)
                session.flush()
                session.add(
                    AuditEvent(
                        actor_id=actor.id,
                        entity_type="repeated_output_quota",
                        entity_id=str(record.id),
                        action="liquid_policy_seeded_from_history",
                        previous_values=None,
                        new_values={
                            "component": record.component,
                            "family": record.family,
                            "policy_type": record.policy_type,
                            "unit": record.unit,
                            "quota_quantity": None,
                            "window_km": 15_000,
                            "tolerance_percent": 20,
                            "minimum_samples": 10,
                            "evidence_count": proposal["evidence_count"],
                            "reason": reason,
                            "active": True,
                            "version": 1,
                        },
                    )
                )
            enqueue_job(
                session,
                batch.id,
                actor.id,
                "preventive_status",
                "liquid_policy_seed",
                batch.batch_key,
            )
            session.commit()
            summary["created"] = len(proposals)
            return summary
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inicializa políticas automáticas para líquidos confirmados."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Guarda las políticas, audita y solicita un solo recálculo.",
    )
    args = parser.parse_args()
    print(json.dumps(run(apply=args.apply), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
