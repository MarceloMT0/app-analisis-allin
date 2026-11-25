import hashlib
import importlib
import json
import shutil
import subprocess
import sys
from contextlib import nullcontext
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from allin_persistence import (
    Actor,
    CalculationRun,
    CompatibilityPolicy,
    CompatibilitySubject,
    DerivedPreventiveStatus,
    RecalculationJob,
)
from allin_persistence.alert_models import AlertTechnicalSnapshot
from sqlalchemy import event, select
from sqlalchemy.engine import make_url
from test_compatibility_api import db as db


@pytest.fixture
def load_cli(monkeypatch):
    scripts = Path(__file__).parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    monkeypatch.syspath_prepend(str(scripts / "office"))
    return importlib.import_module


@pytest.mark.parametrize(
    "address",
    ["office.test:5434/allin_analisis", "localhost:5432/allin_analisis", "localhost:5434/postgres"],
)
def test_query_metrics_rejects_other_postgres_instances(load_cli, monkeypatch, address):
    command = load_cli("enable_query_metrics")
    monkeypatch.setattr(
        command, "get_settings", lambda: SimpleNamespace(database_url="postgresql://" + address)
    )
    monkeypatch.setattr(command, "build_engine", lambda _: pytest.fail("connected to another DB"))
    with pytest.raises(RuntimeError, match="copia local"):
        command.main()


@pytest.mark.parametrize("preloaded", [True, False])
def test_query_metrics_checks_preload_and_disposes_the_connection(
    load_cli, monkeypatch, capsys, preloaded
):
    command = load_cli("enable_query_metrics")
    url = "postgresql://127.0.0.1:5434/allin_analisis"
    queries = []
    disposed = []

    def read(query):
        assert str(query) == "SHOW shared_preload_libraries"
        return "auto_explain,pg_stat_statements" if preloaded else "auto_explain"

    connection = SimpleNamespace(scalar=read, execute=lambda query: queries.append(str(query)))

    def build(database):
        assert database == url
        return SimpleNamespace(
            begin=lambda: nullcontext(connection), dispose=lambda: disposed.append(True)
        )

    monkeypatch.setattr(command, "get_settings", lambda: SimpleNamespace(database_url=url))
    monkeypatch.setattr(command, "build_engine", build)
    if preloaded:
        command.main()
        assert queries == [
            "CREATE EXTENSION IF NOT EXISTS pg_stat_statements",
            "ANALYZE import_source_rows",
            "ANALYZE query_erp_codes",
            "ANALYZE query_erp_descriptions",
            "ANALYZE published_query_data",
        ]
        assert "Seguimiento de consultas habilitado" in capsys.readouterr().out
    else:
        with pytest.raises(RuntimeError, match="Compose actualizado"):
            command.main()
        assert queries == []
    assert disposed == [True]


@pytest.mark.parametrize("kind", ["api", "worker"])
def test_office_service_runs_the_active_release_and_returns_its_exit_code(
    load_cli, monkeypatch, tmp_path, kind
):
    command = load_cli("service_entry")
    root = tmp_path / "office"
    config = root / "shared/config"
    config.mkdir(parents=True)
    (root / "active.json").write_text('{"version": "1.2.0"}', encoding="utf-8")
    (config / "network.json").write_text('{"api_port": 8081}', encoding="utf-8")
    release = root / "releases/1.2.0"
    (release / "application").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    for name in ("ALLIN_CONFIG_FILE", "ALLIN_WEB_ROOT", "ALLIN_VERSION"):
        monkeypatch.setenv(name, "test")

    commands, waits = [], []

    def wait(*, timeout=None):
        waits.append(timeout)
        if kind == "worker" and timeout is None:
            raise KeyboardInterrupt
        return 13

    child = SimpleNamespace(wait=wait, terminate=lambda: waits.append("terminate"))

    def spawn(args):
        commands.append(args)
        return child

    monkeypatch.setattr(command.subprocess, "Popen", spawn)
    monkeypatch.setattr(sys, "argv", ["service_entry.py", kind, "--root", str(root)])
    with pytest.raises(SystemExit) as result:
        command.main()
    assert result.value.code == 13
    assert Path.cwd() == release / "application"
    assert command.os.environ["ALLIN_VERSION"] == "1.2.0"
    assert command.os.environ["ALLIN_CONFIG_FILE"] == str(config / "server.env")
    assert command.os.environ["ALLIN_WEB_ROOT"] == str(release / "application/web")
    assert commands[0][:2] == [str(release / "venv/Scripts/python.exe"), "-m"]
    if kind == "api":
        assert commands[0][2:] == [
            "uvicorn",
            "allin_api.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8081",
            "--no-access-log",
            "--no-proxy-headers",
        ]
        assert waits == [None]
    else:
        assert commands[0][2:] == ["allin_worker.main", "work"]
        assert waits == [None, "terminate", 180]


