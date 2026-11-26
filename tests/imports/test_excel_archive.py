from pathlib import Path
from types import SimpleNamespace
from uuid import UUID
from zipfile import ZipFile

import pytest
from allin_imports import upload


@pytest.mark.parametrize(
    "entries,message",
    [
        ({}, "El archivo no es un libro XLSX"),
        (
            {"xl/workbook.xml": "book", "xl/vbaProject.bin": "macro marker"},
            "Solo XLSX sin macros",
        ),
    ],
)
def test_excel_archive_checks_workbook_structure_and_macro_markers(tmp_path, entries, message):
    path = tmp_path / "upload.xlsx"
    with ZipFile(path, "w") as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    with pytest.raises(ValueError, match=message):
        upload.validate_archive(path)


def test_excel_archive_checks_zip_format_and_uncompressed_size(tmp_path, monkeypatch):
    path = tmp_path / "upload.xlsx"
    path.write_bytes(b"invalid archive")
    with pytest.raises(ValueError, match="no es un XLSX valido"):
        upload.validate_archive(path)

    with ZipFile(path, "w") as archive:
        archive.writestr("xl/workbook.xml", "content")
    assert upload.validate_archive(path) is None
    monkeypatch.setattr(upload, "MAX_UNCOMPRESSED_BYTES", 2)
    with pytest.raises(ValueError, match="limite de contenido descomprimido"):
        upload.validate_archive(path)


def test_excel_archive_rejects_an_uploaded_file_above_its_compressed_limit(tmp_path, monkeypatch):
    path = tmp_path / "upload.xlsx"
    path.write_bytes(b"oversized for this test")
    monkeypatch.setattr(upload, "MAX_FILE_BYTES", 5)
    with pytest.raises(ValueError, match="superior a 64 MB"):
        upload.validate_archive(path)


def test_job_directory_resolves_a_uuid_under_the_requested_root(tmp_path):
    job_id = UUID("360cb428-e36d-42ac-b493-2d6635848176")
    root = tmp_path / "uploads"
    assert upload.job_directory(root, job_id) == root.resolve() / f"import-{job_id}"


@pytest.mark.parametrize("reason", ["link", "parent"])
def test_job_directory_rejects_a_link_or_a_directory_outside_the_root(
    tmp_path, monkeypatch, reason
):
    job_id = UUID("360cb428-e36d-42ac-b493-2d6635848176")
    root = tmp_path / "uploads"
    candidate = root / f"import-{job_id}"
    if reason == "link":
        monkeypatch.setattr(Path, "is_symlink", lambda path: path == candidate)
    else:
        resolve = Path.resolve
        monkeypatch.setattr(
            Path,
            "resolve",
            lambda path, **kwargs: (
                tmp_path / "other" / path.name if path == candidate else resolve(path, **kwargs)
            ),
        )

    with pytest.raises(ValueError, match="carpeta de importacion no es segura"):
        upload.job_directory(root, job_id)


def test_excel_archive_accepts_the_exact_compressed_and_uncompressed_limits(tmp_path, monkeypatch):
    path = tmp_path / "upload.xlsx"
    body = b"fixture"
    with ZipFile(path, "w") as archive:
        archive.writestr("xl/workbook.xml", body)

    monkeypatch.setattr(upload, "MAX_FILE_BYTES", path.stat().st_size)
    monkeypatch.setattr(upload, "MAX_UNCOMPRESSED_BYTES", len(body))
    assert upload.validate_archive(path) is None


def test_excel_archive_bounds_entry_count_and_rejects_encrypted_metadata(tmp_path, monkeypatch):
    path = tmp_path / "upload.xlsx"
    with ZipFile(path, "w") as archive:
        archive.writestr("xl/workbook.xml", b"fixture")

    # Supply only archive metadata so the count boundary needs no large ZIP fixture.
    entry = SimpleNamespace(file_size=1, flag_bits=0, filename="xl/workbook.xml")
    entries = [entry] * 10_000
    monkeypatch.setattr(ZipFile, "infolist", lambda _: entries)
    assert upload.validate_archive(path) is None
    entries.append(entry)
    with pytest.raises(ValueError, match="limite de contenido descomprimido"):
        upload.validate_archive(path)

    entries.pop()
    entry.flag_bits = 1
    with pytest.raises(ValueError, match="No se admiten archivos cifrados"):
        upload.validate_archive(path)
