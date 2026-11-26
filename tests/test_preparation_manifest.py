import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def unrecorded_project(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "preparation", Path(__file__).parents[1] / "scripts/preparation.py"
    )
    preparation = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(preparation)
    monkeypatch.setattr(preparation, "ROOT", tmp_path)
    monkeypatch.setattr(preparation, "MANIFEST", tmp_path / "manifest.json")
    for name in (
        "pyproject.toml",
        "uv.lock",
        "alembic.ini",
        "apps/web/package-lock.json",
        "apps/web/src/main.tsx",
        "apps/web/tests/check.ts",
        "apps/api/src/main.py",
        "packages/allin_contracts/src/allin_contracts/site_registry.json",
        "apps/web/dist/index.html",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("initial")
    return preparation


@pytest.fixture
def prepared_project(unrecorded_project):
    preparation = unrecorded_project
    preparation.MANIFEST.write_text(json.dumps(preparation.current()))
    return preparation


def test_preparation_records_build_sources_and_only_shared_json(unrecorded_project, tmp_path):
    preparation = unrecorded_project
    excluded = (
        tmp_path / "apps/api/src/api_contract.json",
        tmp_path / "packages/allin_contracts/src/allin_contracts/implementation.py",
    )
    for path in excluded:
        path.write_text("outside the web build", encoding="utf-8")
    manifest = preparation.current()
    assert manifest["version"] == 1
    assert manifest["web_sources_hash"] == preparation.web_sources_hash()
    assert manifest["source_hash"] == preparation.digest(preparation.sources())
    assert manifest["web_lock"] == preparation.digest([tmp_path / "apps/web/package-lock.json"])
    assert manifest["assets_hash"] == preparation.digest([tmp_path / "apps/web/dist/index.html"])
    for path in excluded:
        path.write_text("changes only the complete project hash", encoding="utf-8")
    assert preparation.current()["web_sources_hash"] == manifest["web_sources_hash"]
    assert preparation.current()["source_hash"] != manifest["source_hash"]


def test_preparation_schema_checks_exact_heads_and_disposes_the_engine(
    unrecorded_project, tmp_path, monkeypatch
):
    from contextlib import nullcontext

    from alembic.migration import MigrationContext
    from alembic.script import ScriptDirectory

    disposed = []
    connection = object()
    current_heads = ["b", "a"]
    engine = SimpleNamespace(
        connect=lambda: nullcontext(connection), dispose=lambda: disposed.append(True)
    )

    def context(opened):
        assert opened is connection
        return SimpleNamespace(get_current_heads=lambda: current_heads)

    def script(config):
        assert config.config_file_name == str(tmp_path / "alembic.ini")
        return SimpleNamespace(get_heads=lambda: ["a", "b"])

    monkeypatch.setattr(
        "allin_api.config.get_settings", lambda: SimpleNamespace(database_url="fixture")
    )
    monkeypatch.setattr("allin_persistence.build_engine", lambda _: engine)
    monkeypatch.setattr(MigrationContext, "configure", context)
    monkeypatch.setattr(ScriptDirectory, "from_config", script)

    assert unrecorded_project.schema_current()
    current_heads.pop()
    assert not unrecorded_project.schema_current()
    assert disposed == [True, True]


def test_preparation_creates_nested_manifest_and_requires_the_entry_asset(
    unrecorded_project, tmp_path, monkeypatch
):
    preparation = unrecorded_project
    monkeypatch.setattr(preparation, "MANIFEST", tmp_path / "nested" / "sub" / "manifest.json")
    preparation._record_manifest()
    assert preparation._stored_manifest() == preparation.current()
    (tmp_path / "apps/web/dist/index.html").unlink()
    assert preparation._web_current(preparation.current()) is False


def test_web_preparation_ignores_api_and_tests_but_detects_assets(
    prepared_project, tmp_path, monkeypatch
):
    preparation = prepared_project
    monkeypatch.setattr(sys, "argv", ["preparation.py", "web-build"])
    assert preparation.main() == 0
    original = preparation.web_sources_hash()
    (tmp_path / "apps/api/src/main.py").write_text("changed API")
    (tmp_path / "apps/web/tests/check.ts").write_text("changed tests")
    assert preparation.web_sources_hash() == original
    assert preparation.main() == 0
    (tmp_path / "apps/web/dist/index.html").write_text("tampered artifact")
    assert preparation.main() == 1
    (tmp_path / "apps/web/dist/index.html").write_text("initial")
    shared = tmp_path / "packages/allin_contracts/src/allin_contracts/site_registry.json"
    shared.write_text("changed warehouse registry")
    assert preparation.main() == 1
    shared.write_text("initial")
    (tmp_path / "apps/web/src/main.tsx").write_text("changed frontend")
    assert preparation.main() == 1


def test_web_build_walks_only_web_sources(prepared_project, tmp_path, monkeypatch):
    original_walk = Path.walk
    traversed = []

    def trace_walk(path, *args, **kwargs):
        traversed.append(path.relative_to(tmp_path).as_posix())
        return original_walk(path, *args, **kwargs)

    monkeypatch.setattr(Path, "walk", trace_walk)
    monkeypatch.setattr(sys, "argv", ["preparation.py", "web-build"])
    assert prepared_project.main() == 0
    assert sorted(traversed) == ["apps/web", "apps/web/dist"]


def test_record_keeps_the_previous_manifest_if_publication_fails(
    prepared_project, tmp_path, monkeypatch
):
    previous = prepared_project.MANIFEST.read_bytes()
    (tmp_path / "apps/web/src/main.tsx").write_text("new source")
    monkeypatch.setattr(sys, "argv", ["preparation.py", "record"])

    def interrupted_replace(_staged, destination):
        assert destination == prepared_project.MANIFEST
        raise OSError("publication failed")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", interrupted_replace)
        with pytest.raises(OSError, match="publication failed"):
            prepared_project.main()
    assert prepared_project.MANIFEST.read_bytes() == previous
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "alembic.ini",
        "apps",
        "manifest.json",
        "packages",
        "pyproject.toml",
        "uv.lock",
    ]

    assert prepared_project.main() == 0
    assert json.loads(prepared_project.MANIFEST.read_text()) == prepared_project.current()


