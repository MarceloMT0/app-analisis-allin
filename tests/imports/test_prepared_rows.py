import gzip
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from allin_core import normalize_identifier, parse_decimal
from allin_imports.excel_tables import ExcelTableRow
from allin_imports.manifest import sha256_file
from allin_imports.prepared_rows import (
    index_path,
    prepare_rows,
    prepared_path,
    read_source_index,
    reviewed_rows,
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


def test_prepared_index_ignores_an_undecodable_file(tmp_path):
    spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Salidas")
    digest = _write_undecodable_gzip(index_path(tmp_path, spec))
    assert read_source_index(tmp_path, spec, "origin", digest) == {}


def test_undecodable_prepared_rows_are_read_again_from_the_workbook(tmp_path):
    spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Maestro")
    digest = _write_undecodable_gzip(prepared_path(tmp_path, spec))
    workbook = Workbook()
    sheet = workbook.active
    columns = ("Codigo Producto", "Cantidad Minima Cambio")
    sheet.append(columns)
    sheet.append(["A.N", 1])
    sheet.add_table(Table(displayName=spec.table_name, ref="A1:B2"))
    workbook.save(tmp_path / spec.file_name)
    workbook.close()

    with reviewed_rows(tmp_path, spec, "origin", digest) as reviewed:
        headings, rows = reviewed
        assert tuple(headings) == columns
        assert list(rows) == [
            ExcelTableRow(2, {"Codigo Producto": "A.N", "Cantidad Minima Cambio": 1})
        ]
