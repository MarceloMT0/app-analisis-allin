import base64
import hashlib
import importlib
import json
import shutil
import subprocess
import sys
from asyncio import run as run_async
from contextlib import nullcontext
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from allin_persistence import (
    Actor,
    Base,
    CalculationRun,
    CompatibilityPolicy,
    CompatibilitySubject,
    DerivedPreventiveStatus,
    RecalculationJob,
    TechnicalValue,
)
from allin_persistence.alert_models import AlertTechnicalSnapshot
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CalculationProductReference,
)
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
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


@pytest.mark.parametrize("missing", ["--root", "--package"])
def test_office_candidate_requires_both_directories(load_cli, monkeypatch, tmp_path, missing):
    command = load_cli("preflight_config")
    other = "--package" if missing == "--root" else "--root"
    monkeypatch.setattr(sys, "argv", ["preflight_config.py", other, str(tmp_path)])
    with pytest.raises(SystemExit) as result:
        command.main()
    assert result.value.code == 2


@pytest.mark.parametrize(("app_env", "auth_enabled"), [("office", False), ("standalone", True)])
def test_office_candidate_checks_mode_and_authentication_independently(
    load_cli, monkeypatch, tmp_path, app_env, auth_enabled
):
    command = load_cli("preflight_config")
    package = tmp_path / "candidate"
    module = package / "application/apps/api/src/allin_api/config.py"
    module.parent.mkdir(parents=True)
    module.write_text(
        "class Settings:\n"
        "    def __init__(self, _env_file):\n"
        f"        self.app_env = {app_env!r}\n"
        f"        self.allin_auth_enabled = {auth_enabled!r}\n"
        "        self.allin_public_origin = 'https://office.test:8443'\n",
        encoding="utf-8",
    )
    root = tmp_path / "office"
    config = root / "shared/config"
    config.mkdir(parents=True)
    (config / "network.json").write_text('{"origin":"https://office.test:8443"}', encoding="utf-8")
    monkeypatch.setattr(
        sys, "argv", ["preflight_config.py", "--root", str(root), "--package", str(package)]
    )
    with pytest.raises(SystemExit, match="no es compatible"):
        command.main()


def test_office_database_bootstrap_uses_a_private_url_and_an_autocommit_connection(
    load_cli, monkeypatch, tmp_path, capsys
):
    command = load_cli("bootstrap_database")
    settings = {"port": 5543, "owner_password": "test-owner", "app_password": "clave:#QA"}
    config = tmp_path / "database.json"
    config.write_text(json.dumps(settings), encoding="utf-8-sig")
    queries = []

    def connect(**options):
        assert options["autocommit"] is True
        assert (options["host"], options["port"], options["dbname"]) == (
            "127.0.0.1",
            5543,
            "postgres",
        )
        assert options["user"] == "allin_owner"
        return nullcontext(SimpleNamespace(execute=queries.append))

    monkeypatch.setattr(command.psycopg, "connect", connect)
    monkeypatch.setattr(sys, "argv", ["bootstrap_database.py", str(config)])
    command.main()
    assert queries[1] == "CREATE DATABASE appallin OWNER allin ENCODING 'UTF8'"
    assert len(queries) == 2
    private = (tmp_path / "database-url.private").read_text(encoding="utf-8")
    assert make_url(private).password == settings["app_password"]
    assert not capsys.readouterr().out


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
    runtime = tmp_path / "data" / "runtime"
    if startup_failure:
        runtime.mkdir(parents=True)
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

    started, logs, waits = [], [], []

    def start(command, *, cwd, stdout, stderr):
        assert cwd == tmp_path and stdout is stderr
        logs.append(stdout)
        if started and startup_failure:
            raise OSError("second service failed to start")
        process = Process(force=bool(started))
        started.append(process)
        return process

    def request_shutdown(seconds):
        assert marker.is_file()
        waits.append(seconds)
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
    assert waits == ([] if startup_failure else [1])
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


@pytest.mark.parametrize(
    "database_url",
    [
        "postgresql://office.invalid:5434/allin_analisis",
        "postgresql://localhost:5432/allin_analisis",
        "postgresql://localhost:5434/office",
    ],
)
def test_retirement_cli_rejects_other_database_targets(
    load_cli, monkeypatch, tmp_path, database_url
):
    command = load_cli("retire_family_frequency_exceptions")
    monkeypatch.setattr(command, "ROOT", tmp_path)
    monkeypatch.setattr(command, "get_settings", lambda: SimpleNamespace(database_url=database_url))
    monkeypatch.setattr(command, "build_engine", lambda _: pytest.fail("unexpected database"))
    monkeypatch.setattr(sys, "argv", ["retirement.py"])
    with pytest.raises(ValueError, match="autorizado para localhost:5434/allin_analisis"):
        command.main()
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize("exists", [False, True])
def test_retirement_cli_writes_utf8_under_its_default_archive_directory(
    load_cli, monkeypatch, tmp_path, db, exists
):
    from test_retire_family_frequencies import seed

    command = load_cli("retire_family_frequency_exceptions")
    factory, _, _ = db
    actor, identities = seed(factory)
    with factory.begin() as session:
        session.get(CompatibilitySubject, identities[0]).component = "VÁLVULA HIDRÁULICA"
    stamp = datetime(2026, 11, 26, 19, tzinfo=UTC)
    archive_root = (
        tmp_path / "data/local/family-frequency-retirement" / stamp.strftime("%Y%m%dT%H%M%S%fZ")
    )
    if exists:
        archive_root.mkdir(parents=True)
    monkeypatch.setattr(command, "ROOT", tmp_path)
    monkeypatch.setattr(command, "datetime", SimpleNamespace(now=lambda _tz: stamp))
    monkeypatch.setattr(
        command,
        "get_settings",
        lambda: SimpleNamespace(
            database_url="postgresql://localhost:5434/allin_analisis",
            allin_local_user_id=actor,
        ),
    )
    monkeypatch.setattr(command, "build_engine", lambda _: factory.kw["bind"])
    monkeypatch.setattr(sys, "argv", ["retirement.py"])
    command.main()
    report = json.loads((archive_root / "result.json").read_text("utf-8"))
    archive = archive_root / "family-frequency-exceptions.before.json"
    assert "VÁLVULA HIDRÁULICA" in archive.read_text("utf-8")
    assert report["applied"] is False and report["components_planned"] == 2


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
            assert [
                (row.job_type, row.target_mode) for row in session.scalars(select(RecalculationJob))
            ] == [("operational_alerts", "pinned")]
    finally:
        event.remove(engine, "before_cursor_execute", record_reads)
    assert len(catalog_reads) == 1


