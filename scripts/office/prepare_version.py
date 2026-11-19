"""Preserve effective frequencies and enqueue the new publication during maintenance."""

import argparse
import importlib.util
import json
from pathlib import Path
from uuid import UUID

from allin_api.config import get_settings
from allin_persistence import Actor, AuditEvent, build_engine, build_session_factory
from allin_persistence.job_queue import enqueue_job
from sqlalchemy import select, text

SYSTEM_ACTOR = UUID("00000000-0000-0000-0000-000000000002")


def prepare(session, adapt, version, *, preserve_data=False):
    if session.bind.dialect.name == "postgresql":
        if not session.scalar(text("SELECT pg_try_advisory_xact_lock(856710321)")):
            raise RuntimeError("Otro worker esta activo; no se adapta la configuracion.")
    previous = session.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_type == "office_release",
            AuditEvent.entity_id == version,
            AuditEvent.action == "office_release_prepared",
        )
    )
    if previous:
        return {"status": "already_prepared", **previous.new_values}
    if session.get(Actor, SYSTEM_ACTOR) is None:
        session.add(Actor(id=SYSTEM_ACTOR, display_name="Actualizacion automatica de oficina"))
        session.flush()
    session.info["actor_id"] = SYSTEM_ACTOR
    changes = []
    # The shared adaptation verifies every effective frequency before committing.
    result = {"business_configuration": "preserved"} if preserve_data else adapt(session, changes)
    from allin_api.routes.preventivos import _latest_batch

    batch = _latest_batch(session)
    job = enqueue_job(
        session, batch.id, SYSTEM_ACTOR, "preventive_status", "office_release", version
    )
    result = {**result, "job_id": str(job.id), "changes": changes}
    session.add(
        AuditEvent(
            actor_id=SYSTEM_ACTOR,
            entity_type="office_release",
            entity_id=version,
            action="office_release_prepared",
            new_values=result,
        )
    )
    return {"status": "prepared", **result}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--preserve-data", action="store_true")
    args = parser.parse_args()
    if not (args.root / "shared/maintenance.json").is_file():
        raise RuntimeError("La preparacion requiere mantenimiento activo.")
    adapt = None
    if not args.preserve_data:
        spec = importlib.util.spec_from_file_location(
            "frequency_adaptation",
            args.release / "application/scripts/adapt_component_frequencies.py",
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        adapt = module.adapt
    engine = build_engine(get_settings().database_url)
    try:
        with build_session_factory(engine)() as session:
            result = prepare(session, adapt, args.version, preserve_data=args.preserve_data)
            output = args.root / "shared/logs" / f"release-{args.version}-preparation.json"
            # Save the report before committing; failure rolls the transaction back.
            pending = output.with_suffix(".pending")
            pending.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
            session.commit()
            pending.replace(output)
        print(json.dumps({k: v for k, v in result.items() if k != "changes"}))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