@pytest.mark.parametrize(("declared_port", "matches"), [(443, True), (8443, False)])
def test_office_candidate_resolves_default_https_port(
    load_cli, monkeypatch, tmp_path, capsys, declared_port, matches
):
    command = load_cli("preflight_config")
    package = tmp_path / "candidate"
    module = package / "application/apps/api/src/allin_api/config.py"
    module.parent.mkdir(parents=True)
    shutil.copyfile("apps/api/src/allin_api/config.py", module)
    root = tmp_path / "office"
    config = root / "shared/config"
    config.mkdir(parents=True)
    secret = "sample-password-for-test"
    (config / "server.env").write_text(
        "APP_ENV=office\nALLIN_AUTH_ENABLED=true\nALLIN_COOKIE_SECURE=true\n"
        "ALLIN_PUBLIC_ORIGIN=https://office.test\n"
        f"DATABASE_URL=postgresql://test:{secret}@localhost/test\n",
        encoding="utf-8",
    )
    (config / "network.json").write_text(
        json.dumps({"origin": f"https://OFFICE.test:{declared_port}"}), encoding="utf-8"
    )
    monkeypatch.setattr(
        sys, "argv", ["preflight_config.py", "--root", str(root), "--package", str(package)]
    )
    if matches:
        command.main()
        assert json.loads(capsys.readouterr().out) == {
            "candidate_configuration": "pass",
            "transport": "https",
        }
    else:
        with pytest.raises(SystemExit, match="no es compatible") as error:
            command.main()
        assert secret not in str(error.value)
        assert capsys.readouterr().out == ""


def test_generated_dashboard_covers_each_time_scope_and_has_unique_visuals(load_cli):
    cards = load_cli("generate_dashboard_cards").CARDS
    assert len({card["id"] for card in cards}) == len(cards)
    for domain, scope in (("outputs", "period"), ("fleet", "cutoff"), ("demand", "horizon")):
        assert any(card["domain"] == domain and card["time"] == scope for card in cards)


def test_health_benchmark_runs_without_a_published_fleet(load_cli, monkeypatch, tmp_path):
    command = load_cli("benchmark_performance")
    monkeypatch.chdir(tmp_path)
    requests = []

    def respond(request):
        requests.append((request.method, request.url.path))
        if request.url.path != "/health":
            return httpx.Response(404, json={"detail": "No published fleet"})
        return httpx.Response(200, json={"status": "ok"})

    client = httpx.Client
    monkeypatch.setattr(
        command.httpx,
        "Client",
        lambda **kwargs: client(transport=httpx.MockTransport(respond), **kwargs),
    )
    destination = tmp_path / "data/local/health.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "benchmark_performance.py",
            "--read-only",
            "--only",
            "health",
            "--samples",
            "1",
            "--output",
            str(destination),
        ],
    )
    command.main()
    report = json.loads(destination.read_text(encoding="utf-8"))
    assert report["batch_key"] is None
    assert report["calculation_id"] is None
    assert [item["label"] for item in report["operations"]] == ["health"]
    assert len(report["operations"][0]["samples"]) == 1
    assert requests == [("GET", "/health")] * 3


def test_publication_benchmark_preserves_scope_percentiles_and_simulation(
    load_cli, monkeypatch, tmp_path
):
    command = load_cli("benchmark_performance")
    monkeypatch.chdir(tmp_path)
    requests = []
    policy = {
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "code": "A1",
        "alternatives": ["A2"],
        "exclusions": [],
    }

    def respond(request):
        requests.append((request.method, request.url.path))
        match request.url.path:
            case "/ficha/padrones":
                data = {"items": [{"padron": "805"}], "batch_key": "sample-batch"}
            case "/proyeccion/preventiva/resumen":
                data = {"calculation_id": "sample-calculation"}
            case "/preventivos/componentes/compatibilidades/configuracion":
                data = {"policies": [policy]}
            case "/preventivos/componentes/compatibilidades/simular":
                assert request.method == "POST"
                assert json.loads(request.content) == policy
                data = {"ok": True}
            case _:
                data = {"sample": True}
        return httpx.Response(200, json=data, headers={"server-timing": "test;dur=1"})

    client = httpx.Client
    monkeypatch.setattr(
        command.httpx,
        "Client",
        lambda **kwargs: client(transport=httpx.MockTransport(respond), **kwargs),
    )
    destination = tmp_path / "data/local/benchmark.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "benchmark_performance.py",
            "--only",
            "component-detail",
            "--only",
            "preventive-vehicle",
            "--samples",
            "1",
            "--critical-samples",
            "100",
            "--output",
            str(destination),
        ],
    )
    command.main()
    report = json.loads(destination.read_text(encoding="utf-8"))
    assert report["batch_key"] == "sample-batch"
    assert report["calculation_id"] == "sample-calculation"
    vehicle, component = report["operations"]
    assert vehicle["path"] == "/preventivos/padrones/805"
    assert len(vehicle["samples"]) == 1 and "p95_ms" not in vehicle
    assert len(component["samples"]) == 100
    assert component["p95_ms"] == sorted(sample["ms"] for sample in component["samples"])[94]
    assert component["first_request"]["server_timing"] == "test;dur=1"
    assert len(report["simulation"]["samples"]) == 1
    assert len(report["simultaneous"]) == 1
    assert requests.count(("GET", "/preventivos/componentes/agrupados/detalle")) == 103


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["--only", "unknown"], "Unknown operation"),
        (["--samples", "0"], "Samples must"),
        (["--output", "outside/benchmark.json"], "Evidence must remain"),
        (["--base", "https://office.test"], "Only localhost"),
    ],
)
def test_benchmark_rejects_invalid_requests_before_connecting(
    load_cli, monkeypatch, tmp_path, arguments, message
):
    command = load_cli("benchmark_performance")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["benchmark_performance.py", *arguments])
    monkeypatch.setattr(command.httpx, "Client", lambda **_: pytest.fail("opened a connection"))
    with pytest.raises(ValueError, match=message):
        command.main()