@pytest.mark.parametrize("missing", ["preventive_status", "component_compatibility"])
def test_activate_alerts_requires_both_publications_before_reading_cutoff(
    load_cli, monkeypatch, missing
):
    command = load_cli("activate_operational_alerts")

    def latest(session, product, batch_id):
        return None if product == missing else SimpleNamespace(id=uuid4())

    monkeypatch.setattr(command, "latest_run", latest)
    with pytest.raises(ValueError, match="Prepara Preventivos y compatibilidad"):
        command._activation_inputs(SimpleNamespace(), uuid4())


def test_activate_alerts_adds_distinct_nonempty_subjects(load_cli, db):
    command = load_cli("activate_operational_alerts")
    factory, _, _ = db
    catalog = {
        code: SimpleNamespace(effective_component=component, effective_system=system)
        for code, component, system in (
            ("A", "FILTRO", ""),
            ("B", "FILTRO", ""),
            ("C", "FILTRO", "MOTOR"),
            ("D", "", "MOTOR"),
        )
    }
    with factory.begin() as session:
        command._ensure_activation_catalog(session, uuid4(), catalog)
        subjects = [
            (row.component, row.system) for row in session.scalars(select(CompatibilitySubject))
        ]
        assert set(subjects) == {("FILTRO", ""), ("FILTRO", "MOTOR")}
        assert len(subjects) == 2


@pytest.mark.parametrize(
    "address",
    [
        "standalone.test:5434/allin_analisis",
        "localhost:5432/allin_analisis",
        "localhost:5434/other",
    ],
)
def test_activate_alerts_rejects_any_target_outside_the_local_copy(load_cli, monkeypatch, address):
    import allin_api.database

    command = load_cli("activate_operational_alerts")
    session = SimpleNamespace(bind=SimpleNamespace(url=make_url(f"postgresql://{address}")))
    monkeypatch.setattr(
        allin_api.database, "get_session_factory", lambda: lambda: nullcontext(session)
    )
    monkeypatch.setattr(sys, "argv", ["activate.py"])
    with pytest.raises(ValueError, match="limitada a la copia local"):
        command.main()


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


@pytest.mark.parametrize("missing", ["root", "release", "version"])
def test_office_preparation_requires_each_release_argument(
    load_cli, monkeypatch, tmp_path, missing
):
    command = load_cli("prepare_version")
    flags = {"root": str(tmp_path), "release": str(tmp_path), "version": "1.2.0"}
    flags.pop(missing)
    args = [part for option, value in flags.items() for part in (f"--{option}", value)]
    monkeypatch.setattr(sys, "argv", ["prepare_version.py", *args])
    with pytest.raises(SystemExit) as result:
        command.main()
    assert result.value.code == 2


def test_office_preparation_checks_the_worker_lock_and_adapts_by_default(load_cli, db):
    command = load_cli("prepare_version")
    factory, _, _ = db
    lock_checks = []

    def locked(statement):
        lock_checks.append(str(statement))
        return False

    session = SimpleNamespace(bind=SimpleNamespace(dialect=SimpleNamespace(name="postgresql")))
    session.scalar = locked
    with pytest.raises(RuntimeError, match="Otro worker esta activo"):
        command.prepare(session, None, "1.2.1")
    assert lock_checks == ["SELECT pg_try_advisory_xact_lock(856710321)"]

    def adapt(session, changes):
        assert session.info["actor_id"] == command.SYSTEM_ACTOR
        changes.append("Frecuencia verificada")
        return {"business_configuration": "adapted"}

    with factory.begin() as session:
        first = command.prepare(session, adapt, "1.2.1")
        repeated = command.prepare(session, None, "1.2.1")
    assert first["status"] == "prepared" and repeated["status"] == "already_prepared"
    assert first["business_configuration"] == "adapted"
    assert first["changes"] == ["Frecuencia verificada"]
    assert repeated["job_id"] == first["job_id"]


def test_office_preparation_imports_the_release_adaptation_and_writes_utf8(
    load_cli, monkeypatch, tmp_path, capsys, db
):
    command = load_cli("prepare_version")
    factory, url, _ = db
    root = tmp_path / "office"
    release = root / "releases/1.2.2"
    module = release / "application/scripts/adapt_component_frequencies.py"
    module.parent.mkdir(parents=True)
    module.write_text(
        "def adapt(session, changes):\n"
        "    changes.append('Revisión de frecuencia')\n"
        "    return {'business_configuration': 'adapted'}\n",
        encoding="utf-8",
    )
    (root / "shared/logs").mkdir(parents=True)
    (root / "shared/maintenance.json").write_text("{}", encoding="utf-8")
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
            "1.2.2",
        ],
    )
    monkeypatch.setattr(command, "get_settings", lambda: SimpleNamespace(database_url=url))
    monkeypatch.setattr(command, "build_engine", lambda _: factory.kw["bind"])
    command.main()
    report = (root / "shared/logs/release-1.2.2-preparation.json").read_text(encoding="utf-8")
    assert "Revisión de frecuencia" in report
    assert json.loads(report)["changes"] == ["Revisión de frecuencia"]
    assert json.loads(capsys.readouterr().out)["business_configuration"] == "adapted"


def test_reuse_checker_rejects_missing_publication_and_releases_its_lock(
    load_cli, monkeypatch, tmp_path, db
):
    command = load_cli("check_calculation_reuse")
    factory, _, _ = db
    queries, disposed = [], []

    class Guard:
        def execution_options(self, **_options):
            return self

        def __enter__(self):
            return self

        def __exit__(self, *_error):
            pass

        def scalar(self, statement, _parameters=None):
            queries.append(str(statement))
            return True

        def execute(self, statement, _parameters=None):
            queries.append(str(statement))

        invalidated = False

    engine = SimpleNamespace(
        dialect=SimpleNamespace(name="postgresql"),
        connect=Guard,
        dispose=lambda: disposed.append(True),
    )
    monkeypatch.setattr(
        command,
        "get_settings",
        lambda: SimpleNamespace(database_url="postgresql://localhost:5434/allin_analisis"),
    )
    monkeypatch.setattr(command, "build_engine", lambda _: engine)
    monkeypatch.setattr(command, "build_session_factory", lambda _: factory)
    output = tmp_path / "data/local/reuse.json"
    monkeypatch.setattr(command, "OUT", output)

    with pytest.raises(RuntimeError, match="published preventive calculation"):
        command.main()
    assert len(queries) == 2
    assert "pg_try_advisory_lock" in queries[0]
    assert "pg_advisory_unlock" in queries[1]
    assert disposed == [True]
    assert not output.exists()


