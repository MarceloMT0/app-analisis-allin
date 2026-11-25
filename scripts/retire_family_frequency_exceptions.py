"""Archive and retire family/code frequency exceptions in the isolated analysis copy."""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from allin_api.config import get_settings
from allin_api.routes.preventivos import _latest_batch
from allin_persistence import (
    Actor,
    CompatibilitySubject,
    ComponentWorkspaceSettings,
    build_engine,
    build_session_factory,
)
from allin_persistence.compatibility import audit, json_safe
from allin_persistence.job_queue import enqueue_job
from sqlalchemy import select
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_CHANGES = {"family_frequencies", "version", "updated_by", "updated_at"}


def _workspace_state(row):
    return json_safe({column.name: getattr(row, column.name) for column in row.__table__.columns})


def snapshot(session):
    return [
        {
            "subject_id": str(row.subject_id),
            "component": subject.component,
            "system": subject.system,
            "state": _workspace_state(row),
        }
        for row, subject in session.execute(
            select(ComponentWorkspaceSettings, CompatibilitySubject)
            .join(
                CompatibilitySubject,
                CompatibilitySubject.id == ComponentWorkspaceSettings.subject_id,
            )
            .order_by(ComponentWorkspaceSettings.subject_id)
        )
        if row.family_frequencies
    ]


def _lock_archived_rows(session, expected):
    identities = [UUID(value["subject_id"]) for value in expected]
    rows = list(
        session.scalars(
            select(ComponentWorkspaceSettings)
            .where(ComponentWorkspaceSettings.subject_id.in_(identities))
            .order_by(ComponentWorkspaceSettings.subject_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    if snapshot(session) != expected:
        raise ValueError(
            "Las configuraciones cambiaron desde el respaldo; no se retiró ninguna excepción."
        )
    return rows


def _clear_archived_frequencies(session, rows, before, actor):
    removed = 0
    for row in rows:
        old = before[str(row.subject_id)]
        removed += sum(len(codes) for codes in row.family_frequencies.values())
        row.family_frequencies = {}
        row.version += 1
        row.updated_by, row.updated_at = actor.id, datetime.now(UTC)
        audit(
            session,
            actor.id,
            "component_workspace",
            row.subject_id,
            "workspace_family_frequencies_retired",
            {"family_frequencies": old["family_frequencies"], "version": old["version"]},
            {
                "family_frequencies": {},
                "version": row.version,
                "reason": "Retiro de excepciones antiguas por familia solicitado por el usuario",
            },
        )
    return removed


def _unchanged_fields(state):
    return {key: value for key, value in state.items() if key not in ALLOWED_CHANGES}


def _check_retirement(session, rows, before):
    for row in rows:
        old = before[str(row.subject_id)]
        if _unchanged_fields(_workspace_state(row)) != _unchanged_fields(old):
            raise ValueError(
                "Se intentó modificar configuración ajena a las excepciones por familia"
            )
    if snapshot(session):
        raise ValueError("Persisten excepciones por familia")


def retire(session, expected, actor, batch):
    """Caller owns the transaction. All version/snapshot guards precede mutations."""
    if not expected:
        if snapshot(session):
            raise ValueError("Aparecieron nuevas excepciones. Genera un respaldo actualizado.")
        return {"components_changed": 0, "exceptions_removed": 0, "jobs": {}}
    rows = _lock_archived_rows(session, expected)
    before = {value["subject_id"]: value["state"] for value in expected}
    removed = _clear_archived_frequencies(session, rows, before, actor)
    session.flush()
    _check_retirement(session, rows, before)
    jobs = {
        kind: str(
            enqueue_job(session, batch.id, actor.id, kind, "family_frequencies_retired", "all").id
        )
        for kind in ("preventive_status", "component_compatibility")
    }
    return {"components_changed": len(rows), "exceptions_removed": removed, "jobs": jobs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    settings = get_settings()
    target = make_url(settings.database_url)
    if (
        target.host not in {"localhost", "127.0.0.1"}
        or target.port != 5434
        or target.database != "allin_analisis"
    ):
        raise ValueError("Este retiro solo está autorizado para localhost:5434/allin_analisis")
    directory = (
        args.output
        or ROOT
        / "data/local/family-frequency-retirement"
        / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    ).resolve()
    if not directory.is_relative_to((ROOT / "data/local").resolve()):
        raise ValueError("El respaldo debe quedar dentro de data/local, excluido de Git")
    directory.mkdir(parents=True, exist_ok=True)
    engine = build_engine(settings.database_url)
    try:
        with build_session_factory(engine)() as session:
            expected = snapshot(session)
            archive = directory / "family-frequency-exceptions.before.json"
            data = json.dumps(
                {
                    "created_at": datetime.now(UTC).isoformat(),
                    "target": "localhost:5434/allin_analisis",
                    "rows": expected,
                },
                indent=2,
                ensure_ascii=False,
            )
            with archive.open("x", encoding="utf-8") as output:
                output.write(data)
            checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
            session.rollback()
            if args.apply:
                with session.begin():
                    actor = session.get(Actor, settings.allin_local_user_id)
                    if actor is None:
                        raise ValueError("No se encontró el actor local autorizado")
                    result = retire(session, expected, actor, _latest_batch(session))
            else:
                result = {
                    "components_changed": 0,
                    "components_planned": len(expected),
                    "exceptions_planned": sum(
                        len(codes)
                        for value in expected
                        for codes in value["state"]["family_frequencies"].values()
                    ),
                }
            result.update(applied=args.apply, archive=str(archive), archive_sha256=checksum)
            with (directory / "result.json").open("x", encoding="utf-8") as output:
                json.dump(result, output, indent=2)
            print(json.dumps(result))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
