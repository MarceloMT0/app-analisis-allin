import hashlib
import importlib.util
import json
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from allin_api.accounts import administer
from allin_imports.capture_policy import automatic_sources
from allin_persistence import Actor, Base
from allin_persistence.office_models import LocalAccount, LoginSession
from dotenv import dotenv_values
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path("scripts/office").resolve()))
spec = importlib.util.spec_from_file_location("switch_data", Path("scripts/office/switch_data.py"))
transfer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(transfer)


def data_package(tmp_path, database_bytes, *, schema="0039_alert_query_indexes"):
    archive = tmp_path / "data.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(
            "data-manifest.json", json.dumps({"schema": schema, "database_bytes": database_bytes})
        )
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{checksum}  {archive.name}\n", "ascii")
    return archive


def run_preflight(monkeypatch, root, archive, free):
    monkeypatch.setattr(transfer.shutil, "disk_usage", lambda _: SimpleNamespace(free=free))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "switch_data.py",
            "preflight",
            "--root",
            str(root),
            "--version",
            "1.2.0",
            "--file",
            str(archive),
        ],
    )
    transfer.main()


@pytest.mark.parametrize("database_bytes", [-5000, True, 0, 2.5, "5000"])
def test_data_switch_preflight_requires_a_positive_integer_database_size(
    tmp_path, monkeypatch, database_bytes
):
    archive = data_package(tmp_path, database_bytes)
    with pytest.raises(SystemExit, match="no tiene el esquema/tamano esperado"):
        run_preflight(monkeypatch, tmp_path, archive, 20 * 1024**3)


@pytest.mark.parametrize("database_bytes", [1, 4096])
def test_data_switch_preflight_accepts_exactly_the_required_capacity(
    tmp_path, monkeypatch, capsys, database_bytes
):
    archive = data_package(tmp_path, database_bytes)
    required = 3 * database_bytes + 2 * archive.stat().st_size + 10 * 1024**3
    run_preflight(monkeypatch, tmp_path, archive, required)
    assert json.loads(capsys.readouterr().out) == {
        "preflight": "pass",
        "required_free_bytes": required,
    }
    with pytest.raises(SystemExit, match="Espacio para conservar ambas BD"):
        run_preflight(monkeypatch, tmp_path, archive, required - 1)


def test_data_switch_preflight_checks_checksum_and_schema(tmp_path, monkeypatch):
    archive = data_package(tmp_path, 4096, schema="different")
    with pytest.raises(SystemExit, match="no tiene el esquema/tamano esperado"):
        run_preflight(monkeypatch, tmp_path, archive, 20 * 1024**3)
    archive.with_suffix(".zip.sha256").write_text("0" * 64, "ascii")
    with pytest.raises(SystemExit, match="no coincide con su SHA-256"):
        run_preflight(monkeypatch, tmp_path, archive, 20 * 1024**3)


def test_data_switch_preflight_reports_capacity_in_gib(tmp_path, monkeypatch):
    archive = data_package(tmp_path, 1024)
    with pytest.raises(SystemExit) as error:
        run_preflight(monkeypatch, tmp_path, archive, 2 * 1024**3)
    assert "10.0 GiB requeridos, 2.0 GiB disponibles" in str(error.value)


def test_office_accounts_keep_passwords_roles_and_imported_actors(tmp_path):
    old, new = [create_engine(f"sqlite:///{tmp_path / (name + '.db')}") for name in ("old", "new")]
    for engine in (old, new):
        Base.metadata.create_all(engine)
    with Session(old) as db:
        administer(db, "create", "officeadmin", "LongPassword1234", "admin")
        administer(db, "create", "officereader", "LongPassword1234", "viewer")
        db.commit()
        previous = {
            row.username: (row.password_hash, row.role) for row in db.scalars(select(LocalAccount))
        }
    with Session(new) as db:
        administer(db, "create", "localonly", "LongPassword1234", "admin")
        actor = db.scalar(select(Actor).where(Actor.display_name == "localonly"))
        imported_actor = actor.id
        db.commit()
    assert transfer.preserve_accounts(old, new) == 2
    with Session(new) as db:
        assert {
            row.username: (row.password_hash, row.role) for row in db.scalars(select(LocalAccount))
        } == previous
        assert db.get(Actor, imported_actor).display_name == "localonly"
        assert list(db.scalars(select(LoginSession))) == []
    old.dispose()
    new.dispose()


