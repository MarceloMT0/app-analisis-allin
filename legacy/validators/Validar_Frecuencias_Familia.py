from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook


def norm(value) -> str:
    return str(value or "").strip().upper()


def sheet_rows(workbook, sheet_name: str, first_header: str | None = None):
    sheet = workbook[sheet_name]
    iterator = sheet.iter_rows(values_only=True)
    headers = None
    for values in iterator:
        candidate = [norm(value) for value in values]
        if first_header is None or norm(first_header) in candidate:
            headers = candidate
            break
    if headers is None:
        raise AssertionError(f"No se encontro encabezado {first_header} en {sheet_name}.")
    for values in iterator:
        yield dict(zip(headers, values))


def main() -> None:
    path = Path(sys.argv[1])
    analysis_path = Path(sys.argv[2]) if len(sys.argv) > 2 else path
    workbook = load_workbook(path, read_only=True, data_only=False)
    analysis_workbook = workbook if analysis_path == path else load_workbook(analysis_path, read_only=True, data_only=False)

    validations = list(sheet_rows(workbook, "Validaciones", "Archivo"))
    plan_validation = next(
        (row for row in validations if norm(row.get("ARCHIVO")) == "BD_PLAN_COMPONENTES_FAMILIA.XLSX"),
        None,
    )
    if not plan_validation or norm(plan_validation.get("ESTADO")) != "OK":
        raise AssertionError(f"La base 08 no cargo correctamente: {plan_validation}")

    events = list(sheet_rows(analysis_workbook, "Eventos Cambio")) if "Eventos Cambio" in analysis_workbook.sheetnames else []
    tracking = list(sheet_rows(workbook, "Seguimiento Vencimiento"))
    source_counts = Counter(norm(row.get("FUENTE_FRECUENCIA_CODIGO")) for row in events)
    exact_examples = [row for row in events if norm(row.get("FUENTE_FRECUENCIA_CODIGO")) == "PLAN FAMILIAR POR CODIGO"][:10]
    component_examples = [row for row in events if norm(row.get("FUENTE_FRECUENCIA_CODIGO")) == "PLAN FAMILIAR POR COMPONENTE UNIFORME"][:10]
    variable_fallback = [
        row for row in events
        if norm(row.get("CODIGO_PRODUCTO")) == "0108.0012.N"
        and norm(row.get("FUENTE_FRECUENCIA_CODIGO")) == "FRECUENCIA OFICIAL DEL CODIGO"
    ][:10]
    repaired_plan = [
        row for row in tracking
        if norm(row.get("CONDICION_INSTALADA")) == "REPARADO"
        and "PLAN FAMILIAR" in norm(row.get("FUENTE_VIDA"))
    ][:10]
    repaired_historical = [
        row for row in tracking
        if norm(row.get("CONDICION_INSTALADA")) == "REPARADO"
        and norm(row.get("FUENTE_VIDA")).startswith("HISTORICO REPARADO")
    ][:10]
    hidrolina_tracking = [
        row for row in tracking
        if norm(row.get("FAMILIA_BUS")) == "VW 17210 WEICHAI"
        and norm(row.get("CODIGO_ULTIMO_CAMBIO")) == "0110.0007.N"
    ]

    if events and not exact_examples:
        raise AssertionError("No se generaron eventos con frecuencia exacta del plan familiar.")
    if not hidrolina_tracking or any(float(row.get("FRECUENCIA_KM") or 0) != 100000 for row in hidrolina_tracking):
        raise AssertionError(f"La hidrolina no llego a la ficha con 100000 km: {hidrolina_tracking[:5]}")
    if events and source_counts["DOBLE SALIDA, REVISAR"] and any(
        row.get("FRECUENCIA_CODIGO") not in {None, ""}
        for row in events if norm(row.get("FUENTE_FRECUENCIA_CODIGO")) == "DOBLE SALIDA, REVISAR"
    ):
        raise AssertionError("Una doble salida recibio frecuencia numerica.")

    errors = []
    formula_sheets = [(workbook, "Validaciones"), (workbook, "Seguimiento Vencimiento")]
    if "Eventos Cambio" in analysis_workbook.sheetnames:
        formula_sheets.append((analysis_workbook, "Eventos Cambio"))
    for source_workbook, sheet_name in formula_sheets:
        sheet = source_workbook[sheet_name]
        for row in sheet.iter_rows(values_only=False):
            for cell in row:
                if cell.data_type == "e" or (isinstance(cell.value, str) and cell.value.startswith(("#REF!", "#DIV/0!", "#VALUE!", "#NAME?"))):
                    errors.append(f"{sheet_name}!{cell.coordinate}:{cell.value}")
                    if len(errors) >= 20:
                        break
            if len(errors) >= 20:
                break
    if errors:
        raise AssertionError(f"Errores de formula: {errors}")

    def compact(row):
        keys = [
            "PADRON", "FAMILIA_BUS", "CODIGO_PRODUCTO", "COMPONENTE", "CONDICION_INSTALADA",
            "FRECUENCIA_CODIGO", "FUENTE_FRECUENCIA_CODIGO", "FRECUENCIA_KM", "VIDA_REFERENCIA_KM", "FUENTE_VIDA",
        ]
        return {key: row.get(key) for key in keys if key in row}

    print(json.dumps({
        "plan_validation": plan_validation,
        "event_rows": len(events),
        "tracking_rows": len(tracking),
        "source_counts": source_counts,
        "exact_examples": [compact(row) for row in exact_examples],
        "component_examples": [compact(row) for row in component_examples],
        "variable_fallback": [compact(row) for row in variable_fallback],
        "repaired_plan": [compact(row) for row in repaired_plan],
        "repaired_historical": [compact(row) for row in repaired_historical],
        "hidrolina_tracking": [compact(row) for row in hidrolina_tracking[:10]],
        "formula_errors": 0,
    }, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