@pytest.mark.parametrize("startup_failure", [False, True])
def test_supervisor_releases_started_processes_and_logs(
    load_cli, monkeypatch, tmp_path, startup_failure
):
    supervisor = load_cli("serve_local")
    runtime = tmp_path / "runtime"
    monkeypatch.setattr(supervisor, "RUNTIME", runtime)
    monkeypatch.setattr(supervisor, "ROOT", tmp_path)
    stop_file = runtime / "stop.request"
    marker = runtime / "supervisor.json"

    class Process:
        def __init__(self, force):
            self.force = force
            self.signals = []

        def poll(self):
            return None

        def terminate(self):
            self.signals.append("terminate")

        def kill(self):
            self.signals.append("kill")

        def wait(self, timeout):
            self.signals.append(timeout)
            if self.force and timeout == 10:
                raise subprocess.TimeoutExpired("synthetic service", timeout)

    started, logs = [], []

    def start(command, *, cwd, stdout, stderr):
        assert cwd == tmp_path and stdout is stderr
        logs.append(stdout)
        if started and startup_failure:
            raise OSError("second service failed to start")
        process = Process(force=bool(started))
        started.append(process)
        return process

    def request_shutdown(_seconds):
        assert marker.is_file()
        stop_file.touch()

    monkeypatch.setattr(supervisor.subprocess, "Popen", start)
    monkeypatch.setattr(supervisor, "Event", lambda: SimpleNamespace(wait=request_shutdown))
    if startup_failure:
        with pytest.raises(OSError, match="failed to start"):
            supervisor.main()
    else:
        supervisor.main()
        assert started[1].signals == ["terminate", 10, "kill", 5]
    assert started[0].signals == ["terminate", 10]
    assert all(log.closed for log in logs)
    assert not marker.exists()
    assert not stop_file.exists()


def test_retirement_cli_archives_before_applying_and_uses_the_same_actor(
    load_cli, monkeypatch, tmp_path, capsys, db
):
    from test_retire_family_frequencies import seed

    command = load_cli("retire_family_frequency_exceptions")
    factory, _, _ = db
    actor, _ = seed(factory)
    engine = factory.kw["bind"]
    settings = SimpleNamespace(
        database_url="postgresql://localhost:5434/allin_analisis", allin_local_user_id=actor
    )
    monkeypatch.setattr(command, "get_settings", lambda: settings)
    monkeypatch.setattr(command, "build_engine", lambda _: engine)
    monkeypatch.setattr(command, "ROOT", tmp_path)

    for apply in (False, True):
        destination = tmp_path / "data/local" / ("apply" if apply else "preview")
        arguments = ["retirement.py", "--output", str(destination)]
        if apply:
            arguments.append("--apply")
        monkeypatch.setattr(sys, "argv", arguments)
        command.main()
        result = json.loads(capsys.readouterr().out)
        archive = Path(result["archive"]).read_bytes()
        assert len(json.loads(archive)["rows"]) == 2
        assert result["archive_sha256"] == hashlib.sha256(archive).hexdigest()
        assert result["applied"] is apply
        if apply:
            assert result["exceptions_removed"] == 4
            assert result["components_changed"] == 2
            assert set(result["jobs"]) == {"preventive_status", "component_compatibility"}
        else:
            assert result["exceptions_planned"] == 4
            assert result["components_changed"] == 0
    with factory() as session:
        assert command.snapshot(session) == []