def test_office_transfer_requires_an_active_admin_before_changing_accounts(tmp_path):
    old, new = [create_engine(f"sqlite:///{tmp_path / (name + '.db')}") for name in ("old", "new")]
    try:
        for engine in (old, new):
            Base.metadata.create_all(engine)
        with Session(old) as db:
            administer(db, "create", "administrator", "SyntheticOffice1234", "admin")
            administer(db, "create", "viewer", "SyntheticReader1234", "viewer")
            admin = db.scalar(select(LocalAccount).where(LocalAccount.role == "admin"))
            admin.active = False
            db.commit()
        with Session(new) as db:
            administer(db, "create", "existing", "SyntheticExisting1234", "admin")
            db.commit()

        with pytest.raises(ValueError, match="cuenta administradora activa"):
            transfer.preserve_accounts(old, new)

        with Session(new) as db:
            assert list(db.scalars(select(LocalAccount.username))) == ["existing"]
    finally:
        old.dispose()
        new.dispose()


def test_transfer_paths_accept_a_release_version_and_require_valid_input(tmp_path):
    assert transfer.paths(tmp_path, "1.2.3-rc.1")["state"] == (
        tmp_path / "shared" / "config" / "data-switch-1.2.3-rc.1.json"
    )
    with pytest.raises(ValueError, match="Version de datos invalida"):
        transfer.paths(tmp_path, "sin-version")


@pytest.fixture
def staging_office(tmp_path, monkeypatch):
    version = "1.2.0"
    p = transfer.paths(tmp_path, version)
    p["env"].parent.mkdir(parents=True)
    original_url = "postgresql+psycopg://office:disposable@127.0.0.1:5434/current"
    p["env"].write_text(f"DATABASE_URL={original_url}\nEXISTING_SETTING=keep\n", "utf-8")
    p["policy"].write_text('{"sources":["stock"]}', "utf-8")
    (p["env"].parent / "database-admin.json").write_text(
        '{"owner_user":"owner","owner_password":"disposable"}', "utf-8"
    )
    monkeypatch.delenv("DATABASE_URL", raising=False)
    commands = []

    class Connection:
        def __init__(self, database):
            self.database = database

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def execute(self, command, params=None):
            statement = command if isinstance(command, str) else command.as_string()
            commands.append((self.database, statement, params))
            return SimpleNamespace(
                fetchone=lambda: None, fetchall=lambda: [("rows", "r"), ("rows_id_seq", "S")]
            )

    def restore(url, pg_bin, archive, sources, data):
        assert url.endswith("127.0.0.1:5434/appallin_1_2_0")
        assert url.startswith("postgresql+psycopg://owner:")
        assert make_url(url).password == "disposable"
        assert pg_bin == tmp_path / "runtime/pgsql/bin"
        assert archive.is_file()
        assert sources == p["data"] / "sources"
        assert data == p["data"] and data.is_dir()
        return {"counts": {"rows": 1, "actors": 2}}

    def connect(*, dbname, **options):
        assert options.get("autocommit") is (True if dbname == "postgres" else None)
        return Connection(dbname)

    monkeypatch.setattr(transfer.psycopg, "connect", connect)
    monkeypatch.setattr(transfer, "restore_data", restore)
    return SimpleNamespace(version=version, paths=p, original_url=original_url, commands=commands)


@pytest.mark.parametrize("found", ["state", "data", "old_env"])
def test_stage_reports_an_existing_candidate_before_opening_the_database(
    tmp_path, monkeypatch, found
):
    version = "1.2.0"
    existing = transfer.paths(tmp_path, version)[found]
    existing.parent.mkdir(parents=True)
    existing.touch()
    monkeypatch.setattr(
        transfer.psycopg, "connect", lambda **_: pytest.fail("unexpected connection")
    )

    with pytest.raises(ValueError, match="Ya existe una preparacion de datos"):
        transfer.stage(tmp_path, data_package(tmp_path, 1024), version)