def test_reuse_checker_reports_matching_products_inputs_and_references(
    load_cli, monkeypatch, tmp_path, db
):
    command = load_cli("check_calculation_reuse")
    factory, _, batch_id = db
    now = datetime.now(UTC)
    products = {
        "analysis",
        "code_usage",
        "historical",
        "historical_demand",
        "insufficient_outputs",
        "liquid_consumption",
        "projection",
        "repeated",
    }

    def create_run(kind, *, reuse=None):
        with factory.begin() as session:
            flow = CalculationRun(
                batch_id=batch_id,
                calculation_type=kind,
                status="published",
                rules_version="test",
                operations_cutoff_at=now,
                published_at=now,
            )
            session.add(flow)
            session.flush()
            if kind == "preventive_status":
                session.add(
                    CalculationInputSnapshot(
                        calculation_run_id=flow.id,
                        signature="inputs",
                        payload={"operations": ["operation"], "source_signature": "source"},
                    )
                )
            if reuse is not None:
                session.add_all(
                    [
                        CalculationProductReference(
                            calculation_run_id=flow.id,
                            source_run_id=reuse,
                            product=product,
                            signature="artifact",
                        )
                        for product in products
                    ]
                )
            return flow.id

    origin = create_run("preventive_status")
    original_compatibility = create_run("component_compatibility")
    choices, compatibility_ids = [], []

    def calculate(_url, received_batch, *, force_full):
        assert received_batch == batch_id
        choices.append(force_full)
        flow = create_run("preventive_status", reuse=None if force_full else origin)
        return SimpleNamespace(calculation_run_id=flow)

    def compatibility_fingerprint(_session, run_id):
        compatibility_ids.append(run_id)
        return "identical", 100 if run_id == original_compatibility else 80

    monkeypatch.setattr(command, "calculate_preventivos", calculate)
    monkeypatch.setattr(
        command,
        "calculate_compatibility",
        lambda *_: SimpleNamespace(calculation_run_id=create_run("component_compatibility")),
    )
    monkeypatch.setattr(command, "_compatibility_fingerprint", compatibility_fingerprint)
    monkeypatch.setattr(command, "worker_lock", lambda _: nullcontext(True))
    monkeypatch.setattr(
        command,
        "get_settings",
        lambda: SimpleNamespace(database_url="postgresql://localhost:5434/allin_analisis"),
    )
    monkeypatch.setattr(command, "build_engine", lambda _: factory.kw["bind"])
    output = tmp_path / "data/local/reuse.json"
    monkeypatch.setattr(command, "OUT", output)
    command.main()
    report = json.loads(output.read_text(encoding="utf-8"))

    assert choices == [True, False]
    assert report["original_run_id"] == str(origin)
    assert [entry["label"] for entry in report["runs"]] == ["full", "reused"]
    assert report["equivalent"] and report["same_inputs"] and report["compatibility_equivalent"]
    assert set(report["reused_products"]) == products
    assert compatibility_ids[0] == original_compatibility and len(set(compatibility_ids)) == 2
    assert (
        report["old_compatibility_payload_bytes"],
        report["new_compatibility_payload_bytes"],
    ) == (100, 80)


def test_windows_vendor_download_can_retry_an_interrupted_stream(load_cli, monkeypatch, tmp_path):
    command = load_cli("build_release")
    asset = b"synthetic vendor archive"
    checksum = hashlib.sha512(asset).hexdigest()
    cache_root = tmp_path / "offline" / "candidate"
    monkeypatch.setattr(command, "CACHE", cache_root)
    monkeypatch.setattr(command, "VENDORS", {"caddy.zip": ("2.11.7", "caddy-archive")})
    attempted = []
    progress = []

    def display(message, *, flush=False):
        progress.append((message, flush))

    monkeypatch.setattr(command, "print", display, raising=False)

    class Interrupted(BytesIO):
        def read(self, size=-1):
            if self.tell():
                raise OSError("fake transfer interrupted")
            return super().read(3)

    def fetch(url, *, timeout=None):
        attempted.append(url)
        if url == "caddy-archive":
            return Interrupted(asset) if attempted.count(url) == 1 else BytesIO(asset)
        return BytesIO(f"{checksum}  caddy_2.11.7_windows_amd64.zip\n".encode())

    monkeypatch.setattr(command.urllib.request, "urlopen", fetch)
    with pytest.raises(OSError, match="fake transfer interrupted"):
        command.download()
    assert list((cache_root / "vendors").iterdir()) == []

    cache = command.download()
    assert (cache / "caddy.zip").read_bytes() == asset
    provenance = json.loads((cache / "provenance.json").read_text(encoding="utf-8"))
    assert provenance["caddy.zip"]["sha256"] == hashlib.sha256(asset).hexdigest()
    assert len(attempted) == 3
    assert command.download() == cache
    assert len(attempted) == 3
    assert progress == [("Descargando caddy.zip", True)] * 2


def test_office_packaging_stops_on_failed_process(load_cli, monkeypatch, tmp_path):
    command = load_cli("build_release")
    monkeypatch.setattr(command, "ROOT", tmp_path)
    with pytest.raises(subprocess.CalledProcessError) as result:
        command.run(sys.executable, "-c", "raise SystemExit(7)")
    assert result.value.returncode == 7


