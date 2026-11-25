"""Restore a local snapshot beside the office DB and switch only after verification."""

import argparse
import json
import os
import re
import shutil
import zipfile
from contextlib import ExitStack
from pathlib import Path

import psycopg
from allin_api.config import Settings
from allin_persistence import Actor
from allin_persistence.office_models import LocalAccount, LoginSession
from dotenv import set_key
from office_data import digest, restore_data
from psycopg import sql
from sqlalchemy import create_engine, delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


def bundle_info(archive: Path):
    expected = Path(str(archive) + ".sha256").read_text("ascii").strip().split()[0]
    if digest(archive) != expected:
        raise ValueError("El paquete de datos no coincide con su SHA-256.")
    with zipfile.ZipFile(archive) as incoming:
        manifest = json.loads(incoming.read("data-manifest.json"))
    database_bytes = manifest.get("database_bytes")
    if (
        manifest["schema"] != "0039_alert_query_indexes"
        or type(database_bytes) is not int
        or database_bytes <= 0
    ):
        raise ValueError("El paquete de datos no tiene el esquema/tamano esperado.")
    return manifest


def preserve_accounts(old_engine, new_engine):
    with Session(old_engine) as old:
        accounts = list(old.scalars(select(LocalAccount)))
        if not any(row.active and row.role == "admin" for row in accounts):
            raise ValueError("La oficina debe conservar una cuenta administradora activa.")
        actors = {row.actor_id: old.get(Actor, row.actor_id) for row in accounts}
        with Session(new_engine) as new:
            new.execute(delete(LoginSession))
            new.execute(delete(LocalAccount))
            for actor_id, actor in actors.items():
                if new.get(Actor, actor_id) is None:
                    new.add(
                        Actor(
                            **{
                                col.name: getattr(actor, col.name)
                                for col in Actor.__table__.columns
                            }
                        )
                    )
            new.flush()
            for row in accounts:
                new.add(
                    LocalAccount(
                        **{
                            col.name: getattr(row, col.name)
                            for col in LocalAccount.__table__.columns
                        }
                    )
                )
            new.commit()
    return len(accounts)


def paths(root: Path, version: str):
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?", version):
        raise ValueError("Version de datos invalida.")
    config = root / "shared/config"
    return {
        "state": config / f"data-switch-{version}.json",
        "old_env": config / f"server-before-data-{version}.env",
        "new_env": config / f"server-data-{version}.env",
        "old_policy": config / f"sources-before-data-{version}.json",
        "new_policy": config / f"sources-data-{version}.json",
        "env": config / "server.env",
        "policy": root / "shared/automatic-sources.json",
        "data": root / "shared/data-versions" / version,
    }


def save_state(path, value):
    pending = path.with_suffix(".pending")
    pending.write_text(json.dumps(value, indent=2), "utf-8")
    pending.replace(path)


def preflight(root, archive):
    manifest = bundle_info(archive)
    # Keep the existing DB and room for restoration plus the next publication/backup.
    required = 3 * manifest["database_bytes"] + 2 * archive.stat().st_size + 10 * 1024**3
    free = shutil.disk_usage(root).free
    if free < required:
        raise ValueError(
            f"Espacio para conservar ambas BD y actualizar: {required / 1024**3:.1f} GiB "
            f"requeridos, {free / 1024**3:.1f} GiB disponibles."
        )
    return {"preflight": "pass", "required_free_bytes": required}


def _create_staging_database(p, old_url, name, owner):
    with psycopg.connect(dbname="postgres", autocommit=True, **owner) as db:
        exists = db.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone()
        if exists:
            raise ValueError("La BD nueva ya existe; no se sobrescribe.")
        shutil.copy2(p["env"], p["old_env"])
        state = {
            "phase": "staging",
            "old_database": old_url.database,
            "new_database": name,
            "original_env_sha256": digest(p["env"]),
            "had_policy": p["policy"].exists(),
        }
        if state["had_policy"]:
            shutil.copy2(p["policy"], p["old_policy"])
        save_state(p["state"], state)
        db.execute(
            sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8'").format(
                sql.Identifier(name), sql.Identifier(old_url.username)
            )
        )
    return state


def _assign_restored_objects(name, username, owner):
    # Contrib extensions need the cluster owner. Application objects remain owned
    # by the existing non-superuser; never REASSIGN OWNED across other databases.
    with psycopg.connect(dbname=name, **owner) as db:
        objects = db.execute(
            "SELECT c.relname,c.relkind FROM pg_class c "
            "JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname='public' AND c.relkind IN ('r','p','S','v','m') AND NOT EXISTS "
            "(SELECT 1 FROM pg_depend d WHERE d.classid='pg_class'::regclass "
            "AND d.objid=c.oid AND d.deptype='e') "
            "ORDER BY CASE WHEN c.relkind='S' THEN 1 ELSE 0 END,c.relname"
        ).fetchall()
        for object_name, kind in objects:
            command = {"S": "SEQUENCE", "v": "VIEW", "m": "MATERIALIZED VIEW"}.get(kind, "TABLE")
            db.execute(
                sql.SQL("ALTER {} {} OWNER TO {}").format(
                    sql.SQL(command),
                    sql.Identifier("public", object_name),
                    sql.Identifier(username),
                )
            )


