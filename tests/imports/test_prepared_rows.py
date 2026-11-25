from decimal import Decimal

from allin_core import normalize_identifier, parse_decimal
from allin_imports.excel_tables import ExcelTableRow
from allin_imports.prepared_rows import prepare_rows, reviewed_rows
from allin_imports.source_specs import PREVENTIVOS_SOURCE_SPECS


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
