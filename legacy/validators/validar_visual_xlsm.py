from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"m": MAIN_NS, "r": REL_NS, "p": PKG_REL_NS}

UI_SHEETS = {
    "FICHA": {"Ficha Preventivo", "Ficha Componente"},
    "ANALISIS": {"Analisis General", "Analisis Componentes", "Salidas Repetidas", "Detalle Analisis"},
    "PREVENTIVOS": {"Resumen Preventivos", "Seguimiento Padron", "Seguimiento Familia"},
    "PROYECCION": {"Consulta Proyeccion"},
}


def sha_text(parts: list[str]) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.encode("utf-8", errors="surrogatepass"))
        digest.update(b"\n")
    return digest.hexdigest().upper()


def normalize_target(target: str) -> str:
    target = target.replace("\\", "/")
    if target.startswith("/"):
        return target.lstrip("/")
    if target.startswith("../"):
        return "xl/" + target[3:]
    if target.startswith("xl/"):
        return target
    return "xl/" + target


def sheet_map(archive: zipfile.ZipFile) -> tuple[list[dict], dict[str, str]]:
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    rel_targets = {
        rel.attrib["Id"]: normalize_target(rel.attrib["Target"])
        for rel in rels.findall("p:Relationship", NS)
    }
    sheets: list[dict] = []
    paths: dict[str, str] = {}
    for sheet in workbook.findall("m:sheets/m:sheet", NS):
        name = sheet.attrib["name"]
        rel_id = sheet.attrib[f"{{{REL_NS}}}id"]
        state = sheet.attrib.get("state", "visible")
        sheets.append({"name": name, "state": state})
        paths[name] = rel_targets[rel_id]
    return sheets, paths


def read_shared_strings(archive: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    return [
        "".join(node.text or "" for node in item.iter() if node.tag.endswith("}t"))
        for item in root.findall("m:si", NS)
    ]


def hash_sheet_cells(archive: zipfile.ZipFile, xml_path: str, shared_strings: list[str]) -> str:
    root = ET.fromstring(archive.read(xml_path))
    parts: list[str] = []
    for cell in root.findall(".//m:sheetData/m:row/m:c", NS):
        address = cell.attrib.get("r", "")
        cell_type = cell.attrib.get("t", "")
        formula = cell.find("m:f", NS)
        value = cell.find("m:v", NS)
        inline = cell.find("m:is", NS)
        formula_text = "" if formula is None else (formula.text or "")
        value_text = "" if value is None else (value.text or "")
        if cell_type == "s" and value_text:
            try:
                value_text = shared_strings[int(value_text)]
            except (IndexError, ValueError):
                value_text = f"#INVALID_SHARED_STRING:{value_text}"
        inline_text = ""
        if inline is not None:
            inline_text = "".join(node.text or "" for node in inline.iter() if node.tag.endswith("}t"))
        parts.append("|".join((address, cell_type, formula_text, value_text, inline_text)))
    return sha_text(parts)


def count_formula_errors(archive: zipfile.ZipFile, paths: dict[str, str]) -> int:
    errors = 0
    for path in paths.values():
        root = ET.fromstring(archive.read(path))
        for cell in root.findall(".//m:c", NS):
            if cell.attrib.get("t") == "e":
                errors += 1
    return errors


def snapshot(input_path: Path, profile: str) -> dict:
    profile = profile.upper()
    excluded = UI_SHEETS[profile]
    with zipfile.ZipFile(input_path) as archive:
        bad_entry = archive.testzip()
        if bad_entry:
            raise ValueError(f"Entrada ZIP corrupta: {bad_entry}")
        names = archive.namelist()
        if "xl/vbaProject.bin" not in names:
            raise ValueError("El archivo no contiene xl/vbaProject.bin")
        content_types = archive.read("[Content_Types].xml").decode("utf-8", errors="replace")
        if "macroEnabled.main+xml" not in content_types:
            raise ValueError("El paquete no esta declarado como libro macro-enabled")
        sheets, paths = sheet_map(archive)
        shared_strings = read_shared_strings(archive)
        technical = {
            name: hash_sheet_cells(archive, path, shared_strings)
            for name, path in paths.items()
            if name not in excluded
        }
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        defined_parts: list[str] = []
        for item in workbook.findall("m:definedNames/m:definedName", NS):
            name = item.attrib.get("name", "")
            if name.lower().startswith("ui") or name.lower() == "_allinvisuallayoutversion":
                continue
            defined_parts.append(f"{name}|{item.attrib.get('localSheetId','')}|{item.text or ''}")
        return {
            "profile": profile,
            "file": str(input_path),
            "sheets": sheets,
            "technical_sheet_hashes": technical,
            "defined_names_hash": sha_text(sorted(defined_parts)),
            "table_count": sum(name.startswith("xl/tables/table") and name.endswith(".xml") for name in names),
            "chart_count": sum(name.startswith("xl/charts/chart") and name.endswith(".xml") for name in names),
            "formula_error_count": count_formula_errors(archive, paths),
            "vba_present": True,
        }


def compare(before_path: Path, after_path: Path, profile: str) -> None:
    before = json.loads(before_path.read_text(encoding="utf-8"))
    after = json.loads(after_path.read_text(encoding="utf-8"))
    checks = {
        "profile": before.get("profile") == after.get("profile") == profile.upper(),
        "sheet_names": [x["name"] for x in before["sheets"]] == [x["name"] for x in after["sheets"]],
        "technical_sheet_hashes": before["technical_sheet_hashes"] == after["technical_sheet_hashes"],
        "defined_names_hash": before["defined_names_hash"] == after["defined_names_hash"],
        "table_count": before["table_count"] == after["table_count"],
        "chart_count": before["chart_count"] == after["chart_count"],
        "vba_present": bool(after.get("vba_present")),
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise ValueError("Validacion visual no equivalente: " + ", ".join(failed))
    if after.get("formula_error_count", 0) > before.get("formula_error_count", 0):
        raise ValueError("La actualizacion visual incremento los errores de formula")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validador OOXML de actualizaciones visuales Allin")
    sub = parser.add_subparsers(dest="command", required=True)
    snap = sub.add_parser("snapshot")
    snap.add_argument("--input", required=True)
    snap.add_argument("--profile", required=True, choices=sorted(UI_SHEETS))
    snap.add_argument("--output", required=True)
    comp = sub.add_parser("compare")
    comp.add_argument("--before", required=True)
    comp.add_argument("--after", required=True)
    comp.add_argument("--profile", required=True, choices=sorted(UI_SHEETS))
    args = parser.parse_args()
    try:
        if args.command == "snapshot":
            result = snapshot(Path(args.input), args.profile)
            Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            compare(Path(args.before), Path(args.after), args.profile)
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
