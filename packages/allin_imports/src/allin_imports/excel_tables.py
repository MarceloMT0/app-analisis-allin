from __future__ import annotations

import posixpath
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries

NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NS_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


@dataclass(frozen=True, slots=True)
class ExcelTableRow:
    source_row_number: int
    values: dict[str, Any]


def _xlsx_part(base_part: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    return posixpath.normpath(posixpath.join(posixpath.dirname(base_part), target))


def _workbook_sheets(archive):
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    targets = {
        item.attrib["Id"]: _xlsx_part("xl/workbook.xml", item.attrib["Target"])
        for item in relationships
    }
    for sheet in workbook.findall(f".//{NS_MAIN}sheet"):
        target = targets.get(sheet.attrib.get(f"{NS_REL}id", ""))
        if target:
            yield sheet.attrib["name"], target


def _sheet_table_reference(archive, sheet_part, table_name):
    relationships_part = posixpath.join(
        posixpath.dirname(sheet_part), "_rels", posixpath.basename(sheet_part) + ".rels"
    )
    try:
        content = archive.read(relationships_part)
    except KeyError:
        return None
    relationships = ET.fromstring(content)
    for relationship in relationships.findall(f"{NS_PKG_REL}Relationship"):
        if "/table" not in relationship.attrib.get("Type", ""):
            continue
        table_part = _xlsx_part(sheet_part, relationship.attrib["Target"])
        table = ET.fromstring(archive.read(table_part))
        if (table.attrib.get("displayName") or table.attrib.get("name")) == table_name:
            return table.attrib["ref"]
    return None


def find_table_location(path: Path, table_name: str) -> tuple[str, str]:
    with zipfile.ZipFile(path) as archive:
        for sheet_name, sheet_part in _workbook_sheets(archive):
            reference = _sheet_table_reference(archive, sheet_part, table_name)
            if reference is not None:
                return sheet_name, reference

    raise ValueError(f"No se encontro la tabla {table_name} en {path.name}.")


@contextmanager
def open_workbook(path):
    workbook = load_workbook(path, data_only=True, read_only=True)
    try:
        yield workbook
    finally:
        workbook.close()


@contextmanager
def open_excel_table(
    path: Path,
    table_name: str,
    *,
    workbook=None,
) -> Iterator[tuple[tuple[str, ...], Iterator[ExcelTableRow]]]:
    if workbook is None:
        with (
            open_workbook(path) as opened,
            open_excel_table(path, table_name, workbook=opened) as table,
        ):
            yield table
        return
    sheet_name, table_reference = find_table_location(path, table_name)
    worksheet = workbook[sheet_name]
    min_column, min_row, max_column, max_row = range_boundaries(table_reference)
    values = worksheet.iter_rows(
        min_row=min_row,
        max_row=max_row,
        min_col=min_column,
        max_col=max_column,
        values_only=True,
    )
    headers = tuple(str(value).strip() if value is not None else "" for value in next(values))
    if not all(headers) or len(headers) != len(set(headers)):
        raise ValueError(f"La tabla {table_name} tiene encabezados vacios o duplicados.")

    def rows() -> Iterator[ExcelTableRow]:
        for source_row_number, row in enumerate(values, start=min_row + 1):
            if all(value is None for value in row):
                continue
            yield ExcelTableRow(
                source_row_number=source_row_number,
                values=dict(zip(headers, row, strict=True)),
            )

    yield headers, rows()
