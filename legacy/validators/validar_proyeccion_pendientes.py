from __future__ import annotations

import re
import sys
from pathlib import Path

from openpyxl import load_workbook


def rows_as_dict(ws):
    rows = ws.iter_rows(values_only=True)
    headers = [str(value or "").strip() for value in next(rows)]
    return headers, ({headers[i]: row[i] for i in range(len(headers))} for row in rows)


def main(path: str) -> int:
    workbook_path = Path(path)
    wb = load_workbook(workbook_path, read_only=True, data_only=False, keep_links=False)
    required_sheets = {
        "Consulta Proyeccion", "Demanda Componentes", "Detalle Codigos",
        "Preventivos Proyectados", "Demanda Historica", "Calidad y Exclusiones",
    }
    missing = sorted(required_sheets - set(wb.sheetnames))
    assert not missing, f"Hojas faltantes: {missing}"

    for name in ["Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados", "Demanda Historica", "Calidad y Exclusiones", "Metodologia"]:
        assert wb[name]["A2"].value in (None, ""), f"A2 no esta vacio en {name}"

    ws = wb["Preventivos Proyectados"]
    headers = [str(cell.value or "").strip() for cell in ws[5]]
    required = {
        "CODIGO_PLAN_ORIGINAL", "CONDICION_PLAN_ORIGINAL", "CODIGO_NUEVO_SUGERIDO",
        "FUENTE_CODIGO_SUGERIDO", "ESTADO_CODIGO_SUGERIDO", "ACTIVO_CODIGO_PLAN",
        "ACTIVO_CODIGO_SUGERIDO",
    }
    assert required <= set(headers), f"Faltan encabezados preventivos: {sorted(required - set(headers))}"
    index = {header: pos for pos, header in enumerate(headers)}
    invalid_suggestions = []
    radiator_500 = []
    preventive_rows = 0
    for row in ws.iter_rows(min_row=6, values_only=True):
        if not any(value not in (None, "") for value in row):
            continue
        preventive_rows += 1
        suggested = str(row[index["CODIGO_NUEVO_SUGERIDO"]] or "").strip().upper()
        component = str(row[index["COMPONENTE"]] or "").strip().upper()
        padron = str(row[index["PADRON"]] or "").strip()
        if suggested:
            suffix = re.search(r"\.([A-Z])$", suggested)
            if suffix and suffix.group(1) != "N":
                invalid_suggestions.append((padron, component, suggested))
        if padron == "500" and "RADIADOR" in component:
            radiator_500.append({header: row[pos] for header, pos in index.items() if header in {
                "PADRON", "COMPONENTE", "CODIGO_PLAN_ORIGINAL", "CODIGO_NUEVO_SUGERIDO",
                "FUENTE_CODIGO_SUGERIDO", "ESTADO_CODIGO_SUGERIDO", "COSTO_ESTIMADO",
            }})
    assert not invalid_suggestions, f"Sugerencias no nuevas: {invalid_suggestions[:10]}"

    ws_hist = wb["Demanda Historica"]
    hist_headers = [str(cell.value or "").strip() for cell in ws_hist[5]]
    required_hist = {"CODIGO_NUEVO_REFERENCIA", "FUENTE_CODIGO_NUEVO", "PRECIO_NUEVO_REFERENCIA", "PRECIO_NUEVO_DISPONIBLE"}
    assert required_hist <= set(hist_headers), f"Faltan encabezados historicos: {sorted(required_hist - set(hist_headers))}"

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import crear_ficha_local_v1 as generator
    sources, _logs = generator.load_sources([])
    raw_master = []
    for row in sources["Maestro"]:
        code = generator.upper_key(row.get("Codigo Producto"))
        if not code:
            continue
        raw_master.append((code, {
            "active": generator.is_active(row.get("Activo en Ficha")),
            "system": generator.upper_key(row.get("Sistema")),
            "component": generator.upper_key(row.get("Componente Controlado")),
        }))
    systems_by_component = {}
    for _code, classification in raw_master:
        if classification["component"] and classification["system"]:
            systems_by_component.setdefault(classification["component"], set()).add(classification["system"])
    master = {}
    for code, classification in raw_master:
        if not classification["system"] and len(systems_by_component.get(classification["component"], set())) == 1:
            classification["system"] = next(iter(systems_by_component[classification["component"]]))
        master[code] = classification
    active_plan = set()
    for row in sources["PlanComponentes"]:
        if not generator.is_active(row.get("ACTIVO_PLAN")):
            continue
        code = generator.upper_key(row.get("CODIGO_PRODUCTO"))
        classification = master.get(code, {})
        if classification.get("system") and classification.get("component"):
            active_plan.add((
                generator.normalized_family_key(row.get("FAMILIA")),
                classification["system"], classification["component"],
            ))
    association_ws = wb["PR Asociaciones"]
    association_headers, association_rows = rows_as_dict(association_ws)
    inactive_included = 0
    inactive_outside_plan = []
    inherited_codes = []
    for row in association_rows:
        code = generator.upper_key(row.get("CODIGO"))
        if "|" in code:
            inherited_codes.append(code)
        classification = master.get(code, {})
        if classification and not classification.get("active"):
            dimension = (
                generator.normalized_family_key(row.get("FAMILIA")),
                generator.upper_key(row.get("SISTEMA")), generator.upper_key(row.get("COMPONENTE")),
            )
            if dimension in active_plan:
                inactive_included += 1
            else:
                inactive_outside_plan.append((code, dimension))
    assert not inactive_outside_plan, f"Codigos inactivos fuera de plan incluidos: {inactive_outside_plan[:10]}"
    assert not inherited_codes, f"Se detectaron codigos agrupados/heredados: {inherited_codes[:10]}"

    formula_errors = []
    for ws_check in [wb[name] for name in required_sheets | {"Metodologia"}]:
        for row in ws_check.iter_rows():
            for cell in row:
                value = cell.value
                if isinstance(value, str) and any(token in value for token in ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A")):
                    formula_errors.append(f"{ws_check.title}!{cell.coordinate}={value}")
                    if len(formula_errors) >= 20:
                        break
            if len(formula_errors) >= 20:
                break
        if len(formula_errors) >= 20:
            break
    assert not formula_errors, f"Errores de formula/texto: {formula_errors}"

    print(f"OK|preventivos={preventive_rows}|inactivos_plan={inactive_included}|radiador_500={radiator_500}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
