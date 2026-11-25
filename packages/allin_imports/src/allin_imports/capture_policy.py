"""One shared allowlist for the interactive bridge and unattended consumer."""

import json
from pathlib import Path

SOURCES = ("kilometraje", "salidas", "stock")


def bridge_status(shared: Path) -> dict[str, dict]:
    """Only status objects can mark a capture as ready for the daily pair."""
    try:
        raw = json.loads((shared / "bridge/bridge-status.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {source: value for source, value in raw.items() if isinstance(value, dict)}


def automatic_sources(shared: Path) -> tuple[str, ...]:
    path = shared / "automatic-sources.json"
    if not path.exists():
        return SOURCES
    policy = json.loads(path.read_text("utf-8-sig"))
    values = policy.get("sources") if isinstance(policy, dict) else None
    if not isinstance(values, list) or any(value not in SOURCES for value in values):
        raise ValueError("Politica de actualizacion automatica invalida.")
    return tuple(source for source in SOURCES if source in values)
