from datetime import date

import pytest
from allin_contracts.sites import import_site_summary
from allin_imports import open_excel_table
from openpyxl import Workbook
from openpyxl.worksheet.table import Table


@pytest.mark.parametrize("with_site", [True, False])
def test_optional_site_column_is_preserved_without_rewriting_workbook(tmp_path, with_site):
    import hashlib

    path = tmp_path / "salidas.xlsx"
    wb = Workbook()
    sheet = wb.active
    headers = [
        "Fecha Movimiento",
        "Orden Mantenimiento",
        "Codigo Producto",
        "Descripcion",
        "Cantidad",
        "Padron",
    ]
    values = [date(2026, 11, 12), "OT1", "A.N", "Producto", 1, "888"]
    if with_site:
        headers.append("Sede")
        values.append("  Berlín  ")
    sheet.append(headers)
    sheet.append(values)
    sheet.add_table(Table(displayName="tblBDSalidasERP", ref=f"A1:{'G' if with_site else 'F'}2"))
    wb.save(path)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    with open_excel_table(path, "tblBDSalidasERP") as (columns, rows):
        values = [r.values for r in rows]
        assert ("Sede" in columns) is with_site
    summary = import_site_summary(values)
    assert summary["column_present"] is with_site
    assert summary["missing_rows"] == (0 if with_site else 1)
    assert summary["sites"][0]["value"] == ("BERLIN" if with_site else "__none__")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
