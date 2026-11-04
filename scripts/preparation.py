"""Content-based local preparation manifest. No credentials or source data are stored."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/local/runtime/preparation.json"


def digest(paths):
    value = hashlib.sha256()
    for path in sorted(paths):
        value.update(path.relative_to(ROOT).as_posix().encode())
        value.update(path.read_bytes())
    return value.hexdigest()


def sources():
    files = [ROOT / name for name in ("pyproject.toml", "uv.lock", "alembic.ini")]
    for folder in ("apps", "packages", "migrations", "scripts"):
        for path in (ROOT / folder).rglob("*"):
            if not path.is_file() or any(
                part
                in {
                    "node_modules",
                    "tests",
                    ".venv",
                    "dist",
                    "__pycache__",
                    "test-results",
                    "playwright-report",
                }
                for part in path.parts
            ):
                continue
            if path.suffix in {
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
            }:
                files.append(path)
    return files


def web_lock():
    return digest([ROOT / "apps/web/package-lock.json"])


def web_sources_hash():
    return digest(path for path in sources() if path.is_relative_to(ROOT / "apps/web"))


def current():
    return {
        "version": 1,
        "source_hash": digest(sources()),
        "web_lock": web_lock(),
        "web_sources_hash": web_sources_hash(),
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


def main():
    command = sys.argv[1]
    try:
        stored = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stored = {}
    if command == "web-dependencies":
        return (
            0
            if stored.get("web_lock") == web_lock()
            and (ROOT / "apps/web/node_modules/.package-lock.json").is_file()
            else 1
        )
    if command == "web-build":
        if not (ROOT / "apps/web/dist/index.html").is_file():
            return 1
        assets = digest(p for p in (ROOT / "apps/web/dist").rglob("*") if p.is_file())
        return (
            0
            if (
                stored.get("web_sources_hash") == web_sources_hash()
                and stored.get("assets_hash") == assets
            )
            else 1
        )
    if command == "check":
        if (
            not (ROOT / "apps/web/dist/index.html").is_file()
            or not (ROOT / "apps/web/node_modules/.package-lock.json").is_file()
        ):
            return 1
        return 0 if stored == current() and schema_current() else 1
    if command == "record":
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps(current(), indent=2), encoding="utf-8")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