def _copy_office_accounts(current_url, new_url):
    with ExitStack() as engines:
        old = create_engine(current_url)
        engines.callback(old.dispose)
        new = create_engine(new_url)
        engines.callback(new.dispose)
        return preserve_accounts(old, new)


def _write_candidate_configuration(p, new_url):
    shutil.copy2(p["env"], p["new_env"])
    set_key(str(p["new_env"]), "DATABASE_URL", new_url)
    set_key(str(p["new_env"]), "ALLIN_SOURCE_BATCH_ROOT", str(p["data"] / "sources"))
    set_key(str(p["new_env"]), "ALLIN_INGESTION_ENABLED", "true", quote_mode="never")
    p["new_policy"].write_text(json.dumps({"sources": ["kilometraje", "salidas"]}), "utf-8")
    # Validate using the same configuration class as the installed API.
    Settings(_env_file=p["new_env"])


def stage(root, archive, version, *, pg_bin=None):
    manifest = bundle_info(archive)
    p = paths(root, version)
    if p["state"].exists() or p["data"].exists() or p["old_env"].exists():
        raise ValueError("Ya existe una preparacion de datos; revisar su estado antes de repetir.")
    current = Settings(_env_file=p["env"])
    old_url = make_url(current.database_url)
    if old_url.host not in {"127.0.0.1", "localhost"}:
        raise ValueError("La transferencia requiere la BD local del servidor.")
    name = "appallin_" + re.sub(r"[^a-zA-Z0-9]", "_", version)
    if name == old_url.database or len(name) > 63:
        raise ValueError("El nombre nuevo debe ser distinto del actual.")
    admin = json.loads((root / "shared/config/database-admin.json").read_text("utf-8-sig"))
    owner = {
        "host": old_url.host,
        "port": old_url.port,
        "user": admin.get("owner_user", "allin_owner"),
        "password": admin["owner_password"],
    }
    state = _create_staging_database(p, old_url, name, owner)
    p["data"].mkdir(parents=True)
    new_url = old_url.set(database=name).render_as_string(hide_password=False)
    restore_url = old_url.set(
        database=name, username=owner["user"], password=owner["password"]
    ).render_as_string(hide_password=False)
    restored = restore_data(
        restore_url, pg_bin or root / "runtime/pgsql/bin", archive, p["data"] / "sources", p["data"]
    )
    _assign_restored_objects(name, old_url.username, owner)
    accounts = _copy_office_accounts(current.database_url, new_url)
    _write_candidate_configuration(p, new_url)
    state.update(
        phase="prepared",
        tables_verified=len(restored["counts"]),
        office_accounts_preserved=accounts,
        source_schema=manifest["schema"],
    )
    save_state(p["state"], state)
    return {"stage": "pass", "tables_verified": state["tables_verified"], "accounts": accounts}


def activate(root, version):
    p = paths(root, version)
    state = json.loads(p["state"].read_text("utf-8"))
    if state["phase"] != "prepared" or digest(p["env"]) != state["original_env_sha256"]:
        raise ValueError(
            "La configuracion cambio durante la preparacion; revisar antes de activar."
        )
    state["phase"] = "activating"
    save_state(p["state"], state)
    for name, target in (("new_env", "env"), ("new_policy", "policy")):
        pending = p[target].with_suffix(".switch-pending")
        shutil.copy2(p[name], pending)
        os.replace(pending, p[target])
    state["phase"] = "activated"
    save_state(p["state"], state)
    return {"activation": "pass"}


def rollback(root, version):
    p = paths(root, version)
    if not p["state"].exists():
        return {"rollback": "configuration_unchanged"}
    state = json.loads(p["state"].read_text("utf-8"))
    shutil.copy2(p["old_env"], p["env"])
    if state["had_policy"]:
        shutil.copy2(p["old_policy"], p["policy"])
    else:
        p["policy"].unlink(missing_ok=True)
    state["phase"] = "rolled_back"
    save_state(p["state"], state)
    return {"rollback": "old_database_selected_both_databases_retained"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["preflight", "stage", "activate", "rollback"])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--file", type=Path)
    args = parser.parse_args()
    try:
        if args.command in {"preflight", "stage"}:
            if args.file is None:
                parser.error("Falta --file.")
            result = (
                preflight(args.root, args.file)
                if args.command == "preflight"
                else stage(args.root, args.file, args.version)
            )
        else:
            result = (
                activate(args.root, args.version)
                if args.command == "activate"
                else rollback(args.root, args.version)
            )
        print(json.dumps(result))
    except Exception as error:
        # Settings/driver exceptions can contain a URL. Keep private values off the console.
        message = str(error) if type(error) is ValueError else type(error).__name__
        raise SystemExit("No se completo el cambio de BD: " + message) from None


if __name__ == "__main__":
    main()