def test_office_package_keeps_saved_source_and_omits_unrelated_files(
    load_cli, monkeypatch, tmp_path
):
    from alembic.script import ScriptDirectory

    command = load_cli("build_release")
    root = tmp_path / "project"
    cache = tmp_path / "cache"
    vendors = cache / "vendors"

    def write(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    for name in (
        "apps/api/src/main.py",
        "apps/worker/src/main.py",
        "packages/example.py",
        "migrations/env.py",
        "alembic.ini",
        "scripts/adapt_component_frequencies.py",
        "apps/web/dist/index.html",
        "scripts/office/service_entry.py",
    ):
        write(root / name, "saved " + name)
    write(root / "packages/private.xlsx", "excluded fixture")
    write(root / "apps/api/src/.env", "sample secret")
    write(root / "data/local/sample.txt", "excluded input")
    write(root / "docs/deployment/ACTUALIZAR-1.9.0.md", "# Actualizar\n\n> Paso uno\n")
    write(
        root / "scripts/office/release-policy.json",
        json.dumps(
            {
                "schema": "test-head",
                "compatible_from": ["test-head"],
                "code_rollback_schemas": ["test-head"],
            }
        ),
    )
    report_path = tmp_path / "approval.json"
    write(vendors / "caddy.zip", "vendor sample")
    write(vendors / "provenance.json", "{}")
    write(cache / "vendor-python/cpython-3.12.14-windows-x86_64-none/BUILD", "test-runtime")
    uv_path = tmp_path / "uv.exe"
    write(uv_path, "sample runtime")
    (cache / "wheels").mkdir()

    def run(*args, **kwargs):
        if args[:2] == ("uv", "build"):
            write(cache / "wheels/sample.whl", "test wheel")
        elif args[:2] == ("uv", "export"):
            kwargs["stdout"].write("test-package==1.0\n")
        else:
            assert args[0] == "uvx" and "download" in args

    monkeypatch.setattr(command, "ROOT", root)
    monkeypatch.setattr(command, "CACHE", cache)
    monkeypatch.setattr(command, "VENDORS", {"caddy.zip": ("test", "unused")})
    monkeypatch.setattr(command, "download", lambda: vendors)
    monkeypatch.setattr(command, "run", run)
    monkeypatch.setattr(command.shutil, "which", lambda _: str(uv_path))

    def uv_version(args, *, text=False):
        assert args == ["uv", "--version"]
        return "uv test\n" if text else b"uv test\n"

    monkeypatch.setattr(command.subprocess, "check_output", uv_version)
    monkeypatch.setattr(
        ScriptDirectory,
        "from_config",
        lambda _: SimpleNamespace(get_current_head=lambda: "test-head"),
    )
    for version, status in (("1.8.0", "pass_local"), ("1.9.0", "fail_local")):
        write(report_path, json.dumps({"version": version, "status": status}))
        with pytest.raises(ValueError, match="informe local aprobado"):
            command._validated_release("1.9.0", report_path)
    write(report_path, json.dumps({"version": "1.9.0", "status": "pass_local"}))

    hashes = command._file_hashes

    def reverse_source_order(folder):
        files = hashes(folder)
        return dict(reversed(files.items())) if folder.name == "application" else files

    monkeypatch.setattr(command, "_file_hashes", reverse_source_order)
    release = command.build("1.9.0", report_path)
    manifest = json.loads((release / "release.json").read_text(encoding="utf-8"))
    saved_code = release / "application/apps/api/src/main.py"
    assert manifest["files"]["application/apps/api/src/main.py"] == command.digest(saved_code)
    source = hashes(release / "application")
    assert (
        manifest["code_sha256"]
        == hashlib.sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
    )
    assert manifest["format"] == 1 and manifest["uv"] == "uv test"
    assert all(not name.endswith((".xlsx", ".env", "sample.txt")) for name in manifest["files"])
    assert manifest["validation"]["status"] == "pass_local"
    assert manifest["schema"] == "test-head"
    assert manifest["office_acceptance"] == "pending"
    assert (release / "PROMPT-PARA-EL-AGENTE.txt").read_text(encoding="utf-8") == "Paso uno\n"
    archive = Path(str(release) + ".zip")
    assert Path(str(archive) + ".sha256").read_text() == command.digest(archive)


@pytest.mark.parametrize("apply", [False, True])
def test_frequency_adaptation_keeps_the_report_and_respects_preview(
    load_cli, monkeypatch, tmp_path, capsys, apply
):
    command = load_cli("adapt_component_frequencies")
    monkeypatch.chdir(tmp_path)
    actions = []
    session = SimpleNamespace(
        commit=lambda: actions.append("commit"), rollback=lambda: actions.append("rollback")
    )
    engine = SimpleNamespace(
        url=make_url("postgresql://localhost:5434/allin_analisis"),
        dispose=lambda: actions.append("dispose"),
    )

    def adapt(current, report):
        assert current is session
        report.append({"component": "FILTRO HÍBRIDO"})
        return {"components_adapted": 1, "equal_frequencies": 3}

    monkeypatch.setattr(
        command, "get_settings", lambda: SimpleNamespace(database_url=str(engine.url))
    )
    monkeypatch.setattr(command, "build_engine", lambda _: engine)
    monkeypatch.setattr(command, "build_session_factory", lambda _: lambda: nullcontext(session))
    monkeypatch.setattr(command, "adapt", adapt)
    monkeypatch.setattr(
        sys, "argv", ["adapt_component_frequencies.py", *(["--apply"] if apply else [])]
    )
    if apply:
        (tmp_path / "data/local").mkdir(parents=True)
    command.main()

    suffix = "applied" if apply else "preview"
    path = tmp_path / "data/local" / f"frequency-adaptation-20261102-{suffix}.json"
    report = path.read_text(encoding="utf-8")
    assert "FILTRO HÍBRIDO" in report
    assert json.loads(report) == {
        "components_adapted": 1,
        "equal_frequencies": 3,
        "changes": [{"component": "FILTRO HÍBRIDO"}],
    }
    assert json.loads(capsys.readouterr().out)["applied"] is apply
    assert actions == ["commit" if apply else "rollback", "dispose"]


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://localhost:5432/allin_analisis",
        "postgresql://localhost:5434/office",
        "postgresql://other-server.invalid:5434/allin_analisis",
    ],
)
def test_frequency_adaptation_rejects_other_database_targets(load_cli, monkeypatch, tmp_path, url):
    command = load_cli("adapt_component_frequencies")
    monkeypatch.chdir(tmp_path)
    actions = []
    engine = SimpleNamespace(url=make_url(url), dispose=lambda: actions.append("dispose"))
    monkeypatch.setattr(command, "get_settings", lambda: SimpleNamespace(database_url=url))
    monkeypatch.setattr(command, "build_engine", lambda _: engine)
    monkeypatch.setattr(
        command, "build_session_factory", lambda _: pytest.fail("Se abrió otra base de datos")
    )
    monkeypatch.setattr(sys, "argv", ["adapt_component_frequencies.py", "--apply"])

    with pytest.raises(RuntimeError, match="limitada a la copia de análisis"):
        command.main()

    assert actions == ["dispose"]
    assert not (tmp_path / "data").exists()


def test_initial_component_frequency_keeps_defaults_without_creating_family_exceptions(load_cli):
    command = load_cli("adapt_component_frequencies")
    policy = SimpleNamespace(default_frequency_km=8000)
    legacy = {("A", "001", "FILTRO"): 5000, ("B", "001", "FILTRO"): 5000}

    def read_frequency(family, code, component):
        return legacy[family, code, component]

    assert command._initial_frequency("FILTRO", ["001"], {""}, read_frequency, policy) == 8000
    assert command._initial_frequency("FILTRO", ["001"], set(), read_frequency, None) is None
    assert (
        command._initial_frequency("FILTRO", ["001"], {"A", "B", ""}, read_frequency, policy)
        == 5000
    )
    legacy["B", "001", "FILTRO"] = 6000
    with pytest.raises(ValueError, match="excepciones por familia retiradas"):
        command._initial_frequency("FILTRO", ["001"], {"A", "B"}, read_frequency, policy)


