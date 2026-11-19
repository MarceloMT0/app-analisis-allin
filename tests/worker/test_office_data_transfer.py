import importlib.util
import sys
from pathlib import Path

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
