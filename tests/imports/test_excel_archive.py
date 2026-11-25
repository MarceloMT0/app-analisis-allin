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