@pytest.fixture
def portable_probe(load_cli, monkeypatch, tmp_path):
    import allin_api.config

    command = load_cli("probe_portable_update")
    private = tmp_path / "private"
    native = private / "native"
    native.mkdir(parents=True)
    (native / "server.env").write_text("DATABASE_URL=synthetic\n", "utf-8")
    monkeypatch.setattr(command, "PRIVATE", private)
    monkeypatch.setattr(command, "NATIVE", native)
    monkeypatch.setattr(command, "PROBE", private / "portable")
    monkeypatch.setattr(command, "require_probe_space", lambda _: None)
    monkeypatch.setenv("ALLIN_CONFIG_FILE", "synthetic")
    monkeypatch.setattr(
        allin_api.config,
        "Settings",
        lambda **_: SimpleNamespace(database_url="postgresql://localhost:55434/test"),
    )
    postgres = []
    monkeypatch.setattr(command, "pg_run", lambda *args: postgres.append(args[-1]))
    return command, private, postgres


def test_portable_probe_stops_postgres_if_it_cannot_open_the_api_log(portable_probe):
    command, private, postgres = portable_probe
    (private / "portable-update.log").mkdir()

    with pytest.raises(OSError):
        command.main()

    assert postgres == ["start", "stop"]


def test_portable_probe_stops_child_when_api_never_becomes_ready(portable_probe, monkeypatch):
    command, private, postgres = portable_probe
    api_actions = []
    child = SimpleNamespace(
        pid=123,
        poll=lambda: None,
        wait=lambda **_: api_actions.append("wait"),
    )
    engine = SimpleNamespace(dispose=lambda: api_actions.append("dispose"))
    monkeypatch.setattr(command, "create_engine", lambda *_: engine)
    monkeypatch.setattr(
        "allin_persistence.build_session_factory",
        lambda *_: lambda: pytest.fail("Se intentó acceder a datos con la API detenida"),
    )
    monkeypatch.setattr(command.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        command.httpx, "get", lambda *_args, **_kw: SimpleNamespace(status_code=503)
    )
    monkeypatch.setattr(command.subprocess, "Popen", lambda *_args, **_kw: child)

    def stop(args, *, check, **_options):
        assert check is False
        api_actions.append(list(args))

    monkeypatch.setattr(command.subprocess, "run", stop)

    with pytest.raises(RuntimeError, match="La API de prueba no respondio"):
        command.main()

    assert api_actions == [["taskkill", "/PID", "123", "/T", "/F"], "wait", "dispose"]
    assert postgres == ["start", "stop"]
    assert (private / "portable-update.log").is_file()


def test_portable_probe_selects_the_release_and_waits_for_health(portable_probe, monkeypatch):
    command, _, _ = portable_probe
    command.PROBE.mkdir()
    child = SimpleNamespace(poll=lambda: None)
    launches, pauses = [], []
    log = object()
    monkeypatch.setattr(
        command.subprocess, "Popen", lambda *args, **kw: launches.append((args, kw)) or child
    )
    monkeypatch.setattr(command, "time", SimpleNamespace(sleep=pauses.append))
    statuses = iter((503, 200))

    def health(url, *, timeout):
        assert url == "http://127.0.0.1:18002/health" and timeout == 1
        return SimpleNamespace(status_code=next(statuses))

    monkeypatch.setattr(command.httpx, "get", health)
    assert command._start_api("1.2.0-probe", log) is child
    assert json.loads((command.PROBE / "active.json").read_text("utf-8")) == {
        "version": "1.2.0-probe"
    }
    assert pauses == [0.5]
    assert len(launches) == 1 and launches[0][1]["stdout"] is launches[0][1]["stderr"] is log


def test_portable_probe_restores_an_encrypted_copy_after_switching_releases(
    portable_probe, monkeypatch, tmp_path
):
    from allin_persistence import ImportBatch, ImportedVehicle, MaintenanceRecord
    from sqlalchemy.orm import sessionmaker

    command, private, postgres = portable_probe
    (command.PROBE / "shared" / "config").mkdir(parents=True)
    engine = create_engine(f"sqlite:///{tmp_path / 'portable-test.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    now = datetime.now(UTC)
    actor, batch = uuid4(), uuid4()
    with factory.begin() as db:
        db.add_all(
            [
                Actor(id=actor, display_name="probe_admin"),
                Actor(id=uuid4(), display_name="other"),
                ImportBatch(
                    id=batch,
                    batch_key="PORTABLE",
                    source_path="synthetic",
                    status="published",
                    manifest={},
                    source_created_at=now,
                    published_at=now,
                ),
            ]
        )
        db.add(
            ImportedVehicle(batch_id=batch, source_row_number=1, padron="FIXTURE", family="DEMO")
        )

    releases, stops, recovery_sql, recovered, progress = [], [], [], [], []

    def release(version, _log):
        releases.append(version)
        return version

    def pg_connection(url, *, isolation_level=None):
        if url == "postgresql://localhost:55434/test":
            assert isolation_level is None
            return engine
        assert url == "postgresql://localhost:55434/postgres" and isolation_level == "AUTOCOMMIT"
        return SimpleNamespace(
            connect=lambda: nullcontext(SimpleNamespace(execute=recovery_sql.append))
        )

    request_tokens = iter(str(i) for i in range(10))

    def respond(message):
        if message.url.path == "/auth/login":
            value = next(request_tokens)
            return httpx.Response(200, headers={"Set-Cookie": "allin_session=fixture-" + value})
        assert message.url.path == "/preventivos/panel"
        assert message.headers["cookie"].startswith("allin_session=fixture-")
        return httpx.Response(200)

    def export(_url, _tools, destination, _installation):
        destination.write_bytes(b"mocked database and captures")
        return {"counts": {"actors": 2, "maintenance": 1}}

    def restore(url, _tools, archive, sources, folder):
        assert url == "postgresql://localhost:55434/appallin_recovery_probe"
        assert sources == folder / "sources" and folder == private / "recovery-probe"
        recovered.append(archive.read_bytes())

    client = httpx.AsyncClient
    monkeypatch.setattr(command, "_start_api", release)
    monkeypatch.setattr(command, "_stop_api", stops.append)
    monkeypatch.setattr(
        command.subprocess, "run", lambda *_args, **_kw: SimpleNamespace(returncode=1)
    )
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(respond), **kw)
    )
    monkeypatch.setattr(command, "export_data", export)
    monkeypatch.setattr(command, "restore_data", restore)
    monkeypatch.setattr(command, "create_engine", pg_connection)
    monkeypatch.setattr("allin_persistence.build_session_factory", lambda _: factory)
    monkeypatch.setattr(
        command, "print", lambda _message, *, flush=None: progress.append(flush), raising=False
    )

    command.main()

    report = json.loads((private / "portable-update-report.json").read_text("utf-8"))
    assert report["status"] == "pass" and report["encrypted_backup_restore"]["tables"] == 2
    assert releases == stops == ["1.0.0", "1.0.1-probe", "1.0.0"]
    assert recovered == [b"mocked database and captures"]
    assert [str(statement) for statement in recovery_sql] == [
        "CREATE DATABASE appallin_recovery_probe"
    ]
    assert progress == [True, None]
    assert postgres == ["start", "stop"]
    with factory() as db:
        record = db.scalar(select(MaintenanceRecord))
        assert (record.padron, record.created_by) == ("FIXTURE", actor)
    engine.dispose()


