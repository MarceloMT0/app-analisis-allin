from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook


EXPECTED = {
    "Flota": "tblOutFlota",
    "Resumen Preventivos": "tblPrevResumen",
    "Seguimiento Padron": "tblPrevProximoDetalle",
    "Seguimiento Familia": "tblPrevFamilia",
    "Historial Preventivos": "tblPrevEventos",
    "Detalle Preventivos": "tblPrevDetalle",
    "Pendientes Verificacion": "tblPrevPendientes",
}

START_ROWS = {"Resumen Preventivos": 10}

LAST_CHANGE_HEADERS = {
    "FECHA_ULTIMO_CAMBIO", "OT_ULTIMO_CAMBIO", "CODIGO_ULTIMO_CAMBIO",
    "CONDICION_ULTIMO_CAMBIO", "RESOLUCION_ULTIMO_CAMBIO", "KM_ULTIMO_CAMBIO",
    "KM_DESDE_ULTIMO_CAMBIO", "FRECUENCIA_EVALUADA", "FUENTE_FRECUENCIA",
    "VIDA_PROYECTADA_MP_PCT", "RECOMENDACION_CAMBIO",
}

GREASE_SUMMARY_HEADERS = {
    "FECHA_ANCLA_ENGRASE", "OT_ANCLA_ENGRASE", "KM_ANCLA_ENGRASE",
    "FUENTE_ANCLA_ENGRASE", "ESTADO_EVIDENCIA_ENGRASE", "OBSERVACION_ENGRASE_ERP",
}

GREASE_VISIBLE_ORDER = [
    "FRECUENCIA_ENGRASE_KM", "KM_RESTANTE_ENGRASE", "ESTADO_ENGRASE",
    "FECHA_ANCLA_ENGRASE", "FUENTE_ANCLA_ENGRASE", "ALERTA",
]

ALLOWED_PENDING_TYPES = {
    "PLAN_PENDIENTE_CODIGO", "PREVENTIVO_NO_VERIFICABLE", "FAMILIA_SIN_PLAN_MP",
    "MP_SIN_PAQUETE_COMPONENTES", "FAMILIA_SIN_PLAN_ENGRASE",
}


def rows_as_dicts(ws, start_row: int):
    row_iter = ws.iter_rows(min_row=start_row, values_only=True)
    headers = [str(value or "") for value in next(row_iter)]
    for values in row_iter:
        values = list(values)
        if any(value not in (None, "") for value in values):
            yield dict(zip(headers, values))


def bucket(value: object) -> str:
    text = str(value or "").strip()
    upper = text.upper()
    if upper.startswith("CONFIRMADO POR OT"):
        return "Confirmado por OT"
    if upper.startswith("ESTIMADO POR FECHA EXACTA"):
        return "Estimado fecha exacta"
    if upper.startswith("ESTIMADO POR FECHA"):
        return "Estimado ventana"
    if "NO VERIFICABLE" in upper or "SIN EVIDENCIA" in upper:
        return "No verificable"
    return text or "(vacio)"


