"""Exercise release selection and recovery locally, without installing Windows services."""

import asyncio
import json
import os
import secrets
import subprocess
import tempfile
import time
from contextlib import ExitStack
from datetime import date
from pathlib import Path

import httpx
from office_data import decrypt, digest, encrypt, export_data, pg_run, restore_data
from probe_native import require_probe_space
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "data/local/office-install"
PROBE = PRIVATE / "offline-probe"
NATIVE = PRIVATE / "native-probe"
PG = PRIVATE / "native-postgres/pgsql/bin"


def _activate_release(version):
    pending = PROBE / "active.pending"
    pending.write_text(json.dumps({"version": version}), "utf-8")
    pending.replace(PROBE / "active.json")


def _api_command():
    return [
        str(PROBE / "runtime/python/python.exe"),
        str(ROOT / "scripts/office/service_entry.py"),
        "api",
        "--root",
        str(PROBE),
    ]


def _stop_api(child):
    if child and child.poll() is None:
        subprocess.run(
            ["taskkill", "/PID", str(child.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        child.wait(timeout=20)


def _start_api(version, log):
    _activate_release(version)
    child = subprocess.Popen(
        _api_command(), stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW
    )
    try:
        for _ in range(60):
            try:
                if httpx.get("http://127.0.0.1:18002/health", timeout=1).status_code == 200:
                    return child
            except httpx.HTTPError:
                pass
            if child.poll() is not None:
                raise RuntimeError("La version de prueba no arranco.")
            time.sleep(0.5)
        raise RuntimeError("La API de prueba no respondio.")
    except BaseException:
        _stop_api(child)
        raise


def _check_running_release(url, factory, log, report):
    from allin_persistence import Actor, AuditEvent, ImportedVehicle, MaintenanceRecord

    process = None
    try:
        process = _start_api("1.0.0", log)
        with factory() as db:
            actor = db.scalar(select(Actor).where(Actor.display_name == "probe_admin"))
            vehicle = db.scalar(select(ImportedVehicle.padron).limit(1))
            record = MaintenanceRecord(
                padron=vehicle,
                maintenance_type="MP1",
                performed_on=date.today(),
                work_order="OFFICE-VERSION-PROBE",
                status="draft",
                created_by=actor.id,
                updated_by=actor.id,
            )
            db.add(record)
            db.flush()
            record_id = record.id
            db.add(
                AuditEvent(
                    actor_id=actor.id,
                    entity_type="maintenance",
                    entity_id=str(record.id),
                    action="portable_probe_record",
                )
            )
            db.commit()
        _stop_api(process)
        process = _start_api("1.0.1-probe", log)
        with factory() as db:
            assert db.get(MaintenanceRecord, record_id).work_order == "OFFICE-VERSION-PROBE"
        _stop_api(process)
        _activate_release("9.9.9-missing-probe")
        failed = subprocess.run(
            _api_command(),
            stdout=log,
            stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        assert failed.returncode != 0
        process = _start_api("1.0.0", log)
        with factory() as db:
            assert db.get(MaintenanceRecord, record_id).work_order == "OFFICE-VERSION-PROBE"

        async def sessions():
            async def query():
                async with httpx.AsyncClient(
                    base_url="http://127.0.0.1:18002", timeout=30
                ) as client:
                    login = await client.post(
                        "/auth/login",
                        json={"username": "probe_reader", "password": make_url(url).password},
                        headers={"Origin": "https://localhost:18443"},
                    )
                    assert login.status_code == 200
                    # Only this loopback probe supplies the Secure cookie explicitly.
                    token = login.cookies.get("allin_session")
                    result = await client.get(
                        "/preventivos/panel", headers={"Cookie": "allin_session=" + token}
                    )
                    assert result.status_code == 200
                    return token

            tokens = await asyncio.gather(*[query() for _ in range(10)])
            assert len(set(tokens)) == 10

        asyncio.run(sessions())
        report["ten_distinct_server_sessions"] = "pass_loopback_http_with_explicit_secure_cookie"
        report["version_switch_record_preserved"] = "pass"
        report["failed_start_code_recovery_record_preserved"] = "pass"
        print("Verificando respaldo cifrado y restauracion de la copia con capturas...", flush=True)
        with tempfile.TemporaryDirectory(prefix="recovery-archives-", dir=PRIVATE) as temporary:
            archive = Path(temporary) / "portable-recovery.zip"
            manifest = export_data(url, PG, archive, NATIVE)
            sealed = archive.with_suffix(".aibenc")
            recovered = archive.with_suffix(".recovered.zip")
            key = secrets.token_bytes(32)
            encrypt(archive, sealed, key)
            decrypt(sealed, recovered, key)
            assert digest(archive) == digest(recovered)
            with create_engine(
                url.rsplit("/", 1)[0] + "/postgres", isolation_level="AUTOCOMMIT"
            ).connect() as db:
                db.execute(text("CREATE DATABASE appallin_recovery_probe"))
            recovered_url = url.rsplit("/", 1)[0] + "/appallin_recovery_probe"
            recovery_root = PRIVATE / "recovery-probe"
            recovery_root.mkdir()
            restore_data(recovered_url, PG, recovered, recovery_root / "sources", recovery_root)
        report["encrypted_backup_restore"] = {
            "status": "pass",
            "tables": len(manifest["counts"]),
            "external_onedrive": "not_exercised",
        }
        report["status"] = "pass"
    finally:
        _stop_api(process)


def main():
    from allin_api.config import Settings
    from allin_persistence import build_session_factory

    require_probe_space(PRIVATE)
    settings = Settings(_env_file=NATIVE / "server.env")
    url = settings.database_url
    os.environ["ALLIN_CONFIG_FILE"] = str(NATIVE / "server.env")
    pg_run(
        PG, "pg_ctl", url, "-D", NATIVE / "postgres", "-l", NATIVE / "postgres.log", "-w", "start"
    )
    report = {"status": "running", "windows_service_update": "not_exercised"}
    try:
        with ExitStack() as resources:
            resources.callback(
                pg_run, PG, "pg_ctl", url, "-D", NATIVE / "postgres", "-m", "fast", "-w", "stop"
            )
            log = resources.enter_context((PRIVATE / "portable-update.log").open("wb"))
            engine = create_engine(url)
            resources.callback(engine.dispose)
            factory = build_session_factory(engine)
            (PROBE / "shared/config").mkdir(parents=True, exist_ok=True)
            config = (NATIVE / "server.env").read_text("utf-8")
            (PROBE / "shared/config/server.env").write_text(config, "utf-8")
            (PROBE / "shared/config/network.json").write_text(
                json.dumps({"api_port": 18002}), "utf-8"
            )
            _check_running_release(url, factory, log, report)
    finally:
        (PRIVATE / "portable-update-report.json").write_text(json.dumps(report, indent=2), "utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
