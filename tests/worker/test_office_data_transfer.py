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
from sqlalchemy import create_engine, select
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