def main(path: Path) -> int:
    wb = load_workbook(path, read_only=True, data_only=False)
    errors = []
    data = {}
    try:
        for sheet_name, table_name in EXPECTED.items():
            if sheet_name not in wb.sheetnames:
                errors.append(f"Falta hoja {sheet_name}")
                continue
            ws = wb[sheet_name]
            rows = list(rows_as_dicts(ws, START_ROWS.get(sheet_name, 1 if sheet_name == "Flota" else 5)))
            data[sheet_name] = rows
            print(f"TABLA|{table_name}|FILAS={len(rows)}")

        summary = data.get("Resumen Preventivos", [])
        flota = data.get("Flota", [])
        tracking = data.get("Seguimiento Padron", [])
        events = data.get("Historial Preventivos", [])
        detail = data.get("Detalle Preventivos", [])
        pending = data.get("Pendientes Verificacion", [])

        if len(summary) != len(flota):
            errors.append(f"Resumen tiene {len(summary)} padrones y Flota tiene {len(flota)}")

        summary_headers = set(summary[0]) if summary else set()
        missing_grease_headers = sorted(GREASE_SUMMARY_HEADERS - summary_headers)
        if missing_grease_headers:
            errors.append("Faltan columnas de evidencia de engrase: " + ", ".join(missing_grease_headers))

        if "Resumen Preventivos" in wb.sheetnames:
            header_order = [str(cell.value or "") for cell in wb["Resumen Preventivos"][10]]
            visible_positions = [header_order.index(name) for name in GREASE_VISIBLE_ORDER if name in header_order]
            if len(visible_positions) != len(GREASE_VISIBLE_ORDER) or visible_positions != sorted(visible_positions):
                errors.append(
                    "Orden visible de engrase invalido; se espera frecuencia, restante, estado, fecha, fuente y alerta"
                )

        allowed_grease_sources = {"", "Incluido en MP", "Probable por salida ERP"}
        for row in summary:
            padron = str(row.get("PADRON") or "").strip()
            source = str(row.get("FUENTE_ANCLA_ENGRASE") or "").strip()
            evidence = str(row.get("ESTADO_EVIDENCIA_ENGRASE") or "").strip()
            if source not in allowed_grease_sources:
                errors.append(f"Fuente de engrase inesperada para {padron}: {source}")
                break
            if source == "Probable por salida ERP":
                if not row.get("FECHA_ANCLA_ENGRASE") or not row.get("OT_ANCLA_ENGRASE") or not row.get("KM_ANCLA_ENGRASE"):
                    errors.append(f"Engrase ERP sin fecha, OT o km para {padron}")
                    break
                if evidence != "Engrase probable por ERP":
                    errors.append(f"Evidencia de engrase ERP incoherente para {padron}: {evidence}")
                    break
            frequency = row.get("FRECUENCIA_ENGRASE_KM")
            current_km = row.get("KM_ACTUAL")
            anchor_km = row.get("KM_ANCLA_ENGRASE")
            remaining = row.get("KM_RESTANTE_ENGRASE")
            if all(value not in (None, "") for value in (frequency, current_km, anchor_km, remaining)):
                expected_remaining = float(frequency) - (float(current_km) - float(anchor_km))
                if abs(float(remaining) - expected_remaining) > 0.01:
                    errors.append(
                        f"Km restante de engrase incoherente para {padron}: {remaining} / {expected_remaining}"
                    )
                    break

        tracking_headers = set(tracking[0]) if tracking else set()
        missing_headers = sorted(LAST_CHANGE_HEADERS - tracking_headers)
        if missing_headers:
            errors.append("Faltan columnas de ultimo cambio: " + ", ".join(missing_headers))
        event_ids = [row.get("ID_PREVENTIVO") for row in events]
        if len(event_ids) != len(set(event_ids)):
            errors.append("Hay ID_PREVENTIVO duplicados")

        event_states = Counter(str(row.get("ESTADO_VERIFICACION") or "") for row in events)
        evidence = Counter(bucket(row.get("FUENTE_VERIFICACION")) for row in events)
        results = Counter(str(row.get("RESULTADO") or "") for row in detail)
        pending_types = Counter(str(row.get("TIPO") or "") for row in pending)
        print("EVENTOS_ESTADO|" + "|".join(f"{key}={value}" for key, value in event_states.most_common()))
        print("EVIDENCIA|" + "|".join(f"{key}={value}" for key, value in evidence.most_common()))
        print("DETALLE_RESULTADO|" + "|".join(f"{key}={value}" for key, value in results.most_common()))
        print("PENDIENTES_TIPO|" + "|".join(f"{key}={value}" for key, value in pending_types.most_common()))

        unknown_pending = sorted(set(pending_types) - ALLOWED_PENDING_TYPES)
        if unknown_pending:
            errors.append("Tipos de pendiente no permitidos: " + ", ".join(unknown_pending))

        active_padrones = {
            str(row.get("PADRON") or "").strip()
            for row in flota
            if str(row.get("STATUS") or "").strip().upper() == "OPERATIVO"
        }
        active_families = {
            str(row.get("FAMILIA_BUS") or "").strip().upper()
            for row in flota
            if str(row.get("PADRON") or "").strip() in active_padrones
        }
        for row in pending:
            padron = str(row.get("PADRON") or "").strip()
            family = str(row.get("FAMILIA_BUS") or "").strip().upper()
            if padron and padron not in active_padrones:
                errors.append(f"Pendiente para padron no operativo: {padron}")
                break
            if not padron and family and family not in active_families:
                errors.append(f"Pendiente general para familia sin buses operativos: {family}")
                break

        seen_tracking = set()
        for row in tracking:
            tracking_key = (
                str(row.get("PADRON") or ""), str(row.get("SIGUIENTE_MP") or ""),
                str(row.get("CODIGO_PLAN") or ""), str(row.get("COMPONENTE") or ""),
            )
            if tracking_key in seen_tracking:
                errors.append("Fila duplicada en Seguimiento Padron: " + " | ".join(tracking_key))
                break
            seen_tracking.add(tracking_key)

            pct = row.get("VIDA_PROYECTADA_MP_PCT")
            recommendation = str(row.get("RECOMENDACION_CAMBIO") or "")
            if pct not in (None, ""):
                pct_value = float(pct)
                expected_recommendation = (
                    "Corresponde cambiar" if pct_value >= 75 else
                    "Revisar necesidad" if pct_value >= 50 else
                    "Cambio reciente"
                )
                if recommendation != expected_recommendation:
                    errors.append(
                        f"Recomendacion incoherente para {tracking_key}: {pct_value} / {recommendation}"
                    )
                    break
            elif recommendation != "Sin evidencia; mantener plan":
                errors.append(f"Fila sin porcentaje y recomendacion inesperada para {tracking_key}: {recommendation}")
                break

        known_events = set(event_ids)
        orphan_details = sum(1 for row in detail if row.get("ID_PREVENTIVO") not in known_events)
        if orphan_details:
            errors.append(f"Hay {orphan_details} detalles sin evento padre")
        for row in events:
            pct = row.get("CUMPLIMIENTO_PCT")
            if pct not in (None, "") and not 0 <= float(pct) <= 100:
                errors.append(f"Cumplimiento fuera de rango en {row.get('ID_PREVENTIVO')}: {pct}")
                break

        formula_errors = sum(
            1
            for rows in data.values()
            for row in rows
            for value in row.values()
            if isinstance(value, str) and value.startswith("#")
        )
        if formula_errors:
            errors.append(f"Se encontraron {formula_errors} valores de error")

        if errors:
            for error in errors:
                print(f"ERROR|{error}")
            return 1
        print("VALIDACION|OK")
        return 0
    finally:
        wb.close()


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("Seguimiento Preventivos.xlsm")
    raise SystemExit(main(target))
