"""Review/apply the authorized removal of the original oil-only electric exclusion."""

import argparse
import json
from pathlib import Path

from allin_api.config import get_settings
from allin_persistence import (
    Actor,
    CompatibilitySubject,
    TechnicalValue,
    build_engine,
    build_session_factory,
)
from allin_persistence.compatibility import audit, enqueue
from allin_persistence.publications import latest_batch
from sqlalchemy import select

REPORT_DIRECTORY = Path(__file__).resolve().parents[1] / "data" / "local" / "reports"


def _operator(session, settings):
    actor = session.get(Actor, settings.allin_local_user_id)
    if actor:
        return actor
    actor = Actor(id=settings.allin_local_user_id, display_name=settings.allin_local_user_name)
    session.add(actor)
    session.flush()
    return actor


def _original_electric_values(branches):
    if len(branches) != 1 or len(branches[0]) != 1:
        return []
    condition = branches[0][0]
    return condition["values"] if condition["attribute"] == "fuel" else []


def _original_exclusion(session):
    subject = session.scalar(
        select(CompatibilitySubject).where(
            CompatibilitySubject.component == "ACEITE MOTOR",
            CompatibilitySubject.system == "MOTOR",
        )
    )
    if subject is None:
        return None
    values = _original_electric_values(subject.exclusions)
    if not values:
        return None
    electric = {
        str(identity)
        for identity in session.scalars(
            select(TechnicalValue.id).where(
                TechnicalValue.attribute == "fuel", TechnicalValue.label == "ELECTRICO"
            )
        )
    }
    return subject if set(values).issubset(electric) else None


def _apply_change(session, actor, subject, before):
    subject.exclusions = []
    subject.version += 1
    audit(
        session,
        actor.id,
        "compatibility",
        subject.id,
        "electric_oil_exclusion_removed",
        before,
        {
            "component": subject.component,
            "system": subject.system,
            "exclusions": [],
            "version": subject.version,
            "reason": "Eléctrico seleccionable con la misma lógica que los demás motores",
        },
    )
    batch = latest_batch(session)
    if batch:
        enqueue(session, batch.id, actor.id, "compatibility", subject.id)


def _normalize(session, settings, apply):
    actor = _operator(session, settings)
    if apply:
        session.refresh(actor, with_for_update=True)
    subject = _original_exclusion(session)
    if subject is None:
        return []
    before = {"exclusions": subject.exclusions, "version": subject.version}
    if apply:
        _apply_change(session, actor, subject, before)
    return [{"subject_id": str(subject.id), **before}]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    engine = build_engine(settings.database_url)
    try:
        with build_session_factory(engine)() as session:
            changes = _normalize(session, settings, args.apply)
            if args.apply:
                session.commit()
    finally:
        engine.dispose()

    report = {"applied": args.apply, "changes": changes}
    REPORT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    output = REPORT_DIRECTORY / (
        "electric-oils-applied.json" if args.apply else "electric-oils-preview.json"
    )
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"applied": args.apply, "subjects": len(changes), "report": str(output)}))


if __name__ == "__main__":
    main()
