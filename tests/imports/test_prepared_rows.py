import gzip
import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from allin_core import normalize_identifier, parse_decimal
from allin_imports.excel_tables import ExcelTableRow
from allin_imports.manifest import sha256_file
from allin_imports.prepared_rows import (
    index_path,
    metadata,
    prepare_rows,
    prepared_path,
    read_source_index,
    reviewed_rows,
    temporary_path,
)
from allin_imports.source_specs import PREVENTIVOS_SOURCE_SPECS
from openpyxl import Workbook
from openpyxl.worksheet.table import Table


def test_prepared_decimal_scalars_are_read_without_conversion_errors(tmp_path):
    spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Maestro")
    values = {"Codigo Producto": Decimal("Infinity"), "Cantidad Minima Cambio": Decimal("sNaN")}
    fingerprints = {}
    rows = [ExcelTableRow(2, values)]

    with prepare_rows(
        tmp_path, spec, "verified-source", fingerprints, tuple(values), rows
    ) as prepared:
        assert [row.source_row_number for row in prepared] == [2]
    with reviewed_rows(tmp_path, spec, "verified-source", fingerprints[spec.alias]) as reviewed:
        _, rows = reviewed
        row = next(rows)

    assert normalize_identifier(row.values["Codigo Producto"]) == "Infinity"
    assert parse_decimal(row.values["Cantidad Minima Cambio"]) is None


def test_prepared_sales_retain_typed_cells_and_the_verified_index(tmp_path):
    spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Salidas")
    values = {
        "Fecha Movimiento": date(2026, 11, 1),
        "Orden Mantenimiento": "OT-1",
        "Padron": "QA-1",
        "Codigo Producto": "A.N",
        "Fecha de revisión": datetime(2026, 11, 1, 9, 30),
        "Hora": time(9, 30),
        "Duración": timedelta(seconds=2, microseconds=3),
    }
    fingerprints = {}
    with prepare_rows(
        tmp_path, spec, "origin", fingerprints, tuple(values), [ExcelTableRow(2, values)]
    ) as recorded:
        assert list(recorded) == [ExcelTableRow(2, values)]

    digest = fingerprints[spec.alias]["index"]
    index = read_source_index(tmp_path, spec, "origin", digest)
    assert index["scopes"][("OT-1", "QA-1")][1:] == [1, "2026-11-01", "2026-11-01"]
    assert index["erp"]["code_rows"] == {"A.N": [2]}
    assert read_source_index(tmp_path, spec, "other-origin", digest) == {}
    assert read_source_index(tmp_path, spec, "origin", "wrong-digest") == {}
    assert read_source_index(tmp_path, spec, "origin", None) == {}
    with reviewed_rows(tmp_path, spec, "origin", fingerprints[spec.alias]) as reviewed:
        columns, rows = reviewed
        assert columns == tuple(values)
        assert list(rows) == [ExcelTableRow(2, values)]


def _write_undecodable_gzip(path):
    data = bytearray(gzip.compress(b"prepared Excel data", mtime=0))
    data[10] |= 0b00000110  # Reserved block type inside an otherwise valid gzip header.
    path.write_bytes(data)
    return sha256_file(path)


def _write_workbook(folder, spec, columns, values):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(columns)
    sheet.append(values)
    sheet.add_table(Table(displayName=spec.table_name, ref=sheet.dimensions))
    workbook.save(folder / spec.file_name)
    workbook.close()


def test_prepared_index_ignores_an_undecodable_file(tmp_path):
    spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Salidas")
    digest = _write_undecodable_gzip(index_path(tmp_path, spec))
    assert read_source_index(tmp_path, spec, "origin", digest) == {}


def test_undecodable_prepared_rows_are_read_again_from_the_workbook(tmp_path):
    spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Maestro")
    digest = _write_undecodable_gzip(prepared_path(tmp_path, spec))
    columns = ("Codigo Producto", "Cantidad Minima Cambio")
    _write_workbook(tmp_path, spec, columns, ("A.N", 1))

    with reviewed_rows(tmp_path, spec, "origin", digest) as reviewed:
        headings, rows = reviewed
        assert tuple(headings) == columns
        assert list(rows) == [
            ExcelTableRow(2, {"Codigo Producto": "A.N", "Cantidad Minima Cambio": 1})
        ]


def test_prepared_review_uses_the_workbook_when_its_cached_files_are_links(tmp_path, monkeypatch):
    spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Salidas")
    columns = ("Codigo Producto",)
    _write_workbook(tmp_path, spec, columns, ("A.N",))
    hashes = {}
    cached = ExcelTableRow(2, {"Codigo Producto": "cached"})
    with prepare_rows(tmp_path, spec, "origin", hashes, columns, [cached]) as rows:
        assert list(rows) == [cached]

    cached_files = {prepared_path(tmp_path, spec), index_path(tmp_path, spec)}
    real_symlink = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda path: path in cached_files or real_symlink(path))
    assert read_source_index(tmp_path, spec, "origin", hashes[spec.alias]["index"]) == {}
    with reviewed_rows(tmp_path, spec, "origin", hashes[spec.alias]) as reviewed:
        headings, rows = reviewed
        assert tuple(headings) == columns
        assert list(rows) == [ExcelTableRow(2, {"Codigo Producto": "A.N"})]


def test_temporary_review_path_remains_reserved_until_the_writer_releases_it(tmp_path):
    with temporary_path(tmp_path) as path:
        assert path.is_file()
        path.write_text("review", encoding="utf-8")
        assert path.read_text(encoding="utf-8") == "review"
    assert not path.exists()


def test_reviewed_rows_reject_a_prepared_record_with_a_missing_cell(tmp_path):
    spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Maestro")
    path = prepared_path(tmp_path, spec)
    columns = ["Codigo Producto", "Cantidad Minima Cambio"]
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        stream.write(json.dumps([metadata(spec, "origin"), columns]) + "\n")
        stream.write(json.dumps([2, ["A.N"]]) + "\n")
    with reviewed_rows(tmp_path, spec, "origin", sha256_file(path)) as reviewed:
        assert tuple(reviewed[0]) == tuple(columns)
        with pytest.raises(ValueError, match="zip"):
            list(reviewed[1])