def test_native_probe_removes_the_temporary_password_when_initdb_fails(
    load_cli, monkeypatch, tmp_path
):
    command = load_cli("probe_native")
    work = tmp_path / "work"
    monkeypatch.setattr(command, "PRIVATE", tmp_path)
    monkeypatch.setattr(command, "WORK", work)
    monkeypatch.setattr(command, "require_probe_space", lambda _: None)
    monkeypatch.setattr(
        command.socket, "socket", lambda: nullcontext(SimpleNamespace(connect_ex=lambda _: 1))
    )

    def initdb(*args, **_kwargs):
        assert Path(args[0]).name == "initdb.exe"
        assert (work / "password.private").is_file()
        raise OSError("synthetic initdb failure")

    monkeypatch.setattr(command, "run", initdb)
    monkeypatch.setattr(command, "pg_run", lambda *_: pytest.fail("Se intentó arrancar PostgreSQL"))

    with pytest.raises(OSError, match="synthetic initdb failure"):
        command.main()

    assert not (work / "password.private").exists()


def test_native_probe_closes_the_api_log_and_database_after_proxy_shutdown_times_out(
    load_cli, monkeypatch, tmp_path
):
    from zipfile import ZipFile

    command = load_cli("probe_native")
    work = tmp_path / "work"
    vendor = tmp_path / "vendors"
    vendor.mkdir()
    with ZipFile(vendor / "caddy.zip", "w") as archive:
        archive.writestr("caddy.exe", "synthetic executable")
    monkeypatch.setattr(command, "PRIVATE", tmp_path)
    monkeypatch.setattr(command, "WORK", work)
    monkeypatch.setattr(command, "require_probe_space", lambda _: None)
    monkeypatch.setattr(command, "_require_free_ports", lambda: None)
    monkeypatch.setattr(command, "_start_database", lambda _: "postgresql://test")
    monkeypatch.setattr(command, "_restore_probe_snapshot", lambda _: {"tables": 2})
    monkeypatch.setattr(command, "_prepare_environment", lambda _: None)
    monkeypatch.setattr(command, "_probe_stock", lambda *_: {"snapshots": 1})
    monkeypatch.setattr(command, "_wait_for_native_api", lambda: None)

    async def check(*_):
        return None

    monkeypatch.setattr(command, "_check_native_https", check)
    events, handles = [], []

    def open_process(argv, *, stdout, **_kwargs):
        role = "api" if "uvicorn" in argv else "proxy"
        handles.append(stdout)

        def wait(**_):
            events.append(("wait", role))
            if role == "proxy":
                raise TimeoutError("synthetic proxy timeout")

        return SimpleNamespace(terminate=lambda: events.append(("stop", role)), wait=wait)

    monkeypatch.setattr(command.subprocess, "Popen", open_process)
    monkeypatch.setattr(command, "pg_run", lambda *args: events.append((args[-1], "db")))

    with pytest.raises(TimeoutError, match="synthetic proxy timeout"):
        command.main()

    assert events == [
        ("stop", "proxy"),
        ("wait", "proxy"),
        ("stop", "api"),
        ("wait", "api"),
        ("stop", "db"),
    ]
    assert len(handles) == 2 and all(handle.closed for handle in handles)
    report = json.loads((work / "report.json").read_text("utf-8"))
    assert report["seed_restore"] == {"tables": 2}
    assert report["status"] == "failed"


def test_native_https_checks_direct_routes_assets_and_permissions(load_cli, monkeypatch):
    command = load_cli("probe_native")
    calls = []
    authenticated = False

    def handle(request):
        nonlocal authenticated
        path = request.url.path
        calls.append((request.method, path))
        if path == "/auth/login":
            assert request.headers["Origin"] == "https://localhost:18443"
            assert json.loads(request.read()) == {
                "username": "probe_reader",
                "password": "synthetic",
            }
            authenticated = True
            return httpx.Response(200, json={"csrf_token": "synthetic"})
        if path == "/preventivos/importaciones/excel":
            assert request.headers["X-Allin-CSRF"] == "synthetic"
            return httpx.Response(403)
        if path == "/preventivos/panel":
            return httpx.Response(200 if authenticated else 401)
        if path.startswith("/app"):
            return httpx.Response(200, text='<script src="/assets/allin.js"></script>')
        assert path == "/assets/allin.js"
        return httpx.Response(200)

    create_client = httpx.AsyncClient
    monkeypatch.setattr(
        command.httpx,
        "AsyncClient",
        lambda **kw: create_client(transport=httpx.MockTransport(handle), **kw),
    )
    times = iter((3, 5))
    monkeypatch.setattr(command, "time", SimpleNamespace(monotonic=lambda: next(times)))
    report = {}
    run_async(command._check_native_https(False, "synthetic", report))
    assert calls.count(("GET", "/preventivos/panel")) == 11
    assert calls.count(("GET", "/assets/allin.js")) == 6
    assert report["ten_concurrent_queries"] == {"status": "pass", "seconds": 2}
    assert report["https_assets_direct_links_auth"] == "pass"


def test_native_probe_retries_readiness_before_loading_the_local_certificate(
    load_cli, monkeypatch, tmp_path
):
    command = load_cli("probe_native")
    certificate = tmp_path / "pki/pki/authorities/local/root.crt"
    certificate.parent.mkdir(parents=True)
    certificate.write_text("synthetic", encoding="utf-8")
    monkeypatch.setattr(command, "WORK", tmp_path)
    pauses = []
    outcomes = iter((httpx.ConnectError("test startup"), 503, 200))

    def health(url):
        assert url == "http://127.0.0.1:18002/health"
        status = next(outcomes)
        if isinstance(status, Exception):
            raise status
        return SimpleNamespace(status_code=status)

    context = object()
    files = []

    def load_certificate(*, cafile):
        files.append(Path(cafile))
        return context

    monkeypatch.setattr(command.httpx, "get", health)
    monkeypatch.setattr(command.ssl, "create_default_context", load_certificate)
    monkeypatch.setattr(command.time, "sleep", pauses.append)

    assert command._wait_for_native_api() is context
    assert pauses == [1, 1]
    assert files == [certificate]