def test_preparation_checks_artifacts_dependencies_and_schema(
    prepared_project, tmp_path, monkeypatch
):
    marker = tmp_path / "apps/web/node_modules/.package-lock.json"
    marker.parent.mkdir()
    marker.write_text("installed")
    schema_matches = True
    checks = []

    def schema_current():
        checks.append(schema_matches)
        return schema_matches

    monkeypatch.setattr(prepared_project, "schema_current", schema_current)
    monkeypatch.setattr(sys, "argv", ["preparation.py", "check"])
    assert prepared_project.main() == 0
    schema_matches = False
    assert prepared_project.main() == 1

    monkeypatch.setattr(sys, "argv", ["preparation.py", "web-dependencies"])
    assert prepared_project.main() == 0
    (tmp_path / "apps/web/package-lock.json").write_text("updated lock")
    assert prepared_project.main() == 1
    marker.unlink()
    monkeypatch.setattr(sys, "argv", ["preparation.py", "check"])
    assert prepared_project.main() == 1
    assert checks == [True, False]


@pytest.mark.parametrize("bad_manifest", ["[1, 2]", "{truncated"])
def test_invalid_manifest_requests_a_rebuild(prepared_project, monkeypatch, bad_manifest):
    prepared_project.MANIFEST.write_text(bad_manifest)
    monkeypatch.setattr(sys, "argv", ["preparation.py", "web-build"])
    assert prepared_project.main() == 1
    monkeypatch.setattr(sys, "argv", ["preparation.py"])
    assert prepared_project.main() == 2
