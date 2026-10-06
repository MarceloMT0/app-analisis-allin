from __future__ import annotations

import hashlib
import re
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
LEGACY_ROOT = WORKSPACE_ROOT / "legacy"


def test_legacy_snapshot_matches_manifest() -> None:
    entries = []
    for line in (LEGACY_ROOT / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64}) \*(.+)", line)
        assert match is not None, f"Entrada SHA-256 invalida: {line}"
        entries.append((match.group(1), match.group(2)))

    assert len(entries) == 31
    for expected, relative_path in entries:
        path = LEGACY_ROOT / Path(relative_path)
        assert path.is_file(), f"Falta archivo legacy: {relative_path}"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
