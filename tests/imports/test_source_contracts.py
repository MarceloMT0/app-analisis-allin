from datetime import date

import pytest
from allin_imports import PILOT_SOURCE_FILENAMES, PREVENTIVOS_SOURCE_SPECS
from allin_imports.upload import inspect_sources
from openpyxl import Workbook
from openpyxl.worksheet.table import Table


def test_preventivos_uses_seven_xlsx_files_and_ten_logical_sources() -> None:
    assert len(PILOT_SOURCE_FILENAMES) == 7
    assert len(PREVENTIVOS_SOURCE_SPECS) == 10
    assert all(name.endswith(".xlsx") for name in PILOT_SOURCE_FILENAMES)
    assert len({source.table_name for source in PREVENTIVOS_SOURCE_SPECS}) == 10


@pytest.mark.parametrize(
    ("movement_date", "quantity"), [(True, 1), (date(2026, 11, 12), "Infinity")]
)
def test_excel_review_reports_invalid_movement_before_confirmation(
    tmp_path, movement_date, quantity
):
    sales = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Salidas")
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(sales.required_columns)
    sheet.append([movement_date, "OT1", "A.N", "Producto", quantity, "888"])
    sheet.append([date(2026, 11, 11), "OT2", "A.N", "Producto", "-1", "888"])
    sheet.add_table(Table(displayName=sales.table_name, ref="A1:F3"))
    workbook.save(tmp_path / sales.file_name)
    workbook.close()
    reused_tables = {spec.alias: {} for spec in PREVENTIVOS_SOURCE_SPECS if spec != sales}

    report = inspect_sources(tmp_path, {}, reused_tables=reused_tables)

    assert report["errors"] == [
        "Salidas: 1 filas incompletas o invalidas. Revisar filas de Excel: 2. "
        "Comprueba fechas, padrones y valores guardados (no solo formulas)."
    ]
    report_table = next(table for table in report["tables"] if table.get("source") == "Salidas")
    assert report_table["last_valid_date"] == "2026-11-11"


def test_excel_review_preserves_fleet_row_count_and_samples_duplicate_padrones(tmp_path):
    fleet = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Flota")
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(fleet.required_columns)
    for padron in [800, " 800 ", "800", "800", "800", "800", "800", "801"]:
        sheet.append([padron, "PLACA", "OPERATIVO", "Familia"])
    sheet.add_table(Table(displayName=fleet.table_name, ref="A1:D9"))
    workbook.save(tmp_path / fleet.file_name)
    workbook.close()
    reused_tables = {spec.alias: {} for spec in PREVENTIVOS_SOURCE_SPECS if spec != fleet}

    report = inspect_sources(tmp_path, {"Flota": 9}, reused_tables=reused_tables)

    assert "Revisar filas de Excel: 3, 4, 5, 6, 7" in report["errors"][0]
    assert "disminuye de 9 a 8 filas" in report["warnings"][0]
    table = next(table for table in report["tables"] if table.get("source") == "Flota")
    assert (table["row_count"], table["invalid_rows"], table["last_valid_date"]) == (8, 6, None)
