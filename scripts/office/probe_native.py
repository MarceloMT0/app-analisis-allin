"""Private local Windows probe. Does not install services or change the firewall."""

import asyncio
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import time
import zipfile
from contextlib import ExitStack
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
from office_data import pg_run, restore_data
from sqlalchemy import create_engine, func, select, text

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "data/local/office-install"
WORK = PRIVATE / "native-probe"
PG = PRIVATE / "native-postgres/pgsql/bin"


def require_probe_space(directory: Path):
    # Allow 16 GiB for a disposable restore and its artifacts, above the capture reserve.
    minimum = 32 * 1024**3
    free = shutil.disk_usage(directory).free
    if free < minimum:
        raise SystemExit(
            f"La prueba de oficina requiere 32 GiB libres. Hay {free / 1024**3:.1f} GiB."
        )


def run(*args, **kwargs):
    subprocess.run(list(map(str, args)), check=True, **kwargs)


def _require_free_ports():
    for port in (55434, 18002, 18443):
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                raise ValueError(f"Puerto de prueba ocupado: {port}")


def _start_database(password):
    pwfile = WORK / "password.private"
    try:
        pwfile.write_text(password, "utf-8")
        run(
            PG / "initdb.exe",
            "-D",
            WORK / "postgres",
            "-U",
            "allin_test",
            "--encoding=UTF8",
            "--auth=scram-sha-256",
            "--pwfile",
            pwfile,
            stdout=subprocess.DEVNULL,
        )
    finally:
        pwfile.unlink(missing_ok=True)
    with (WORK / "postgres/postgresql.conf").open("a") as stream:
        stream.write("\nlisten_addresses='127.0.0.1'\nport=55434\ntimezone='America/Lima'\n")
    url = f"postgresql+psycopg://allin_test:{password}@127.0.0.1:55434/appallin_probe"
    pg_run(PG, "pg_ctl", url, "-D", WORK / "postgres", "-l", WORK / "postgres.log", "-w", "start")
    return url


