"""Review/apply the authorized removal of the original oil-only electric exclusion."""

import argparse
import json
from pathlib import Path

from allin_api.config import get_settings
from allin_persistence import (
    Actor,
    CompatibilitySubject,
    ImportBatch,
    TechnicalValue,
    build_engine,
    build_session_factory,
)
from allin_persistence.compatibility import audit, enqueue
from sqlalchemy import select


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    engine = build_engine(settings.database_url)
    report = {"applied": args.apply, "changes": []}
    try:
        with build_session_factory(engine)() as session:
            actor = session.get(Actor, settings.allin_local_user_id)
            if not actor:
                actor = Actor(
                    id=settings.allin_local_user_id, display_name=settings.allin_local_user_name
                )
                session.add(actor)
                session.flush()
            if args.apply:
                session.refresh(actor, with_for_update=True)
            electric = {
                str(v.id)
                for v in session.scalars(
                    select(TechnicalValue).where(
                        TechnicalValue.attribute == "fuel", TechnicalValue.label == "ELECTRICO"
                    )
                )
            }
            batch = session.scalar(
                select(ImportBatch)
                .where(ImportBatch.status == "published")
                .order_by(ImportBatch.published_at.desc())
                .limit(1)
            )
            for subject in session.scalars(
                select(CompatibilitySubject).where(
                    CompatibilitySubject.component == "ACEITE MOTOR",
                    CompatibilitySubject.system == "MOTOR",
                )
            ):
                branches = subject.exclusions
                if len(branches) != 1 or len(branches[0]) != 1:
                    continue
                condition = branches[0][0]
                if (
                    condition["attribute"] != "fuel"
                    or not condition["values"]
                    or not set(condition["values"]).issubset(electric)
                ):
                    continue
                before = {"exclusions": branches, "version": subject.version}
                report["changes"].append({"subject_id": str(subject.id), **before})
                if args.apply:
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
                            "reason": "Eléctrico seleccionable con la misma lógica "
                            "que los demás motores",
                        },
                    )
                    if batch:
                        enqueue(session, batch.id, actor.id, "compatibility", subject.id)
            if args.apply:
                session.commit()
    finally:
        engine.dispose()
    directory = Path(__file__).resolve().parents[1] / "data" / "local" / "reports"
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / (
        "electric-oils-applied.json" if args.apply else "electric-oils-preview.json"
    )
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {"applied": args.apply, "subjects": len(report["changes"]), "report": str(output)}
        )
    )


if __name__ == "__main__":
    main()