def test_stage_accepts_a_database_name_exactly_at_postgres_limit(
    tmp_path, monkeypatch, staging_office
):
    version = "1.2.0-" + "a" * 48
    ordinary = staging_office.paths["env"].read_bytes()
    commands = []

    def create_candidate(_paths, old_url, name, _owner):
        assert len(name) == 63
        commands.append(name)
        return {}

    monkeypatch.setattr(transfer, "_create_staging_database", create_candidate)
    monkeypatch.setattr(transfer, "restore_data", lambda *_: {"counts": {}})
    monkeypatch.setattr(transfer, "_assign_restored_objects", lambda *_: None)
    monkeypatch.setattr(transfer, "_copy_office_accounts", lambda *_: 0)
    archive = data_package(tmp_path, 1024)
    assert transfer.stage(tmp_path, archive, version)["stage"] == "pass"
    assert len(commands) == 1
    assert staging_office.paths["env"].read_bytes() == ordinary
    with pytest.raises(ValueError, match="nombre nuevo debe ser distinto"):
        transfer.stage(tmp_path, archive, version + "a")


def test_stage_prepares_candidate_while_the_live_configuration_is_unchanged(
    tmp_path, monkeypatch, staging_office
):
    office = staging_office
    p = office.paths
    disposed = []
    original_env = p["env"].read_bytes()
    original_policy = p["policy"].read_bytes()
    monkeypatch.setattr(
        transfer, "create_engine", lambda url: SimpleNamespace(dispose=lambda: disposed.append(url))
    )
    monkeypatch.setattr(transfer, "preserve_accounts", lambda *_: 3)

    assert transfer.stage(tmp_path, data_package(tmp_path, 1024), office.version) == {
        "stage": "pass",
        "tables_verified": 2,
        "accounts": 3,
    }

    assert p["env"].read_bytes() == p["old_env"].read_bytes() == original_env
    assert p["policy"].read_bytes() == p["old_policy"].read_bytes() == original_policy
    candidate_url = office.original_url.replace("/current", "/appallin_1_2_0")
    settings = dotenv_values(p["new_env"])
    assert settings == {
        "DATABASE_URL": candidate_url,
        "EXISTING_SETTING": "keep",
        "ALLIN_SOURCE_BATCH_ROOT": str(p["data"] / "sources"),
        "ALLIN_INGESTION_ENABLED": "true",
    }
    assert json.loads(p["new_policy"].read_text("utf-8")) == {"sources": ["kilometraje", "salidas"]}
    assert json.loads(p["state"].read_text("utf-8")) == {
        "phase": "prepared",
        "old_database": "current",
        "new_database": "appallin_1_2_0",
        "original_env_sha256": hashlib.sha256(original_env).hexdigest(),
        "had_policy": True,
        "tables_verified": 2,
        "office_accounts_preserved": 3,
        "source_schema": "0039_alert_query_indexes",
    }
    assert office.commands[-2:] == [
        ("appallin_1_2_0", 'ALTER TABLE "public"."rows" OWNER TO "office"', None),
        ("appallin_1_2_0", 'ALTER SEQUENCE "public"."rows_id_seq" OWNER TO "office"', None),
    ]
    assert sorted(disposed) == sorted([office.original_url, candidate_url])


def test_stage_disposes_original_engine_when_candidate_engine_creation_fails(
    tmp_path, monkeypatch, staging_office
):
    office = staging_office
    p = office.paths
    original_env = p["env"].read_bytes()
    disposed = []

    def build_engine(url):
        if url != office.original_url:
            raise ValueError("candidate engine unavailable")
        return SimpleNamespace(dispose=lambda: disposed.append(url))

    monkeypatch.setattr(transfer, "create_engine", build_engine)
    with pytest.raises(ValueError, match="candidate engine unavailable"):
        transfer.stage(tmp_path, data_package(tmp_path, 1024), office.version)

    assert disposed == [office.original_url]
    assert p["env"].read_bytes() == original_env
    assert json.loads(p["state"].read_text("utf-8"))["phase"] == "staging"
    assert not p["new_env"].exists()