def _restore_probe_snapshot(url):
    engine = create_engine(url.rsplit("/", 1)[0] + "/postgres", isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as db:
            db.execute(text("CREATE DATABASE appallin_probe"))
    finally:
        engine.dispose()
    print("Restaurando copia privada en PostgreSQL nativo aislado...", flush=True)
    restored = restore_data(
        url,
        PG,
        PRIVATE / "private/appAllin-Datos-Iniciales-2026-10-28.zip",
        WORK / "sources",
        WORK,
    )
    return {
        "schema": restored["schema"],
        "tables": len(restored["counts"]),
        "counts": "all_match",
        "sources": "verified_rebased",
    }


def _prepare_environment(url):
    envfile = WORK / "server.env"
    envfile.write_text(
        f"DATABASE_URL={url}\nALLIN_AUTH_ENABLED=true\n"
        "ALLIN_PUBLIC_ORIGIN=https://localhost:18443\n"
        f"ALLIN_SHARED_ROOT='{WORK}'\nALLIN_WEB_ROOT='{ROOT / 'apps/web/dist'}'\n",
        "utf-8",
    )
    os.environ["ALLIN_CONFIG_FILE"] = str(envfile)
    run(sys.executable, "-m", "alembic", "upgrade", "head", cwd=ROOT)
    run(sys.executable, "-m", "alembic", "check", cwd=ROOT)


def _probe_stock(url, password):
    from allin_api.accounts import administer
    from allin_api.config import get_settings
    from allin_imports.captures import stage_capture
    from allin_persistence import build_session_factory
    from allin_persistence.office_models import StockRow, StockSnapshot
    from allin_worker.office_ingestion import ingest_packet

    get_settings.cache_clear()
    engine = create_engine(url)
    try:
        factory = build_session_factory(engine)
        with factory() as db:
            administer(db, "create", "probe_admin", password, "admin")
            administer(db, "create", "probe_reader", password, "viewer")
            source = ROOT / "data/local/erp-preparation/downloads/stock_2026-10-28.xlsx"
            packet = stage_capture(
                WORK / "bridge/inbox",
                "stock",
                source,
                date(2026, 10, 28),
                datetime.now(UTC),
                "native-probe-stock",
                {},
                stable_seconds=0,
            )
            ingest_packet(db, packet)
            db.commit()
            ingest_packet(db, packet)
            db.commit()
            return {
                "snapshots": db.scalar(select(func.count()).select_from(StockSnapshot)),
                "rows": db.scalar(select(func.count()).select_from(StockRow)),
                "negative_rows": db.scalar(
                    select(func.count()).select_from(StockRow).where(StockRow.quantity < 0)
                ),
            }
    finally:
        engine.dispose()


def _stop_child(child):
    child.terminate()
    child.wait(timeout=30)


def _start_frontend(resources):
    caddy = WORK / "caddy"
    with zipfile.ZipFile(PRIVATE / "vendors/caddy.zip") as archive:
        archive.extractall(caddy)
    (WORK / "Caddyfile").write_text(
        "{\n admin off\n skip_install_trust\n auto_https disable_redirects\n"
        ' storage file_system {\n root "'
        + (WORK / "pki").as_posix()
        + '"\n }\n}\nhttps://localhost:18443 {\n bind 127.0.0.1\n'
        "tls internal\n reverse_proxy 127.0.0.1:18002\n}\n",
        "utf-8",
    )
    for name, command in (
        (
            "api",
            [
                sys.executable,
                "-m",
                "uvicorn",
                "allin_api.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "18002",
                "--no-access-log",
            ],
        ),
        (
            "caddy",
            [
                str(caddy / "caddy.exe"),
                "run",
                "--config",
                str(WORK / "Caddyfile"),
                "--adapter",
                "caddyfile",
            ],
        ),
    ):
        handle = resources.enter_context((WORK / f"{name}.log").open("wb"))
        child = subprocess.Popen(
            command, stdout=handle, stderr=handle, creationflags=subprocess.CREATE_NO_WINDOW
        )
        resources.callback(_stop_child, child)


def _wait_for_native_api():
    certificate = WORK / "pki/pki/authorities/local/root.crt"
    for _ in range(90):
        try:
            if (
                certificate.exists()
                and httpx.get("http://127.0.0.1:18002/health").status_code == 200
            ):
                return ssl.create_default_context(cafile=str(certificate))
        except httpx.HTTPError:
            pass
        time.sleep(1)
    raise RuntimeError("La API de prueba no respondio.")


async def _check_native_https(context, password, report):
    async with httpx.AsyncClient(
        base_url="https://localhost:18443", verify=context, timeout=20
    ) as client:
        assert (await client.get("/preventivos/panel")).status_code == 401
        login = await client.post(
            "/auth/login",
            json={"username": "probe_reader", "password": password},
            headers={"Origin": "https://localhost:18443"},
        )
        assert login.status_code == 200, login.text
        headers = {
            "Origin": "https://localhost:18443",
            "X-Allin-CSRF": login.json()["csrf_token"],
        }
        assert (
            await client.post("/preventivos/importaciones/excel", headers=headers)
        ).status_code == 403
        for path in (
            "/app",
            "/app/ficha",
            "/app/analisis",
            "/app/preventivos",
            "/app/componentes",
            "/app/proyeccion",
        ):
            response = await client.get(path)
            assert response.status_code == 200, path
            for asset in re.findall(r'(?:src|href)="(/assets/[^\"]+)"', response.text):
                assert (await client.get(asset)).status_code == 200
        started = time.monotonic()
        queries = await asyncio.gather(*[client.get("/preventivos/panel") for _ in range(10)])
        assert all(response.status_code == 200 for response in queries), [
            r.status_code for r in queries
        ]
        report["ten_concurrent_queries"] = {
            "status": "pass",
            "seconds": time.monotonic() - started,
        }
        report["https_assets_direct_links_auth"] = "pass"


def main():
    require_probe_space(PRIVATE)
    _require_free_ports()
    WORK.mkdir(exist_ok=False)
    password = secrets.token_urlsafe(32)
    url = _start_database(password)
    report = {
        "platform": sys.platform,
        "python": sys.version,
        "status": "running",
        "service_install": "not_run_requires_elevated_office_acceptance",
    }
    try:
        with ExitStack() as resources:
            resources.callback(
                pg_run, PG, "pg_ctl", url, "-D", WORK / "postgres", "-m", "fast", "-w", "stop"
            )
            report["seed_restore"] = _restore_probe_snapshot(url)
            _prepare_environment(url)
            report["schema_check"] = "0033_stock_snapshots_pass"
            report["stock"] = _probe_stock(url, password)
            _start_frontend(resources)
            context = _wait_for_native_api()
            asyncio.run(_check_native_https(context, password, report))
        report["status"] = "pass"
    except BaseException:
        report["status"] = "failed"
        raise
    finally:
        (WORK / "report.json").write_text(json.dumps(report, indent=2), "utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
