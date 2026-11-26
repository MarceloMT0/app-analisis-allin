from xml.etree import ElementTree
from zipfile import ZipFile

import pytest
from allin_imports.excel_tables import find_table_location, open_excel_table, open_workbook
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
    found.add_table(Table(displayName="SourceRows", name="InternalRows", ref="C2:C3"))
    workbook.save(path)
    workbook.close()

    assert find_table_location(path, "SourceRows") == ("Datos", "C2:C3")
    with open_excel_table(path, "SourceRows") as (headers, rows):
        assert headers == ("ID",)
        assert [(r.source_row_number, r.values) for r in rows] == [(3, {"ID": "P.N"})]
    with pytest.raises(ValueError, match="No se encontro la tabla"):
        find_table_location(path, "MissingRows")


@pytest.mark.parametrize("invalid_header", ["   ", " ID "])
def test_table_reader_rejects_empty_or_duplicate_normalized_headers(tmp_path, invalid_header):
    path = tmp_path / "sources.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["ID", invalid_header])
    sheet.append(["P.N", "Pieza"])
    sheet.add_table(Table(displayName="SourceRows", ref="A1:B2"))
    workbook.save(path)
    workbook.close()

    with pytest.raises(ValueError, match="encabezados vacios o duplicados"):
        with open_excel_table(path, "SourceRows"):
            pytest.fail("se abrió una tabla con encabezados inválidos")


def test_reused_workbook_reads_stored_values_and_keeps_the_table_rectangle(tmp_path):
    path = tmp_path / "sources.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Datos"
    sheet["B2"] = " ID "
    sheet["C2"] = "Cantidad"
    sheet["B3"] = "P.N"
    sheet["C3"] = "=1+2"
    sheet["A4"] = "fuera de la tabla"
    sheet["B5"] = "Q.N"
    sheet["C5"] = 0
    sheet.add_table(Table(displayName="SourceRows", ref="B2:C5"))
    workbook.save(path)
    workbook.close()

    with open_workbook(path) as opened:
        with pytest.raises(TypeError):
            opened["Datos"]["B3"] = "cambio"
        with open_excel_table(path, "SourceRows", workbook=opened) as (headers, rows):
            assert headers == ("ID", "Cantidad")
            assert [(row.source_row_number, row.values) for row in rows] == [
                (3, {"ID": "P.N", "Cantidad": None}),
                (5, {"ID": "Q.N", "Cantidad": 0}),
            ]


def test_table_reader_rejects_inconsistent_width_in_an_unbounded_source(tmp_path):
    original = tmp_path / "original.xlsx"
    path = tmp_path / "sources.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["ID", "Cantidad"])
    sheet.append(["P.N", 1, "celda adicional"])
    sheet.add_table(Table(displayName="SourceRows", ref="A1:B2"))
    workbook.save(original)
    workbook.close()

    # Exercise a damaged table definition without supplying a fake worksheet reader.
    with ZipFile(original) as sized, ZipFile(path, "w") as unsized:
        for name in sized.namelist():
            content = sized.read(name)
            if name == "xl/worksheets/sheet1.xml":
                root = ElementTree.fromstring(content)
                root.remove(root.find("{*}dimension"))
                content = ElementTree.tostring(root)
            if name == "xl/tables/table1.xml":
                root = ElementTree.fromstring(content)
                root.set("ref", "1:2")
                content = ElementTree.tostring(root)
            unsized.writestr(name, content)

    with open_excel_table(path, "SourceRows") as (headers, rows):
        assert headers == ("ID", "Cantidad")
        with pytest.raises(ValueError):
            list(rows)