def test_activate_alerts_keeps_the_lima_cutoff_and_reads_technical_catalog_once(load_cli, db):
    command = load_cli("activate_operational_alerts")
    factory, _, batch_id = db
    now = datetime(2026, 11, 5, 3, 30, tzinfo=UTC)
    actor_id = uuid4()
    with factory.begin() as session:
        editor = Actor(id=uuid4(), display_name="Autor del ejemplo")
        subject = CompatibilitySubject(component="FILTRO", system="MOTOR")
        session.add_all([editor, subject])
        session.flush()
        session.add(
            CompatibilityPolicy(
                code="TEST",
                subject_id=subject.id,
                reason="Example",
                updated_by=editor.id,
            )
        )
        runs = {}
        for kind in ("preventive_status", "component_compatibility"):
            run = CalculationRun(
                batch_id=batch_id,
                calculation_type=kind,
                status="published",
                rules_version="test",
                operations_cutoff_at=now,
                published_at=now,
            )
            session.add(run)
            runs[kind] = run
        session.flush()
        technical_id = runs["component_compatibility"].id
        session.add(
            DerivedPreventiveStatus(
                batch_id=batch_id,
                calculation_run_id=runs["preventive_status"].id,
                padron="1",
                family="F",
                operational_status="Operativo",
                current_odometer_km=0,
                last_maintenance_type="MP1",
                next_maintenance_type="MP2",
                base_state="Al día",
                display_state="Al día",
                issues=[],
                vehicle_component_sheet={"cutoff_date": "2026-10-31"},
            )
        )

    catalog_reads = []

    def record_reads(_conn, _cursor, statement, _params, _context, _executemany):
        if "from technical_values" in statement.lower():
            catalog_reads.append(statement)

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", record_reads)
    try:
        with factory.begin() as session:
            settings = command.activate(session, actor_id, now=now)
            assert settings.compatibility_from == date(2026, 11, 5)
            assert settings.repeated_from == date(2026, 10, 2)
            assert command.activate(session, actor_id, now=now) is settings
            snapshot = list(session.scalars(select(AlertTechnicalSnapshot)))
            assert [(row.source_run_id, row.observed_through) for row in snapshot] == [
                (technical_id, date(2026, 10, 31))
            ]
            assert [row.job_type for row in session.scalars(select(RecalculationJob))] == [
                "operational_alerts"
            ]
    finally:
        event.remove(engine, "before_cursor_execute", record_reads)
    assert len(catalog_reads) == 1


@pytest.mark.parametrize("apply", [False, True])
def test_activate_alerts_cli_commits_only_when_requested(load_cli, monkeypatch, apply):
    import allin_api.config
    import allin_api.database

    command = load_cli("activate_operational_alerts")
    actor = uuid4()
    actions = []
    session = SimpleNamespace(
        bind=SimpleNamespace(url=make_url("postgresql://localhost:5434/allin_analisis")),
        commit=lambda: actions.append("commit"),
        rollback=lambda: actions.append("rollback"),
    )

    def activate(active_session, actor_id):
        assert active_session is session and actor_id == actor
        return SimpleNamespace(
            compatibility_from=date(2026, 11, 5), repeated_from=date(2026, 10, 2)
        )

    monkeypatch.setattr(command, "activate", activate)
    monkeypatch.setattr(
        allin_api.config, "get_settings", lambda: SimpleNamespace(allin_local_user_id=actor)
    )
    monkeypatch.setattr(
        allin_api.database, "get_session_factory", lambda: lambda: nullcontext(session)
    )
    monkeypatch.setattr(sys, "argv", ["activate.py", *(["--apply"] if apply else [])])
    command.main()
    assert actions == (["commit"] if apply else ["rollback"])


def test_office_preparation_requires_maintenance_and_records_the_preserved_release(
    load_cli, monkeypatch, tmp_path, capsys, db
):
    command = load_cli("prepare_version")
    factory, url, _ = db
    root = tmp_path / "office"
    release = root / "releases/1.2.0"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "prepare_version.py",
            "--root",
            str(root),
            "--release",
            str(release),
            "--version",
            "1.2.0",
            "--preserve-data",
        ],
    )
    monkeypatch.setattr(command, "get_settings", lambda: SimpleNamespace(database_url=url))
    monkeypatch.setattr(command, "build_engine", lambda _: factory.kw["bind"])
    with pytest.raises(RuntimeError, match="mantenimiento activo"):
        command.main()

    (root / "shared/logs").mkdir(parents=True)
    (root / "shared/maintenance.json").write_text("{}", encoding="utf-8")
    command.main()
    report = json.loads(
        (root / "shared/logs/release-1.2.0-preparation.json").read_text(encoding="utf-8")
    )
    assert report["status"] == "prepared"
    assert report["business_configuration"] == "preserved"
    assert report["changes"] == []
    printed = json.loads(capsys.readouterr().out)
    assert printed["job_id"] == report["job_id"]
    assert "changes" not in printed
