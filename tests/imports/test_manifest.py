from pathlib import Path

import pytest
from allin_imports import (
    PILOT_SOURCE_FILENAMES,
    build_batch_manifest,
    load_and_verify_batch_manifest,
)


def test_manifest_rejects_incomplete_batch(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Lote incompleto"):
        build_batch_manifest(tmp_path)


@pytest.mark.parametrize("operation", [build_batch_manifest, load_and_verify_batch_manifest])
def test_manifest_reports_a_missing_batch_directory(tmp_path: Path, operation) -> None:
    missing_batch = tmp_path / "missing-batch"
    with pytest.raises(FileNotFoundError, match="missing-batch"):
        operation(missing_batch)


def test_manifest_hashes_complete_batch(tmp_path: Path) -> None:
    for index, file_name in enumerate(PILOT_SOURCE_FILENAMES):
        (tmp_path / file_name).write_bytes(f"source-{index}".encode())

    manifest = build_batch_manifest(tmp_path)

    assert manifest.batch_id == tmp_path.name
    assert [item.file_name for item in manifest.files] == list(PILOT_SOURCE_FILENAMES)
    assert all(len(item.sha256) == 64 for item in manifest.files)

    (tmp_path / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    verified = load_and_verify_batch_manifest(tmp_path)
    assert verified.files == manifest.files


def test_manifest_detects_modified_source(tmp_path: Path) -> None:
    for index, file_name in enumerate(PILOT_SOURCE_FILENAMES):
        (tmp_path / file_name).write_bytes(f"source-{index}".encode())
    manifest = build_batch_manifest(tmp_path)
    (tmp_path / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    (tmp_path / PILOT_SOURCE_FILENAMES[0]).write_bytes(b"changed")

    with pytest.raises(ValueError, match="no coincide"):
        load_and_verify_batch_manifest(tmp_path)


def test_manifest_rejects_duplicate_source_entries(tmp_path: Path) -> None:
    for file_name in PILOT_SOURCE_FILENAMES:
        (tmp_path / file_name).touch()
    manifest = build_batch_manifest(tmp_path)
    manifest.files += (manifest.files[0],)
    (tmp_path / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")

    with pytest.raises(ValueError, match="archivos del manifiesto"):
        load_and_verify_batch_manifest(tmp_path)