def test_native_probe_stops_when_health_never_recovers(load_cli, monkeypatch, tmp_path):
    command = load_cli("probe_native")
    certificate = tmp_path / "pki/pki/authorities/local/root.crt"
    certificate.parent.mkdir(parents=True)
    certificate.write_text("synthetic", encoding="utf-8")
    monkeypatch.setattr(command, "WORK", tmp_path)
    health_checks, contexts = [], []

    def health(url):
        health_checks.append(url)
        return SimpleNamespace(status_code=503)

    monkeypatch.setattr(command.httpx, "get", health)
    monkeypatch.setattr(command.ssl, "create_default_context", lambda **kw: contexts.append(kw))
    monkeypatch.setattr(command.time, "sleep", lambda _: None)

    with pytest.raises(RuntimeError, match="API de prueba no respondio"):
        command._wait_for_native_api()

    assert health_checks == ["http://127.0.0.1:18002/health"] * 90
    assert contexts == []


def test_native_probe_has_an_inclusive_space_budget(load_cli, monkeypatch, tmp_path):
    command = load_cli("probe_native")
    storage = SimpleNamespace(free=32 * 1024**3)
    monkeypatch.setattr(command.shutil, "disk_usage", lambda _: storage)

    command.require_probe_space(tmp_path)
    storage.free = 16 * 1024**3
    with pytest.raises(SystemExit, match=r"requiere 32 GiB libres\. Hay 16\.0 GiB"):
        command.require_probe_space(tmp_path)


def test_native_probe_configures_an_isolated_database_and_checks_schema(
    load_cli, monkeypatch, tmp_path
):
    command = load_cli("probe_native")
    install = tmp_path / "runtime"
    monkeypatch.setattr(command, "WORK", tmp_path)
    monkeypatch.setattr(command, "PG", install)
    monkeypatch.setattr(command, "ROOT", tmp_path)
    monkeypatch.setenv("ALLIN_CONFIG_FILE", "synthetic-baseline")
    invocations, database = [], []

    def invoke(args, *, check, **kwargs):
        assert check is True
        invocations.append((args, kwargs))
        if Path(args[0]).name == "initdb.exe":
            password_file = Path(args[-1])
            assert password_file.read_text("utf-8") == "synthetic-password"
            password_file.unlink()
            target = Path(args[2])
            target.mkdir()
            (target / "postgresql.conf").write_text("", "utf-8")

    monkeypatch.setattr(command.subprocess, "run", invoke)
    monkeypatch.setattr(command, "pg_run", lambda *args: database.append(args))

    url = command._start_database("synthetic-password")
    config = tmp_path / "postgres" / "postgresql.conf"
    assert "port=55434" in config.read_text("utf-8")
    assert not (tmp_path / "password.private").exists()
    assert database == [
        (
            install,
            "pg_ctl",
            url,
            "-D",
            tmp_path / "postgres",
            "-l",
            tmp_path / "postgres.log",
            "-w",
            "start",
        )
    ]
    command._prepare_environment(url)
    assert command.os.environ["ALLIN_CONFIG_FILE"] == str(tmp_path / "server.env")
    assert "DATABASE_URL=" + url in (tmp_path / "server.env").read_text("utf-8")
    assert invocations[1:] == [
        ([sys.executable, "-m", "alembic", "upgrade", "head"], {"cwd": tmp_path}),
        ([sys.executable, "-m", "alembic", "check"], {"cwd": tmp_path}),
    ]


def test_native_probe_restores_the_expected_snapshot_and_disposes_admin_connection(
    load_cli, monkeypatch, tmp_path
):
    command = load_cli("probe_native")
    calls = []
    url = "postgresql://localhost:55434/appallin_probe"
    tools = tmp_path / "bin"
    private = tmp_path / "private"
    work = tmp_path / "work"
    monkeypatch.setattr(command, "PG", tools)
    monkeypatch.setattr(command, "PRIVATE", private)
    monkeypatch.setattr(command, "WORK", work)

    def create(admin_url, **kwargs):
        assert admin_url == "postgresql://localhost:55434/postgres"
        assert kwargs == {"isolation_level": "AUTOCOMMIT"}
        connection = SimpleNamespace(execute=lambda statement: calls.append(str(statement)))
        return SimpleNamespace(
            connect=lambda: nullcontext(connection), dispose=lambda: calls.append("dispose")
        )

    def restore(*args):
        calls.append(args)
        return {"schema": "fixture", "counts": {"a": 0, "b": 1}}

    monkeypatch.setattr(command, "create_engine", create)
    monkeypatch.setattr(command, "restore_data", restore)
    monkeypatch.setattr(
        command, "print", lambda _message, *, flush: calls.append(flush), raising=False
    )

    assert command._restore_probe_snapshot(url) == {
        "schema": "fixture",
        "tables": 2,
        "counts": "all_match",
        "sources": "verified_rebased",
    }
    assert calls == [
        "CREATE DATABASE appallin_probe",
        "dispose",
        True,
        (
            url,
            tools,
            private / "private/appAllin-Datos-Iniciales-2026-10-28.zip",
            work / "sources",
            work,
        ),
    ]


def test_native_probe_leaves_existing_work_directory_untouched(load_cli, monkeypatch, tmp_path):
    command = load_cli("probe_native")
    existing = tmp_path / "probe"
    existing.mkdir()
    stored = existing / "report.json"
    stored.write_text("previous probe", encoding="utf-8")
    monkeypatch.setattr(command, "WORK", existing)
    monkeypatch.setattr(command, "require_probe_space", lambda _: None)
    monkeypatch.setattr(command, "_require_free_ports", lambda: None)
    monkeypatch.setattr(command, "_start_database", lambda _: pytest.fail("existing probe reused"))

    with pytest.raises(FileExistsError):
        command.main()

    assert stored.read_text("utf-8") == "previous probe"


