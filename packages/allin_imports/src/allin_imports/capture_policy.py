"""One shared allowlist for the interactive bridge and unattended consumer."""

import json
from pathlib import Path

SOURCES = ("kilometraje", "salidas", "stock")


def automatic_sources(shared: Path) -> tuple[str, ...]:
    path = shared / "automatic-sources.json"
    if not path.exists():
        return SOURCES
    policy = json.loads(path.read_text("utf-8-sig"))
    values = policy.get("sources")
    if not isinstance(values, list) or any(value not in SOURCES for value in values):
        raise ValueError("Politica de actualizacion automatica invalida.")
    return tuple(source for source in SOURCES if source in values)
