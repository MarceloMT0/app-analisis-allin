import pytest
from allin_imports.excel_tables import find_table_location, open_excel_table
from openpyxl import Workbook
from openpyxl.worksheet.table import Table


def test_table_locator_skips_other_sheets_and_reads_the_real_range(tmp_path):
    path = tmp_path / "sources.xlsx"
    workbook = Workbook()
    workbook.active.title = "Sin tablas"
    other = workbook.create_sheet("Tabla ajena")
    other.append(["ID"])
    other.append(["otra"])
    other.add_table(Table(displayName="OtherRows", ref="A1:A2"))
    found = workbook.create_sheet("Datos")
    found["C2"] = "ID"
    found["C3"] = "P.N"
    found.add_table(Table(displayName="SourceRows", ref="C2:C3"))
    workbook.save(path)
    workbook.close()

    assert find_table_location(path, "SourceRows") == ("Datos", "C2:C3")
    with open_excel_table(path, "SourceRows") as (headers, rows):
        assert headers == ("ID",)
        assert [(r.source_row_number, r.values) for r in rows] == [(3, {"ID": "P.N"})]
    with pytest.raises(ValueError, match="No se encontro la tabla"):
        find_table_location(path, "MissingRows")
