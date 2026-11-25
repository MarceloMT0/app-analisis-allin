from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from allin_imports.source_specs import PILOT_SOURCE_FILENAMES


class SourceFingerprint(BaseModel):
    file_name: str
    sha256: str
    size_bytes: int


class BatchManifest(BaseModel):
    batch_id: str
    created_at: datetime
    files: tuple[SourceFingerprint, ...]


def load_and_verify_batch_manifest(batch_dir: Path) -> BatchManifest:
    batch_dir = batch_dir.resolve(strict=True)
    manifest_path = batch_dir / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError("El lote no contiene manifest.json.")

    manifest = BatchManifest.model_validate(
        json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    )
    if manifest.batch_id != batch_dir.name:
        raise ValueError("El identificador del manifiesto no coincide con el directorio del lote.")

    expected_names = set(PILOT_SOURCE_FILENAMES)
    manifest_by_name = {item.file_name: item for item in manifest.files}
    if len(manifest.files) != len(expected_names) or set(manifest_by_name) != expected_names:
        raise ValueError("Los archivos del manifiesto no coinciden con el contrato del piloto.")

    for file_name in PILOT_SOURCE_FILENAMES:
        source_path = batch_dir / file_name
        if not source_path.is_file():
            raise ValueError(f"Lote incompleto; falta: {file_name}")
        fingerprint = manifest_by_name[file_name]
        if source_path.stat().st_size != fingerprint.size_bytes:
            raise ValueError(f"El tamano de {file_name} no coincide con el manifiesto.")
        if sha256_file(source_path) != fingerprint.sha256.lower():
            raise ValueError(f"La huella SHA-256 de {file_name} no coincide con el manifiesto.")

    return manifest


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build_batch_manifest(batch_dir: Path) -> BatchManifest:
    batch_dir = batch_dir.resolve(strict=True)
    missing = [name for name in PILOT_SOURCE_FILENAMES if not (batch_dir / name).is_file()]
    if missing:
        raise ValueError(f"Lote incompleto; faltan: {', '.join(missing)}")

    files = tuple(
        SourceFingerprint(
            file_name=name,
            sha256=sha256_file(batch_dir / name),
            size_bytes=(batch_dir / name).stat().st_size,
        )
        for name in PILOT_SOURCE_FILENAMES
    )
    return BatchManifest(batch_id=batch_dir.name, created_at=datetime.now(UTC), files=files)