def test_native_probe_stock_counts_only_negative_rows_and_replays_the_packet(
    load_cli, monkeypatch, tmp_path
):
    from allin_persistence.office_models import SourceCapture, StockRow, StockSnapshot

    command = load_cli("probe_native")
    engine = create_engine(f"sqlite:///{tmp_path / 'stock.db'}")
    Base.metadata.create_all(engine)
    captured_at = datetime(2026, 10, 28, 15, tzinfo=UTC)
    snapshot_id, capture_id = uuid4(), uuid4()
    with Session(engine) as db:
        db.add(
            SourceCapture(
                id=capture_id,
                identity="x" * 64,
                source="stock",
                target_day=captured_at.date(),
                captured_at=captured_at,
                manifest={},
                packet_path=str(tmp_path / "packet"),
            )
        )
        db.add(
            StockSnapshot(
                id=snapshot_id,
                capture_id=capture_id,
                captured_at=captured_at,
                row_count=3,
                original_sha256="y" * 64,
                headers=[],
            )
        )
        db.add_all(
            [
                StockRow(snapshot_id=snapshot_id, row_number=index, quantity=quantity, payload={})
                for index, quantity in enumerate((-1, 0, 1), 1)
            ]
        )
        db.commit()

    accounts, ingested = [], []
    packet = tmp_path / "packet"
    monkeypatch.setattr(command, "ROOT", tmp_path)
    monkeypatch.setattr(command, "WORK", tmp_path / "work")
    monkeypatch.setattr(command, "create_engine", lambda _: engine)
    monkeypatch.setattr("allin_api.accounts.administer", lambda _db, *args: accounts.append(args))

    def stage(folder, source, path, target_day, _stamp, receipt, evidence, *, stable_seconds):
        assert (folder, source, target_day, receipt) == (
            tmp_path / "work" / "bridge" / "inbox",
            "stock",
            captured_at.date(),
            "native-probe-stock",
        )
        assert path == tmp_path / "data/local/erp-preparation/downloads/stock_2026-10-28.xlsx"
        assert evidence == {} and stable_seconds == 0
        return packet

    monkeypatch.setattr("allin_imports.captures.stage_capture", stage)
    monkeypatch.setattr(
        "allin_worker.office_ingestion.ingest_packet", lambda _db, data: ingested.append(data)
    )

    assert command._probe_stock("fixture", "fixture") == {
        "snapshots": 1,
        "rows": 3,
        "negative_rows": 1,
    }
    assert ingested == [packet, packet]
    assert accounts == [
        ("create", "probe_admin", "fixture", "admin"),
        ("create", "probe_reader", "fixture", "viewer"),
    ]


def test_electric_oil_normalization_removes_only_the_original_exclusion_once(
    load_cli, monkeypatch, tmp_path, capsys, db
):
    command = load_cli("normalize_electric_oil_usage")
    factory, url, _ = db
    actor_id = uuid4()
    with factory.begin() as session:
        electric = TechnicalValue(attribute="fuel", label="ELECTRICO")
        session.add(electric)
        session.flush()
        original = [
            [{"attribute": "fuel", "values": [str(electric.id)], "reference": "Revisión técnica"}]
        ]
        subject = CompatibilitySubject(
            component="ACEITE MOTOR", system="MOTOR", exclusions=original
        )
        unrelated = CompatibilitySubject(
            component="ACEITE MOTOR", system="DIRECCION", exclusions=original
        )
        session.add_all([subject, unrelated])
        session.flush()
        subject_id, unrelated_id = subject.id, unrelated.id

    settings = SimpleNamespace(
        database_url=url, allin_local_user_id=actor_id, allin_local_user_name="Operador sintético"
    )
    monkeypatch.setattr(command, "get_settings", lambda: settings)
    monkeypatch.setattr(command, "build_engine", lambda _: factory.kw["bind"])
    monkeypatch.setattr(
        command, "__file__", str(tmp_path / "scripts/normalize_electric_oil_usage.py")
    )
    monkeypatch.setattr(command, "REPORT_DIRECTORY", tmp_path / "data/local/reports", raising=False)
    locks = []
    refresh = Session.refresh

    def refresh_actor(session, entity, **options):
        if isinstance(entity, Actor) and options.get("with_for_update"):
            locks.append(entity.id)
        return refresh(session, entity, **options)

    monkeypatch.setattr(Session, "refresh", refresh_actor)

    for args, expected_changes in (([], 1), (["--apply"], 1), (["--apply"], 0)):
        monkeypatch.setattr(sys, "argv", ["normalize.py", *args])
        command.main()
        result = json.loads(capsys.readouterr().out)
        assert result["subjects"] == expected_changes
        assert result["applied"] == bool(args)
        if expected_changes:
            assert "Revisión técnica" in Path(result["report"]).read_text(encoding="utf-8")
        with factory() as session:
            saved = session.get(CompatibilitySubject, subject_id)
            assert saved.exclusions == ([] if args else original)
            assert saved.version == (2 if args else 1)
            assert session.get(CompatibilitySubject, unrelated_id).exclusions == original
            assert len(list(session.scalars(select(RecalculationJob)))) == (1 if args else 0)
    assert locks == [actor_id, actor_id]


def test_office_backup_key_can_be_recovered_in_a_fresh_installation(
    load_cli, monkeypatch, tmp_path
):
    import allin_api.config

    command = load_cli("office_data")
    monkeypatch.setattr(allin_api.config, "get_settings", lambda: SimpleNamespace())
    original = tmp_path / "office-original"
    recovered = tmp_path / "office-recovered"
    external = tmp_path / "backups"
    recovery_key = tmp_path / "recovery-key.txt"
    for root in (original, recovered):
        (root / "shared/config").mkdir(parents=True)
    (original / "shared/config/backup.json").write_text(
        json.dumps({"onedrive_restricted_folder": str(external)}), encoding="utf-8"
    )

    def run(operation, root, *extra):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "office_data.py",
                operation,
                "--pg-bin",
                str(tmp_path),
                "--root",
                str(root),
                "--recovery-file",
                str(recovery_key),
                *extra,
            ],
        )
        command.main()

    run("key-init", original)
    recovered_bytes = base64.urlsafe_b64decode(recovery_key.read_bytes())
    assert len(recovered_bytes) == 32
    run("key-import", recovered)
    for root in (original, recovered):
        protected = (root / "shared/config/backup-key.dpapi").read_bytes()
        assert command.protect(protected, decrypt=True) == recovered_bytes

    source = tmp_path / "synthetic-source"
    source.write_bytes(b"synthetic backup contents")
    encrypted = tmp_path / "synthetic.aibenc"
    command.encrypt(source, encrypted, recovered_bytes)
    run("decrypt", recovered, "--file", str(encrypted))
    result = encrypted.with_suffix(".recovered.zip")
    assert result.read_bytes() == source.read_bytes()
    assert result.with_suffix(".zip.sha256").read_text() == command.digest(result)
