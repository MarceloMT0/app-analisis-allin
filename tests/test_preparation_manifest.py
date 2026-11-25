import importlib.util
import json
import sys
from pathlib import Path


def test_web_preparation_ignores_api_and_tests_but_detects_assets(tmp_path, monkeypatch):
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
    preparation.MANIFEST.write_text(json.dumps(preparation.current()))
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
