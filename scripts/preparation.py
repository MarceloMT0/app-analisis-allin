"""Content-based local preparation manifest. No credentials or source data are stored."""

import hashlib
import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/local/runtime/preparation.json"


def digest(paths):
    value = hashlib.sha256()
    for path in sorted(paths):
        value.update(path.relative_to(ROOT).as_posix().encode())
        value.update(path.read_bytes())
    return value.hexdigest()


SOURCE_EXTENSIONS = {
    ".py",
    ".ps1",
    ".tsx",
    ".ts",
    ".css",
    ".json",
    ".html",
    ".toml",
    ".webp",
    ".png",
    ".svg",
    ".mjs",
}
IGNORED_DIRECTORIES = {
    "node_modules",
    "tests",
    ".venv",
    "dist",
    "__pycache__",
    "test-results",
    "playwright-report",
}


def _source_files(folder):
    for directory, subdirs, names in folder.walk():
        subdirs[:] = [name for name in subdirs if name not in IGNORED_DIRECTORIES]
        yield from (directory / name for name in names if Path(name).suffix in SOURCE_EXTENSIONS)


def sources():
    files = [ROOT / name for name in ("pyproject.toml", "uv.lock", "alembic.ini")]
    for folder in ("apps", "packages", "migrations", "scripts"):
        files.extend(_source_files(ROOT / folder))
    return files


def web_lock():
    return digest([ROOT / "apps/web/package-lock.json"])


def web_sources_hash(files=None):
    web = ROOT / "apps/web"
    contracts = ROOT / "packages/allin_contracts/src/allin_contracts"
    if files is None:
        contract_json = (path for path in contracts.glob("*.json") if path.is_file())
        return digest([*_source_files(web), *contract_json])
    return digest(
        path
        for path in files
        if path.is_relative_to(web) or (path.parent == contracts and path.suffix == ".json")
    )


def current():
    files = sources()
    return {
        "version": 1,
        "source_hash": digest(files),
        "web_lock": web_lock(),
        "web_sources_hash": web_sources_hash(files),
        "assets_hash": digest(p for p in (ROOT / "apps/web/dist").rglob("*") if p.is_file()),
    }


def schema_current():
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.script import ScriptDirectory
    from allin_api.config import get_settings
    from allin_persistence import build_engine

    engine = build_engine(get_settings().database_url)
    try:
        with engine.connect() as connection:
            return set(MigrationContext.configure(connection).get_current_heads()) == set(
                ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_heads()
            )
    finally:
        engine.dispose()


def _stored_manifest():
    try:
        stored = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return stored if isinstance(stored, dict) else {}


def _dependencies_current(stored):
    return (ROOT / "apps/web/node_modules/.package-lock.json").is_file() and stored.get(
        "web_lock"
    ) == web_lock()


def _web_current(stored):
    if not (ROOT / "apps/web/dist/index.html").is_file():
        return False
    if stored.get("web_sources_hash") != web_sources_hash():
        return False
    assets = digest(path for path in (ROOT / "apps/web/dist").rglob("*") if path.is_file())
    return stored.get("assets_hash") == assets


def _project_current(stored):
    return (
        (ROOT / "apps/web/dist/index.html").is_file()
        and (ROOT / "apps/web/node_modules/.package-lock.json").is_file()
        and stored == current()
        and schema_current()
    )


def _record_manifest():
    payload = json.dumps(current(), indent=2)
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    pending = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=MANIFEST.parent, delete=False
        ) as out:
            pending = Path(out.name)
            out.write(payload)
        pending.replace(MANIFEST)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


_CHECKS = {
    "web-dependencies": _dependencies_current,
    "web-build": _web_current,
    "check": _project_current,
}


def main():
    if len(sys.argv) < 2:
        return 2
    command = sys.argv[1]
    if command == "record":
        _record_manifest()
        return 0
    check = _CHECKS.get(command)
    if check is None:
        return 2
    return 0 if check(_stored_manifest()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