def test_activation_and_rollback_keep_the_old_configuration(tmp_path):
    p = transfer.paths(tmp_path, "1.2.0")
    p["env"].parent.mkdir(parents=True)
    original = "DATABASE_URL=old-database\nEXISTING_SETTING=keep\n"
    p["env"].write_text(original, "utf-8")
    p["old_env"].write_text(original, "utf-8")
    p["new_env"].write_text("DATABASE_URL=new-database\nEXISTING_SETTING=keep\n", "utf-8")
    p["new_policy"].write_text('{"sources":["kilometraje","salidas"]}', "utf-8")
    transfer.save_state(
        p["state"],
        {
            "phase": "prepared",
            "had_policy": False,
            "original_env_sha256": transfer.digest(p["env"]),
        },
    )
    transfer.activate(tmp_path, "1.2.0")
    assert "new-database" in p["env"].read_text()
    assert automatic_sources(tmp_path / "shared") == ("kilometraje", "salidas")
    transfer.rollback(tmp_path, "1.2.0")
    assert p["env"].read_text() == original
    assert not p["policy"].exists()
    assert transfer.rollback(tmp_path, "1.2.0") == {
        "rollback": "old_database_selected_both_databases_retained"
    }


@pytest.mark.parametrize("phase, changed", [("prepared", True), ("staging", False)])
def test_activate_requires_a_prepared_copy_and_the_original_configuration(tmp_path, phase, changed):
    paths = transfer.paths(tmp_path, "1.2.0")
    paths["env"].parent.mkdir(parents=True)
    paths["env"].write_text("before", "utf-8")
    transfer.save_state(
        paths["state"], {"phase": phase, "original_env_sha256": transfer.digest(paths["env"])}
    )
    if changed:
        paths["env"].write_text("changed", "utf-8")

    with pytest.raises(ValueError, match="configuracion cambio durante la preparacion"):
        transfer.activate(tmp_path, "1.2.0")

    assert json.loads(paths["state"].read_text("utf-8"))["phase"] == phase
    assert paths["env"].read_text("utf-8") == ("changed" if changed else "before")


def test_data_switch_cli_applies_the_requested_action(tmp_path, monkeypatch, capsys):
    def record(root, version):
        assert (root, version) == (tmp_path, "1.2.0")
        return {"activation": "pass"}

    monkeypatch.setattr(transfer, "activate", record)
    root_arg = ["--root", str(tmp_path)]
    version_arg = ["--version", "1.2.0"]
    monkeypatch.setattr(sys, "argv", ["switch_data.py", "activate", *root_arg, *version_arg])
    transfer.main()
    assert json.loads(capsys.readouterr().out) == {"activation": "pass"}

    for args, missing in ((version_arg, "--root"), (root_arg, "--version")):
        monkeypatch.setattr(sys, "argv", ["switch_data.py", "activate", *args])
        with pytest.raises(SystemExit) as error:
            transfer.main()
        assert error.value.code == 2
        assert f"required: {missing}" in capsys.readouterr().err


def test_candidate_policy_refuses_unknown_sources_and_retains_default(tmp_path):
    assert automatic_sources(tmp_path) == ("kilometraje", "salidas", "stock")
    (tmp_path / "automatic-sources.json").write_text('{"sources":["other"]}', "utf-8")
    with pytest.raises(ValueError):
        automatic_sources(tmp_path)


def test_bridge_does_not_read_a_disabled_stock_source(tmp_path, monkeypatch):
    from allin_worker.capture_bridge import collect

    (tmp_path / "automatic-sources.json").write_text('{"sources":[]}', "utf-8")
    result = collect({"shared_root": str(tmp_path / "bridge"), "automation_root": "unused"})
    assert all(value["status"] == "disabled" for value in result.values())
    assert not (tmp_path / "bridge/inbox").exists()
