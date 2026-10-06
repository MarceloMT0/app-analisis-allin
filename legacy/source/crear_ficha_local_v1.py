from __future__ import annotations

import math
import hashlib
import json
import os
import pickle
import posixpath
import re
import time
import zipfile
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime, date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from statistics import median
from typing import Any
from xml.etree import ElementTree as ET

from openpyxl import Workbook, load_workbook
from openpyxl.utils.cell import range_boundaries
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.workbook.defined_name import DefinedName

try:
    import pandas as pd
except Exception:  # pragma: no cover - fallback for machines without pandas
    pd = None


ROOT = Path(__file__).resolve().parents[2]
ALLINGROUP_ROOT = ROOT.parent
BASE = Path(os.environ.get("ALLIN_BASE_PATH", ALLINGROUP_ROOT / "Bases Allin"))
OUT = Path(os.environ.get("ALLIN_OUTPUT_XLSX", ROOT / "Ficha Allin Local V1 limpia.xlsx"))
TRACE = Path(os.environ.get("ALLIN_TRACE_PATH", ROOT / "Sistema_Allin" / "Logs" / "local_builder_trace.log"))
CACHE_DIR = Path(os.environ.get("ALLIN_CACHE_DIR", ROOT / "Sistema_Allin" / "Cache" / "fuentes"))
CACHE_SCHEMA_VERSION = "fuentes-v1"

VALID_BUILD_SCOPES = {"COMPLETO", "FICHA", "ANALISIS", "PREVENTIVOS", "PROYECCION"}
BUILD_SCOPE = os.environ.get("ALLIN_BUILD_SCOPE", "COMPLETO").strip().upper()
if BUILD_SCOPE not in VALID_BUILD_SCOPES:
    raise ValueError(f"ALLIN_BUILD_SCOPE invalido: {BUILD_SCOPE}")

# Registro explicito de dependencias. Los nombres representan productos de
# calculo, no hojas; un producto comun se construye una sola vez por ejecucion.
MODE_PIPELINES = {
    "ANALISIS": {
        "flota", "salidas_netas", "fact_comun", "historial", "life_references",
        "salidas_repetidas", "analisis_general", "analisis_componentes", "v5_caches",
    },
    "FICHA": {
        "flota", "preventivo", "salidas_netas", "fact_comun", "historial",
        "life_references", "seguimiento_componentes", "ficha_catalogo", "overhaul",
    },
    "PREVENTIVOS": {
        "flota", "preventivo", "salidas_netas", "eventos_cambio", "historial",
        "life_references", "seguimiento_preventivo",
    },
    "PROYECCION": {
        "flota", "preventivo", "salidas_netas", "fact_comun", "proyeccion",
    },
}
MODE_PIPELINES["COMPLETO"] = set().union(*MODE_PIPELINES.values()) | {"fact_outputs"}

MODE_SOURCES = {
    "ANALISIS": {"Flota", "Kilometraje", "Salidas", "Maestro", "PlanComponentes", "Parametros"},
    "FICHA": {
        "Flota", "Kilometraje", "Salidas", "Maestro", "PlanComponentes", "PlanSecuencia",
        "PlanEspeciales", "PlanEngrase", "Overhaul", "HistoricoPreventivo", "Parametros",
    },
    "PREVENTIVOS": {
        "Flota", "Kilometraje", "Salidas", "Maestro", "PlanComponentes", "PlanSecuencia",
        "PlanEspeciales", "PlanEngrase", "HistoricoPreventivo", "Parametros",
    },
    "PROYECCION": {
        "Flota", "Kilometraje", "Salidas", "Maestro", "PlanComponentes", "PlanSecuencia",
        "PlanEspeciales", "PlanEngrase", "HistoricoPreventivo", "Parametros",
    },
}

TXT_SIN_PLAN = "Sin plan de mantenimiento"
TXT_SIN_FRECUENCIA = "Sin frecuencia"
TXT_SIN_REGISTRO = "Sin registro"
TXT_SIN_REFERENCIA = "Sin referencia"
TXT_PENDIENTE = "Pendiente por clasificar"
STATUS_OPERATIVO = "OPERATIVO"


SOURCES = [
    ("Flota", "BD_Flota_Allin.xlsx", "tblBDFlotaAllin", ["PADRON", "PLACA", "STATUS", "FAMILIA_BUS"]),
    ("Kilometraje", "BD_Kilometraje_Allin.xlsx", "tblBDKilometrajeAllin", ["FECHA", "PADRON", "RECORRIDO"]),
    ("Salidas", "BD_SalidasERP.xlsx", "tblBDSalidasERP", ["Fecha Movimiento", "Orden Mantenimiento", "Codigo Producto", "Descripcion", "Cantidad", "Padron"]),
    ("Maestro", "BD_Maestro_Componentes.xlsx", "tblBDMaestroComponentes", ["Codigo Producto", "Componente Controlado", "Sistema", "Frecuencia Km", "Cantidad Minima Cambio", "Activo en Ficha", "GrupoComponente", "EXPANDE_GRUPO"]),
    ("PlanComponentes", "BD_Plan_Componentes_Familia.xlsx", "tblDetalleComponentesMP", ["FAMILIA", "CODIGO_PRODUCTO", "TIPOS_ACTIVIDAD", "ACTIVO_PLAN", "FRECUENCIA_KM"]),
    ("PlanSecuencia", "BD_Plan_Componentes_Familia.xlsx", "tblSecuenciaMPFamilia", ["FAMILIA", "MP_ACTUAL", "MP_SIGUIENTE_BASE", "INTERVALO_KM", "ACTIVO"]),
    ("PlanEspeciales", "BD_Plan_Componentes_Familia.xlsx", "tblEspecialesMPFamilia", ["FAMILIA", "MP_BASE", "MP_ESPECIAL", "KM_HITO_ESPECIAL", "MULTIPLO_REPETICION_KM", "TOLERANCIA_KM", "ACTIVO"]),
    ("PlanEngrase", "BD_Plan_Componentes_Familia.xlsx", "tblPlanEngraseFamilia", ["FAMILIA", "FRECUENCIA_KM", "ACTIVO"]),
    ("Overhaul", "BD_Overhaul_Allin.xlsx", "tblBDOverhaulAllin", ["TIPO_OVH", "OT", "PADRON", "FECHA_INGRESO", "FECHA_OPERATIVO", "TRABAJO_REALIZADO", "ESTADO"]),
    ("HistoricoPreventivo", "BD_Historico_Preventivo_Allin.xlsx", "tblBDHistoricoPreventivoAllin", ["PADRON", "FECHA_PREVENTIVO", "TIPO_PREVENTIVO"]),
    ("Parametros", "Parametros.xlsx", "tblParametros", ["Parametro", "Valor", "Tipo"]),
]
MODE_SOURCES["COMPLETO"] = {alias for alias, *_rest in SOURCES}
PROFILE_OUTPUT_SHEETS = {
    "FICHA": {"Flota", "Preventivo", "Salidas", "Seguimiento Vencimiento", "Pendientes de Clasificar", "Overhaul", "Ficha Comp Catalogo", "Control Actualizacion"},
    "ANALISIS": {"Ana Dim Filtros", "Ana Dim Componentes", "Ana Dim Padrones", "AC Component Catalogo", "Cache AG Kpi Dia", "Cache AC Detalle", "Cache AC Alertas", "Cache AC Desempeno", "Cache AC Intervalos Vida", "Ana Alertas", "SR Casos", "SR Calidad", "SR Parametros", "SR Vista Casos", "SR Vista Detalle", "SR Listas", "Control Actualizacion"},
    "PREVENTIVOS": {"Flota", "Preventivo", "Resumen Preventivos", "Seguimiento Padron", "Seguimiento Familia", "Historial Preventivos", "Detalle Preventivos", "Pendientes Verificacion", "Control Actualizacion"},
    "PROYECCION": {"PR Asociaciones", "Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados", "Demanda Historica", "Calidad y Exclusiones", "Metodologia", "Control Actualizacion"},
}

SOURCE_COLUMNS = {
    "Flota": ["PADRON", "PLACA", "STATUS", "FAMILIA_BUS", "MARCA_UNIDAD", "ANIO_FABRICACION", "COMBUSTIBLE"],
    "Kilometraje": ["FECHA", "PADRON", "RECORRIDO"],
    "Salidas": ["Fecha Movimiento", "Orden Mantenimiento", "Codigo Producto", "Descripcion", "Unidad Medida", "Cantidad", "Padron", "Descripcion Formulario", "Razon Mantenimiento"],
    "Maestro": ["Codigo Producto", "Descripcion ERP", "Componente Controlado", "Sistema", "Frecuencia Km", "Cantidad Minima Cambio", "Precio Referencial", "Moneda", "Activo en Ficha", "GrupoComponente", "EXPANDE_GRUPO"],
    "PlanComponentes": ["FAMILIA", "CODIGO_PRODUCTO", "DESCRIPCION_ERP", "MP_APLICA", "ACTIVIDADES", "TIPOS_ACTIVIDAD", "CANTIDAD", "CANTIDAD_POR_MP", "UNIDAD", "ACTIVO_PLAN", "FRECUENCIA_KM", "OBSERVACION_FRECUENCIA"],
    "PlanSecuencia": ["FAMILIA", "MP_ACTUAL", "MP_SIGUIENTE_BASE", "INTERVALO_KM", "ACTIVO", "OBSERVACION"],
    "PlanEspeciales": ["FAMILIA", "MP_BASE", "MP_ESPECIAL", "KM_HITO_ESPECIAL", "MULTIPLO_REPETICION_KM", "TOLERANCIA_KM", "ACTIVO", "OBSERVACION"],
    "PlanEngrase": ["FAMILIA", "FRECUENCIA_KM", "ACTIVO", "OBSERVACION"],
    "Overhaul": ["TIPO_OVH", "OT", "PADRON", "FECHA_INGRESO", "FECHA_OPERATIVO", "TRABAJO_REALIZADO", "LUGAR", "ESTADO", "OBSERVACION"],
    "HistoricoPreventivo": ["PADRON", "FECHA_PREVENTIVO", "TIPO_PREVENTIVO", "OT", "OBSERVACION"],
    "Parametros": ["Parametro", "Valor", "Tipo"],
}

PREVENTIVO_HEADERS = [
    "PADRON", "FAMILIA_BUS", "KM_TOTAL", "KM_CICLO", "MP_ESPERADO", "ORDEN_MP_ESPERADO",
    "FRECUENCIA_MP_ESPERADO", "KM_RESTANTE_MP", "ULTIMO_MP", "ORDEN_ULTIMO_MP",
    "FECHA_ULTIMO_MP", "ESTADO", "ALERTA", "PROMEDIO_DIARIO_USADO", "FUENTE_PROMEDIO_DIARIO",
    "DIAS_ESTIMADOS_MP", "FECHA_ESTIMADA_MP", "KM_ULTIMO_MP", "FECHA_KM_ULTIMO_MP",
    "FUENTE_KM_ULTIMO_MP", "INTERVALO_SIGUIENTE_MP", "KM_DESDE_ULTIMO_MP", "KM_OBJETIVO_MP",
    "FECHA_CRUCE_MP", "FUENTE_DESFASE_MP",
]

EVENTOS_CAMBIO_HEADERS = [
    "FECHA", "OT", "PADRON", "CODIGO_PRODUCTO", "DESCRIPCION", "CANTIDAD",
    "COMPONENTE", "SISTEMA", "GRUPO_COMPONENTE", "KM_EVENTO",
    "CONDICION_INSTALADA", "FRECUENCIA_CODIGO", "FUENTE_FRECUENCIA_CODIGO",
    "CONDICION_HISTORICA", "TIPO_RESOLUCION_EVENTO",
]

HISTORIAL_INTERVALOS_HEADERS = [
    "PADRON", "COMPONENTE", "SISTEMA", "FECHA_ANTERIOR", "KM_ANTERIOR",
    "FECHA_ACTUAL", "KM_ACTUAL", "INTERVALO_KM", "FRECUENCIA_KM",
    "ESTADO_INTERVALO", "USAR_EN_PROMEDIO", "CODIGO_INSTALADO",
    "CONDICION_INSTALADA",
]

PREV_RESUMEN_HEADERS = [
    "PADRON", "FAMILIA_BUS", "STATUS", "KM_ACTUAL", "FECHA_ULTIMO_KM", "ULTIMO_MP",
    "FECHA_ULTIMO_MP", "OT_ULTIMO_MP", "KM_ULTIMO_MP", "VERIFICACION_ULTIMO_MP",
    "ESPERADOS", "CAMBIADOS", "PARCIALES", "NO_CAMBIADOS", "ADICIONALES",
    "CUMPLIMIENTO_PCT", "SIGUIENTE_MP", "KM_OBJETIVO_MP", "KM_RESTANTE_MP",
    "DIAS_PARA_ATRASO", "FECHA_OBJETIVO_CRUCE", "ESTADO_MP", "FRECUENCIA_ENGRASE_KM",
    "KM_RESTANTE_ENGRASE", "ESTADO_ENGRASE", "FECHA_ANCLA_ENGRASE",
    "OT_ANCLA_ENGRASE", "KM_ANCLA_ENGRASE", "FUENTE_ANCLA_ENGRASE", "ALERTA",
    "ESTADO_EVIDENCIA_ENGRASE", "OBSERVACION_ENGRASE_ERP",
]

PREV_EVENTOS_HEADERS = [
    "ID_PREVENTIVO", "PADRON", "FAMILIA_BUS", "MP", "FECHA_PREVENTIVO", "OT",
    "KM_PREVENTIVO", "FUENTE_KM", "FUENTE_VERIFICACION", "NIVEL_CONFIANZA",
    "ESPERADOS", "CAMBIADOS", "PARCIALES", "NO_CAMBIADOS", "ADICIONALES",
    "CUMPLIMIENTO_PCT", "ESTADO_VERIFICACION", "OBSERVACION",
]

PREV_DETALLE_HEADERS = [
    "ID_PREVENTIVO", "PADRON", "FAMILIA_BUS", "MP", "FECHA_PREVENTIVO", "OT",
    "SISTEMA", "COMPONENTE", "CODIGO_PLAN", "DESCRIPCION_PLAN", "ACTIVIDAD",
    "CANTIDAD_ESPERADA", "UNIDAD_PLAN", "CODIGO_ENTREGADO", "DESCRIPCION_ENTREGADA",
    "CANTIDAD_REAL", "UNIDAD_REAL", "RESULTADO", "FUENTE_VERIFICACION", "OBSERVACION",
]

PREV_PROXIMO_HEADERS = [
    "PADRON", "FAMILIA_BUS", "SIGUIENTE_MP", "KM_ACTUAL", "KM_OBJETIVO_MP",
    "KM_RESTANTE_MP", "DIAS_PARA_ATRASO", "FECHA_OBJETIVO_CRUCE", "ESTADO_MP",
    "SISTEMA", "COMPONENTE", "CODIGO_PLAN", "DESCRIPCION_PLAN", "ACTIVIDAD",
    "CANTIDAD", "UNIDAD", "ACTIVO_EN_FICHA", "OBSERVACION",
    "FECHA_ULTIMO_CAMBIO", "OT_ULTIMO_CAMBIO", "CODIGO_ULTIMO_CAMBIO",
    "CONDICION_ULTIMO_CAMBIO", "RESOLUCION_ULTIMO_CAMBIO", "KM_ULTIMO_CAMBIO",
    "KM_DESDE_ULTIMO_CAMBIO", "FRECUENCIA_EVALUADA", "FUENTE_FRECUENCIA",
    "VIDA_PROYECTADA_MP_PCT", "RECOMENDACION_CAMBIO",
]

PREV_FAMILIA_HEADERS = [
    "FAMILIA_BUS", "BUSES", "OPERATIVOS", "AL_DIA", "PROXIMOS", "VENCIDOS",
    "REVISAR", "SIN_PLAN_O_REGISTRO", "PREVENTIVOS_EVALUADOS", "CUMPLIMIENTO_PROMEDIO_PCT",
    "PENDIENTES_VERIFICACION", "REPUESTO_MAS_OMITIDO", "OMISIONES",
]

PREV_PENDIENTES_HEADERS = [
    "TIPO", "PADRON", "FAMILIA_BUS", "MP", "FECHA", "OT", "DETALLE", "ACCION_SUGERIDA",
]

NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NS_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def trace(logs: list[list[Any]], proceso: str, estado: str, segundos: float, detalle: str = "") -> None:
    row = [now_text(), proceso, estado, round(segundos, 3), detalle]
    logs.append(row)
    TRACE.parent.mkdir(parents=True, exist_ok=True)
    with TRACE.open("a", encoding="utf-8") as f:
        f.write("\t".join(map(str, row)) + "\n")


def key(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, int):
        return str(v)
    return str(v).strip()


def upper_key(v: Any) -> str:
    return key(v).upper()


def normalized_family_key(v: Any) -> str:
    """Clave tecnica: ignora mayusculas y espacios repetidos sin alterar el texto visible."""
    return " ".join(upper_key(v).split())


def num(v: Any, default: float = 0.0) -> float:
    if v is None or v == "":
        return default
    if isinstance(v, (int, float)):
        return float(v)
    text = str(v).replace("%", "").replace(",", ".").strip()
    try:
        val = float(text)
    except ValueError:
        return default
    if "%" in str(v):
        val /= 100.0
    return val


def as_date(v: Any) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)):
        return datetime.fromordinal(datetime(1899, 12, 30).toordinal() + int(v)).date()
    return datetime.fromisoformat(str(v)[:10]).date()


def date_text(v: Any) -> str:
    d = as_date(v)
    return "" if d is None else d.strftime("%Y-%m-%d")


def is_active(v: Any) -> bool:
    return upper_key(v) not in {"NO", "FALSE", "0", "INACTIVO"}


def _xlsx_part(base_part: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    return posixpath.normpath(posixpath.join(posixpath.dirname(base_part), target))


def find_table_location(path: Path, table_name: str) -> tuple[str, str]:
    with zipfile.ZipFile(path) as zf:
        workbook = ET.fromstring(zf.read("xl/workbook.xml"))
        workbook_rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rid_to_target = {
            rel.attrib["Id"]: _xlsx_part("xl/workbook.xml", rel.attrib["Target"])
            for rel in workbook_rels
        }
        sheets = []
        for sheet in workbook.findall(f".//{NS_MAIN}sheet"):
            rid = sheet.attrib.get(f"{NS_REL}id")
            target = rid_to_target.get(rid)
            if target:
                sheets.append((sheet.attrib["name"], target))

        for sheet_name, sheet_part in sheets:
            rels_part = posixpath.join(posixpath.dirname(sheet_part), "_rels", posixpath.basename(sheet_part) + ".rels")
            if rels_part not in zf.namelist():
                continue
            sheet_rels = ET.fromstring(zf.read(rels_part))
            for rel in sheet_rels.findall(f"{NS_PKG_REL}Relationship"):
                if "/table" not in rel.attrib.get("Type", ""):
                    continue
                table_part = _xlsx_part(sheet_part, rel.attrib["Target"])
                table_xml = ET.fromstring(zf.read(table_part))
                display_name = table_xml.attrib.get("displayName") or table_xml.attrib.get("name")
                if display_name == table_name:
                    return sheet_name, table_xml.attrib["ref"]
    raise RuntimeError(f"No se encontro la tabla {table_name} en {path.name}")


def load_excel_table(file_name: str, table_name: str, keep_columns: list[str] | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    path = BASE / file_name
    sheet_name, ref = find_table_location(path, table_name)
    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        ws = wb[sheet_name]
        min_col, min_row, max_col, max_row = range_boundaries(ref)
        row_iter = ws.iter_rows(min_row=min_row, max_row=max_row, min_col=min_col, max_col=max_col, values_only=True)
        headers = [key(v) for v in next(row_iter)]
        if keep_columns:
            wanted = set(keep_columns)
            indexes = [idx for idx, header in enumerate(headers) if header in wanted]
        else:
            indexes = list(range(len(headers)))
        data = []
        selected_headers = [headers[idx] for idx in indexes]
        for row in row_iter:
            data.append({headers[idx]: row[idx] for idx in indexes})
        return data, selected_headers
    finally:
        wb.close()


def _source_cache_signature(path: Path, table_name: str, keep_columns: list[str] | None) -> str:
    stat = path.stat()
    payload = {
        "schema": CACHE_SCHEMA_VERSION,
        "path": str(path.resolve()),
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "table": table_name,
        "columns": keep_columns or [],
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_excel_table_cached(
    alias: str,
    file_name: str,
    table_name: str,
    keep_columns: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str], str]:
    """Reutiliza la lectura normalizada mientras el archivo y la tabla no cambien.

    El cache es descartable y solo contiene valores ya leidos desde las bases. Si
    falta, se corrompe o cambia la firma de la fuente, se reconstruye de forma
    transparente usando el lector Excel habitual.
    """
    if os.environ.get("ALLIN_DISABLE_SOURCE_CACHE") == "1":
        rows, headers = load_excel_table(file_name, table_name, keep_columns)
        return rows, headers, "Excel (cache desactivado)"

    source_path = BASE / file_name
    signature = _source_cache_signature(source_path, table_name, keep_columns)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{alias}_{table_name}")
    cache_path = CACHE_DIR / f"{safe_name}.pickle"
    try:
        with cache_path.open("rb") as stream:
            cached = pickle.load(stream)
        if cached.get("signature") == signature:
            return cached["rows"], cached["headers"], "Cache local"
    except (FileNotFoundError, EOFError, OSError, pickle.PickleError, AttributeError, TypeError, ValueError):
        pass

    rows, headers = load_excel_table(file_name, table_name, keep_columns)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = cache_path.with_suffix(cache_path.suffix + ".tmp")
    try:
        with temp_path.open("wb") as stream:
            pickle.dump({"signature": signature, "headers": headers, "rows": rows}, stream, protocol=pickle.HIGHEST_PROTOCOL)
        temp_path.replace(cache_path)
    except OSError:
        try:
            temp_path.unlink()
        except OSError:
            pass
    return rows, headers, "Excel (cache actualizado)"


def load_sources(
    logs: list[list[Any]], required_aliases: set[str] | None = None
) -> tuple[dict[str, list[dict[str, Any]]], list[list[Any]]]:
    validations = []
    required_aliases = required_aliases or {alias for alias, *_rest in SOURCES}
    # Las claves omitidas siguen disponibles como listas vacias para que los
    # constructores compartidos no necesiten ramas especiales.
    sources = {alias: [] for alias, *_rest in SOURCES}
    for alias, file_name, table_name, required in SOURCES:
        if alias not in required_aliases:
            continue
        t0 = time.perf_counter()
        try:
            rows, headers, load_source = load_excel_table_cached(
                alias, file_name, table_name, SOURCE_COLUMNS.get(alias)
            )
            missing = [c for c in required if c not in headers]
            state = "ERROR" if missing else "OK"
            detail = "Faltan columnas: " + ", ".join(missing) if missing else "OK"
            sources[alias] = rows
            validations.append([file_name, table_name, state, len(rows), detail, " | ".join(headers), now_text()])
            trace(logs, f"Cargar {alias}", state, time.perf_counter() - t0, f"{len(rows)} filas; {load_source}")
        except Exception as exc:
            sources[alias] = []
            validations.append([file_name, table_name, "ERROR", 0, str(exc), "", now_text()])
            trace(logs, f"Cargar {alias}", "ERROR", time.perf_counter() - t0, str(exc))
    return sources, validations


def params_dict(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {upper_key(r.get("Parametro")): r.get("Valor") for r in rows}


def projection_parameters(params: dict[str, Any] | None) -> tuple[int, int, date]:
    """Parametros comunes para estimaciones; conserva valores seguros si faltan."""
    params = params or {}
    window_days = int(num(params.get("VENTANA_PROMEDIO_DIAS"), 60))
    if window_days <= 0:
        window_days = 60
    min_days = int(num(params.get("MIN_DIAS_CON_DATO"), 60))
    if min_days <= 0:
        min_days = 60
    cutoff_raw = params.get("FECHA_CORTE", "HOY")
    if upper_key(cutoff_raw) == "HOY":
        cutoff = date.today()
    else:
        try:
            cutoff = as_date(cutoff_raw) or date.today()
        except (TypeError, ValueError):
            cutoff = date.today()
    return window_days, min_days, cutoff


def round_projection_days(value: float) -> int:
    """Redondeo al entero mas cercano, simetrico tambien para vencidos."""
    return math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5)


def projected_date(last_km_date: Any, km_remaining: Any, daily_average: Any) -> tuple[Any, Any]:
    last_date = as_date(last_km_date)
    remaining = num(km_remaining, float("nan"))
    average = num(daily_average, 0.0)
    if last_date is None or not math.isfinite(remaining) or average <= 0:
        return "", ""
    days = round_projection_days(remaining / average)
    try:
        return days, date_text(last_date + timedelta(days=days))
    except (OverflowError, ValueError):
        # Un promedio residual extremadamente pequeno no debe impedir la
        # actualizacion completa. Se conserva el desfase numerico auditable,
        # pero no se inventa una fecha fuera del rango calendario soportado.
        return days, ""


def build_flota(sources: dict[str, list[dict[str, Any]]], params: dict[str, Any] | None = None) -> tuple[list[list[Any]], dict[str, list[Any]], dict[str, list[tuple[date, float, float]]]]:
    params = params or params_dict(sources.get("Parametros", []))
    window_days, min_days, cutoff = projection_parameters(params)
    km_by_padron: dict[str, list[tuple[date, float, float]]] = defaultdict(list)
    for r in sources["Kilometraje"]:
        p = key(r.get("PADRON"))
        d = as_date(r.get("FECHA"))
        if p and d:
            km_by_padron[p].append((d, num(r.get("RECORRIDO")), 0.0))
    for p, rows in km_by_padron.items():
        rows.sort(key=lambda x: x[0])
        total = 0.0
        acc = []
        for d, rec, _ in rows:
            total += rec
            acc.append((d, rec, total))
        km_by_padron[p] = acc

    avg_by_padron = {}
    estimation_avg_by_padron = {}
    estimation_days_by_padron = {}
    estimation_span_by_padron = {}
    estimation_complete_by_padron = {}
    recent_distance_by_padron = {}
    for p, rows in km_by_padron.items():
        if len(rows) > 1:
            avg_by_padron[p] = sum(r[1] for r in rows[1:]) / (len(rows) - 1)

        eligible_rows = [row for row in rows[1:] if row[0] <= cutoff]
        last_valid_date = eligible_rows[-1][0] if eligible_rows else None
        local_window_start = last_valid_date - timedelta(days=window_days - 1) if last_valid_date else None
        daily_totals = defaultdict(float)
        for d, rec, _total in eligible_rows:  # El primer registro es kilometraje base.
            if local_window_start is not None and local_window_start <= d <= last_valid_date:
                daily_totals[d] += rec
        data_days = len(daily_totals)
        calendar_span = (
            (max(daily_totals) - min(daily_totals)).days + 1
            if daily_totals else 0
        )
        complete_calendar_coverage = data_days == calendar_span
        estimation_days_by_padron[p] = data_days
        estimation_span_by_padron[p] = calendar_span
        estimation_complete_by_padron[p] = complete_calendar_coverage
        recent_distance_by_padron[p] = sum(daily_totals.values())
        if calendar_span >= min_days and complete_calendar_coverage:
            # La fecha proyectada es calendario: se incluyen tambien los dias
            # con registro y recorrido cero. La ventana termina en la ultima
            # lectura real del bus, no en la fecha de corte del reporte.
            estimation_avg_by_padron[p] = sum(daily_totals.values()) / calendar_span

    dataset_last_km_date = max(
        (rows[-1][0] for rows in km_by_padron.values() if rows and rows[-1][0] <= cutoff),
        default=None,
    )
    current_coverage_by_padron = {
        p: bool(rows and dataset_last_km_date is not None and rows[-1][0] <= cutoff
                and (dataset_last_km_date - rows[-1][0]).days <= 7)
        for p, rows in km_by_padron.items()
    }
    estimation_fam_distance = defaultdict(float)
    estimation_fam_days = defaultdict(int)
    for r in sources["Flota"]:
        p = key(r.get("PADRON"))
        fam = key(r.get("FAMILIA_BUS"))
        if (upper_key(r.get("STATUS")) == STATUS_OPERATIVO and p in estimation_avg_by_padron
                and recent_distance_by_padron.get(p, 0) > 0 and current_coverage_by_padron.get(p, False)):
            estimation_fam_distance[fam] += recent_distance_by_padron[p]
            estimation_fam_days[fam] += estimation_span_by_padron[p]

    rows_out = []
    by_padron = {}
    for r in sources["Flota"]:
        p = key(r.get("PADRON"))
        fam = key(r.get("FAMILIA_BUS"))
        km_rows = km_by_padron.get(p, [])
        km_base = km_rows[0][1] if km_rows else 0.0
        km_total = km_rows[-1][2] if km_rows else 0.0
        last_km = date_text(km_rows[-1][0]) if km_rows else ""
        avg = avg_by_padron.get(p)
        # Compatibilidad: PROMEDIO_DIARIO conserva su historico y respaldo familiar.
        if avg is None:
            legacy_fam_values = [
                avg_by_padron.get(key(fr.get("PADRON")))
                for fr in sources["Flota"]
                if key(fr.get("FAMILIA_BUS")) == fam and key(fr.get("PADRON")) in avg_by_padron
            ]
            if legacy_fam_values:
                avg = sum(legacy_fam_values) / len(legacy_fam_values)

        estimation_avg = None
        estimation_source = "Sin estimacion"
        status = upper_key(r.get("STATUS"))
        last_km_date = km_rows[-1][0] if km_rows else None
        has_recent_km = bool(current_coverage_by_padron.get(p, False))
        zero_recent_activity = has_recent_km and recent_distance_by_padron.get(p, 0) <= 0
        if status == STATUS_OPERATIVO and has_recent_km and not zero_recent_activity:
            if p in estimation_avg_by_padron and estimation_avg_by_padron[p] > 0:
                estimation_avg = estimation_avg_by_padron[p]
                estimation_source = f"Bus - {estimation_span_by_padron[p]} dias calendario"
            elif estimation_fam_days[fam]:
                estimation_avg = estimation_fam_distance[fam] / estimation_fam_days[fam]
                estimation_source = f"Familia - {window_days} dias calendario"
        elif status == STATUS_OPERATIVO and zero_recent_activity:
            estimation_source = "Sin recorrido reciente - no usar familia"
        elif status == STATUS_OPERATIVO and estimation_fam_days[fam]:
            estimation_avg = estimation_fam_distance[fam] / estimation_fam_days[fam]
            estimation_source = f"Familia - {window_days} dias calendario"
        row = [
            p, key(r.get("PLACA")), key(r.get("STATUS")), fam,
            key(r.get("MARCA_UNIDAD")), r.get("ANIO_FABRICACION"), key(r.get("COMBUSTIBLE")),
            km_base, km_total, last_km, km_total - km_base, round(avg, 3) if avg is not None else TXT_SIN_REGISTRO,
            round(estimation_avg, 3) if estimation_avg is not None else "",
            estimation_source, estimation_days_by_padron.get(p, 0), window_days,
        ]
        rows_out.append(row)
        by_padron[p] = row
    return rows_out, by_padron, km_by_padron


def normalized_mp(value: Any) -> str:
    return upper_key(value).replace(" ", "")


def mp_order(value: Any) -> int | str:
    match = re.search(r"\d+", normalized_mp(value))
    return int(match.group()) if match else ""


def build_preventive_plan_rules(
    sources: dict[str, list[dict[str, Any]]],
) -> tuple[dict[tuple[str, str], tuple[str, float]], dict[tuple[str, str], list[dict[str, float | str]]]]:
    """Carga la secuencia y los MPs especiales exclusivamente desde la base 08."""
    sequence: dict[tuple[str, str], tuple[str, float]] = {}
    for row in sources.get("PlanSecuencia", []):
        if not is_active(row.get("ACTIVO")):
            continue
        family = normalized_family_key(row.get("FAMILIA"))
        current_mp = normalized_mp(row.get("MP_ACTUAL"))
        next_mp = normalized_mp(row.get("MP_SIGUIENTE_BASE"))
        interval = num(row.get("INTERVALO_KM"))
        if family and current_mp and current_mp != "MP0" and next_mp and next_mp != "MP0" and interval > 0:
            sequence[(family, current_mp)] = (next_mp, interval)

    specials: dict[tuple[str, str], list[dict[str, float | str]]] = defaultdict(list)
    for row in sources.get("PlanEspeciales", []):
        if not is_active(row.get("ACTIVO")):
            continue
        family = normalized_family_key(row.get("FAMILIA"))
        base_mp = normalized_mp(row.get("MP_BASE"))
        special_mp = normalized_mp(row.get("MP_ESPECIAL"))
        if not family or not base_mp or not special_mp:
            continue
        specials[(family, base_mp)].append({
            "mp": special_mp,
            "hit": num(row.get("KM_HITO_ESPECIAL")),
            "multiple": num(row.get("MULTIPLO_REPETICION_KM")),
            "tolerance": num(row.get("TOLERANCIA_KM")),
        })
    for rules in specials.values():
        rules.sort(key=lambda rule: int(mp_order(rule["mp"]) or 0), reverse=True)
    return sequence, specials


def resolve_preventive_special(
    specials: dict[tuple[str, str], list[dict[str, float | str]]],
    family: str,
    base_mp: str,
    target_km: float,
) -> str:
    """Renombra el MP por cercania al hito sin mover el objetivo kilometrico."""
    for rule in specials.get((family, base_mp), []):
        hit = float(rule["hit"])
        multiple = float(rule["multiple"])
        tolerance = float(rule["tolerance"])
        if hit <= 0:
            continue
        if multiple > 0:
            occurrence = max(0, int(round((target_km - hit) / multiple)))
            nominal = hit + occurrence * multiple
        else:
            nominal = hit
        if abs(target_km - nominal) <= tolerance:
            return str(rule["mp"])
    return base_mp


def build_preventivo(
    sources: dict[str, list[dict[str, Any]]],
    flota_rows: list[list[Any]],
    km_by_padron: dict[str, list[tuple[date, float, float]]] | None = None,
    params: dict[str, Any] | None = None,
) -> list[list[Any]]:
    """Calcula solo el siguiente MP, reiniciando el ciclo desde el ultimo MP registrado."""
    params = params or params_dict(sources.get("Parametros", []))
    _window_days, _min_days, cutoff = projection_parameters(params)
    if km_by_padron is None:
        _flota, _flota_by_padron, km_by_padron = build_flota(sources, params)

    sequence, specials = build_preventive_plan_rules(sources)
    planned_families = {family for family, _mp in sequence}

    history_by_padron: dict[str, list[tuple[date, str, str]]] = defaultdict(list)
    for r in sources["HistoricoPreventivo"]:
        p = key(r.get("PADRON"))
        d = as_date(r.get("FECHA_PREVENTIVO"))
        mp = normalized_mp(r.get("TIPO_PREVENTIVO"))
        if not p or d is None or not mp:
            continue
        history_by_padron[p].append((d, mp, key(r.get("OT"))))
    for values in history_by_padron.values():
        values.sort(key=lambda item: item[0])

    out = []
    for f in flota_rows:
        p, fam, km_total = f[0], f[3], float(f[8])
        status = upper_key(f[2])
        last_km_date = f[9]
        daily_average = f[12] if len(f) > 12 else ""
        average_source = f[13] if len(f) > 13 else "Sin estimacion"
        family_key = normalized_family_key(fam)
        empty_technical = ["", "", "", "", "", "", "", ""]
        if family_key not in planned_families:
            out.append([
                p, fam, km_total, 0, TXT_SIN_PLAN, "", "", "", TXT_SIN_REGISTRO, "", "", TXT_SIN_PLAN,
                "No existe un plan preventivo activo para la familia.",
                daily_average, average_source, "", "",
            ] + empty_technical)
            continue

        # MP0 es engrase y no puede desplazar el ultimo MP del ciclo principal.
        principal_history = [item for item in history_by_padron.get(p, []) if item[1] != "MP0"]
        last_date, last_mp, _ot = principal_history[-1] if principal_history else (None, TXT_SIN_REGISTRO, "")
        if last_date is None:
            out.append([
                p, fam, km_total, 0, TXT_SIN_REGISTRO, "", "", "", TXT_SIN_REGISTRO, "", "",
                TXT_SIN_REGISTRO, "No existe un ultimo MP registrado.", daily_average, average_source, "", "",
            ] + empty_technical)
            continue
        next_rule = sequence.get((family_key, last_mp))
        if next_rule is None:
            out.append([
                p, fam, km_total, 0, "", "", "", "", last_mp, "", date_text(last_date), "Revisar",
                f"El ultimo MP {last_mp} no pertenece al plan activo de la familia.",
                daily_average, average_source, "", "",
            ] + empty_technical)
            continue

        base_next_mp, interval = next_rule
        last_order = mp_order(last_mp)
        exp_order = mp_order(base_next_mp)
        exp_mp = base_next_mp
        exp_freq = interval

        alerts = []
        if interval <= 0:
            out.append([
                p, fam, km_total, 0, exp_mp, exp_order, exp_freq, "", last_mp, last_order, date_text(last_date),
                "Revisar", "El intervalo al siguiente MP no es positivo.", daily_average, average_source, "", "",
            ] + empty_technical)
            continue
        if isinstance(exp_order, int) and isinstance(last_order, int) and exp_order > last_order + 1:
            missing_orders = ", ".join(str(x) for x in range(last_order + 1, exp_order))
            alerts.append(f"Secuencia del plan incompleta: despues de {last_mp} sigue {exp_mp}; falta orden {missing_orders}.")
        if (cutoff - last_date).days > 365:
            alerts.append("El ultimo MP registrado tiene mas de 365 dias; revisar vigencia del dato.")

        # Una fecha representa el cierre del dia: en duplicados se conserva el ultimo acumulado diario.
        daily_history: list[tuple[date, float]] = []
        for km_date, _rec, cumulative in km_by_padron.get(p, []):
            if daily_history and daily_history[-1][0] == km_date:
                daily_history[-1] = (km_date, cumulative)
            else:
                daily_history.append((km_date, cumulative))
        km_dates = [item[0] for item in daily_history]
        anchor_idx = bisect_right(km_dates, last_date) - 1
        if anchor_idx < 0:
            out.append([
                p, fam, km_total, 0, exp_mp, exp_order, exp_freq, "", last_mp, last_order, date_text(last_date),
                "Revisar", "No existe kilometraje anterior o igual a la fecha del ultimo MP.",
                daily_average, average_source, "", "",
            ] + empty_technical)
            continue

        anchor_date, km_last_mp = daily_history[anchor_idx]
        anchor_gap = (last_date - anchor_date).days
        anchor_source = "Exacta" if anchor_gap == 0 else f"Anterior - {anchor_gap} dias"
        if anchor_gap > 7:
            out.append([
                p, fam, km_total, 0, exp_mp, exp_order, exp_freq, "", last_mp, last_order, date_text(last_date),
                "Revisar", f"La lectura anterior al ultimo MP tiene {anchor_gap} dias de diferencia.",
                daily_average, average_source, "", "", km_last_mp, date_text(anchor_date), anchor_source,
                interval, "", "", "", "Sin estimacion",
            ])
            continue

        if km_last_mp <= 0 or km_total <= 0:
            out.append([
                p, fam, km_total, 0, exp_mp, exp_order, exp_freq, "", last_mp, last_order, date_text(last_date),
                "Revisar", "El kilometraje del ultimo MP o el kilometraje actual no es positivo.",
                daily_average, average_source, "", "", km_last_mp, date_text(anchor_date), anchor_source,
                interval, "", "", "", "Sin estimacion",
            ])
            continue
        if km_total < km_last_mp:
            out.append([
                p, fam, km_total, 0, exp_mp, exp_order, exp_freq, "", last_mp, last_order, date_text(last_date),
                "Revisar", "El kilometraje actual es menor que el kilometraje registrado en el ultimo MP.",
                daily_average, average_source, "", "", km_last_mp, date_text(anchor_date), anchor_source,
                interval, "", "", "", "Sin estimacion",
            ])
            continue

        km_since = km_total - km_last_mp
        km_target = km_last_mp + interval
        exp_mp = resolve_preventive_special(specials, family_key, base_next_mp, km_target)
        exp_order = mp_order(exp_mp)
        km_remaining = km_target - km_total
        estado = "Al dia"
        estimated_days: Any = ""
        estimated_date: Any = ""
        crossing_date: date | None = None
        lag_source = "Sin estimacion"
        epsilon = 0.001

        if km_remaining < -epsilon:
            crossing_date = next((d for d, total in daily_history[anchor_idx + 1:] if total >= km_target), None)
            if crossing_date is None:
                estado = "Revisar"
                alerts.append("El kilometraje objetivo fue superado, pero no se pudo localizar la fecha de cruce.")
            elif crossing_date > cutoff:
                estado = "Revisar"
                alerts.append("La fecha de cruce del MP es posterior a FECHA_CORTE.")
            else:
                estado = f"Vencido {exp_mp}"
                estimated_days = -(cutoff - crossing_date).days
                estimated_date = date_text(crossing_date)
                lag_source = "Cruce real de kilometraje"
        elif abs(km_remaining) <= epsilon:
            crossing_date = next((d for d, total in daily_history[anchor_idx + 1:] if total >= km_target), None)
            estado = f"Corresponde {exp_mp}"
            estimated_days = 0
            estimated_date = date_text(crossing_date or as_date(last_km_date))
            lag_source = "Cruce real de kilometraje"
            km_remaining = 0.0
        else:
            estimated_days, estimated_date = projected_date(last_km_date, km_remaining, daily_average)
            if estimated_days != "":
                lag_source = "Proyeccion por promedio"

        if status != STATUS_OPERATIVO:
            estado = "Inoperativo"
            estimated_days, estimated_date, lag_source = "", "", "Sin estimacion"

        out.append([
            p, fam, km_total, km_since, exp_mp, exp_order, exp_freq, km_remaining,
            last_mp, last_order, date_text(last_date), estado, " | ".join(alerts),
            daily_average, average_source, estimated_days, estimated_date,
            km_last_mp, date_text(anchor_date), anchor_source, interval, km_since, km_target,
            date_text(crossing_date), lag_source,
        ])
    return out


def display_date(v: Any) -> str:
    d = as_date(v)
    return "" if d is None else d.strftime("%d/%m/%Y")


def parse_mp_list(v: Any) -> list[str]:
    values = {token.upper() for token in re.findall(r"MP\s*\d+", upper_key(v))}
    return sorted((value.replace(" ", "") for value in values), key=lambda x: int(re.search(r"\d+", x).group()))


def plan_quantity_for_mp(row: dict[str, Any], mp: str) -> float | str:
    mapping_text = key(row.get("CANTIDAD_POR_MP"))
    if mapping_text:
        for mp_token, raw_qty in re.findall(r"(MP\s*\d+)\s*:\s*([\d.,]+)", mapping_text, flags=re.IGNORECASE):
            if mp_token.upper().replace(" ", "") == upper_key(mp).replace(" ", ""):
                return round(num(raw_qty), 6)
    raw = row.get("CANTIDAD")
    if raw in {None, ""}:
        return ""
    return round(num(raw), 6)


def build_last_change_index(eventos: list[list[Any]]) -> dict[tuple[str, str, str], list[Any]]:
    """Indexa el ultimo cambio historicamente util por padron, componente y sistema."""
    latest: dict[tuple[str, str, str], tuple[tuple[date, float, str], list[Any]]] = {}
    for event in eventos:
        if len(event) < 15:
            continue
        event_date = as_date(event[0])
        padron = key(event[2])
        component = upper_key(event[6])
        system = upper_key(event[7])
        event_km = num(event[9])
        historical_condition = upper_key(event[13])
        if (
            event_date is None or not padron or not component or event_km <= 0
            or historical_condition not in {"NUEVO", "REPARADO", "GENERAL"}
        ):
            continue
        lookup_key = (padron, component, system)
        marker = (event_date, event_km, key(event[1]))
        if lookup_key not in latest or marker > latest[lookup_key][0]:
            latest[lookup_key] = (marker, event)
    return {lookup_key: value[1] for lookup_key, value in latest.items()}


def preventive_change_recommendation(projected_life_pct: Any, evidence_ok: bool = True) -> str:
    if not evidence_ok or projected_life_pct in {None, ""}:
        return "Sin evidencia; mantener plan"
    pct = num(projected_life_pct)
    if pct >= 75:
        return "Corresponde cambiar"
    if pct >= 50:
        return "Revisar necesidad"
    return "Cambio reciente"


def evaluate_preventive_last_change(
    last_event: list[Any] | None,
    padron: str,
    family: str,
    planned_item: dict[str, Any],
    km_current: Any,
    km_target: Any,
    life_refs: dict[Any, Any],
    exact_plan_frequency: dict[tuple[str, str], float],
    component_plan_frequency: dict[tuple[str, str], float],
    reference_cache: dict[tuple[Any, ...], tuple[float, str, int]] | None = None,
) -> list[Any]:
    """Resume evidencia y vida proyectada sin retirar el repuesto del paquete."""
    if not last_event:
        return ["", "", "", "", "", "", "", "", "Sin cambio registrado", "", preventive_change_recommendation("", False)]

    event_date = as_date(last_event[0])
    event_km = num(last_event[9])
    condition = key(last_event[13]) if len(last_event) > 13 else key(last_event[10])
    resolution = key(last_event[14]) if len(last_event) > 14 else ""
    condition_u = upper_key(condition)
    condition_display = "General - multicodigo mixto" if condition_u == "GENERAL" else condition
    component = key(planned_item.get("component"))
    system = key(planned_item.get("system"))
    code = key(planned_item.get("code"))
    master_frequency = num(planned_item.get("master_frequency"))

    current_km = num(km_current)
    current_delta: Any = round(current_km - event_km, 3) if current_km >= event_km > 0 else ""
    target_km = num(km_target)
    projected_delta = target_km - event_km if target_km >= event_km > 0 else None

    reference_key = (
        padron, normalized_family_key(family), upper_key(component), upper_key(system),
        condition_u, upper_key(code), round(master_frequency, 6),
    )
    cached_reference = reference_cache.get(reference_key) if reference_cache is not None else None
    if cached_reference is None:
        official, official_source = resolve_component_frequency(
            family, code, component, master_frequency,
            exact_plan_frequency, component_plan_frequency,
        )
        historical_life, historical_source, historical_intervals = select_historical_life(
            life_refs, padron, family, component, system, condition
        )
        cached_reference = resolve_life_reference_value(
            condition, official, official_source,
            historical_life, historical_source, historical_intervals,
        )
        if reference_cache is not None:
            reference_cache[reference_key] = cached_reference
    reference, reference_source, _intervals = cached_reference

    projected_pct: Any = ""
    evidence_ok = bool(event_date and event_km > 0 and current_delta != "" and projected_delta is not None and reference > 0)
    if evidence_ok:
        projected_pct = round(projected_delta / reference * 100, 1)
    recommendation = preventive_change_recommendation(projected_pct, evidence_ok)
    if current_delta == "":
        reference_source = "Kilometraje actual menor que el ultimo cambio"
    elif projected_delta is None:
        reference_source = "Km objetivo anterior al ultimo cambio"

    return [
        display_date(event_date), key(last_event[1]), key(last_event[3]), condition_display,
        resolution, round(event_km, 3), current_delta, round(reference, 3) if reference > 0 else "",
        reference_source, projected_pct, recommendation,
    ]


def select_preventive_grease_anchor(
    mp_anchor: dict[str, Any] | None,
    erp_events: list[dict[str, Any]],
    current_km: Any,
) -> dict[str, Any]:
    """Selecciona un ancla de engrase conservadora y conserva la evidencia dudosa."""
    if not mp_anchor or not as_date(mp_anchor.get("date")) or num(mp_anchor.get("km")) <= 0:
        return {
            "date": "", "ot": "", "km": "", "source": "",
            "evidence": "Sin MP base valido",
            "observation": "Sin MP registrado con fecha y kilometraje validos para estimar el engrase.",
        }

    mp_date = as_date(mp_anchor.get("date"))
    mp_km = num(mp_anchor.get("km"))
    fleet_km = num(current_km)
    anchor = {
        "date": mp_date,
        "ot": key(mp_anchor.get("ot")),
        "km": round(mp_km, 3),
        "source": "Incluido en MP",
        "evidence": "Incluido en MP",
        "observation": "",
    }
    probable: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []

    for event in erp_events:
        event_date = as_date(event.get("date"))
        if event_date is None or event_date <= mp_date:
            continue
        event_ot = key(event.get("ot"))
        event_km_raw = event.get("km")
        event_km = num(event_km_raw)
        reasons: list[str] = []
        if not event_ot:
            reasons.append("sin OT")
        if event_km_raw in {None, ""} or event_km <= 0:
            reasons.append(key(event.get("km_source")) or "sin km valido")
        elif event_km < mp_km:
            reasons.append("km anterior al ultimo MP")
        elif fleet_km > 0 and event_km > fleet_km:
            reasons.append("km mayor que el km actual")

        evaluated = dict(event)
        evaluated["date"] = event_date
        evaluated["ot"] = event_ot
        evaluated["km"] = round(event_km, 3) if event_km > 0 else ""
        evaluated["reason"] = ", ".join(dict.fromkeys(reasons))
        if reasons:
            reviews.append(evaluated)
        else:
            probable.append(evaluated)

    if probable:
        selected = max(probable, key=lambda event: (event["date"], key(event.get("ot"))))
        anchor.update({
            "date": selected["date"],
            "ot": selected["ot"],
            "km": selected["km"],
            "source": "Probable por salida ERP",
            "evidence": "Engrase probable por ERP",
        })

    if reviews:
        latest_review = max(reviews, key=lambda event: (event["date"], key(event.get("ot"))))
        extra = f" (+{len(reviews) - 1} eventos)" if len(reviews) > 1 else ""
        anchor["observation"] = (
            f"Salida de grasa por revisar: {display_date(latest_review['date'])} | "
            f"{latest_review['reason']}{extra}"
        )
        if not probable:
            anchor["evidence"] = "Salida de grasa por revisar"

    return anchor


def build_preventive_tracking(
    sources: dict[str, list[dict[str, Any]]],
    flota_rows: list[list[Any]],
    flota_by_padron: dict[str, list[Any]],
    km_by_padron: dict[str, list[tuple[date, float, float]]],
    preventivo_rows: list[list[Any]],
    net_outputs: list[dict[str, Any]] | None = None,
    eventos: list[list[Any]] | None = None,
    life_refs: dict[Any, Any] | None = None,
    params: dict[str, Any] | None = None,
) -> dict[str, tuple[list[str], list[list[Any]]]]:
    """Construye seguimiento de ejecucion: plan esperado frente a salidas ERP reales."""
    params = params or params_dict(sources.get("Parametros", []))
    life_refs = life_refs or {
        "padron": {}, "familia": {}, "flota": {}, "min_selected": 4,
    }
    active_padrones = {
        key(row[0]) for row in flota_rows
        if len(row) > 2 and upper_key(row[2]) == STATUS_OPERATIVO
    }
    active_families = {
        normalized_family_key(row[3]) for row in flota_rows
        if len(row) > 3 and key(row[0]) in active_padrones and normalized_family_key(row[3])
    }
    planned_families = {
        normalized_family_key(row.get("FAMILIA"))
        for row in sources.get("PlanSecuencia", [])
        if is_active(row.get("ACTIVO")) and normalized_family_key(row.get("FAMILIA"))
    }
    grease_by_family = {
        normalized_family_key(row.get("FAMILIA")): num(row.get("FRECUENCIA_KM"))
        for row in sources.get("PlanEngrase", [])
        if is_active(row.get("ACTIVO")) and num(row.get("FRECUENCIA_KM")) > 0
    }
    master_candidates: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in sources.get("Maestro", []):
        code = upper_key(row.get("Codigo Producto"))
        if not code:
            continue
        master_candidates[code].append({
            "component": key(row.get("Componente Controlado")),
            "system": key(row.get("Sistema")),
            "active": is_active(row.get("Activo en Ficha")),
            "description": key(row.get("Descripcion ERP")),
            "frequency": num(row.get("Frecuencia Km")),
        })

    master_by_code: dict[str, dict[str, Any]] = {}
    for code, candidates in master_candidates.items():
        ordered = sorted(candidates, key=lambda x: (not x["active"], not bool(x["component"]), not bool(x["system"])))
        chosen = ordered[0]
        components = {upper_key(item["component"]) for item in candidates if item["component"]}
        chosen = dict(chosen)
        chosen["ambiguous"] = len(components) > 1
        if chosen["ambiguous"]:
            chosen["component"] = ""
        master_by_code[code] = chosen

    expected_by_family_mp: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    grease_codes_by_family: dict[str, set[str]] = defaultdict(set)
    pending_rows: list[list[Any]] = []
    for row_index, row in enumerate(sources.get("PlanComponentes", []), 2):
        family = normalized_family_key(row.get("FAMILIA"))
        code = upper_key(row.get("CODIGO_PRODUCTO"))
        activity_types = {part.strip() for part in upper_key(row.get("TIPOS_ACTIVIDAD")).split("|") if part.strip()}
        mps = parse_mp_list(row.get("MP_APLICA"))
        active_plan = is_active(row.get("ACTIVO_PLAN"))
        invalid_code = not code or "COTIZAR" in code
        if active_plan and not invalid_code and family and "ENGRASE" in activity_types:
            grease_codes_by_family[family].add(code)
        if not active_plan or "CAMBIO" not in activity_types:
            continue
        if invalid_code:
            if family not in active_families:
                continue
            pending_rows.append([
                "PLAN_PENDIENTE_CODIGO", "", key(row.get("FAMILIA")), ", ".join(mps), "", "",
                f"Fila {row_index}: {key(row.get('ACTIVIDADES')) or key(row.get('DESCRIPCION_ERP'))}",
                "Completar el codigo del repuesto en la base 08.",
            ])
            continue
        master = master_by_code.get(code, {})
        for mp in mps:
            expected_by_family_mp[(family, mp)].append({
                "code": code,
                "description": key(row.get("DESCRIPCION_ERP")) or key(master.get("description")),
                "component": key(master.get("component")),
                "system": key(master.get("system")),
                "activity": key(row.get("ACTIVIDADES")),
                "quantity": plan_quantity_for_mp(row, mp),
                "unit": key(row.get("UNIDAD")),
                "active_master": "SI" if master.get("active") else "NO",
                "ambiguous": bool(master.get("ambiguous")),
                "master_frequency": num(master.get("frequency")),
            })

    if net_outputs is None:
        net_outputs, _reconciliation = salidas_netas_por_anulacion(sources.get("Salidas", []), flota_by_padron)
    outputs_by_padron: dict[str, list[dict[str, Any]]] = defaultdict(list)
    grease_groups_by_padron: dict[str, dict[tuple[date, str], dict[str, Any]]] = defaultdict(dict)
    for row in net_outputs:
        padron = key(row.get("_padron"))
        outputs_by_padron[padron].append(row)
        flota = flota_by_padron.get(padron, [])
        family_key = normalized_family_key(flota[3]) if len(flota) > 3 else ""
        code = upper_key(row.get("_code") or row.get("Codigo Producto"))
        movement_date = as_date(row.get("_fecha") or row.get("Fecha Movimiento"))
        quantity = num(row.get("Cantidad"))
        if (
            not padron or movement_date is None or quantity <= 0
            or code not in grease_codes_by_family.get(family_key, set())
        ):
            continue
        movement_ot = key(row.get("_ot") or row.get("Orden Mantenimiento"))
        group_key = (movement_date, movement_ot)
        group = grease_groups_by_padron[padron].setdefault(group_key, {
            "date": movement_date, "ot": movement_ot, "codes": set(), "quantity": 0.0,
        })
        group["codes"].add(code)
        group["quantity"] += quantity

    last_change_by_component = build_last_change_index(eventos or [])
    exact_plan_frequency, component_plan_frequency = build_family_component_frequency_lookup(
        sources.get("PlanComponentes", []), sources.get("Maestro", [])
    )
    reference_cache: dict[tuple[Any, ...], tuple[float, str, int]] = {}

    km_dates_by_padron = {
        padron: [item[0] for item in rows]
        for padron, rows in km_by_padron.items()
    }

    def km_anchor(padron: str, event_date: date) -> tuple[Any, str]:
        rows = km_by_padron.get(padron, [])
        dates = km_dates_by_padron.get(padron, [])
        idx = bisect_right(dates, event_date) - 1
        if idx < 0:
            return "", "Sin lectura anterior"
        anchor_date, _rec, total = rows[idx]
        gap = (event_date - anchor_date).days
        if gap > 7:
            return "", f"Lectura anterior con {gap} dias"
        return round(total, 3), "Exacta" if gap == 0 else f"Anterior - {gap} dias"

    grease_events_by_padron: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for padron, groups in grease_groups_by_padron.items():
        for group in groups.values():
            event_km, km_source = km_anchor(padron, group["date"])
            grease_events_by_padron[padron].append({
                "date": group["date"],
                "ot": group["ot"],
                "km": event_km,
                "km_source": km_source,
                "codes": " | ".join(sorted(group["codes"])),
                "quantity": round(group["quantity"], 6),
            })
        grease_events_by_padron[padron].sort(key=lambda event: (event["date"], key(event.get("ot"))))

    def select_actuals(padron: str, event_date: date, event_ot: str) -> tuple[list[dict[str, Any]], str, str]:
        padron_rows = outputs_by_padron.get(padron, [])
        if event_ot:
            selected = [row for row in padron_rows if key(row.get("_ot")) == event_ot]
            if selected:
                return selected, "Confirmado por OT", "Alta"
            return [], "OT sin salidas ERP", "Sin evidencia"

        nearby = []
        for row in padron_rows:
            movement_date = row.get("_fecha")
            reason = upper_key(row.get("Razon Mantenimiento"))
            if movement_date is None or "PREVENT" not in reason:
                continue
            if abs((movement_date - event_date).days) <= 3:
                nearby.append(row)
        if not nearby:
            return [], "No verificable", "Sin evidencia"

        by_ot: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in nearby:
            by_ot[key(row.get("_ot")) or "(SIN OT)"].append(row)
        ranked = sorted(
            by_ot.items(),
            key=lambda item: (
                min(abs((row["_fecha"] - event_date).days) for row in item[1]),
                -len(item[1]),
                item[0],
            ),
        )
        selected_ot, selected = ranked[0]
        min_gap = min(abs((row["_fecha"] - event_date).days) for row in selected)
        if min_gap == 0:
            source = f"Estimado por fecha exacta; OT ERP {selected_ot}"
            confidence = "Media"
        else:
            source = f"Estimado por fecha +/-{min_gap} dias; OT ERP {selected_ot}"
            confidence = "Baja"
        return selected, source, confidence

    def aggregate_actuals(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        grouped: dict[str, dict[str, Any]] = {}
        for row in rows:
            code = upper_key(row.get("Codigo Producto"))
            if not code:
                continue
            master = master_by_code.get(code, {})
            if code not in grouped:
                grouped[code] = {
                    "code": code,
                    "description": key(row.get("Descripcion")),
                    "quantity": 0.0,
                    "remaining": 0.0,
                    "unit": key(row.get("Unidad Medida")),
                    "component": key(master.get("component")),
                    "system": key(master.get("system")),
                }
            grouped[code]["quantity"] += num(row.get("Cantidad"))
            grouped[code]["remaining"] += num(row.get("Cantidad"))
        return list(grouped.values())

    detail_rows: list[list[Any]] = []
    event_rows: list[list[Any]] = []
    event_summary_by_id: dict[str, dict[str, Any]] = {}
    latest_event_by_padron: dict[str, dict[str, Any]] = {}
    omitted_counter: Counter[tuple[str, str]] = Counter()

    history = []
    for source_index, row in enumerate(sources.get("HistoricoPreventivo", []), 1):
        padron = key(row.get("PADRON"))
        event_date = as_date(row.get("FECHA_PREVENTIVO"))
        mp = upper_key(row.get("TIPO_PREVENTIVO")).replace(" ", "")
        if padron and event_date and mp:
            history.append((padron, event_date, mp, key(row.get("OT")), key(row.get("OBSERVACION")), source_index))
    history.sort(key=lambda x: (x[0], x[1], x[5]))

    for padron, event_date, mp, event_ot, source_observation, source_index in history:
        flota = flota_by_padron.get(padron, [])
        family = key(flota[3]) if flota else ""
        family_key = normalized_family_key(family)
        event_id = f"{padron}-{event_date.strftime('%Y%m%d')}-{mp}-{source_index:04d}"
        expected = [dict(item) for item in expected_by_family_mp.get((family_key, mp), [])]
        actual_source_rows, verification_source, confidence = select_actuals(padron, event_date, event_ot)
        actuals = aggregate_actuals(actual_source_rows)
        is_verifiable = bool(actual_source_rows)
        km_event, km_source = km_anchor(padron, event_date)

        full = partial = missing = 0
        compliance_points = 0.0
        for expected_item in expected:
            expected_qty = expected_item["quantity"]
            need = float(expected_qty) if expected_qty not in {None, ""} and num(expected_qty) > 0 else None
            candidates = [item for item in actuals if item["remaining"] > 0.000001 and item["code"] == expected_item["code"]]
            if not candidates and expected_item["component"]:
                candidates = [
                    item for item in actuals
                    if item["remaining"] > 0.000001
                    and upper_key(item["component"]) == upper_key(expected_item["component"])
                ]

            matched_codes = []
            matched_descriptions = []
            matched_units = []
            matched_qty = 0.0
            target = need if need is not None else (0.000001 if candidates else 0.0)
            for candidate in candidates:
                if need is None:
                    take = candidate["remaining"]
                else:
                    take = min(candidate["remaining"], max(need - matched_qty, 0.0))
                if take <= 0:
                    continue
                candidate["remaining"] -= take
                matched_qty += take
                matched_codes.append(candidate["code"])
                matched_descriptions.append(candidate["description"])
                matched_units.append(candidate["unit"])
                if need is not None and matched_qty + 0.000001 >= target:
                    break

            if not is_verifiable:
                result = "No verificable"
            elif matched_qty <= 0.000001:
                result = "No cambiado"
                missing += 1
                omitted_counter[(family, expected_item["component"] or expected_item["code"])] += 1
            elif need is not None and matched_qty + 0.000001 < need:
                result = "Parcial"
                partial += 1
                compliance_points += min(matched_qty / need, 1.0)
            else:
                result = "Cambiado"
                full += 1
                compliance_points += 1.0

            observation = ""
            if expected_item["ambiguous"]:
                observation = "Codigo con clasificacion ambigua en el maestro; se comparo primero por codigo exacto."
            elif matched_codes and any(code != expected_item["code"] for code in matched_codes):
                observation = "Cumplimiento por componente equivalente; el codigo entregado difiere del plan."
            detail_rows.append([
                event_id, padron, family, mp, display_date(event_date), event_ot,
                expected_item["system"], expected_item["component"], expected_item["code"],
                expected_item["description"], expected_item["activity"], expected_qty,
                expected_item["unit"], " | ".join(dict.fromkeys(matched_codes)),
                " | ".join(dict.fromkeys(matched_descriptions)), round(matched_qty, 6) if matched_qty else "",
                " | ".join(dict.fromkeys(matched_units)), result, verification_source, observation,
            ])

        extras = 0
        for actual in actuals:
            if actual["remaining"] <= 0.000001:
                continue
            extras += 1
            detail_rows.append([
                event_id, padron, family, mp, display_date(event_date), event_ot,
                actual["system"], actual["component"], "", "", "Salida adicional al paquete",
                "", "", actual["code"], actual["description"], round(actual["remaining"], 6),
                actual["unit"], "Adicional", verification_source, "No estaba previsto como cambio en este MP.",
            ])

        expected_count = len(expected)
        compliance = round(compliance_points / expected_count * 100, 1) if is_verifiable and expected_count else ""
        if not expected_count and mp == "MP0" and family_key in grease_by_family:
            verification_state = "MP0 con plan de engrase"
        elif not expected_count and mp == "MP0":
            verification_state = "Sin plan de engrase"
        elif not expected_count and family_key not in planned_families:
            verification_state = "Familia sin plan MP"
        elif not expected_count:
            verification_state = "MP sin paquete de componentes"
        elif not is_verifiable:
            verification_state = "No verificable"
        elif missing or partial:
            verification_state = "Cumplimiento incompleto"
        else:
            verification_state = "Cumplimiento completo"

        event_row = [
            event_id, padron, family, mp, display_date(event_date), event_ot, km_event, km_source,
            verification_source, confidence, expected_count, full, partial, missing, extras,
            compliance, verification_state, source_observation,
        ]
        event_rows.append(event_row)
        event_summary = {
            "row": event_row, "id": event_id, "date": event_date, "mp": mp, "ot": event_ot,
            "km": km_event, "verification": verification_source, "expected": expected_count,
            "full": full, "partial": partial, "missing": missing, "extras": extras,
            "compliance": compliance, "state": verification_state,
        }
        event_summary_by_id[event_id] = event_summary
        if padron not in latest_event_by_padron or event_date >= latest_event_by_padron[padron]["date"]:
            latest_event_by_padron[padron] = event_summary

        if verification_state == "No verificable" and padron in active_padrones:
            pending_rows.append([
                "PREVENTIVO_NO_VERIFICABLE", padron, family, mp, display_date(event_date), event_ot,
                verification_source, "Completar la OT del historico o revisar las salidas preventivas cercanas.",
            ])
        if padron in active_padrones:
            if verification_state == "Familia sin plan MP":
                pending_rows.append([
                    "FAMILIA_SIN_PLAN_MP", padron, family, mp, display_date(event_date), event_ot,
                    "La familia no tiene una secuencia preventiva activa.",
                    "Crear el plan MP de la familia o asignar una equivalencia validada.",
                ])
            elif verification_state == "MP sin paquete de componentes":
                pending_rows.append([
                    "MP_SIN_PAQUETE_COMPONENTES", padron, family, mp, display_date(event_date), event_ot,
                    "La familia tiene plan MP, pero este MP no tiene componentes activos.",
                    "Completar o validar el paquete de componentes de este MP.",
                ])
            elif verification_state == "Sin plan de engrase":
                pending_rows.append([
                    "FAMILIA_SIN_PLAN_ENGRASE", padron, family, mp, display_date(event_date), event_ot,
                    "La familia no tiene una frecuencia activa de engrase.",
                    "Definir o validar el plan de engrase de la familia.",
                ])

    preventive_by_padron = {row[0]: row for row in preventivo_rows}
    summary_rows: list[list[Any]] = []
    next_rows: list[list[Any]] = []
    family_acc: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "buses": 0, "operativos": 0, "al_dia": 0, "proximos": 0, "vencidos": 0,
        "revisar": 0, "sin": 0, "evaluated": 0, "compliance": [], "pending": 0,
    })

    for flota in flota_rows:
        padron, status, family = key(flota[0]), upper_key(flota[2]), key(flota[3])
        km_current, last_km_date = flota[8], flota[9]
        prev = preventive_by_padron.get(padron, [])
        latest = latest_event_by_padron.get(padron)
        next_mp = key(prev[4]) if prev else ""
        km_target = prev[22] if len(prev) > 22 else ""
        km_remaining = prev[7] if len(prev) > 7 else ""
        interval = num(prev[20]) if len(prev) > 20 else 0.0
        state = key(prev[11]) if len(prev) > 11 else "Sin registro"
        if state == "Al dia" and isinstance(km_remaining, (int, float)) and km_remaining <= max(1000.0, interval * 0.2):
            state = f"Proximo {next_mp}" if next_mp else "Proximo"
        days = prev[15] if len(prev) > 15 else ""
        target_date = prev[16] if len(prev) > 16 else ""
        alert = key(prev[12]) if len(prev) > 12 else ""

        grease_frequency = grease_by_family.get(normalized_family_key(family), 0.0)
        family_key = normalized_family_key(family)
        grease_anchor = (
            select_preventive_grease_anchor(
                latest,
                grease_events_by_padron.get(padron, []),
                km_current,
            )
            if grease_frequency > 0
            else {"date": None, "ot": "", "km": "", "source": "", "evidence": "", "observation": ""}
        )
        grease_anchor_km = (
            num(grease_anchor.get("km"))
            if grease_anchor.get("km") not in {None, ""}
            else None
        )
        if grease_frequency > 0 and grease_anchor_km is not None:
            km_since_grease_anchor = num(km_current) - grease_anchor_km
            grease_remaining: Any = round(grease_frequency - km_since_grease_anchor, 3)
            if grease_remaining < 0:
                grease_state = "Vencido"
            elif grease_remaining <= max(500.0, grease_frequency * 0.2):
                grease_state = "Proximo"
            else:
                grease_state = "Al dia"
        else:
            grease_remaining, grease_state = "", "Sin estimacion"

        grease_observation = key(grease_anchor.get("observation"))
        if grease_frequency > 0 and not grease_codes_by_family.get(family_key):
            missing_code_alert = "Plan de engrase sin codigo ERP clasificado como ENGRASE."
            grease_observation = " | ".join(filter(None, [grease_observation, missing_code_alert]))
        alert = " | ".join(filter(None, [alert, grease_observation]))

        summary_rows.append([
            padron, family, status, km_current, display_date(last_km_date),
            latest["mp"] if latest else key(prev[8]) if prev else "Sin registro",
            display_date(latest["date"]) if latest else display_date(prev[10]) if prev else "",
            latest["ot"] if latest else "", latest["km"] if latest else prev[17] if len(prev) > 17 else "",
            latest["verification"] if latest else "No verificable", latest["expected"] if latest else "",
            latest["full"] if latest else "", latest["partial"] if latest else "",
            latest["missing"] if latest else "", latest["extras"] if latest else "",
            latest["compliance"] if latest else "", next_mp, km_target, km_remaining, days,
            display_date(target_date), state, grease_frequency or "", grease_remaining, grease_state,
            display_date(grease_anchor.get("date")), grease_anchor.get("ot", ""),
            grease_anchor.get("km", ""), grease_anchor.get("source", ""), alert,
            grease_anchor.get("evidence", ""), grease_observation,
        ])

        family_data = family_acc[family]
        family_data["buses"] += 1
        if status == STATUS_OPERATIVO:
            family_data["operativos"] += 1
        state_key = upper_key(state)
        if state_key.startswith("VENCIDO"):
            family_data["vencidos"] += 1
        elif state_key.startswith("PROXIMO") or state_key.startswith("CORRESPONDE"):
            family_data["proximos"] += 1
        elif state_key == "AL DIA":
            family_data["al_dia"] += 1
        elif state_key == "REVISAR":
            family_data["revisar"] += 1
        else:
            family_data["sin"] += 1
        if latest and latest["compliance"] != "":
            family_data["evaluated"] += 1
            family_data["compliance"].append(float(latest["compliance"]))
        if status == STATUS_OPERATIVO and (
            not latest or latest["state"] in {
                "No verificable", "Familia sin plan MP", "MP sin paquete de componentes",
                "Sin plan de engrase",
            }
        ):
            family_data["pending"] += 1

        expected_next = expected_by_family_mp.get((normalized_family_key(family), upper_key(next_mp).replace(" ", "")), [])
        if expected_next:
            for item in expected_next:
                observation = ""
                last_event = last_change_by_component.get((
                    padron, upper_key(item["component"]), upper_key(item["system"]),
                ))
                last_change_values = evaluate_preventive_last_change(
                    last_event, padron, family, item, km_current, km_target,
                    life_refs, exact_plan_frequency, component_plan_frequency, reference_cache,
                )
                next_rows.append([
                    padron, family, next_mp, km_current, km_target, km_remaining, days,
                    display_date(target_date), state, item["system"], item["component"], item["code"],
                    item["description"], item["activity"], item["quantity"], item["unit"],
                    item["active_master"], observation,
                ] + last_change_values)
        elif status == STATUS_OPERATIVO and next_mp and next_mp not in {TXT_SIN_REGISTRO, TXT_SIN_PLAN}:
            next_mp_u = normalized_mp(next_mp)
            if next_mp_u == "MP0" and normalized_family_key(family) not in grease_by_family:
                pending_rows.append([
                    "FAMILIA_SIN_PLAN_ENGRASE", padron, family, next_mp, display_date(target_date), "",
                    "La familia no tiene una frecuencia activa de engrase.",
                    "Definir o validar el plan de engrase de la familia.",
                ])
            elif normalized_family_key(family) not in planned_families:
                pending_rows.append([
                    "FAMILIA_SIN_PLAN_MP", padron, family, next_mp, display_date(target_date), "",
                    "La familia no tiene una secuencia preventiva activa.",
                    "Crear el plan MP de la familia o asignar una equivalencia validada.",
                ])
            elif next_mp_u != "MP0":
                pending_rows.append([
                    "MP_SIN_PAQUETE_COMPONENTES", padron, family, next_mp, display_date(target_date), "",
                    "La familia tiene plan MP, pero el siguiente MP no tiene componentes activos.",
                    "Completar o validar el paquete de componentes de este MP; la programacion se conserva.",
                ])

    family_rows = []
    for family in sorted(family_acc, key=upper_key):
        data = family_acc[family]
        omissions = [(count, component) for (fam, component), count in omitted_counter.items() if fam == family]
        top_count, top_component = max(omissions, default=(0, ""))
        avg_compliance = round(sum(data["compliance"]) / len(data["compliance"]), 1) if data["compliance"] else ""
        family_rows.append([
            family, data["buses"], data["operativos"], data["al_dia"], data["proximos"],
            data["vencidos"], data["revisar"], data["sin"], data["evaluated"], avg_compliance,
            data["pending"], top_component, top_count or "",
        ])

    return {
        "Resumen Preventivos": (PREV_RESUMEN_HEADERS, summary_rows),
        "Seguimiento Padron": (PREV_PROXIMO_HEADERS, next_rows),
        "Seguimiento Familia": (PREV_FAMILIA_HEADERS, family_rows),
        "Historial Preventivos": (PREV_EVENTOS_HEADERS, event_rows),
        "Detalle Preventivos": (PREV_DETALLE_HEADERS, detail_rows),
        "Pendientes Verificacion": (PREV_PENDIENTES_HEADERS, pending_rows),
    }


def km_at_date(km_rows: list[tuple[date, float, float]], d: date) -> float:
    last = 0.0
    for row_date, _rec, total in km_rows:
        if row_date <= d:
            last = total
        else:
            break
    return last


def build_km_lookup(km_by_padron: dict[str, list[tuple[date, float, float]]]) -> dict[str, tuple[list[date], list[float]]]:
    return {p: ([row[0] for row in rows], [row[2] for row in rows]) for p, rows in km_by_padron.items()}


def km_at_date_fast(km_lookup: dict[str, tuple[list[date], list[float]]], p: str, d: date) -> float:
    dates, totals = km_lookup.get(p, ([], []))
    idx = bisect_right(dates, d) - 1
    return totals[idx] if idx >= 0 else 0.0


def add_unique(current: str, token: str) -> str:
    token = key(token)
    if not token:
        return current
    values = [x for x in current.split(" | ") if x]
    if token not in values:
        values.append(token)
    return " | ".join(values)


def condition_from_code(code: Any) -> str:
    """Clasifica la condicion del repuesto usando el sufijo del codigo ERP."""
    code_u = upper_key(code)
    if not code_u:
        return "Sin identificar"
    if code_u.endswith(".R"):
        return "Reparado"
    return "Nuevo"


def historical_condition_from_code(code: Any) -> str:
    """Clasifica solo sufijos que identifican inequívocamente la condición."""
    code_u = upper_key(code)
    if code_u.endswith(".N"):
        return "NUEVO"
    if code_u.endswith(".R"):
        return "REPARADO"
    return "NO RESUELTA"


def resolve_historical_event_condition(candidates: list[dict[str, Any]]) -> tuple[str, str]:
    """Separa la condicion historica de la condicion operativa instalada.

    Un evento con varios codigos sigue siendo ambiguo para la ficha, pero puede
    marcar un limite historico. Si todos los codigos comparten condicion se usa
    esa condicion; una mezcla Nuevo/Reparado alimenta solo el historico general.
    """
    conditions = {historical_condition_from_code(candidate.get("code")) for candidate in candidates}
    if len(candidates) == 1:
        condition = next(iter(conditions), "SIN IDENTIFICAR")
        if condition in {"NUEVO", "REPARADO"}:
            return condition.title(), "Codigo unico"
        return "No resuelta", "Codigo unico no resuelto"
    if conditions == {"NUEVO"}:
        return "Nuevo", "Multicodigo uniforme"
    if conditions == {"REPARADO"}:
        return "Reparado", "Multicodigo uniforme"
    if conditions == {"NUEVO", "REPARADO"}:
        return "General", "Multicodigo mixto"
    return "No resuelta", "Multicodigo no resuelto"


def is_anulacion_salida(r: dict[str, Any]) -> bool:
    form = upper_key(r.get("Descripcion Formulario")).replace("\xa0", " ")
    return "ANUL" in form


def salidas_netas_por_anulacion(rows: list[dict[str, Any]], flota_by_padron: dict[str, list[Any]]) -> tuple[list[dict[str, Any]], list[list[Any]]]:
    salidas_by_key: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    anulaciones_by_key: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)

    for r in rows:
        p = key(r.get("Padron"))
        d = as_date(r.get("Fecha Movimiento"))
        if p not in flota_by_padron or d is None:
            continue
        code = upper_key(r.get("Codigo Producto"))
        ot = key(r.get("Orden Mantenimiento"))
        qty_raw = num(r.get("Cantidad"))
        is_cancellation = is_anulacion_salida(r)
        # Las anulaciones pueden llegar con signo positivo o negativo. El
        # formulario define el sentido del movimiento; el signo no debe hacer
        # que se descarte antes de conciliarlo.
        qty = abs(qty_raw) if is_cancellation else qty_raw
        if not code or (not is_cancellation and qty <= 0):
            continue
        item = dict(r)
        item["_fecha"] = d
        item["_ot"] = ot
        item["_padron"] = p
        item["_code"] = code
        item["_qty_original"] = qty
        item["_qty_neta"] = qty
        match_key = (ot, p, code)
        if is_cancellation:
            anulaciones_by_key[match_key].append(item)
        else:
            salidas_by_key[match_key].append(item)

    netas: list[dict[str, Any]] = []
    conciliacion: list[list[Any]] = []
    all_keys = set(salidas_by_key) | set(anulaciones_by_key)
    for match_key in sorted(all_keys):
        salida_items = sorted(salidas_by_key.get(match_key, []), key=lambda x: (x["_fecha"], key(x.get("Descripcion"))))
        anul_items = sorted(anulaciones_by_key.get(match_key, []), key=lambda x: x["_fecha"])
        salida_qty = sum(item["_qty_original"] for item in salida_items)
        anul_qty = sum(item["_qty_original"] for item in anul_items)
        anul_excedente = 0.0

        for anul in anul_items:
            restante = anul["_qty_original"]
            while restante > 0.000001:
                candidatos = [s for s in salida_items if s["_qty_neta"] > 0.000001 and s["_fecha"] <= anul["_fecha"]]
                if not candidatos:
                    candidatos = [s for s in salida_items if s["_qty_neta"] > 0.000001]
                if not candidatos:
                    anul_excedente += restante
                    break
                salida = max(candidatos, key=lambda x: x["_fecha"])
                aplicado = min(salida["_qty_neta"], restante)
                salida["_qty_neta"] -= aplicado
                restante -= aplicado

        net_qty = 0.0
        for item in salida_items:
            if item["_qty_neta"] > 0.000001:
                out = dict(item)
                out["Cantidad"] = item["_qty_neta"]
                net_qty += item["_qty_neta"]
                netas.append(out)

        if anul_items:
            if anul_qty <= 0.000001:
                estado = "ANULACION_CANTIDAD_CERO"
            elif salida_qty <= 0:
                estado = "ANULACION_SIN_SALIDA"
            elif anul_excedente > 0.000001:
                estado = "ANULACION_EXCEDE_SALIDA"
            elif net_qty <= 0.000001:
                estado = "SALIDA_TOTALMENTE_ANULADA"
            else:
                estado = "SALIDA_PARCIALMENTE_ANULADA"
            ot, p, code = match_key
            conciliacion.append([
                ot, p, code, round(salida_qty, 6), round(anul_qty, 6), round(net_qty, 6),
                round(anul_excedente, 6), len(salida_items), len(anul_items), estado,
            ])

    return netas, conciliacion


def build_family_component_frequency_lookup(rows: list[dict[str, Any]], master_rows: list[dict[str, Any]]):
    """Frecuencias fijas del plan 08, con fallback por componente solo si todos sus codigos coinciden."""
    exact_values: dict[tuple[str, str], set[float]] = defaultdict(set)
    component_values: dict[tuple[str, str], list[float | None]] = defaultdict(list)
    components_by_code: dict[str, set[str]] = defaultdict(set)
    for master_row in master_rows:
        if not is_active(master_row.get("Activo en Ficha")):
            continue
        master_code = upper_key(master_row.get("Codigo Producto"))
        master_component = upper_key(master_row.get("Componente Controlado"))
        if master_code and master_component:
            components_by_code[master_code].add(master_component)

    for r in rows:
        if not is_active(r.get("ACTIVO_PLAN")):
            continue
        activity_types = {part.strip() for part in upper_key(r.get("TIPOS_ACTIVIDAD")).split("|") if part.strip()}
        if "CAMBIO" not in activity_types:
            continue
        family = normalized_family_key(r.get("FAMILIA"))
        code = upper_key(r.get("CODIGO_PRODUCTO"))
        raw_frequency = r.get("FRECUENCIA_KM")
        frequency = num(raw_frequency) if raw_frequency not in {None, ""} else 0.0
        if not family or not code:
            continue
        if frequency > 0:
            exact_values[(family, code)].add(float(frequency))
        for component in components_by_code.get(code, set()):
            component_values[(family, component)].append(float(frequency) if frequency > 0 else None)

    exact = {
        lookup_key: next(iter(values))
        for lookup_key, values in exact_values.items()
        if len(values) == 1
    }
    by_component = {}
    for lookup_key, values in component_values.items():
        numeric = [value for value in values if value is not None]
        if len(numeric) != len(values) or not numeric:
            continue
        unique_values = {round(value, 6) for value in numeric}
        if len(unique_values) == 1:
            by_component[lookup_key] = numeric[0]
    return exact, by_component


def resolve_component_frequency(
    family: Any,
    code: Any,
    component: Any,
    master_frequency: float,
    exact_plan: dict[tuple[str, str], float],
    component_plan: dict[tuple[str, str], float],
) -> tuple[float, str]:
    family_key = normalized_family_key(family)
    code_key = upper_key(code)
    component_key = upper_key(component)
    exact_frequency = exact_plan.get((family_key, code_key))
    if exact_frequency:
        return exact_frequency, "Plan familiar por codigo"
    component_frequency = component_plan.get((family_key, component_key))
    if component_frequency:
        return component_frequency, "Plan familiar por componente uniforme"
    if master_frequency:
        return master_frequency, "Frecuencia oficial del codigo"
    return 0.0, TXT_SIN_FRECUENCIA


def resolve_life_reference_value(
    condition: Any,
    official_frequency: Any,
    official_source: Any,
    historical_life: Any,
    historical_source: Any,
    historical_intervals: Any = 0,
) -> tuple[float, str, int]:
    """Combina frecuencia e historico con la regla comun de las fichas."""
    condition_u = upper_key(condition)
    official = num(official_frequency)
    historical = num(historical_life)
    official_label = key(official_source) or "Frecuencia oficial o planificada"
    historical_label = key(historical_source)
    intervals = int(num(historical_intervals))
    if condition_u == "NUEVO":
        if official > 0:
            return official, official_label, 0
        if historical > 0:
            return historical, historical_label, intervals
    elif condition_u == "REPARADO":
        if official > 0 and historical > 0:
            if historical < official:
                level = historical_label.replace("Historico ", "").strip().lower()
                return historical, f"Historico reparado {level}".strip(), intervals
            return official, official_label, 0
        if official > 0:
            return official, official_label, 0
        if historical > 0:
            return historical, historical_label, intervals
    return 0.0, TXT_SIN_REFERENCIA, intervals


def build_salidas_eventos(
    sources: dict[str, list[dict[str, Any]]],
    flota_by_padron: dict[str, list[Any]],
    km_by_padron: dict[str, list[tuple[date, float, float]]],
    salidas_limpias: list[dict[str, Any]] | None = None,
    conciliacion_anulaciones: list[list[Any]] | None = None,
    include_fact_rows: bool = True,
):
    km_lookup = build_km_lookup(km_by_padron)
    exact_plan_frequency, component_plan_frequency = build_family_component_frequency_lookup(
        sources.get("PlanComponentes", []), sources.get("Maestro", [])
    )
    master_by_code = defaultdict(list)
    group_rows = defaultdict(list)
    components = {}
    seen_master_rows = set()
    for r in sources["Maestro"]:
        if not is_active(r.get("Activo en Ficha")):
            continue
        code = upper_key(r.get("Codigo Producto"))
        comp = key(r.get("Componente Controlado"))
        sistema = key(r.get("Sistema"))
        group = key(r.get("GrupoComponente"))
        row = {
            "code": code,
            "comp": comp,
            "sistema": sistema,
            "freq": num(r.get("Frecuencia Km")),
            "min_qty": num(r.get("Cantidad Minima Cambio"), 1.0) or 1.0,
            "price": num(r.get("Precio Referencial"), 0.0),
            "currency": key(r.get("Moneda")),
            "group": group,
            "expands_group": is_active(r.get("EXPANDE_GRUPO")),
        }
        master_key = (
            code, comp.upper(), sistema.upper(), group.upper(), row["freq"],
            row["min_qty"], row["price"], row["currency"].upper(), row["expands_group"],
        )
        if master_key in seen_master_rows:
            continue
        seen_master_rows.add(master_key)
        if code:
            master_by_code[code].append(row)
        if group:
            group_rows[group.upper()].append(row)
        if comp:
            ckey = (comp.upper(), sistema.upper())
            old = components.get(ckey)
            if old is None:
                components[ckey] = [comp, sistema, row["freq"]]
            else:
                if row["freq"] and (not old[2] or row["freq"] < old[2]):
                    old[2] = row["freq"]

    if salidas_limpias is None or conciliacion_anulaciones is None:
        salidas_limpias, conciliacion_anulaciones = salidas_netas_por_anulacion(sources["Salidas"], flota_by_padron)

    grouped = {}
    for r in salidas_limpias:
        p = key(r.get("Padron"))
        d = as_date(r.get("Fecha Movimiento"))
        if p not in flota_by_padron or d is None:
            continue
        code = upper_key(r.get("Codigo Producto"))
        desc = key(r.get("Descripcion"))
        ot = key(r.get("Orden Mantenimiento"))
        gkey = (d, ot, p, code, desc)
        if gkey not in grouped:
            grouped[gkey] = [d, ot, p, code, desc, 0.0, 0]
        grouped[gkey][5] += num(r.get("Cantidad"))
        grouped[gkey][6] += 1

    salidas = []
    ana_salidas = []
    pendientes_map = {}
    event_candidates = {}
    insufficient_by_component: dict[tuple[str, str, str], list[Any]] = {}
    for d, ot, p, code, desc, qty, movs in grouped.values():
        clas = "Clasificado" if code in master_by_code else TXT_PENDIENTE
        if include_fact_rows:
            salidas.append([date_text(d), ot, p, code, desc, qty, movs, clas])
        if code not in master_by_code:
            if include_fact_rows:
                rec = pendientes_map.setdefault(code, [code, desc, 0, 0.0, "", "", TXT_PENDIENTE])
                rec[2] += 1
                rec[3] += qty
                rec[4] = add_unique(rec[4], p)
                if not rec[5] or date_text(d) > rec[5]:
                    rec[5] = date_text(d)
            continue
        flota = flota_by_padron.get(p, [])
        familia = flota[3] if len(flota) > 3 else ""
        km_salida = km_at_date_fast(km_lookup, p, d)
        for mr in master_by_code[code]:
            comp = mr["comp"]
            sistema = mr["sistema"]
            if not comp:
                continue
            price = mr["price"]
            currency = mr["currency"]
            cost = qty * price if price else ""
            if include_fact_rows:
                ana_salidas.append([
                    date_text(d), d.strftime("%Y-%m"), ot, p, familia, code, desc, qty, movs,
                    comp, sistema, mr["freq"] or "", price or "", currency, cost, km_salida,
                ])
        for mr in master_by_code[code]:
            if abs(qty) < mr["min_qty"]:
                insufficient_key = (p, mr["comp"].upper(), mr["sistema"].upper())
                insufficient_row = [
                    date_text(d), ot, p, code, desc, qty, mr["comp"], mr["sistema"],
                    km_salida, condition_from_code(code), mr["min_qty"],
                ]
                previous = insufficient_by_component.get(insufficient_key)
                if previous is None or (as_date(insufficient_row[0]), num(insufficient_row[8]), key(insufficient_row[1])) > (
                    as_date(previous[0]), num(previous[8]), key(previous[1])
                ):
                    insufficient_by_component[insufficient_key] = insufficient_row
                continue
            # GrupoComponente define pertenencia. Solo el componente padre con
            # EXPANDE_GRUPO=SI genera cambios heredados en los demas miembros.
            # Una salida individual de disco/plato/collarin no cambia el kit.
            expanded = (
                group_rows.get(mr["group"].upper(), [mr])
                if mr["group"] and mr["expands_group"] else [mr]
            )
            for item in expanded:
                comp = item["comp"]
                sistema = item["sistema"]
                if not comp:
                    continue
                ekey = (d, ot, p, comp.upper(), sistema.upper())
                rec = event_candidates.setdefault(ekey, {
                    "date": date_text(d), "ot": ot, "padron": p, "comp": comp,
                    "sistema": sistema, "km": km_salida, "direct": {}, "inherited": {},
                })
                is_direct = comp.upper() == mr["comp"].upper() and sistema.upper() == mr["sistema"].upper()
                bucket = rec["direct"] if is_direct else rec["inherited"]
                candidate_key = (code, desc)
                if candidate_key not in bucket:
                    installed_frequency, frequency_source = resolve_component_frequency(
                        familia, code, comp, mr["freq"], exact_plan_frequency, component_plan_frequency
                    )
                    bucket[candidate_key] = {
                        "code": code,
                        "desc": desc,
                        "qty": qty,
                        "condition": condition_from_code(code),
                        "freq": installed_frequency,
                        "frequency_source": frequency_source,
                        "group": item["group"],
                    }

    events = []
    for rec in event_candidates.values():
        candidates = rec["direct"] if rec["direct"] else rec["inherited"]
        distinct_codes = []
        descriptions = ""
        groups = ""
        qty_total = 0.0
        frequency_by_code = {}
        frequency_source_by_code = {}
        for candidate in candidates.values():
            code_value = candidate["code"]
            if code_value not in distinct_codes:
                distinct_codes.append(code_value)
            descriptions = add_unique(descriptions, candidate["desc"])
            groups = add_unique(groups, candidate["group"])
            qty_total += candidate["qty"]
            frequency_by_code[code_value] = candidate["freq"]
            frequency_source_by_code[code_value] = candidate["frequency_source"]

        code_text = " | ".join(distinct_codes)
        historical_condition, event_resolution = resolve_historical_event_condition(list(candidates.values()))
        if len(distinct_codes) == 1:
            condition = condition_from_code(distinct_codes[0])
            installed_frequency = frequency_by_code.get(distinct_codes[0], 0) or ""
            installed_frequency_source = frequency_source_by_code.get(distinct_codes[0], "")
        else:
            condition = "Doble salida, revisar"
            installed_frequency = ""
            installed_frequency_source = "Doble salida, revisar"

        events.append([
            rec["date"], rec["ot"], rec["padron"], code_text, descriptions, qty_total,
            rec["comp"], rec["sistema"], groups, rec["km"], condition, installed_frequency,
            installed_frequency_source, historical_condition, event_resolution,
        ])

    salidas.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    ana_salidas.sort(key=lambda x: (x[0], x[3], x[9], x[5]))
    pendientes = sorted(pendientes_map.values(), key=lambda x: (-x[2], x[0]))
    eventos = sorted(events, key=lambda x: (x[2], x[6], x[0], x[1]))
    insufficient = sorted(insufficient_by_component.values(), key=lambda x: (x[2], upper_key(x[7]), upper_key(x[6]), x[0], x[1]))
    return salidas, pendientes, eventos, components, ana_salidas, conciliacion_anulaciones, insufficient


def build_fact_comun(
    sources: dict[str, list[dict[str, Any]]],
    flota_by_padron: dict[str, list[Any]],
    km_by_padron: dict[str, list[tuple[date, float, float]]],
    salidas_limpias: list[dict[str, Any]] | None = None,
    conciliacion_anulaciones: list[list[Any]] | None = None,
):
    return build_salidas_eventos(
        sources, flota_by_padron, km_by_padron, salidas_limpias, conciliacion_anulaciones
    )


def build_historial(eventos: list[list[Any]], components: dict[tuple[str, str], list[Any]], params: dict[str, Any]):
    """Construye intervalos reales sin compararlos con la frecuencia esperada.

    FRECUENCIA_KM se conserva en la salida solo como dato de trazabilidad. La
    validez historica depende exclusivamente de la calidad del intervalo real.
    """
    by_comp = defaultdict(list)
    for ev in eventos:
        d = as_date(ev[0])
        if d is None:
            continue
        by_comp[(ev[2], ev[6].upper(), ev[7].upper())].append((d, float(ev[9]), ev))
    interval_rows = defaultdict(list)
    for ckey, rows in by_comp.items():
        rows.sort(key=lambda x: (x[0], x[1]))
        for prev, curr in zip(rows, rows[1:]):
            p, comp_u, sist_u = ckey
            interval = curr[1] - prev[1]
            condition = key(prev[2][13]) if len(prev[2]) > 13 else key(prev[2][10]) if len(prev[2]) > 10 else "Sin identificar"
            freq = num(prev[2][11]) if len(prev[2]) > 11 else 0
            interval_rows[(p, comp_u, sist_u, condition.upper())].append((prev, curr, interval, freq, condition))

    hist = []
    vida_sum = defaultdict(float)
    vida_n = defaultdict(int)
    for ckey, rows in interval_rows.items():
        for prev, curr, interval, freq, condition in rows:
            p, comp_u, sist_u, _condition_u = ckey
            condition_u = upper_key(condition)
            if condition_u in {"DOBLE SALIDA, REVISAR", "SIN IDENTIFICAR", "NO RESUELTA"}:
                estado = "Revisar condicion"
                usar = False
            elif curr[0] < prev[0]:
                estado = "Revisar fechas"
                usar = False
            elif interval <= 0:
                estado = "Revisar historial"
                usar = False
            else:
                estado = "Valido"
                usar = True
            hist.append([
                p, prev[2][6], prev[2][7], date_text(prev[0]), prev[1], date_text(curr[0]),
                curr[1], interval, freq, estado, usar, prev[2][3], condition,
            ])
            if usar:
                vida_sum[(p, comp_u, sist_u, condition_u)] += interval
                vida_n[(p, comp_u, sist_u, condition_u)] += 1
                vida_sum[("ALL", comp_u, sist_u, condition_u)] += interval
                vida_n[("ALL", comp_u, sist_u, condition_u)] += 1
    return hist, vida_sum, vida_n


def build_life_references(historial, flota_by_padron, params):
    """Construye medianas de vida por padron, familia y flota para cada componente."""
    # Cada nivel usa todos sus intervalos reales validos, sin recortarlos por
    # frecuencia oficial ni por IQR. La mediana limita por si misma el efecto
    # de valores extremos sin ocultar fallas prematuras reales.
    min_selected = max(4, int(num(params.get("MIN_INTERVALOS_HIST_SELECCION"), 4)))

    pad_values = defaultdict(list)
    family_values = defaultdict(list)
    family_pads = defaultdict(set)
    fleet_values = defaultdict(list)
    fleet_pads = defaultdict(set)
    for row in historial:
        if len(row) < 11 or not bool(row[10]):
            continue
        p = key(row[0])
        comp_u = upper_key(row[1])
        sist_u = upper_key(row[2])
        interval = num(row[7])
        condition_u = upper_key(row[12]) if len(row) > 12 else "SIN IDENTIFICAR"
        if not p or not comp_u or interval <= 0 or condition_u in {"DOBLE SALIDA, REVISAR", "SIN IDENTIFICAR", "NO RESUELTA"}:
            continue
        family = upper_key(flota_by_padron.get(p, ["", "", "", ""])[3])
        pad_values[(p, comp_u, sist_u, condition_u)].append(interval)
        if family:
            family_values[(family, comp_u, sist_u, condition_u)].append(interval)
            family_pads[(family, comp_u, sist_u, condition_u)].add(p)
        fleet_values[(comp_u, sist_u, condition_u)].append(interval)
        fleet_pads[(comp_u, sist_u, condition_u)].add(p)

    def summarize(values_map, pads_map=None):
        out = {}
        for k, values in values_map.items():
            clean = [float(v) for v in values if isinstance(v, (int, float)) and float(v) > 0]
            if not clean:
                continue
            pad_count = len(pads_map.get(k, set())) if pads_map is not None else 1
            out[k] = (round(float(median(clean)), 0), len(clean), pad_count)
        return out

    return {
        "padron": summarize(pad_values),
        "familia": summarize(family_values, family_pads),
        "flota": summarize(fleet_values, fleet_pads),
        "min_pad": min_selected,
        "min_family": min_selected,
        "min_family_pads": 1,
        "min_fleet": min_selected,
        "min_fleet_pads": 1,
        "min_selected": min_selected,
    }


def select_historical_life(life_refs, padron, familia, componente, sistema, condicion):
    """Selecciona la primera vida elegible: padron, familia y finalmente flota."""
    condition_u = upper_key(condicion)
    if condition_u in {"", "SIN IDENTIFICAR"}:
        return "", "Condicion no identificada", 0
    if condition_u == "SIN REGISTRO":
        return "", "Sin cambio registrado", 0
    if condition_u == "DOBLE SALIDA, REVISAR":
        return "", "Doble salida, revisar", 0

    comp_u = upper_key(componente)
    sist_u = upper_key(sistema)
    family_u = upper_key(familia)
    min_selected = max(4, int(life_refs.get("min_selected", 4)))
    candidates = [
        ("Historico del padron", life_refs["padron"].get((key(padron), comp_u, sist_u, condition_u))),
        ("Historico de la familia", life_refs["familia"].get((family_u, comp_u, sist_u, condition_u))),
        ("Historico de la flota", life_refs["flota"].get((comp_u, sist_u, condition_u))),
    ]
    for source, stat in candidates:
        if stat and stat[1] >= min_selected:
            return float(stat[0]), source, int(stat[1])
    # Si ningun nivel califica, se informa la cantidad real encontrada en flota.
    # Flota contiene los intervalos de padron y familia; el maximo queda como
    # respaldo para bases incompletas o pruebas unitarias parciales.
    fleet_stat = candidates[-1][1]
    insufficient_count = int(fleet_stat[1]) if fleet_stat else max(
        (int(stat[1]) for _source, stat in candidates if stat),
        default=0,
    )
    return "", "Sin historial suficiente", insufficient_count


def build_salidas_repetidas(eventos, flota_by_padron, life_refs, params, ana_salidas=None, salidas_limpias=None):
    """Detecta cambios consecutivos prematuros por padron y componente.

    La referencia se calcula con la misma regla de las fichas: para Nuevo se
    prioriza la frecuencia planificada y para Reparado se usa el menor entre
    frecuencia e historico suficiente. Sin referencia se conserva un respaldo
    auditable por dias o kilometros.
    """
    threshold_pct = num(params.get("UMBRAL_SALIDAS_REPETIDAS_PCT"), 0.75)
    if threshold_pct <= 0 or threshold_pct > 1:
        threshold_pct = 0.75
    fallback_days = int(num(params.get("UMBRAL_SALIDAS_REPETIDAS_DIAS"), 30))
    if fallback_days <= 0:
        fallback_days = 30
    fallback_km = num(params.get("UMBRAL_SALIDAS_REPETIDAS_KM"), 5000)
    if fallback_km <= 0:
        fallback_km = 5000

    grouped = defaultdict(list)
    quality_rows = []
    for event in eventos:
        d = as_date(event[0])
        padron = key(event[2])
        component = key(event[6])
        system = key(event[7])
        if d is None or not padron or not component:
            continue
        grouped[(padron, upper_key(component), upper_key(system))].append((d, num(event[9]), event))

    detected_records = []
    invalid_conditions = {"", "SIN IDENTIFICAR", "DOBLE SALIDA, REVISAR"}

    def resolve_repeated_reference(padron, family, component, system, event, condition):
        """Resuelve la referencia sin depender de la validez del intervalo."""
        historical_life, historical_source, historical_intervals = select_historical_life(
            life_refs, padron, family, component, system, condition
        )
        official_frequency = num(event[11]) if len(event) > 11 else 0.0
        official_source = key(event[12]) if len(event) > 12 else "Frecuencia oficial o planificada"
        return resolve_life_reference_value(
            condition, official_frequency, official_source,
            historical_life, historical_source, historical_intervals,
        )

    for (padron, _comp_u, _system_u), rows in grouped.items():
        rows.sort(key=lambda item: (item[0], item[1], key(item[2][1])))
        pair_records = []
        family = key(flota_by_padron.get(padron, ["", "", "", ""])[3])
        for pair_index, (prev, curr) in enumerate(zip(rows, rows[1:]), 1):
            prev_date, prev_km, prev_event = prev
            curr_date, curr_km, curr_event = curr
            component = key(curr_event[6])
            system = key(curr_event[7])
            prev_condition = key(prev_event[10])
            curr_condition = key(curr_event[10])
            days_between = (curr_date - prev_date).days
            km_between = curr_km - prev_km

            if upper_key(prev_condition) in invalid_conditions or upper_key(curr_condition) in invalid_conditions:
                quality_rows.append([
                    "CONDICION_NO_RESUELTA", padron, family, system, component,
                    date_text(prev_date), key(prev_event[1]), date_text(curr_date), key(curr_event[1]),
                    f"Condicion anterior: {prev_condition or 'Sin identificar'}; condicion actual: {curr_condition or 'Sin identificar'}.",
                    "Revisar los codigos asociados al evento antes de evaluar recurrencia.",
                ])
                pair_records.append(None)
                continue
            reference, reference_source, historical_intervals = resolve_repeated_reference(
                padron, family, component, system, prev_event, prev_condition
            )
            interval_quality = days_between <= 0 or km_between <= 0
            pct_consumed: Any = ""
            alert = "Sin referencia"
            detected = False
            if reference > 0 and km_between >= 0:
                pct_consumed = km_between / reference
                if pct_consumed < 0.25:
                    alert = "Critico"
                elif pct_consumed < 0.50:
                    alert = "Alto"
                elif pct_consumed < threshold_pct:
                    alert = "Medio"
                else:
                    alert = "Normal"
                detected = pct_consumed < threshold_pct
            elif reference > 0:
                alert = "Revisar"
            else:
                detected = days_between <= fallback_days or km_between <= fallback_km

            if interval_quality:
                quality_rows.append([
                    "INTERVALO_NO_VALIDO", padron, family, system, component,
                    date_text(prev_date), key(prev_event[1]), date_text(curr_date), key(curr_event[1]),
                    f"Intervalo de {days_between} dias y {round(km_between, 1)} km.",
                    "Revisar duplicidad, fecha, OT o lectura de kilometraje.",
                ])
                detected = True

            if not detected:
                pair_records.append(None)
                continue

            transition = f"{prev_condition} -> {curr_condition}"
            observations = []
            if upper_key(prev_event[3]) == upper_key(curr_event[3]):
                observations.append("Mismo codigo ERP en ambas salidas.")
            else:
                observations.append("Codigo diferente; mismo componente clasificado.")
            if days_between == 0:
                observations.append("Salidas registradas en la misma fecha; revisar.")
            elif days_between < 0:
                observations.append("Fechas no cronologicas; revisar.")
            if km_between == 0:
                observations.append("Kilometraje sin variacion; revisar.")
            elif km_between < 0:
                observations.append(f"Kilometraje retrocede {abs(round(km_between, 1))} km; revisar.")
            if reference <= 0 and not interval_quality:
                observations.append(f"Detectado por respaldo: hasta {fallback_days} dias o {int(fallback_km):,} km.")
            elif reference <= 0:
                observations.append("Intervalo de calidad sin frecuencia de referencia disponible.")
            record = {
                "pair_index": pair_index,
                "padron": padron,
                "family": family,
                "system": system,
                "component": component,
                "prev_date": prev_date,
                "prev_event": prev_event,
                "prev_condition": prev_condition,
                "prev_km": prev_km,
                "curr_date": curr_date,
                "curr_event": curr_event,
                "curr_condition": curr_condition,
                "curr_km": curr_km,
                "days": days_between,
                "km": km_between,
                "reference": reference,
                "reference_source": reference_source,
                "historical_intervals": historical_intervals,
                "pct": pct_consumed,
                "alert": alert,
                "transition": transition,
                "observations": observations,
            }
            pair_records.append(record)

        run_start = 0
        while run_start < len(pair_records):
            if pair_records[run_start] is None:
                run_start += 1
                continue
            run_end = run_start
            while run_end + 1 < len(pair_records) and pair_records[run_end + 1] is not None:
                run_end += 1
            episode_outputs = run_end - run_start + 2
            episode_id = f"{padron}-{_comp_u}-{run_start + 1:04d}"
            for pos in range(run_start, run_end + 1):
                record = pair_records[pos]
                record["episode_outputs"] = episode_outputs
                record["episode_id"] = episode_id
                detected_records.append(record)
            run_start = run_end + 1

    severity_order = {"CRITICO": 0, "ALTO": 1, "MEDIO": 2, "REVISAR": 3, "SIN REFERENCIA": 4, "NORMAL": 5}
    detected_records.sort(key=lambda record: (
        severity_order.get(upper_key(record["alert"]), 9),
        record["pct"] if isinstance(record["pct"], (int, float)) else 99,
        -record["curr_date"].toordinal(),
        record["padron"],
        upper_key(record["component"]),
    ))

    case_rows = []
    for sequence, record in enumerate(detected_records, 1):
        prev_event = record["prev_event"]
        curr_event = record["curr_event"]
        case_rows.append([
            f"SR-{sequence:06d}", record["curr_date"].strftime("%Y-%m"), record["padron"], record["family"],
            record["system"], record["component"], date_text(record["prev_date"]), key(prev_event[1]),
            key(prev_event[3]), record["prev_condition"], round(record["prev_km"], 3),
            date_text(record["curr_date"]), key(curr_event[1]), key(curr_event[3]), record["curr_condition"],
            round(record["curr_km"], 3), record["days"], round(record["km"], 3),
            round(record["reference"], 3) if record["reference"] > 0 else "", record["reference_source"],
            int(record["historical_intervals"] or 0), round(record["pct"], 6) if isinstance(record["pct"], (int, float)) else "",
            record["alert"], record["transition"], record["episode_outputs"], " ".join(record["observations"]),
        ])

    # La vista visible trabaja con un padre por episodio y sus movimientos hijos.
    # Se genera aqui para que VBA solo filtre matrices ya calculadas.
    raw_units = defaultdict(list)
    for row in salidas_limpias or []:
        raw_key = (
            date_text(as_date(row.get("Fecha Movimiento"))), key(row.get("Orden Mantenimiento")),
            key(row.get("Padron")), upper_key(row.get("Codigo Producto")), upper_key(row.get("Descripcion")),
        )
        unit = key(row.get("Unidad Medida"))
        if unit and unit not in raw_units[raw_key]:
            raw_units[raw_key].append(unit)

    movement_lookup = defaultdict(list)
    seen_movements = set()

    def normalized_cost(value):
        """Devuelve un importe monetario positivo, redondeado a centimos."""
        if value is None or value == "":
            return ""
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError):
            return ""
        if not amount.is_finite() or amount <= 0:
            return ""
        return float(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    for row in ana_salidas or []:
        lookup_key = (date_text(as_date(row[0])), key(row[2]), key(row[3]), upper_key(row[9]), upper_key(row[10]))
        unit_key = (date_text(as_date(row[0])), key(row[2]), key(row[3]), upper_key(row[5]), upper_key(row[6]))
        movement = (
            date_text(as_date(row[0])), key(row[2]), key(row[3]), key(row[4]), key(row[10]), key(row[9]),
            key(row[5]), key(row[6]), num(row[7]), " | ".join(raw_units.get(unit_key, [])),
            condition_from_code(row[5]), num(row[15]), normalized_cost(row[14]), upper_key(row[13]),
        )
        # El costo es un atributo del movimiento, no parte de su identidad. Mantener
        # explicita la clave evita que una variacion de precio duplique una salida.
        movement_key = lookup_key + movement[6:12]
        if movement_key not in seen_movements:
            seen_movements.add(movement_key)
            movement_lookup[lookup_key].append(movement)

    def event_movements(
        event, family, role, previous_date=None, previous_km=None, pct="", observation="",
        reference="", reference_source="",
    ):
        event_key = (date_text(as_date(event[0])), key(event[1]), key(event[2]), upper_key(event[6]), upper_key(event[7]))
        rows = movement_lookup.get(event_key, [])
        if not rows:
            rows = [(
                date_text(as_date(event[0])), key(event[1]), key(event[2]), family, key(event[7]), key(event[6]),
                key(event[3]), key(event[4]), num(event[5]), "", key(event[10]), num(event[9]), "", "",
            )]
        result = []
        for movement in rows:
            current_date = as_date(movement[0])
            days_delta = (current_date - previous_date).days if previous_date and current_date else ""
            km_delta = movement[11] - previous_km if previous_km is not None else ""
            result.append({
                "role": role, "date": movement[0], "ot": movement[1], "padron": movement[2],
                "family": movement[3] or family, "system": movement[4], "component": movement[5],
                "code": movement[6], "description": movement[7], "quantity": round(movement[8], 4),
                "unit": movement[9], "condition": movement[10], "km": round(movement[11], 3) if movement[11] else "",
                "cost": movement[12], "currency": movement[13],
                "days": days_delta, "km_delta": round(km_delta, 3) if isinstance(km_delta, (int, float)) else "",
                "reference": round(reference, 3) if isinstance(reference, (int, float)) and reference > 0 else "",
                "reference_source": reference_source,
                "pct": round(pct, 6) if isinstance(pct, (int, float)) else "", "observation": observation,
            })
        return result

    def summarize_descriptions(children):
        unique_descriptions = []
        seen_descriptions = set()
        for child in children:
            description = key(child["description"])
            description_u = upper_key(description)
            if description and description_u not in seen_descriptions:
                seen_descriptions.add(description_u)
                unique_descriptions.append(description)
        if len(unique_descriptions) == 1:
            return unique_descriptions[0]
        if unique_descriptions:
            return f"{len(unique_descriptions)} descripciones; ver detalle"
        return ""

    def summarize_quantities(children):
        totals = defaultdict(float)
        for child in children:
            unit = upper_key(child.get("unit"))
            quantity = child.get("quantity")
            if not unit or not isinstance(quantity, (int, float)) or quantity <= 0:
                return "Cantidad incompleta; ver detalle"
            totals[unit] += float(quantity)
        if not totals:
            return "Cantidad incompleta; ver detalle"

        def quantity_text(value):
            rounded = round(value, 4)
            if abs(rounded - round(rounded)) < 0.000001:
                return str(int(round(rounded)))
            return f"{rounded:.4f}".rstrip("0").rstrip(".").replace(".", ",")

        return " + ".join(f"{quantity_text(value)} {unit}" for unit, value in sorted(totals.items()))

    def summarize_costs(children):
        total = Decimal("0.00")
        currencies = set()
        if not children:
            return "", "", "INCOMPLETO"
        for child in children:
            cost = child.get("cost")
            currency = upper_key(child.get("currency"))
            if not isinstance(cost, (int, float)) or cost <= 0 or not currency:
                return "", " | ".join(sorted(currencies)), "INCOMPLETO"
            currencies.add(currency)
            if len(currencies) > 1:
                return "", " | ".join(sorted(currencies)), "INCOMPLETO"
            total += Decimal(str(cost))
        return float(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)), next(iter(currencies)), "COMPLETO"

    severity_rank = {"CRITICO": 0, "ALTO": 1, "MEDIO": 2, "REVISAR": 3, "SIN REFERENCIA": 4, "NORMAL": 5}
    hierarchical_cases = []
    records_by_episode = defaultdict(list)
    for record in detected_records:
        records_by_episode[record["episode_id"]].append(record)

    for episode_key, records in records_by_episode.items():
        records.sort(key=lambda item: (item["prev_date"], item["curr_date"], item["pair_index"]))
        first = records[0]
        last = records[-1]
        worst = min(records, key=lambda item: (
            severity_rank.get(upper_key(item["alert"]), 9),
            item["pct"] if isinstance(item["pct"], (int, float)) else 99,
            item["curr_date"],
        ))
        codes = []
        transitions = []
        for item in records:
            for ev in (item["prev_event"], item["curr_event"]):
                for code_value in key(ev[3]).split(" | "):
                    if code_value and code_value not in codes:
                        codes.append(code_value)
            if item["transition"] not in transitions:
                transitions.append(item["transition"])
        event_chain = [(
            first["prev_date"], first["prev_km"], first["prev_event"], "SALIDA INICIAL", "", "", "",
            "Pieza que inicia el episodio.",
        )]
        for item in records:
            event_chain.append((
                item["curr_date"], item["curr_km"], item["curr_event"], "SALIDA REPETIDA", item["pct"],
                item["reference"], item["reference_source"],
                "Nueva salida del mismo componente. " + " ".join(item["observations"]),
            ))
        children = []
        prior_date = None
        prior_km = None
        for event_date, event_km, event, role, pct_value, reference_value, reference_source, event_observation in event_chain:
            children.extend(event_movements(
                event, first["family"], role, prior_date, prior_km, pct_value,
                event_observation,
                reference_value, reference_source,
            ))
            prior_date, prior_km = event_date, event_km
        description_summary = summarize_descriptions(children)
        quantity_summary = summarize_quantities(children)
        cost_summary, currency_summary, cost_status = summarize_costs(children)
        episode_observations = list(dict.fromkeys(sum((item["observations"] for item in records), [])))
        if len(event_chain) >= 3:
            episode_observations.append(f"Episodio con {len(event_chain)} salidas consecutivas.")
        hierarchical_cases.append({
            "source_id": episode_key, "type": "SALIDA REPETIDA", "padron": first["padron"],
            "family": first["family"], "system": first["system"], "component": first["component"],
            "start": first["prev_date"], "last": last["curr_date"], "events": len(event_chain),
            "codes": len(codes), "condition": " / ".join(dict.fromkeys([first["prev_condition"], last["curr_condition"]])),
            "km": min(item["km"] for item in records), "days": min(item["days"] for item in records),
            "reference": worst["reference"] if worst["reference"] > 0 else "",
            "reference_source": worst["reference_source"],
            "pct": worst["pct"] if isinstance(worst["pct"], (int, float)) else "",
            "result": worst["alert"], "severity": worst["alert"],
            "transition": " | ".join(transitions), "observation": " ".join(episode_observations),
            "description_summary": description_summary, "quantity_summary": quantity_summary,
            "cost_summary": cost_summary, "currency_summary": currency_summary,
            "cost_status": cost_status, "children": children,
        })

    # Los eventos con varios codigos se muestran una sola vez como caso de calidad,
    # no como un intervalo repetido por cada pareja contigua.
    for event in eventos:
        condition = key(event[10]) if len(event) > 10 else ""
        if upper_key(condition) not in {"", "SIN IDENTIFICAR", "DOBLE SALIDA, REVISAR"}:
            continue
        event_date = as_date(event[0])
        padron = key(event[2])
        family = key(flota_by_padron.get(padron, ["", "", "", ""])[3])
        case_type = "MULTIPLES CODIGOS" if upper_key(condition) == "DOBLE SALIDA, REVISAR" else "CONDICION NO RESUELTA"
        children = event_movements(event, family, "SALIDA A REVISAR", observation="Revisar los codigos asociados al mismo evento.")
        cost_summary, currency_summary, cost_status = summarize_costs(children)
        hierarchical_cases.append({
            "source_id": f"Q-{padron}-{date_text(event_date)}-{key(event[1])}-{upper_key(event[6])}",
            "type": case_type, "padron": padron, "family": family, "system": key(event[7]),
            "component": key(event[6]), "start": event_date, "last": event_date, "events": 1,
            "codes": len([value for value in key(event[3]).split(" | ") if value]), "condition": condition or "Sin identificar",
            "km": "", "days": "", "reference": "", "reference_source": "", "pct": "", "result": "Revisar", "severity": "Revisar",
            "transition": "", "observation": "La condicion del componente no puede resolverse automaticamente.",
            "description_summary": summarize_descriptions(children),
            "quantity_summary": summarize_quantities(children),
            "cost_summary": cost_summary, "currency_summary": currency_summary,
            "cost_status": cost_status, "children": children,
        })

    hierarchical_cases.sort(key=lambda item: (
        -(item["last"].toordinal() if isinstance(item["last"], date) else 0),
        severity_rank.get(upper_key(item["severity"]), 9), item["padron"], upper_key(item["component"]), item["source_id"],
    ))
    view_case_rows = []
    view_detail_rows = []
    id_counter = defaultdict(int)
    for case in hierarchical_cases:
        last_date = case["last"] if isinstance(case["last"], date) else as_date(case["last"])
        prefix = "SR" if case["type"] == "SALIDA REPETIDA" else "QC"
        counter_key = (prefix, case["padron"], date_text(last_date))
        id_counter[counter_key] += 1
        case_id = f"{prefix}-{case['padron']}-{last_date.strftime('%Y%m%d') if last_date else 'SINFECHA'}-{id_counter[counter_key]:02d}"
        view_case_rows.append([
            case_id, case["type"], case["padron"], case["family"], case["system"], case["component"],
            date_text(case["start"]), date_text(case["last"]), case["events"], case["codes"], case["condition"],
            round(case["km"], 3) if isinstance(case["km"], (int, float)) else "",
            case["days"], round(case["reference"], 3) if isinstance(case["reference"], (int, float)) else "",
            round(case["pct"], 6) if isinstance(case["pct"], (int, float)) else "", case["result"], case["severity"],
            case["transition"], case["observation"], case.get("reference_source", ""),
            case.get("description_summary", ""), case.get("quantity_summary", ""),
            case.get("cost_summary", ""), case.get("currency_summary", ""), case.get("cost_status", "INCOMPLETO"),
        ])
        for order, child in enumerate(case["children"], 1):
            view_detail_rows.append([
                case_id, order, child["role"], child["date"], child["ot"], child["padron"], child["family"],
                child["system"], child["component"], child["code"], child["description"], child["quantity"], child["unit"],
                child["condition"], child["km"], child["days"], child["km_delta"], child["pct"], child["observation"],
                child["reference"], child["reference_source"], child.get("cost", ""), child.get("currency", ""),
            ])

    quality_rows.sort(key=lambda row: (upper_key(row[0]), row[1], upper_key(row[4]), row[7]))
    list_columns = [
        sorted({key(row[index]) for row in view_case_rows if key(row[index])}, key=upper_key)
        for index in (2, 5)
    ]
    max_list_rows = max((len(values) for values in list_columns), default=0)
    sr_list_rows = [
        [values[row_index] if row_index < len(values) else "" for values in list_columns]
        for row_index in range(max_list_rows)
    ]
    return {
        "SR Casos": ([
            "ID_CASO", "MES_REPETIDA", "PADRON", "FAMILIA_BUS", "SISTEMA", "COMPONENTE",
            "FECHA_ANTERIOR", "OT_ANTERIOR", "CODIGO_ANTERIOR", "CONDICION_ANTERIOR", "KM_ANTERIOR",
            "FECHA_REPETIDA", "OT_REPETIDA", "CODIGO_REPETIDO", "CONDICION_REPETIDA", "KM_REPETIDA",
            "DIAS_ENTRE", "KM_ENTRE", "VIDA_REFERENCIA", "FUENTE_VIDA", "INTERVALOS_HISTORICOS",
            "PCT_VIDA_CONSUMIDA", "ALERTA", "TRANSICION", "EPISODIO_SALIDAS", "OBSERVACION",
        ], case_rows),
        "SR Calidad": ([
            "TIPO", "PADRON", "FAMILIA_BUS", "SISTEMA", "COMPONENTE", "FECHA_ANTERIOR",
            "OT_ANTERIOR", "FECHA_ACTUAL", "OT_ACTUAL", "DETALLE", "ACCION_SUGERIDA",
        ], quality_rows),
        "SR Parametros": (["PARAMETRO", "VALOR", "UNIDAD", "RESUMEN"], [
            ["UMBRAL_CON_REFERENCIA", threshold_pct, "porcentaje", "Caso si consume menos de este porcentaje de VIDA_REFERENCIA"],
            ["LIMITE_CRITICO", 0.25, "porcentaje", "Critico por debajo de este porcentaje"],
            ["LIMITE_ALTO", 0.50, "porcentaje", "Alto desde Critico hasta este porcentaje"],
            ["LIMITE_MEDIO", threshold_pct, "porcentaje", "Medio desde Alto hasta el umbral de deteccion"],
            ["RESPALDO_SIN_REFERENCIA_DIAS", fallback_days, "dias", "Sin referencia: detectar por dias"],
            ["RESPALDO_SIN_REFERENCIA_KM", fallback_km, "km", "Sin referencia: detectar por kilometros"],
            ["CONDICION_INTERVALO", "Pieza instalada en la salida anterior", "texto", "La condicion pertenece a la pieza que inicio el intervalo"],
        ]),
        "SR Vista Casos": ([
            "ID_CASO_VISTA", "TIPO_CASO", "PADRON", "FAMILIA_BUS", "SISTEMA", "COMPONENTE",
            "FECHA_INICIO", "FECHA_ULTIMA", "EVENTOS", "CODIGOS_DISTINTOS", "CONDICION_RESUMEN",
            "KM_ENTRE", "DIAS_ENTRE", "VIDA_REFERENCIA", "PCT_VIDA_CONSUMIDA", "RESULTADO",
            "SEVERIDAD", "TRANSICION", "OBSERVACION", "FUENTE_VIDA_REFERENCIA", "DESCRIPCION_RESUMEN",
            "CANTIDAD_UNIDAD_RESUMEN", "COSTO_ESTIMADO_RESUMEN", "MONEDA_RESUMEN", "ESTADO_COSTO_RESUMEN",
        ], view_case_rows),
        "SR Vista Detalle": ([
            "ID_CASO_VISTA", "ORDEN_DETALLE", "ROL", "FECHA", "OT", "PADRON", "FAMILIA_BUS",
            "SISTEMA", "COMPONENTE", "CODIGO_PRODUCTO", "DESCRIPCION", "CANTIDAD", "UNIDAD", "CONDICION",
            "KM_EVENTO", "DIAS_DESDE_ANTERIOR", "KM_DESDE_ANTERIOR", "PCT_VIDA_CONSUMIDA", "OBSERVACION",
            "VIDA_REFERENCIA", "FUENTE_VIDA_REFERENCIA", "COSTO_ESTIMADO", "MONEDA",
        ], view_detail_rows),
        "SR Listas": (["PADRON", "COMPONENTE"], sr_list_rows),
    }


def build_ficha_component_catalog(components, master_rows, eventos):
    """Crea las opciones de Ficha Componente sin mezclar selector y calculo."""
    display_by_key = {}
    for comp, _sistema, _freq in components.values():
        comp_key = upper_key(comp)
        if comp_key and comp_key not in display_by_key:
            display_by_key[comp_key] = key(comp)

    repaired = set()
    for row in master_rows:
        if not is_active(row.get("Activo en Ficha")):
            continue
        comp_key = upper_key(row.get("Componente Controlado"))
        if comp_key and upper_key(row.get("Codigo Producto")).endswith(".R"):
            repaired.add(comp_key)
    for ev in eventos:
        if len(ev) > 10 and upper_key(ev[10]) == "REPARADO":
            repaired.add(upper_key(ev[6]))

    rows = []
    for comp_key, comp in sorted(display_by_key.items(), key=lambda item: item[1].upper()):
        is_repairable = comp_key in repaired
        rows.append([comp, comp, "", "SI" if is_repairable else "NO"])
        if is_repairable:
            rows.append([f"{comp} - NUEVO", comp, "Nuevo", "SI"])
            rows.append([f"{comp} - REPARADO", comp, "Reparado", "SI"])
    return rows


def build_ac_component_catalog(ana_salidas):
    """Opciones de Analisis Componentes basadas solo en salidas clasificadas."""
    display_by_key = {}
    repaired = set()
    for row in ana_salidas:
        comp = key(row[9]) if len(row) > 9 else ""
        comp_key = upper_key(comp)
        if not comp_key:
            continue
        display_by_key.setdefault(comp_key, comp)
        if condition_from_code(row[5] if len(row) > 5 else "") == "Reparado":
            repaired.add(comp_key)

    rows = []
    for comp_key, comp in sorted(display_by_key.items(), key=lambda item: item[1].upper()):
        is_repairable = comp_key in repaired
        rows.append([comp, comp, "", "SI" if is_repairable else "NO"])
    return rows


def build_ac_historical_performance(
    sources: dict[str, list[dict[str, Any]]],
    historial: list[list[Any]],
    life_refs: dict[str, Any],
    flota_by_padron: dict[str, list[Any]],
    ana_salidas: list[list[Any]],
) -> dict[str, tuple[list[str], list[list[Any]]]]:
    """Prepara frecuencias e intervalos para el panel historico de Analisis Componentes."""
    min_history = int(num(life_refs.get("min_selected"), 4))
    exact_plan, component_plan = build_family_component_frequency_lookup(
        sources.get("PlanComponentes", []), sources.get("Maestro", [])
    )

    family_display: dict[str, str] = {}
    for flota in flota_by_padron.values():
        if len(flota) > 3 and key(flota[3]):
            family_display.setdefault(normalized_family_key(flota[3]), key(flota[3]))
    for row in sources.get("PlanComponentes", []):
        if key(row.get("FAMILIA")):
            family_display.setdefault(normalized_family_key(row.get("FAMILIA")), key(row.get("FAMILIA")))

    master_by_component: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    master_by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in sources.get("Maestro", []):
        if not is_active(row.get("Activo en Ficha")):
            continue
        code = upper_key(row.get("Codigo Producto"))
        component = key(row.get("Componente Controlado"))
        system = key(row.get("Sistema"))
        if not code or not component or not system:
            continue
        record = {
            "code": code,
            "component": component,
            "system": system,
            "condition": upper_key(condition_from_code(code)),
            "master_frequency": num(row.get("Frecuencia Km")),
        }
        master_by_component[(upper_key(component), upper_key(system), record["condition"])].append(record)
        master_by_code[code].append(record)

    combinations: set[tuple[str, str, str, str]] = set()
    display_names: dict[tuple[str, str], tuple[str, str]] = {}
    for row in ana_salidas:
        component = key(row[9]) if len(row) > 9 else ""
        system = key(row[10]) if len(row) > 10 else ""
        family = key(row[4]) if len(row) > 4 else ""
        condition = upper_key(condition_from_code(row[5] if len(row) > 5 else ""))
        if not component or not system or not family or condition not in {"NUEVO", "REPARADO"}:
            continue
        component_u, system_u = upper_key(component), upper_key(system)
        family_norm = normalized_family_key(family)
        family_display.setdefault(family_norm, family)
        display_names[(component_u, system_u)] = (component, system)
        combinations.add((component_u, system_u, condition, family_norm))

    # El plan puede contener una frecuencia aunque no haya una salida reciente.
    for row in sources.get("PlanComponentes", []):
        if not is_active(row.get("ACTIVO_PLAN")):
            continue
        activity_types = {part.strip() for part in upper_key(row.get("TIPOS_ACTIVIDAD")).split("|") if part.strip()}
        if "CAMBIO" not in activity_types:
            continue
        code = upper_key(row.get("CODIGO_PRODUCTO"))
        family_norm = normalized_family_key(row.get("FAMILIA"))
        for master in master_by_code.get(code, []):
            component_u = upper_key(master["component"])
            system_u = upper_key(master["system"])
            display_names[(component_u, system_u)] = (master["component"], master["system"])
            combinations.add((component_u, system_u, master["condition"], family_norm))

    # Los eventos multicodigo mixtos son limites historicos generales. Se
    # muestran cuando Condicion=TODOS, sin mezclarlos con Nuevo o Reparado.
    for row in historial:
        if len(row) < 13 or not bool(row[10]) or upper_key(row[12]) != "GENERAL":
            continue
        padron = key(row[0])
        family = key(flota_by_padron.get(padron, ["", "", "", ""])[3])
        component = key(row[1])
        system = key(row[2])
        if not family or not component or not system:
            continue
        component_u, system_u = upper_key(component), upper_key(system)
        family_norm = normalized_family_key(family)
        family_display.setdefault(family_norm, family)
        display_names[(component_u, system_u)] = (component, system)
        combinations.add((component_u, system_u, "GENERAL", family_norm))

    cache_rows: list[list[Any]] = []
    for component_u, system_u, condition, family_norm in sorted(combinations):
        component, system = display_names.get((component_u, system_u), (component_u, system_u))
        family = family_display.get(family_norm, family_norm)
        codes = master_by_component.get((component_u, system_u, condition), [])
        plan_values: set[float] = set()
        master_values: set[float] = set()
        reference_values: list[float] = []
        reference_sources: list[str] = []

        family_stat = life_refs.get("familia", {}).get((upper_key(family), component_u, system_u, condition))
        fleet_stat = life_refs.get("flota", {}).get((component_u, system_u, condition))
        family_intervals = int(family_stat[1]) if family_stat else 0
        fleet_intervals = int(fleet_stat[1]) if fleet_stat else 0
        family_life = float(family_stat[0]) if family_stat and family_intervals >= min_history else 0.0
        fleet_life = float(fleet_stat[0]) if fleet_stat and fleet_intervals >= min_history else 0.0
        historical_life = family_life or fleet_life
        historical_source = "Historico de la familia" if family_life else "Historico de la flota" if fleet_life else "Sin historial suficiente"
        historical_intervals = family_intervals if family_life else fleet_intervals

        for master in codes:
            master_frequency = num(master["master_frequency"])
            if master_frequency > 0:
                master_values.add(master_frequency)
            official, official_source = resolve_component_frequency(
                family, master["code"], component, master_frequency, exact_plan, component_plan
            )
            plan_exact = exact_plan.get((family_norm, master["code"]))
            if plan_exact:
                plan_values.add(float(plan_exact))
            elif component_plan.get((family_norm, component_u)):
                plan_values.add(float(component_plan[(family_norm, component_u)]))
            reference, source, _intervals = resolve_life_reference_value(
                condition, official, official_source,
                historical_life, historical_source, historical_intervals,
            )
            if reference > 0:
                reference_values.append(reference)
                if source not in reference_sources:
                    reference_sources.append(source)

        if not codes and historical_life > 0:
            reference_values.append(historical_life)
            reference_sources.append(historical_source)

        condition_display = "GENERAL — MULTICÓDIGO MIXTO" if condition == "GENERAL" else condition.title()
        cache_rows.append([
            component, system, condition_display, family,
            min(plan_values) if plan_values else "", max(plan_values) if plan_values else "", len(plan_values),
            min(master_values) if master_values else "", max(master_values) if master_values else "", len(master_values),
            family_life or "", family_intervals, fleet_life or "", fleet_intervals,
            min(reference_values) if reference_values else "",
            max(reference_values) if reference_values else "",
            " | ".join(reference_sources) if reference_sources else TXT_SIN_REFERENCIA,
        ])

    interval_rows: list[list[Any]] = []
    for row in historial:
        if len(row) < 13 or not bool(row[10]):
            continue
        padron = key(row[0])
        family = key(flota_by_padron.get(padron, ["", "", "", ""])[3])
        condition = key(row[12])
        if upper_key(condition) not in {"NUEVO", "REPARADO", "GENERAL"}:
            continue
        condition_display = "GENERAL — MULTICÓDIGO MIXTO" if upper_key(condition) == "GENERAL" else condition
        interval_rows.append([
            padron, family, key(row[2]), key(row[1]), condition_display,
            row[3], row[5], num(row[7]),
        ])

    return {
        "Cache AC Desempeno": ([
            "COMPONENTE", "SISTEMA", "CONDICION", "FAMILIA_BUS",
            "PLAN_MIN_KM", "PLAN_MAX_KM", "PLAN_VALORES",
            "MAESTRO_MIN_KM", "MAESTRO_MAX_KM", "MAESTRO_VALORES",
            "VIDA_HIST_FAMILIA_KM", "INTERVALOS_FAMILIA",
            "VIDA_HIST_FLOTA_KM", "INTERVALOS_FLOTA",
            "REFERENCIA_MIN_KM", "REFERENCIA_MAX_KM", "FUENTE_REFERENCIA",
        ], cache_rows),
        "Cache AC Intervalos Vida": ([
            "PADRON", "FAMILIA_BUS", "SISTEMA", "COMPONENTE", "CONDICION",
            "FECHA_INICIO", "FECHA_FIN", "INTERVALO_KM",
        ], interval_rows),
    }


def build_seguimiento(flota_rows, eventos, components, vida_sum, vida_n, params, life_refs=None, insufficient_events=None):
    threshold = num(params.get("UMBRAL_PROXIMO_PCT"), 0.1)
    life_refs = life_refs or {"padron": {}, "familia": {}, "flota": {}, "min_pad": 2, "min_family": 5, "min_family_pads": 2, "min_fleet": 10, "min_fleet_pads": 3, "min_selected": 4}
    last_event = {}
    for ev in eventos:
        k = (ev[2], ev[6].upper(), ev[7].upper())
        marker = (as_date(ev[0]), float(ev[9]))
        if k not in last_event or marker > last_event[k][0]:
            last_event[k] = (marker, ev)
    last_insufficient = {}
    for movement in insufficient_events or []:
        if len(movement) < 11:
            continue
        k = (key(movement[2]), upper_key(movement[6]), upper_key(movement[7]))
        marker = (as_date(movement[0]), num(movement[8]), key(movement[1]))
        if marker[0] is None:
            continue
        if k not in last_insufficient or marker > last_insufficient[k][0]:
            last_insufficient[k] = (marker, movement)
    rows = []
    for f in flota_rows:
        p, familia, status, km_actual = f[0], f[3], upper_key(f[2]), float(f[8])
        last_km_date = f[9]
        daily_average = f[12] if len(f) > 12 else ""
        average_source = f[13] if len(f) > 13 else "Sin estimacion"
        for (_comp_u, _sist_u), c in sorted(components.items(), key=lambda x: (upper_key(x[1][1]), upper_key(x[1][0]))):
            comp, sistema, _catalog_freq = c
            k = (p, comp.upper(), sistema.upper())
            ev = last_event.get(k, (None, None))[1]
            insufficient = last_insufficient.get(k, (None, None))[1]
            if ev:
                fecha, ot, codigo, km_ult = ev[0], ev[1], ev[3], float(ev[9])
                km_desde = km_actual - km_ult
                condition = key(ev[10]) if len(ev) > 10 else condition_from_code(codigo)
                freq = num(ev[11]) if len(ev) > 11 else 0
                frequency_source = key(ev[12]) if len(ev) > 12 else "Frecuencia oficial del codigo"
            else:
                fecha, ot, codigo, km_ult, km_desde = TXT_SIN_REGISTRO, "", "", "", TXT_SIN_REGISTRO
                condition, freq, frequency_source = TXT_SIN_REGISTRO, 0, ""

            # Una entrega menor a la cantidad minima no es un cambio. Si no
            # existe un cambio valido, se muestra para trazabilidad sin crear
            # vida, historial ni proyeccion. Si ya existe uno, se conserva
            # como ancla y la entrega insuficiente queda advertida en FUENTE.
            insufficient_note = ""
            insufficient_is_latest = False
            if insufficient and (
                ev is None
                or (as_date(insufficient[0]) or date.min) > (as_date(ev[0]) or date.min)
            ):
                insufficient_is_latest = True
                insufficient_note = (
                    f"Salida posterior no alcanza para cambio: {insufficient[0]} | "
                    f"OT {insufficient[1]} | {insufficient[3]}"
                )
                fecha, ot, codigo = insufficient[0], insufficient[1], insufficient[3]
                condition = insufficient[9]
                km_ult = insufficient[8] or ""
                km_desde = "No alcanza para cambio"
                frequency_source = insufficient_note

            family_u = upper_key(familia)
            condition_u = upper_key(condition)
            pad_stat = life_refs["padron"].get((p, comp.upper(), sistema.upper(), condition_u))
            family_stat = life_refs["familia"].get((family_u, comp.upper(), sistema.upper(), condition_u))
            fleet_stat = life_refs["flota"].get((comp.upper(), sistema.upper(), condition_u))
            pad_life = pad_stat[0] if pad_stat else TXT_SIN_REGISTRO
            family_life = family_stat[0] if family_stat else TXT_SIN_REGISTRO
            fleet_life = fleet_stat[0] if fleet_stat else TXT_SIN_REGISTRO
            pad_intervals = int(pad_stat[1]) if pad_stat else 0
            family_intervals = int(family_stat[1]) if family_stat else 0
            fleet_intervals = int(fleet_stat[1]) if fleet_stat else 0
            historical_life, historical_source, historical_intervals = select_historical_life(
                life_refs, p, familia, comp, sistema, condition
            )

            if condition_u == "DOBLE SALIDA, REVISAR":
                vida_ref = 0.0
                fuente_vida = "Doble salida, revisar"
                intervalos_ref = 0
                confianza_ref = "Sin datos"
            elif insufficient_is_latest:
                vida_ref = 0.0
                fuente_vida = insufficient_note or "No alcanza para cambio"
                intervalos_ref = 0
                confianza_ref = "Sin datos"
            elif ev is None:
                vida_ref = 0.0
                fuente_vida = "Sin cambio registrado"
                intervalos_ref = 0
                confianza_ref = "Sin datos"
            elif condition_u in {"", "SIN IDENTIFICAR", "SIN REGISTRO"}:
                vida_ref = 0.0
                fuente_vida = "Condicion no identificada"
                intervalos_ref = 0
                confianza_ref = "Sin datos"
            elif condition_u == "REPARADO" and freq and historical_life:
                if float(historical_life) < float(freq):
                    vida_ref = float(historical_life)
                    level = historical_source.replace("Historico ", "").strip()
                    fuente_vida = f"Historico reparado {level} menor que frecuencia"
                else:
                    vida_ref = float(freq)
                    if frequency_source.startswith("Plan familiar"):
                        fuente_vida = "Plan familiar menor o igual al historico"
                    else:
                        fuente_vida = "Frecuencia oficial menor o igual al historico"
                intervalos_ref = historical_intervals
                confianza_ref = "Alta" if historical_source == "Historico del padron" else "Media"
            elif freq:
                vida_ref = float(freq)
                fuente_vida = frequency_source or "Frecuencia oficial del codigo"
                intervalos_ref = historical_intervals
                confianza_ref = "Alta"
            elif historical_life:
                vida_ref = float(historical_life)
                fuente_vida = historical_source
                intervalos_ref = historical_intervals
                if historical_source == "Historico del padron":
                    confianza_ref = "Alta"
                elif historical_source == "Historico de la familia":
                    confianza_ref = "Media"
                else:
                    confianza_ref = "Media" if historical_intervals >= 8 else "Baja"
            else:
                vida_ref = 0.0
                fuente_vida = TXT_SIN_REFERENCIA
                intervalos_ref = historical_intervals
                confianza_ref = "Sin datos"

            if status != STATUS_OPERATIVO:
                estado = "Inoperativo"
            elif insufficient_is_latest:
                estado = "No alcanza para cambio"
            elif ev is None:
                estado = TXT_SIN_REGISTRO
            elif not vida_ref:
                estado = TXT_SIN_REFERENCIA
            elif km_desde >= vida_ref:
                estado = "Vencido"
            elif vida_ref - km_desde <= vida_ref * threshold:
                estado = "Proximo"
            else:
                estado = "Vigente"
            vida = pad_life if pad_stat else family_life if family_stat else fleet_life
            restante = vida_ref - km_desde if isinstance(km_desde, float) and vida_ref else ""
            if insufficient_is_latest:
                frequency_display = "No alcanza para cambio"
            elif ev is None:
                frequency_display = "Sin codigo instalado"
            elif condition_u == "DOBLE SALIDA, REVISAR":
                frequency_display = ""
            else:
                frequency_display = freq or TXT_SIN_FRECUENCIA
            estimated_days, estimated_date = ("", "")
            if status == STATUS_OPERATIVO and ev is not None and vida_ref and not insufficient_is_latest:
                estimated_days, estimated_date = projected_date(last_km_date, restante, daily_average)
            if ev is not None and insufficient_note and not insufficient_is_latest:
                fuente_vida = f"{fuente_vida}; {insufficient_note}" if fuente_vida else insufficient_note
            rows.append([
                p, familia, comp, sistema, frequency_display, km_actual,
                fecha, ot, codigo, km_ult, km_desde, restante, estado, vida,
                vida_ref or "", fuente_vida, intervalos_ref, confianza_ref,
                pad_life, family_life, fleet_life,
                condition,
                "No alcanza para cambio" if insufficient_is_latest else historical_life,
                insufficient_note if insufficient_is_latest else historical_source,
                0 if insufficient_is_latest else historical_intervals,
                pad_intervals, family_intervals, fleet_intervals,
                daily_average, average_source, estimated_days, estimated_date,
            ])
    return rows


def avg(values: list[float]) -> float | str:
    return round(sum(values) / len(values), 2) if values else TXT_SIN_REGISTRO


def min_or_text(values: list[float]) -> float | str:
    return round(min(values), 2) if values else TXT_SIN_REGISTRO


def max_or_text(values: list[float]) -> float | str:
    return round(max(values), 2) if values else TXT_SIN_REGISTRO


def period_labels(fecha: Any) -> dict[str, str]:
    d = as_date(fecha)
    if d is None:
        return {"DIA": "", "SEMANA": "", "MES": "", "ANIO": ""}
    iso = d.isocalendar()
    return {
        "DIA": d.strftime("%Y-%m-%d"),
        "SEMANA": f"{iso.year}-W{iso.week:02d}",
        "MES": d.strftime("%Y-%m"),
        "ANIO": str(d.year),
    }


def build_fact_comun_outputs(ana_salidas: list[list[Any]], eventos: list[list[Any]], historial: list[list[Any]]) -> dict[str, tuple[list[str], list[list[Any]]]]:
    return {
        "FC Salidas Clasif": (["FECHA", "MES", "OT", "PADRON", "FAMILIA_BUS", "CODIGO_PRODUCTO", "DESCRIPCION", "CANTIDAD", "MOVIMIENTOS", "COMPONENTE", "SISTEMA", "FRECUENCIA_KM", "PRECIO_REFERENCIAL", "MONEDA", "COSTO_ESTIMADO", "KM_SALIDA"], ana_salidas),
        "FC Eventos Cambio": (EVENTOS_CAMBIO_HEADERS, eventos),
        "FC Historial Intervalos": (HISTORIAL_INTERVALOS_HEADERS, historial),
    }


def build_analisis_general(ana_salidas: list[list[Any]], flota_by_padron: dict[str, list[Any]]) -> dict[str, tuple[list[str], list[list[Any]]]]:
    ref_dates = [as_date(r[0]) for r in ana_salidas if as_date(r[0]) is not None]
    ref_date = max(ref_dates) if ref_dates else date.today()

    total_qty = sum(num(r[7]) for r in ana_salidas)
    total_cost = sum(num(r[14]) for r in ana_salidas)
    padrones = {r[3] for r in ana_salidas if r[3]}
    familias = {r[4] for r in ana_salidas if r[4]}
    sistemas = {r[10] for r in ana_salidas if r[10]}
    componentes = {r[9] for r in ana_salidas if r[9]}
    codigos = {r[5] for r in ana_salidas if r[5]}
    ultima = date_text(ref_date) if ana_salidas else ""

    kpis = [
        ["TOTAL_SALIDAS_CLASIFICADAS", len(ana_salidas)],
        ["CANTIDAD_TOTAL", total_qty],
        ["COSTO_TOTAL", total_cost or ""],
        ["PADRONES_AFECTADOS", len(padrones)],
        ["FAMILIAS_AFECTADAS", len(familias)],
        ["SISTEMAS_AFECTADOS", len(sistemas)],
        ["COMPONENTES_CON_SALIDAS", len(componentes)],
        ["CODIGOS_ERP_USADOS", len(codigos)],
        ["ULTIMA_SALIDA", ultima],
    ]

    evolucion = defaultdict(lambda: [0, 0.0, 0.0])
    rankings = defaultdict(lambda: [0, 0.0, 0.0, set(), ""])
    matriz = defaultdict(lambda: [0, 0.0, 0.0, set()])
    comp_totals = defaultdict(lambda: [0, 0.0, 0.0, ""])

    for r in ana_salidas:
        fecha, mes, _ot, p, fam, code, _desc, qty, _movs, comp, sistema, _freq, _price, _currency, cost, _km = r
        qty_n = num(qty)
        cost_n = num(cost)
        for desglose, grupo in [("TOTAL", "TOTAL"), ("SISTEMA", sistema), ("FAMILIA", fam)]:
            if grupo:
                vals = evolucion[(mes, desglose, grupo)]
                vals[0] += 1
                vals[1] += qty_n
                vals[2] += cost_n
        for dimension, grupo in [
            ("SISTEMA", sistema),
            ("FAMILIA", fam),
            ("PADRON", p),
            ("CODIGO_ERP", code),
            ("COMPONENTE", comp),
        ]:
            if not grupo:
                continue
            vals = rankings[(dimension, grupo)]
            vals[0] += 1
            vals[1] += qty_n
            vals[2] += cost_n
            vals[3].add(p)
            vals[4] = max(vals[4], fecha)
        if fam and sistema:
            vals = matriz[(fam, sistema)]
            vals[0] += 1
            vals[1] += qty_n
            vals[2] += cost_n
            vals[3].add(p)
        if comp:
            vals = comp_totals[(comp, sistema)]
            vals[0] += 1
            vals[1] += qty_n
            vals[2] += cost_n
            vals[3] = max(vals[3], fecha)

    evolucion_rows = [
        [mes, desglose, grupo, vals[0], vals[1], vals[2] or ""]
        for (mes, desglose, grupo), vals in evolucion.items()
    ]

    ranking_rows = []
    for dimension in ["SISTEMA", "FAMILIA", "PADRON", "CODIGO_ERP", "COMPONENTE"]:
        rows = [
            [dimension, grupo, vals[0], vals[1], vals[2] or "", len(vals[3]), vals[4]]
            for (dim, grupo), vals in rankings.items()
            if dim == dimension
        ]
        ranking_rows.extend(sorted(rows, key=lambda x: (-x[2], x[1]))[:20])

    total_comp_salidas = sum(vals[0] for vals in comp_totals.values())
    acumulado = 0.0
    pareto_rows = []
    for (comp, sistema), vals in sorted(comp_totals.items(), key=lambda x: (-x[1][0], x[0][0]))[:50]:
        pct = vals[0] / total_comp_salidas if total_comp_salidas else 0.0
        acumulado += pct
        pareto_rows.append([comp, sistema, vals[0], vals[1], vals[2] or "", round(pct, 4), round(acumulado, 4), vals[3]])

    matriz_rows = []
    for (fam, sistema), vals in matriz.items():
        km_total = sum(num(flota_by_padron.get(p, [""] * 9)[8]) for p in vals[3])
        norm = (vals[0] / km_total * 10000) if km_total else ""
        matriz_rows.append([fam, sistema, vals[0], vals[1], vals[2] or "", len(vals[3]), km_total or "", round(norm, 4) if norm != "" else ""])

    return {
        "AG KPIs": (["METRICA", "VALOR"], kpis),
        "AG Evolucion": (["PERIODO", "DESGLOSE", "GRUPO", "SALIDAS", "CANTIDAD", "COSTO"], sorted(evolucion_rows, key=lambda x: (x[0], x[1], x[2]))),
        "AG Ranking Impacto": (["DIMENSION", "GRUPO", "SALIDAS", "CANTIDAD", "COSTO", "PADRONES_AFECTADOS", "ULTIMA_SALIDA"], ranking_rows),
        "AG Pareto Comp": (["COMPONENTE", "SISTEMA", "SALIDAS", "CANTIDAD", "COSTO", "PCT_TOTAL", "PCT_ACUMULADO", "ULTIMA_SALIDA"], pareto_rows),
        "AG Matriz Fam Sist": (["FAMILIA_BUS", "SISTEMA", "SALIDAS", "CANTIDAD", "COSTO", "PADRONES", "KM_TOTAL", "SALIDAS_10000KM"], sorted(matriz_rows, key=lambda x: (-x[2], x[0], x[1]))),
    }


def build_analisis_componentes_dashboard(ana_salidas: list[list[Any]]) -> dict[str, tuple[list[str], list[list[Any]]]]:
    by_comp = defaultdict(lambda: [0, 0.0, 0.0, set(), set(), ""])
    consumo = defaultdict(lambda: [0, 0.0, 0.0])
    rankings = defaultdict(lambda: [0, 0.0, 0.0, set(), ""])
    detalle = []

    for r in ana_salidas:
        fecha, mes, ot, p, fam, code, desc, qty, _movs, comp, sistema, _freq, _price, _currency, cost, km_salida = r
        qty_n = num(qty)
        cost_n = num(cost)
        condition = upper_key(condition_from_code(code))
        scopes = ["TODOS"]
        if condition in {"NUEVO", "REPARADO"}:
            scopes.append(condition)
        for scope in scopes:
            for comp_key, sistema_key in [(comp, sistema), ("TODOS", "TODOS")]:
                vals = by_comp[(comp_key, sistema_key, scope)]
                vals[0] += 1
                vals[1] += qty_n
                vals[2] += cost_n
                vals[3].add(p)
                vals[4].add(code)
                vals[5] = max(vals[5], fecha)

                cvals = consumo[(comp_key, sistema_key, scope, mes)]
                cvals[0] += 1
                cvals[1] += qty_n
                cvals[2] += cost_n

            for dimension, grupo in [("PADRON", p), ("FAMILIA", fam), ("CODIGO_ERP", code), ("SISTEMA", sistema)]:
                if not grupo:
                    continue
                vals = rankings[(comp, sistema, scope, dimension, grupo)]
                vals[0] += 1
                vals[1] += qty_n
                vals[2] += cost_n
                vals[3].add(p)
                vals[4] = max(vals[4], fecha)

        detalle.append([fecha, ot, p, fam, code, condition_from_code(code), desc, qty, comp, sistema, cost or "", km_salida])

    kpi_rows = [
        [comp, sistema, condition, vals[0], vals[1], vals[2] or "", vals[5], len(vals[3]), len(vals[4])]
        for (comp, sistema, condition), vals in by_comp.items()
    ]
    consumo_rows = [
        [comp, sistema, condition, mes, vals[0], vals[1], vals[2] or ""]
        for (comp, sistema, condition, mes), vals in consumo.items()
    ]

    ranking_rows = []
    for comp in sorted({key_[0] for key_ in rankings}):
        comp_keys = [key_ for key_ in rankings if key_[0] == comp]
        for sistema in sorted({key_[1] for key_ in comp_keys}):
            for condition in sorted({key_[2] for key_ in comp_keys}):
                for dimension in ["PADRON", "FAMILIA", "CODIGO_ERP", "SISTEMA"]:
                    rows = [
                        [c, s, cond, dim, grupo, vals[0], vals[1], vals[2] or "", len(vals[3]), vals[4]]
                        for (c, s, cond, dim, grupo), vals in rankings.items()
                        if c == comp and s == sistema and cond == condition and dim == dimension
                    ]
                    ranking_rows.extend(sorted(rows, key=lambda x: (-x[5], x[4]))[:20])

    detalle_by_condition = defaultdict(list)
    for row in detalle:
        detalle_by_condition[(upper_key(row[8]), upper_key(row[9]), upper_key(row[5]))].append(row)
    detalle_rows = []
    for rows in detalle_by_condition.values():
        detalle_rows.extend(sorted(rows, key=lambda x: x[0], reverse=True)[:200])
    detalle_rows.sort(key=lambda x: x[0], reverse=True)

    return {
        "AC KPIs": (["COMPONENTE", "SISTEMA", "CONDICION", "TOTAL_SALIDAS", "CANTIDAD_TOTAL", "COSTO_TOTAL", "ULTIMA_SALIDA", "PADRONES_AFECTADOS", "CODIGOS_ERP"], sorted(kpi_rows, key=lambda x: (x[0] != "TODOS", x[2], -x[3], x[0]))),
        "AC Consumo": (["COMPONENTE", "SISTEMA", "CONDICION", "MES", "SALIDAS", "CANTIDAD", "COSTO"], sorted(consumo_rows, key=lambda x: (x[0], x[2], x[3]))),
        "AC Ranking Impacto": (["COMPONENTE", "SISTEMA", "CONDICION", "DIMENSION", "GRUPO", "SALIDAS", "CANTIDAD", "COSTO", "PADRONES_AFECTADOS", "ULTIMA_SALIDA"], ranking_rows),
        "AC Detalle Reciente": (["FECHA", "OT", "PADRON", "FAMILIA_BUS", "CODIGO_PRODUCTO", "CONDICION", "DESCRIPCION", "CANTIDAD", "COMPONENTE", "SISTEMA", "COSTO", "KM_SALIDA"], detalle_rows),
    }


def build_analisis_componentes(ana_salidas: list[list[Any]], flota_by_padron: dict[str, list[Any]], km_by_padron: dict[str, list[tuple[date, float, float]]]):
    ref_dates = [as_date(r[0]) for r in ana_salidas if as_date(r[0]) is not None]
    ref_date = max(ref_dates) if ref_dates else date.today()

    by_comp = defaultdict(list)
    by_padron = defaultdict(list)
    by_familia = defaultdict(list)
    by_mes = defaultdict(lambda: [0, 0.0, 0.0])
    by_code = defaultdict(lambda: [0, 0.0, 0.0, "", set(), set(), set()])
    by_interval = defaultdict(list)
    by_interval_condition = defaultdict(list)
    by_comp_scope = defaultdict(list)
    systems_by_component = defaultdict(set)
    lista_padrones, lista_familias, lista_sistemas, lista_componentes = set(), set(), set(), set()

    for r in ana_salidas:
        d = as_date(r[0])
        if d is None:
            continue
        fecha, mes, ot, p, fam, code, desc, qty, movs, comp, sistema, freq, price, currency, cost, km_salida = r
        qty_n = num(qty)
        cost_n = num(cost)
        km_n = num(km_salida)
        comp_key = (comp.upper(), sistema.upper())
        padron_key = (p, fam, comp.upper(), sistema.upper())
        fam_key = (fam, comp.upper(), sistema.upper())
        mes_key = (mes, sistema, comp)
        code_key = (comp.upper(), sistema.upper(), code, desc)
        condition = upper_key(condition_from_code(code))
        by_comp[comp_key].append(r)
        by_comp_scope[("TODOS", comp.upper(), sistema.upper())].append(r)
        if condition in {"NUEVO", "REPARADO"}:
            by_comp_scope[(condition, comp.upper(), sistema.upper())].append(r)
        by_padron[padron_key].append(r)
        by_familia[fam_key].append(r)
        by_mes[mes_key][0] += 1
        by_mes[mes_key][1] += qty_n
        by_mes[mes_key][2] += cost_n
        by_code[code_key][0] += 1
        by_code[code_key][1] += qty_n
        by_code[code_key][2] += cost_n
        by_code[code_key][3] = max(by_code[code_key][3], fecha)
        by_code[code_key][4].add(p)
        by_code[code_key][5].add(ot)
        by_code[code_key][6].add(currency)
        by_interval[(p, comp.upper(), sistema.upper())].append((d, km_n, r))
        if condition in {"NUEVO", "REPARADO"}:
            by_interval_condition[(p, comp.upper(), sistema.upper(), condition)].append((d, km_n, r))
        lista_padrones.add(p)
        lista_familias.add(fam)
        lista_sistemas.add(sistema)
        lista_componentes.add(comp)
        if comp and sistema:
            systems_by_component[upper_key(comp)].add(key(sistema))

    intervalos = []
    intervalo_stats = defaultdict(lambda: [[], []])
    intervalo_stats_scope = defaultdict(lambda: [[], []])

    def append_intervals(grouped_rows, condition_scope):
        for grouped_key, rows in grouped_rows.items():
            p, comp_u, sistema_u = grouped_key[:3]
            scope = condition_scope or grouped_key[3]
            rows.sort(key=lambda x: (x[0], x[1]))
            for prev, curr in zip(rows, rows[1:]):
                days = (curr[0] - prev[0]).days
                km_delta = curr[1] - prev[1]
                comp = curr[2][9]
                sistema = curr[2][10]
                fam = curr[2][4]
                estado = "Valido" if days > 0 and km_delta > 0 else "Revisar intervalo"
                intervalos.append([
                    p, fam, comp, sistema, scope, prev[2][0], curr[2][0], days,
                    prev[1], curr[1], km_delta, estado,
                ])
                if estado != "Valido":
                    continue
                intervalo_stats_scope[(scope, comp_u, sistema_u)][0].append(days)
                intervalo_stats_scope[(scope, comp_u, sistema_u)][1].append(km_delta)
                if scope == "TODOS":
                    intervalo_stats[(comp_u, sistema_u)][0].append(days)
                    intervalo_stats[(comp_u, sistema_u)][1].append(km_delta)
                    intervalo_stats[(p, fam, comp_u, sistema_u)][0].append(days)
                    intervalo_stats[(p, fam, comp_u, sistema_u)][1].append(km_delta)
                    intervalo_stats[(fam, comp_u, sistema_u)][0].append(days)
                    intervalo_stats[(fam, comp_u, sistema_u)][1].append(km_delta)

    append_intervals(by_interval, "TODOS")
    append_intervals(by_interval_condition, "")

    resumen_comp = []
    alertas = []
    for (comp_u, sistema_u), rows in by_comp.items():
        rows.sort(key=lambda x: x[0])
        last = rows[-1]
        comp, sistema = last[9], last[10]
        padrones = {r[3] for r in rows}
        ots = {r[2] for r in rows}
        codes = {r[5] for r in rows}
        qty_total = sum(num(r[7]) for r in rows)
        cost_total = sum(num(r[14]) for r in rows)
        freq_vals = [num(r[11]) for r in rows if num(r[11]) > 0]
        freq = min(freq_vals) if freq_vals else 0
        days_since = (ref_date - as_date(last[0])).days if as_date(last[0]) else ""
        flota = flota_by_padron.get(last[3], [])
        km_actual = num(flota[8]) if len(flota) > 8 else 0
        km_since = km_actual - num(last[15]) if km_actual and num(last[15]) else ""
        avg_days = avg(intervalo_stats[(comp_u, sistema_u)][0])
        avg_km = avg(intervalo_stats[(comp_u, sistema_u)][1])
        resumen_comp.append([
            comp, sistema, len(rows), qty_total, cost_total or "", last[0], days_since, km_since,
            avg_days, avg_km, len(padrones), len(ots), len(codes), freq or TXT_SIN_FRECUENCIA,
        ])

    for (condition, comp_u, sistema_u), rows in by_comp_scope.items():
        rows.sort(key=lambda x: x[0])
        last = rows[-1]
        comp, sistema = last[9], last[10]
        padrones = {r[3] for r in rows}
        codes = {r[5] for r in rows}
        freq_vals = [num(r[11]) for r in rows if num(r[11]) > 0]
        freq = min(freq_vals) if freq_vals else 0
        avg_km = avg(intervalo_stats_scope[(condition, comp_u, sistema_u)][1])
        if isinstance(avg_km, (int, float)) and freq and avg_km < freq * 0.7:
            alertas.append([comp, sistema, condition, "Alta recurrencia", f"Promedio {avg_km} km menor al 70% de frecuencia {freq}", len(rows), len(padrones), last[0]])
        if len(padrones) >= 5:
            alertas.append([comp, sistema, condition, "Alta dispersion", f"Afecta {len(padrones)} padrones", len(rows), len(padrones), last[0]])
        if len(codes) >= 5:
            alertas.append([comp, sistema, condition, "Revisar clasificacion", f"Usa {len(codes)} codigos ERP distintos", len(rows), len(padrones), last[0]])

    for comp_u, systems in systems_by_component.items():
        if len(systems) <= 1:
            continue
        rows = [row for (scope, current_comp, _system), values in by_comp_scope.items() if scope == "TODOS" and current_comp == comp_u for row in values]
        latest = max((row[0] for row in rows), default="")
        pads = {row[3] for row in rows if row[3]}
        alertas.append([
            key(rows[0][9]) if rows else comp_u, "VARIOS", "TODOS", "COMPONENTE_MULTISISTEMA",
            "Sistemas asociados: " + " | ".join(sorted(systems)), len(rows), len(pads), latest,
        ])

    resumen_padron = []
    for (p, fam, comp_u, sistema_u), rows in by_padron.items():
        rows.sort(key=lambda x: x[0])
        last = rows[-1]
        comp, sistema = last[9], last[10]
        qty_total = sum(num(r[7]) for r in rows)
        cost_total = sum(num(r[14]) for r in rows)
        ots = {r[2] for r in rows}
        avg_days = avg(intervalo_stats[(p, fam, comp_u, sistema_u)][0])
        avg_km = avg(intervalo_stats[(p, fam, comp_u, sistema_u)][1])
        score = len(rows) * 10 + (30 if isinstance(avg_km, (int, float)) and avg_km < 30000 else 0)
        resumen_padron.append([p, fam, comp, sistema, len(rows), qty_total, cost_total or "", last[0], avg_days, avg_km, len(ots), score])

    resumen_familia = []
    for (fam, comp_u, sistema_u), rows in by_familia.items():
        rows.sort(key=lambda x: x[0])
        last = rows[-1]
        comp, sistema = last[9], last[10]
        padrones = {r[3] for r in rows}
        ots = {r[2] for r in rows}
        qty_total = sum(num(r[7]) for r in rows)
        cost_total = sum(num(r[14]) for r in rows)
        avg_days = avg(intervalo_stats[(fam, comp_u, sistema_u)][0])
        avg_km = avg(intervalo_stats[(fam, comp_u, sistema_u)][1])
        resumen_familia.append([fam, comp, sistema, len(rows), qty_total, cost_total or "", len(padrones), len(ots), last[0], avg_days, avg_km])

    resumen_mes = [[mes, sistema, comp, vals[0], vals[1], vals[2] or ""] for (mes, sistema, comp), vals in by_mes.items()]
    resumen_codigo = []
    for (comp_u, sistema_u, code, desc), vals in by_code.items():
        currencies = " | ".join(sorted(x for x in vals[6] if x))
        resumen_codigo.append([code, desc, comp_u, sistema_u, vals[0], vals[1], vals[2] or "", currencies, vals[3], len(vals[4]), len(vals[5])])

    listas = []
    for tipo, values in [
        ("PADRON", lista_padrones),
        ("FAMILIA", lista_familias),
        ("SISTEMA", lista_sistemas),
        ("COMPONENTE", lista_componentes),
        ("VISTA", {"General", "Por padron", "Por familia"}),
    ]:
        for value in sorted(v for v in values if v):
            listas.append([tipo, value])

    outputs = {
        "Ana Salidas Clasificadas": (["FECHA", "MES", "OT", "PADRON", "FAMILIA_BUS", "CODIGO_PRODUCTO", "DESCRIPCION", "CANTIDAD", "MOVIMIENTOS", "COMPONENTE", "SISTEMA", "FRECUENCIA_KM", "PRECIO_REFERENCIAL", "MONEDA", "COSTO_ESTIMADO", "KM_SALIDA"], ana_salidas),
        "Ana Resumen Componente": (["COMPONENTE", "SISTEMA", "TOTAL_SALIDAS", "CANTIDAD_TOTAL", "COSTO_ESTIMADO", "ULTIMA_SALIDA", "DIAS_DESDE_ULTIMA", "KM_DESDE_ULTIMA", "FREC_PROM_DIAS", "FREC_PROM_KM", "PADRONES_AFECTADOS", "OTS", "CODIGOS_ERP", "FRECUENCIA_TEORICA"], sorted(resumen_comp, key=lambda x: (-x[2], x[1], x[0]))),
        "Ana Resumen Padron": (["PADRON", "FAMILIA_BUS", "COMPONENTE", "SISTEMA", "TOTAL_SALIDAS", "CANTIDAD_TOTAL", "COSTO_ESTIMADO", "ULTIMA_SALIDA", "FREC_PROM_DIAS", "FREC_PROM_KM", "OTS", "SCORE_RECURRENCIA"], sorted(resumen_padron, key=lambda x: (-x[11], x[0], x[2]))),
        "Ana Resumen Familia": (["FAMILIA_BUS", "COMPONENTE", "SISTEMA", "TOTAL_SALIDAS", "CANTIDAD_TOTAL", "COSTO_ESTIMADO", "PADRONES_AFECTADOS", "OTS", "ULTIMA_SALIDA", "FREC_PROM_DIAS", "FREC_PROM_KM"], sorted(resumen_familia, key=lambda x: (-x[3], x[0], x[1]))),
        "Ana Mes": (["MES", "SISTEMA", "COMPONENTE", "TOTAL_SALIDAS", "CANTIDAD_TOTAL", "COSTO_ESTIMADO"], sorted(resumen_mes, key=lambda x: (x[0], x[1], x[2]))),
        "Ana Codigo ERP": (["CODIGO_PRODUCTO", "DESCRIPCION", "COMPONENTE", "SISTEMA", "TOTAL_SALIDAS", "CANTIDAD_TOTAL", "COSTO_ESTIMADO", "MONEDA", "ULTIMA_SALIDA", "PADRONES_AFECTADOS", "OTS"], sorted(resumen_codigo, key=lambda x: (-x[4], x[2], x[0]))),
        "Ana Intervalos": (["PADRON", "FAMILIA_BUS", "COMPONENTE", "SISTEMA", "CONDICION", "FECHA_ANTERIOR", "FECHA_ACTUAL", "DIAS_INTERVALO", "KM_ANTERIOR", "KM_ACTUAL", "KM_INTERVALO", "ESTADO"], sorted(intervalos, key=lambda x: (x[0], x[2], x[4], x[6]))),
        "Ana Alertas": (["COMPONENTE", "SISTEMA", "CONDICION", "ALERTA", "DETALLE", "TOTAL_SALIDAS", "PADRONES_AFECTADOS", "ULTIMA_SALIDA"], sorted(alertas, key=lambda x: (x[2], x[3], -x[5], x[0]))),
        "Ana Listas Filtros": (["TIPO", "VALOR"], listas),
    }
    outputs.update(build_analisis_componentes_dashboard(ana_salidas))
    return outputs


def projection_master_conflict_detail(code: str, candidates: list[dict[str, Any]]) -> str:
    """Describe la causa raiz de un codigo ambiguo sin generar alertas derivadas."""
    descriptions = []
    seen = set()
    for candidate in candidates:
        component = key(candidate.get("component")) or "componente sin definir"
        system = key(candidate.get("raw_system")) or "sistema sin definir"
        active = "SI" if candidate.get("active") else "NO"
        price = num(candidate.get("price"))
        price_text = f"precio S/ {price:,.2f}" if price > 0 else "sin precio"
        description = f"{component} / {system} / Activo {active} / {price_text}"
        if description not in seen:
            seen.add(description)
            descriptions.append(description)
    return f"El codigo {code} tiene clasificaciones contradictorias en el maestro: " + "; ".join(descriptions) + "."


def select_projection_new_candidate(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Elige entre los codigos de la ultima fecha usando primero su recurrencia.

    La cantidad minima no interviene aqui: este indice identifica el codigo que
    utiliza la familia, mientras que el calculo de demanda conserva sus propios
    minimos. Los desempates usan fecha y orden de fuente para ser deterministas.
    """
    if not events:
        return {}
    latest_date = max(as_date(event.get("date")) for event in events if as_date(event.get("date")) is not None)
    latest_codes = sorted({
        upper_key(event.get("code"))
        for event in events
        if as_date(event.get("date")) == latest_date and upper_key(event.get("code"))
    })
    if not latest_codes:
        return {}
    counts = Counter(upper_key(event.get("code")) for event in events if upper_key(event.get("code")))
    latest_event_by_code = {}
    for event in events:
        code = upper_key(event.get("code"))
        if code not in latest_codes:
            continue
        current = latest_event_by_code.get(code)
        rank = (as_date(event.get("date")) or date.min, int(num(event.get("source_order"))))
        if current is None or rank > current[0]:
            latest_event_by_code[code] = (rank, event)
    chosen_code = max(
        latest_codes,
        key=lambda code: (
            counts[code],
            latest_event_by_code[code][0][0],
            latest_event_by_code[code][0][1],
            code,
        ),
    )
    selected = dict(latest_event_by_code[chosen_code][1])
    selected["event_count"] = counts[chosen_code]
    selected["latest_candidates"] = latest_codes
    if len(latest_codes) > 1:
        candidate_counts = ", ".join(f"{code} ({counts[code]} eventos)" for code in latest_codes)
        selected["selection_note"] = (
            f"Se encontraron varios codigos nuevos en la ultima fecha. Se selecciono {chosen_code} "
            f"por ser el de mayor recurrencia: {candidate_counts}."
        )
    return selected


def preferred_projection_unit(unit_counts: Counter[str]) -> str:
    """Completa solo el alias discreto UN/UND cuando existe evidencia del codigo."""
    candidates = {unit: unit_counts.get(unit, 0) for unit in ("UN", "UND") if unit_counts.get(unit, 0) > 0}
    if not candidates:
        return ""
    # En empate se prefiere UN, que es la abreviatura mas usada en las vistas.
    return max(candidates, key=lambda unit: (candidates[unit], unit == "UN"))


def projection_sequence_issue(
    family: str,
    last_mp: str,
    anchor_km: float,
    target_km: float,
    sequence: dict[tuple[str, str], tuple[str, float]],
) -> tuple[str, str, str] | None:
    """Separa la antigua alerta generica de secuencia en su causa concreta."""
    family_key = normalized_family_key(family)
    planned_families = {seq_family for seq_family, _mp in sequence}
    normalized_last = normalized_mp(last_mp)
    if family_key not in planned_families:
        return (
            "FAMILIA_SIN_SECUENCIA_MP",
            f"La familia {key(family)} no tiene una secuencia MP activa.",
            "Completar la secuencia preventiva de la familia.",
        )
    if not normalized_last or normalized_last.startswith("SINREGISTRO"):
        return (
            "BUS_SIN_ULTIMO_MP",
            "El bus no tiene un ultimo MP registrado; no se puede determinar el siguiente mantenimiento.",
            "Registrar o corregir el ultimo MP del bus.",
        )
    if (family_key, normalized_last) not in sequence:
        return (
            "FAMILIA_SIN_SECUENCIA_MP",
            f"La secuencia activa de {key(family)} no permite continuar desde {normalized_last}.",
            "Completar o corregir la transicion del MP en el plan.",
        )
    if anchor_km <= 0:
        return (
            "KM_ANCLA_ULTIMO_MP_INVALIDO",
            f"El bus tiene registrado {normalized_last}, pero el kilometraje ancla del ultimo MP es cero o invalido.",
            "Corregir el kilometraje asociado al ultimo MP.",
        )
    if target_km <= 0:
        return (
            "FAMILIA_SIN_SECUENCIA_MP",
            f"La secuencia activa de {key(family)} no produce un objetivo kilometrico valido desde {normalized_last}.",
            "Completar o corregir el intervalo de la secuencia MP.",
        )
    return None


def build_projection_outputs(
    sources: dict[str, list[dict[str, Any]]],
    flota_rows: list[list[Any]],
    flota_by_padron: dict[str, list[Any]],
    km_by_padron: dict[str, list[tuple[date, float, float]]],
    preventivo_rows: list[list[Any]],
    eventos: list[list[Any]],
    net_outputs: list[dict[str, Any]],
    params: dict[str, Any],
) -> dict[str, tuple[list[str], list[list[Any]]]]:
    """Construye la proyeccion preventiva e historica sin procesar bases en VBA."""
    _window, _minimum, cutoff = projection_parameters(params)
    max_horizon_days = 730
    horizons = (30, 60, 90, 180)
    quality: list[list[Any]] = []

    master_candidates_by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in sources.get("Maestro", []):
        code = upper_key(row.get("Codigo Producto"))
        if not code:
            continue
        candidate = {
            "component": key(row.get("Componente Controlado")),
            "system": key(row.get("Sistema")),
            "raw_system": key(row.get("Sistema")),
            "description": key(row.get("Descripcion ERP")),
            "active": is_active(row.get("Activo en Ficha")),
            "min_qty": max(1.0, num(row.get("Cantidad Minima Cambio"), 1)),
            "price": num(row.get("Precio Referencial")),
            "currency": key(row.get("Moneda")) or "PEN",
        }
        master_candidates_by_code[code].append(candidate)

    systems_by_component: dict[str, set[str]] = defaultdict(set)
    system_display_by_key: dict[str, str] = {}
    for candidates in master_candidates_by_code.values():
        for candidate in candidates:
            component_key = upper_key(candidate.get("component"))
            system_key = upper_key(candidate.get("system"))
            if component_key and system_key:
                systems_by_component[component_key].add(system_key)
                system_display_by_key.setdefault(system_key, key(candidate.get("system")))
    for candidates in master_candidates_by_code.values():
        for candidate in candidates:
            component_key = upper_key(candidate.get("component"))
            if component_key and not candidate.get("system") and len(systems_by_component.get(component_key, set())) == 1:
                inferred_system = next(iter(systems_by_component[component_key]))
                candidate["system"] = system_display_by_key.get(inferred_system, inferred_system)

    master_by_code: dict[str, dict[str, Any]] = {}
    ambiguous_master_codes: set[str] = set()
    for code, candidates in master_candidates_by_code.items():
        classifications = {
            (upper_key(candidate.get("system")), upper_key(candidate.get("component")))
            for candidate in candidates
            if candidate.get("system") or candidate.get("component")
        }
        if len(classifications) > 1:
            ambiguous_master_codes.add(code)
            quality.append([
                "CODIGO_MAESTRO_AMBIGUO", "", "", "", "", "", code,
                projection_master_conflict_detail(code, candidates),
                "Corregir la clasificacion del codigo en el maestro; no se generan alertas derivadas para este mismo problema.",
            ])
            continue
        # Duplicados equivalentes no son ambiguos. Se conserva primero la fila
        # activa y, a igualdad, la que tenga precio y descripcion mas completos.
        master_by_code[code] = max(
            candidates,
            key=lambda candidate: (
                bool(candidate.get("active")),
                num(candidate.get("price")) > 0,
                bool(candidate.get("description")),
            ),
        )

    def is_purchase_new_code(code: Any) -> bool:
        """Codigo utilizable para sugerir una futura compra nueva.

        La ficha general conserva su regla historica (solo .R es reparado).
        Esta validacion mas estricta se usa exclusivamente en Proyeccion.
        """
        code_u = upper_key(code)
        if not code_u or "COTIZAR" in code_u or code_u in {"N/A", "NA", "S/C", "SC"}:
            return False
        explicit_condition = re.search(r"\.([A-Z])$", code_u)
        if explicit_condition:
            return explicit_condition.group(1) == "N"
        return True

    seq, specials = build_preventive_plan_rules(sources)

    def resolve_special(family: str, base_mp: str, target_km: float) -> str:
        return resolve_preventive_special(specials, family, base_mp, target_km)

    package_by_family_mp: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    grease_package_by_family: dict[str, list[dict[str, Any]]] = defaultdict(list)
    plan_component_families: set[tuple[str, str, str]] = set()
    for row_index, row in enumerate(sources.get("PlanComponentes", []), 2):
        if not is_active(row.get("ACTIVO_PLAN")):
            continue
        family = normalized_family_key(row.get("FAMILIA"))
        code = upper_key(row.get("CODIGO_PRODUCTO"))
        activity_types = {x.strip() for x in upper_key(row.get("TIPOS_ACTIVIDAD")).split("|") if x.strip()}
        mps = parse_mp_list(row.get("MP_APLICA"))
        invalid_code = not code or "COTIZAR" in code
        source_master = master_by_code.get(code, {})
        item = {
            "code": code,
            "source_code": code,
            "description": key(source_master.get("description")) or key(row.get("DESCRIPCION_ERP")),
            "component": key(source_master.get("component")),
            "system": key(source_master.get("system")),
            "activity": key(row.get("ACTIVIDADES")),
            "unit": key(row.get("UNIDAD")),
            "active_master": "SI" if source_master.get("active") else "NO",
            "price": num(source_master.get("price")),
            "currency": key(source_master.get("currency")) or "PEN",
            "source_row": row_index,
            "row": row,
        }
        if invalid_code:
            quality.append(["CODIGO_PLAN_INVALIDO", "", key(row.get("FAMILIA")), "", "", "", code,
                            f"Fila {row_index}: codigo vacio o por cotizar.", "No genera demanda hasta completar codigo."])
            continue
        if not source_master and code not in ambiguous_master_codes:
            quality.append(["CODIGO_FUERA_MAESTRO", "", key(row.get("FAMILIA")), "", "", "", code,
                            f"Fila {row_index}: codigo no encontrado en maestro 04.", "Clasificar el codigo antes de proyectar."])
        # En Proyeccion el plan activo es autoridad suficiente. Activo en Ficha
        # sigue visible para auditoria, pero no invalida demanda ni genera error.
        if item["component"]:
            plan_component_families.add((family, upper_key(item["system"]), upper_key(item["component"])))
        if "CAMBIO" in activity_types:
            for mp in mps:
                package_by_family_mp[(family, mp)].append(item)
        if "ENGRASE" in activity_types or "MP0" in mps:
            grease_package_by_family[family].append(item)

    grease_frequency_by_family = {
        normalized_family_key(row.get("FAMILIA")): num(row.get("FRECUENCIA_KM"))
        for row in sources.get("PlanEngrase", [])
        if is_active(row.get("ACTIVO")) and num(row.get("FRECUENCIA_KM")) > 0
    }
    for family, items in grease_package_by_family.items():
        # MP0 usa su propio ciclo, pero comparte la misma funcion de expansion del paquete.
        unique_items: dict[tuple[str, int], dict[str, Any]] = {}
        for item in items:
            unique_items[(item["code"], item["source_row"])] = item
        package_by_family_mp[(family, "MP0")] = list(unique_items.values())

    # Flujo directo y exclusivo para Proyeccion. No utiliza Eventos Cambio ni
    # GrupoComponente, de modo que ampliar el historico por plan no altera las
    # fichas, las vidas historicas ni los vencimientos existentes.
    projection_movements: dict[tuple[date, str, str, str], dict[str, Any]] = {}
    unit_counts_by_code: dict[str, Counter[str]] = defaultdict(Counter)
    incomplete_new_by_padron: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    incomplete_new_by_family: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for source_order, row in enumerate(net_outputs, 2):
        movement_date = row.get("_fecha") or as_date(row.get("Fecha Movimiento"))
        padron = key(row.get("_padron") or row.get("Padron"))
        ot = key(row.get("_ot") or row.get("Orden Mantenimiento"))
        code = upper_key(row.get("_code") or row.get("Codigo Producto"))
        unit = upper_key(row.get("Unidad Medida"))
        if code and unit:
            unit_counts_by_code[code][unit] += 1
        if not code or code in ambiguous_master_codes:
            continue
        master = master_by_code.get(code)
        if not master or not master.get("component") or not master.get("system"):
            continue
        family_display = key(flota_by_padron.get(padron, ["", "", "", ""])[3])
        family = normalized_family_key(family_display)
        dimension = (family, upper_key(master["system"]), upper_key(master["component"]))
        if not master.get("active") and dimension not in plan_component_families:
            continue
        missing_fields = []
        if movement_date is None:
            missing_fields.append("fecha")
        if not padron:
            missing_fields.append("padron")
        if not ot:
            missing_fields.append("OT")
        if missing_fields:
            if is_purchase_new_code(code) and padron:
                incomplete = {
                    "code": code, "missing": missing_fields, "date": movement_date,
                    "padron": padron, "family": family, "system": key(master["system"]),
                    "component": key(master["component"]), "source_order": source_order,
                }
                incomplete_new_by_padron[(padron, upper_key(master["system"]), upper_key(master["component"]))].append(incomplete)
                if family:
                    incomplete_new_by_family[(family, upper_key(master["system"]), upper_key(master["component"]))].append(incomplete)
            continue
        movement_key = (movement_date, ot, padron, code)
        movement = projection_movements.setdefault(movement_key, {
            "date": movement_date, "ot": ot, "padron": padron, "code": code,
            "family": family, "family_display": family_display,
            "system": key(master["system"]), "component": key(master["component"]),
            "description": key(row.get("Descripcion")) or key(master.get("description")),
            "quantity": 0.0, "units": set(), "unit_counts": Counter(), "reasons": set(), "master": master,
            "source_order": source_order,
        })
        movement["source_order"] = max(int(num(movement.get("source_order"))), source_order)
        movement["quantity"] += num(row.get("Cantidad"))
        reason = key(row.get("Razon Mantenimiento"))
        if unit:
            movement["units"].add(unit)
            movement["unit_counts"][unit] += 1
        if reason:
            movement["reasons"].add(reason)

    projection_identity_events = list(projection_movements.values())
    for movement in projection_identity_events:
        units = set(movement.get("units", set()))
        movement["effective_unit"] = next(iter(units)) if len(units) == 1 else ""
        if not movement["effective_unit"] and (not units or units.issubset({"UN", "UND"})):
            inferred_unit = preferred_projection_unit(unit_counts_by_code.get(movement["code"], Counter()))
            if inferred_unit:
                movement["effective_unit"] = inferred_unit
                movement["unit_observation"] = (
                    f"La unidad vacia se completo como {inferred_unit} segun las salidas anteriores del codigo {movement['code']}."
                )

    projection_events: list[dict[str, Any]] = []
    for movement in projection_identity_events:
        if movement["quantity"] + 1e-9 < num(movement["master"].get("min_qty"), 1):
            continue
        projection_events.append(movement)

    def build_latest_new_index(key_fields: tuple[str, ...]) -> dict[tuple[Any, ...], dict[str, Any]]:
        candidates: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
        for movement in projection_identity_events:
            if not is_purchase_new_code(movement["code"]):
                continue
            index_key = tuple(
                normalized_family_key(movement[field]) if field == "family"
                else key(movement[field]) if field == "padron"
                else upper_key(movement[field])
                for field in key_fields
            )
            candidates[index_key].append({
                "code": movement["code"], "date": movement["date"], "ot": movement["ot"],
                "padron": movement["padron"], "description": movement["description"],
                "price": num(movement["master"].get("price")),
                "currency": key(movement["master"].get("currency")) or "PEN",
                "active": bool(movement["master"].get("active")),
                "source_order": movement.get("source_order", 0),
            })
        result: dict[tuple[Any, ...], dict[str, Any]] = {}
        for index_key, events_for_key in candidates.items():
            selected = select_projection_new_candidate(events_for_key)
            if selected:
                result[index_key] = {"status": "OK", **selected}
        return result

    latest_new_padron = build_latest_new_index(("padron", "system", "component"))
    latest_new_family = build_latest_new_index(("family", "system", "component"))
    family_codes_by_dimension: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for movement in projection_identity_events:
        family_codes_by_dimension[(
            normalized_family_key(movement.get("family")),
            upper_key(movement.get("system")),
            upper_key(movement.get("component")),
        )].add(upper_key(movement.get("code")))

    def resolve_new_code(item: dict[str, Any], padron: str, family: str) -> dict[str, Any]:
        original_code = upper_key(item.get("source_code"))
        system = key(item.get("system"))
        component = key(item.get("component"))
        if original_code in ambiguous_master_codes:
            return {"status": "MAESTRO_AMBIGUO", "code": "", "source": "Codigo ambiguo en maestro"}
        if is_purchase_new_code(original_code):
            master = master_by_code.get(original_code, {})
            return {
                "status": "OK", "code": original_code, "source": "Codigo planificado",
                "description": key(master.get("description")) or key(item.get("description")),
                "price": num(master.get("price")), "currency": key(master.get("currency")) or "PEN",
                "active": bool(master.get("active")),
            }

        exact_code = original_code[:-2] + ".N" if original_code.endswith(".R") else ""
        exact_master = master_by_code.get(exact_code, {}) if exact_code else {}
        if exact_master and upper_key(exact_master.get("system")) == upper_key(system) \
                and upper_key(exact_master.get("component")) == upper_key(component):
            return {
                "status": "OK", "code": exact_code, "source": "Mismo codigo terminado en .N",
                "description": key(exact_master.get("description")) or key(item.get("description")),
                "price": num(exact_master.get("price")), "currency": key(exact_master.get("currency")) or "PEN",
                "active": bool(exact_master.get("active")),
            }

        padron_candidate = latest_new_padron.get((key(padron), upper_key(system), upper_key(component)))
        if padron_candidate:
            return {**padron_candidate, "source": "Ultimo codigo nuevo del padron"}

        family_candidate = latest_new_family.get((normalized_family_key(family), upper_key(system), upper_key(component)))
        if family_candidate:
            return {**family_candidate, "source": "Ultimo codigo nuevo de la familia"}
        incomplete = incomplete_new_by_padron.get((key(padron), upper_key(system), upper_key(component)), [])
        if not incomplete:
            incomplete = incomplete_new_by_family.get((normalized_family_key(family), upper_key(system), upper_key(component)), [])
        if incomplete:
            evidence = max(incomplete, key=lambda row: (as_date(row.get("date")) or date.min, int(num(row.get("source_order")))))
            return {
                "status": "INCOMPLETO", "code": "", "source": "Salida nueva incompleta",
                "evidence_code": evidence.get("code", ""), "missing": evidence.get("missing", []),
            }
        family_codes = family_codes_by_dimension.get((normalized_family_key(family), upper_key(system), upper_key(component)), set())
        only_repaired = bool(family_codes) and not any(is_purchase_new_code(code) for code in family_codes)
        return {
            "status": "PENDIENTE", "code": "", "source": "Sin candidato",
            "only_repaired": only_repaired,
        }

    preventive_headers = [
        "PADRON", "FAMILIA", "ULTIMO_MP_REAL", "MP_PROYECTADO", "OCURRENCIA", "KM_ACTUAL",
        "KM_OBJETIVO", "KM_RESTANTE", "FECHA_PROYECTADA", "DIAS_DESDE_CORTE", "MES_PROYECTADO",
        "ESTADO", "PROMEDIO_DIARIO", "FUENTE_PROMEDIO", "SISTEMA", "COMPONENTE",
        "CODIGO", "DESCRIPCION", "ACTIVIDAD", "CANTIDAD", "UNIDAD", "ACTIVO_EN_FICHA",
        "CONFIANZA_FECHA", "TIPO_PROYECCION", "OBSERVACION", "PRECIO_REFERENCIAL", "MONEDA",
        "COSTO_ESTIMADO", "PRECIO_DISPONIBLE",
        "CODIGO_PLAN_ORIGINAL", "CONDICION_PLAN_ORIGINAL", "CODIGO_NUEVO_SUGERIDO",
        "FUENTE_CODIGO_SUGERIDO", "ESTADO_CODIGO_SUGERIDO", "ACTIVO_CODIGO_PLAN",
        "ACTIVO_CODIGO_SUGERIDO",
    ]
    projected_preventive_rows: list[list[Any]] = []
    missing_preventive_price_codes: set[tuple[str, str, str, str, str]] = set()
    price_alert_keys: set[tuple[str, str, str, str]] = set()
    unresolved_new_codes: set[tuple[str, str, str, str, str]] = set()
    selection_observations: set[tuple[str, str, str, str]] = set()
    preventivo_by_padron = {key(row[0]): row for row in preventivo_rows}
    flota_operativa = {key(row[0]) for row in flota_rows if upper_key(row[2]) == STATUS_OPERATIVO}
    flota_proyectable = {
        key(row[0]) for row in flota_rows
        if upper_key(row[2]) == STATUS_OPERATIVO and num(row[12]) > 0
    }

    # El historico es la unica fuente que puede reiniciar un ciclo. Las fechas
    # proyectadas nunca se convierten en anclas para generar MPs posteriores.
    history_by_padron: dict[str, list[tuple[date, str, str]]] = defaultdict(list)
    for row in sources.get("HistoricoPreventivo", []):
        padron = key(row.get("PADRON"))
        maintenance_date = as_date(row.get("FECHA_PREVENTIVO"))
        if padron and maintenance_date and maintenance_date <= cutoff:
            history_by_padron[padron].append((
                maintenance_date,
                key(row.get("OT")),
                upper_key(row.get("TIPO_PREVENTIVO")).replace(" ", ""),
            ))
    for values in history_by_padron.values():
        values.sort()

    def km_anchor_for_maintenance(padron: str, maintenance_date: date) -> float:
        rows = km_by_padron.get(padron, [])
        if not rows:
            return 0.0
        dates = [item[0] for item in rows]
        index = bisect_right(dates, maintenance_date) - 1
        if index < 0 or (maintenance_date - rows[index][0]).days > 7:
            return 0.0
        return num(rows[index][2])

    def append_package(padron: str, family_display: str, family_key: str, last_real_mp: str, projected_mp: str,
                       occurrence: int, km_current: float, target_km: float, projected_date: date,
                       avg: float, avg_source: str, state: str, projection_type: str, observations: list[str]) -> None:
        package = package_by_family_mp.get((family_key, projected_mp), [])
        if not package:
            quality.append(["MP_SIN_PAQUETE_COMPONENTES", padron, family_display, projected_mp, "", "", "",
                            f"La familia {family_display} tiene secuencia MP, pero no existe un paquete activo de componentes para {projected_mp}.",
                            "Completar el paquete de componentes del MP; se conserva la alerta de mantenimiento."])
            return
        for item in package:
            quantity = plan_quantity_for_mp(item["row"], projected_mp)
            if quantity in {None, ""} or num(quantity) <= 0 or not item["unit"]:
                quality.append(["CANTIDAD_O_UNIDAD_FALTANTE", padron, family_display, projected_mp, item["system"], item["component"], item["code"],
                                "No existe cantidad positiva y unidad utilizable.", "Completar cantidad/unidad; fila excluida de demanda."])
                continue
            days = max(0, (projected_date - cutoff).days)
            confidence = "Alta" if upper_key(avg_source).startswith("BUS") else "Media"
            resolution = resolve_new_code(item, padron, family_key)
            resolution_status = key(resolution.get("status"))
            suggested_code = upper_key(resolution.get("code")) if resolution_status == "OK" else ""
            effective_code = suggested_code or upper_key(item.get("source_code"))
            effective_description = (
                key(resolution.get("description")) if suggested_code else key(item.get("description"))
            )
            active_suggested = "SI" if suggested_code and resolution.get("active") else ("NO" if suggested_code else "")
            if resolution_status == "MAESTRO_AMBIGUO":
                suggestion_state = "Codigo ambiguo en maestro"
            elif resolution_status == "INCOMPLETO":
                suggestion_state = "Salida nueva incompleta"
            elif resolution_status == "PENDIENTE":
                suggestion_state = "Requiere codigo nuevo"
            else:
                suggestion_state = "Resuelto"
            unit_price = num(resolution.get("price")) if suggested_code else 0.0
            currency = key(resolution.get("currency")) or "PEN"
            price_available = bool(suggested_code) and unit_price > 0
            estimated_cost = num(quantity) * unit_price if price_available else ""
            selection_note = key(resolution.get("selection_note"))
            if selection_note:
                observation_key = (family_display, item["system"], item["component"], suggested_code)
                if observation_key not in selection_observations:
                    selection_observations.add(observation_key)
                    quality.append([
                        "OBS_CODIGO_NUEVO_SELECCIONADO", padron, family_display, projected_mp,
                        item["system"], item["component"], suggested_code, selection_note,
                        "Decision automatica; no requiere correccion salvo que el codigo preferido sea otro.",
                    ])
            if resolution_status in {"INCOMPLETO", "PENDIENTE"}:
                unresolved_key = (family_display, item["system"], item["component"], upper_key(item.get("source_code")), resolution_status)
                if unresolved_key not in unresolved_new_codes:
                    unresolved_new_codes.add(unresolved_key)
                    original_code = upper_key(item.get("source_code"))
                    if resolution_status == "INCOMPLETO":
                        missing_text = ", ".join(resolution.get("missing", []))
                        evidence_code = upper_key(resolution.get("evidence_code"))
                        detail = (
                            f"Se encontro una salida nueva {evidence_code}, pero no se utilizo porque falta {missing_text}."
                        )
                    elif resolution.get("only_repaired"):
                        detail = (
                            f"No se pudo resolver una reposicion nueva para {original_code}: los registros familiares "
                            "disponibles corresponden unicamente a codigos reparados."
                        )
                    else:
                        direct_code = original_code[:-2] + ".N" if original_code.endswith(".R") else ""
                        direct_text = f"; no existe {direct_code}" if direct_code else ""
                        detail = (
                            f"No se pudo resolver una reposicion nueva para {original_code}{direct_text} ni existe otra "
                            "salida nueva elegible del mismo componente para el padron o la familia."
                        )
                    quality.append([
                        "SALIDA_NUEVA_INCOMPLETA" if resolution_status == "INCOMPLETO" else "CODIGO_NUEVO_NO_RESUELTO",
                        padron, family_display, projected_mp, item["system"], item["component"], upper_key(item.get("source_code")),
                        detail,
                        "Completar la evidencia o definir el codigo nuevo; la cantidad se conserva y el costo queda pendiente.",
                    ])
            if resolution_status == "OK" and not price_available:
                missing_key = (family_display, item["system"], item["component"], effective_code, item["unit"])
                root_price_key = (normalized_family_key(family_display), upper_key(item["system"]), upper_key(item["component"]), effective_code)
                if missing_key not in missing_preventive_price_codes and root_price_key not in price_alert_keys:
                    missing_preventive_price_codes.add(missing_key)
                    price_alert_keys.add(root_price_key)
                    quality.append([
                        "CODIGO_NUEVO_SIN_PRECIO", "", family_display, projected_mp, item["system"], item["component"], effective_code,
                        f"El codigo nuevo {effective_code} fue identificado, pero no tiene un precio referencial positivo. La cantidad se proyecta y el costo queda pendiente.",
                        "Completar el Precio Referencial del codigo nuevo en el maestro.",
                    ])
            row_observations = list(observations)
            if selection_note:
                row_observations.append(selection_note)
            if suggested_code != upper_key(item.get("source_code")):
                if suggested_code:
                    row_observations.append(
                        f"Codigo original {upper_key(item.get('source_code'))}; reposicion nueva sugerida {suggested_code}."
                    )
                else:
                    row_observations.append(f"Codigo original {upper_key(item.get('source_code'))}; {suggestion_state}.")
            projected_preventive_rows.append([
                padron, family_display, last_real_mp, projected_mp, occurrence, round(km_current, 3), round(target_km, 3),
                round(target_km - km_current, 3), projected_date, days, projected_date.strftime("%Y-%m"), state,
                round(avg, 3), avg_source, item["system"], item["component"],
                effective_code, effective_description, item["activity"], round(num(quantity), 6), item["unit"],
                active_suggested or item["active_master"], confidence, projection_type, " | ".join(row_observations),
                round(unit_price, 6) if price_available else "", currency,
                round(estimated_cost, 6) if price_available else "", "SI" if price_available else "NO",
                upper_key(item.get("source_code")), condition_from_code(item.get("source_code")), suggested_code,
                key(resolution.get("source")), suggestion_state, item["active_master"], active_suggested,
            ])

    for flota in flota_rows:
        padron, family_display = key(flota[0]), key(flota[3])
        if padron not in flota_operativa:
            continue
        family = normalized_family_key(family_display)
        prev = preventivo_by_padron.get(padron)
        if not prev:
            quality.append(["BUS_SIN_PREVENTIVO", padron, family_display, "", "", "", "", "Sin calculo preventivo.", "Revisar historico y plan."])
            continue
        avg = num(prev[13])
        avg_source = key(prev[14])
        current_km = num(prev[2])
        last_km_date = as_date(flota[9]) or cutoff
        last_real_mp = upper_key(prev[8]).replace(" ", "")
        projected_mp = normalized_mp(prev[4])
        target = num(prev[22])
        anchor_km = num(prev[17]) if len(prev) > 17 else 0.0
        sequence_issue = projection_sequence_issue(
            family_display, last_real_mp, anchor_km, target, seq
        )
        if sequence_issue:
            issue_type, detail, action = sequence_issue
            quality.append([issue_type, padron, family_display, last_real_mp, "", "", "", detail, action])
            continue
        if avg <= 0:
            quality.append(["BUS_SIN_PROMEDIO", padron, family_display, last_real_mp, "", "", "",
                            "Recorrido reciente igual a cero o sin promedio utilizable; se trata como inactivo para la proyeccion.",
                            "No buscar promedio familiar ni proyectar salidas o MPs hasta registrar recorrido positivo."])
            continue

        km_remaining = max(0.0, target - current_km)
        estimated_date = last_km_date + timedelta(days=round_projection_days(km_remaining / avg))
        if target <= current_km or estimated_date <= cutoff:
            projected_date = cutoff
            state = "Inmediato"
        else:
            projected_date = estimated_date
            state = "Dentro del horizonte"
        if (projected_date - cutoff).days <= max_horizon_days:
            append_package(padron, family_display, family, last_real_mp, projected_mp, 1, current_km,
                           target, projected_date, avg, avg_source, state, "MP",
                           ["Solo siguiente MP; el ciclo no reinicia hasta registrar el mantenimiento real."])

        # MP0/engrase se calcula aparte y tambien muestra solo la siguiente
        # ocurrencia desde el ultimo mantenimiento realmente registrado.
        grease_frequency = grease_frequency_by_family.get(family, 0.0)
        grease_package = package_by_family_mp.get((family, "MP0"), [])
        if grease_frequency > 0 and grease_package:
            maintenance_history = history_by_padron.get(padron, [])
            if maintenance_history:
                grease_anchor_date, _grease_ot, grease_anchor_mp = maintenance_history[-1]
                grease_anchor = km_anchor_for_maintenance(padron, grease_anchor_date)
                if grease_anchor > 0:
                    next_grease = grease_anchor + grease_frequency
                    grease_remaining = max(0.0, next_grease - current_km)
                    estimated_grease_date = last_km_date + timedelta(
                        days=round_projection_days(grease_remaining / avg)
                    )
                    if next_grease <= current_km or estimated_grease_date <= cutoff:
                        grease_date = cutoff
                        grease_state = "Inmediato"
                    else:
                        grease_date = estimated_grease_date
                        grease_state = "Dentro del horizonte"
                    if (grease_date - cutoff).days <= max_horizon_days:
                        append_package(
                            padron, family_display, family, last_real_mp, "MP0", 1,
                            current_km, next_grease, grease_date, avg, avg_source,
                            grease_state, "ENGRASE",
                            [f"Solo siguiente engrase desde {grease_anchor_mp}; no reinicia sin registro real."],
                        )

    # Asociacion de los eventos directos de Proyeccion a MPs. Estos eventos ya
    # estan consolidados por FECHA + OT + PADRON + CODIGO y no heredan grupos.
    association_rows: list[list[Any]] = []
    external_events: list[dict[str, Any]] = []
    unit_observation_keys: set[tuple[date, str, str, str]] = set()
    association_alert_keys: set[tuple[date, str, str]] = set()
    for event in projection_events:
        d = as_date(event["date"]); ot = key(event["ot"]); padron = key(event["padron"]); code = upper_key(event["code"])
        if d is None or not padron or not code or padron not in flota_proyectable:
            continue
        family_display = key(event["family_display"])
        units = set(event.get("units", set())); reasons = set(event.get("reasons", set()))
        effective_unit = key(event.get("effective_unit"))
        exact_ot = [(hd, hmp) for hd, hot, hmp in history_by_padron.get(padron, []) if ot and hot == ot]
        nearby = [(hd, hmp) for hd, _hot, hmp in history_by_padron.get(padron, []) if abs((d - hd).days) <= 3]
        preventive_reason = any("PREVENT" in upper_key(reason) for reason in reasons)
        if len(exact_ot) == 1:
            association, linked_mp = "Preventiva confirmada", exact_ot[0][1]
        elif len(exact_ot) > 1 or (preventive_reason and len(nearby) > 1):
            association, linked_mp = "Asociacion ambigua", ""
        elif preventive_reason and len(nearby) == 1:
            association, linked_mp = "Preventiva asumida", nearby[0][1]
        else:
            association, linked_mp = "Externa a preventivo", ""
        association_rows.append([d, ot, padron, family_display, code, event["component"], event["system"], condition_from_code(code), event["quantity"],
                                 effective_unit or ", ".join(sorted(units)), " | ".join(sorted(reasons)), association, linked_mp])
        if association == "Asociacion ambigua":
            alert_key = (d, padron, ot)
            if alert_key not in association_alert_keys:
                association_alert_keys.add(alert_key)
                candidate_rows = exact_ot if len(exact_ot) > 1 else nearby
                candidate_text = ", ".join(f"{mp} del {date_text(mp_date)}" for mp_date, mp in candidate_rows)
                quality.append(["ASOCIACION_MP_AMBIGUA", padron, family_display, linked_mp, "", "", "",
                                f"La salida del padron {padron}, del {date_text(d)}, coincide con {candidate_text}.",
                                "Corregir la asociacion en el historico preventivo; la salida no entra en demanda historica."])
        if association != "Externa a preventivo":
            continue
        unit_observation = key(event.get("unit_observation"))
        if unit_observation:
            observation_key = (d, padron, ot, code)
            if observation_key not in unit_observation_keys:
                unit_observation_keys.add(observation_key)
                quality.append([
                    "OBS_UNIDAD_COMPLETADA", padron, family_display, "", event["system"], event["component"], code,
                    unit_observation, "Decision automatica basada en las salidas anteriores del mismo codigo.",
                ])
        if not effective_unit:
            quality.append(["UNIDAD_NO_RESUELTA", padron, family_display, "", event["system"], event["component"], code,
                            f"Unidades encontradas: {', '.join(sorted(units)) or 'ninguna'}.", "Completar unidad; evento excluido."])
            continue
        external_events.append({
            "date": d, "padron": padron, "family": normalized_family_key(family_display), "family_display": family_display,
            "system": key(event["system"]), "component": key(event["component"]), "condition": condition_from_code(code), "unit": effective_unit,
            "quantity": num(event["quantity"]), "code": code,
        })

    operational_by_family: dict[str, list[str]] = defaultdict(list)
    display_family: dict[str, str] = {}
    daily_km_family: dict[str, float] = defaultdict(float)
    for row in flota_rows:
        if upper_key(row[2]) != STATUS_OPERATIVO or num(row[12]) <= 0:
            continue
        family = normalized_family_key(row[3]); padron = key(row[0])
        operational_by_family[family].append(padron); display_family.setdefault(family, key(row[3]))
        daily_km_family[family] += num(row[12])

    # El calculo anterior recorria hasta 640 mil lecturas por cada componente.
    # Solo existen dos ventanas historicas, por lo que se agregan una vez por
    # familia y luego cada consulta es O(1).
    historical_starts = {
        12: cutoff - timedelta(days=365),
        24: cutoff - timedelta(days=730),
    }
    km_history_by_family: dict[int, dict[str, float]] = {
        12: defaultdict(float),
        24: defaultdict(float),
    }
    for family, padrones in operational_by_family.items():
        total_12 = 0.0
        total_24 = 0.0
        for padron in padrones:
            for reading_date, recorrido, _cum in km_by_padron.get(padron, []):
                if reading_date > cutoff or reading_date < historical_starts[24]:
                    continue
                recorrido_valido = max(0.0, num(recorrido))
                total_24 += recorrido_valido
                if reading_date >= historical_starts[12]:
                    total_12 += recorrido_valido
        km_history_by_family[12][family] = total_12
        km_history_by_family[24][family] = total_24
    km_history_fleet = {
        months: sum(values.values()) for months, values in km_history_by_family.items()
    }

    grouped_external: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    fleet_external: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    observed_applicable: set[tuple[str, str, str]] = set()
    for ev in external_events:
        k = (ev["family"], upper_key(ev["system"]), upper_key(ev["component"]), upper_key(ev["unit"]))
        grouped_external[k].append(ev)
        fleet_external[k[1:]].append(ev)
        observed_applicable.add(k[:3])

    historical_headers = [
        "FAMILIA", "SISTEMA", "COMPONENTE", "UNIDAD", "VENTANA_MESES", "FECHA_INICIO",
        "FECHA_FIN", "EVENTOS_VALIDOS", "PADRONES_EVENTOS", "FAMILIAS_EVENTOS", "KM_HISTORICOS",
        "TASA_EVENTOS_100K", "MEDIANA_CANTIDAD", "KM_PROYECTADOS_90D", "EVENTOS_PROYECTADOS_90D",
        "DEMANDA_30D", "DEMANDA_60D", "DEMANDA_90D", "DEMANDA_180D", "DEMANDA_DIARIA",
        "FUENTE", "CONFIANZA", "CODIGOS_OBSERVADOS", "ULTIMA_SALIDA", "OBSERVACION",
        "PRECIO_MEDIANO_CODIGOS", "MONEDA", "CODIGOS_CON_PRECIO", "CODIGOS_SIN_PRECIO",
        "COBERTURA_CODIGOS_PRECIO", "COSTO_30D", "COSTO_60D", "COSTO_90D", "COSTO_180D",
        "COSTO_DIARIO", "COSTO_ESTIMABLE",
        "CODIGO_NUEVO_REFERENCIA", "FUENTE_CODIGO_NUEVO", "PRECIO_NUEVO_REFERENCIA",
        "PRECIO_NUEVO_DISPONIBLE",
    ]
    historical_rows: list[list[Any]] = []
    historical_resolution_alerts: set[tuple[str, str, str, str]] = set()
    historical_price_alerts: set[tuple[str, str, str, str]] = set()
    all_applicable = plan_component_families | observed_applicable
    units_by_dimension: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for k in grouped_external:
        units_by_dimension[k[:3]].add(k[3])
    for family, system, component in sorted(all_applicable):
        units = units_by_dimension.get((family, system, component), set())
        if not units:
            continue
        for unit in sorted(units):
            fam_events = grouped_external.get((family, system, component, unit), [])
            selected: list[dict[str, Any]] = []
            fleet: list[dict[str, Any]] = []
            source = "Sin estimacion historica"; confidence = "Sin estimacion"; months = 0; families_count = 0
            start_12 = cutoff - timedelta(days=365)
            start_24 = cutoff - timedelta(days=730)
            events_12 = [e for e in fam_events if e["date"] >= start_12]
            events_24 = [e for e in fam_events if e["date"] >= start_24]
            if len(events_12) >= 4:
                selected, source, months = events_12, "Familia - 12 meses", 12
                confidence = "Alta" if len(events_12) >= 8 and len({e["padron"] for e in events_12}) >= 3 else "Media"
            elif len(events_24) >= 4:
                selected, source, months, confidence = events_24, "Familia - 24 meses", 24, "Media"
            else:
                fleet = [e for e in fleet_external.get((system, component, unit), []) if e["date"] >= start_24]
                families_count = len({e["family"] for e in fleet})
                applies = (family, system, component) in all_applicable
                if len(fleet) >= 8 and families_count >= 3 and applies:
                    selected, source, months, confidence = fleet, "Flota - 24 meses", 24, "Baja"
            if not selected:
                fleet_count = len(fleet)
                quality.append(["HISTORIAL_INSUFICIENTE", "", display_family.get(family, family), "", system, component, "",
                                f"{component} / {unit} tiene {len(events_24)} eventos familiares en 24 meses y {fleet_count} eventos de flota; no alcanza el respaldo minimo.",
                                "La demanda historica queda en cero; se conserva solamente la demanda preventiva."])
                historical_rows.append([display_family.get(family, family), system, component, unit, 0, "", cutoff,
                                        0, 0, 0, 0, 0, 0, round(daily_km_family.get(family, 0) * 90, 3), 0,
                                        0, 0, 0, 0, 0, source, confidence, "", "", "Sin respaldo suficiente.",
                                        "", "PEN", "", "", 0, 0, 0, 0, 0, 0, "NO",
                                        "", "Sin candidato", "", "NO"])
                continue
            start_date = historical_starts[12 if months == 12 else 24]
            km_hist = (
                km_history_by_family[months].get(family, 0.0)
                if source.startswith("Familia")
                else km_history_fleet[24]
            )
            if km_hist <= 0:
                quality.append(["KM_HISTORICO_INSUFICIENTE", "", display_family.get(family, family), "", system, component, "",
                                "No existe kilometraje historico positivo para calcular tasa.", "Revisar base 02."])
                continue
            event_count = len(selected); rate = event_count / km_hist * 100000.0
            median_qty = median([e["quantity"] for e in selected if e["quantity"] > 0]) if any(e["quantity"] > 0 for e in selected) else 0
            daily_demand = rate * daily_km_family.get(family, 0) / 100000.0 * median_qty
            demands = {h: daily_demand * h for h in horizons}
            codes = sorted({e["code"] for e in selected})
            priced_codes = sorted(code for code in codes if num(master_by_code.get(code, {}).get("price")) > 0)
            unpriced_codes = sorted(set(codes) - set(priced_codes))
            observed_prices = [num(master_by_code[code].get("price")) for code in priced_codes]
            median_price = median(observed_prices) if observed_prices else 0
            price_coverage = len(priced_codes) / len(codes) if codes else 0
            new_reference = latest_new_family.get((family, system, component), {})
            if new_reference.get("status") == "OK":
                reference_code = upper_key(new_reference.get("code"))
                reference_source = "Ultimo codigo nuevo de la familia"
                reference_price = num(new_reference.get("price"))
            else:
                reference_code = ""
                reference_source = "Sin candidato"
                reference_price = 0.0
            selection_note = key(new_reference.get("selection_note"))
            if selection_note:
                observation_key = (display_family.get(family, family), system, component, reference_code)
                if observation_key not in selection_observations:
                    selection_observations.add(observation_key)
                    quality.append([
                        "OBS_CODIGO_NUEVO_SELECCIONADO", "", display_family.get(family, family), "",
                        system, component, reference_code, selection_note,
                        "Decision automatica; no requiere correccion salvo que el codigo preferido sea otro.",
                    ])
            costs = {h: demands[h] * reference_price for h in horizons} if reference_price > 0 else {h: 0 for h in horizons}
            daily_cost = daily_demand * reference_price if reference_price > 0 else 0
            if not reference_code:
                incomplete = incomplete_new_by_family.get((family, system, component), [])
                if incomplete:
                    evidence = max(incomplete, key=lambda row: (as_date(row.get("date")) or date.min, int(num(row.get("source_order")))))
                    missing_text = ", ".join(evidence.get("missing", []))
                    detail = f"Se encontro una salida nueva {upper_key(evidence.get('code'))}, pero no se utilizo porque falta {missing_text}."
                    issue_type = "SALIDA_NUEVA_INCOMPLETA"
                else:
                    family_codes = family_codes_by_dimension.get((family, system, component), set())
                    only_repaired = bool(family_codes) and not any(is_purchase_new_code(code) for code in family_codes)
                    detail = (
                        f"No se encontro una reposicion nueva para {component}; los registros familiares disponibles corresponden unicamente a codigos reparados."
                        if only_repaired else
                        f"No se encontro una salida ERP de componente nuevo elegible para {component} en la familia {display_family.get(family, family)}."
                    )
                    issue_type = "CODIGO_NUEVO_NO_RESUELTO"
                alert_key = (issue_type, family, system, component)
                if alert_key not in historical_resolution_alerts:
                    historical_resolution_alerts.add(alert_key)
                    quality.append([
                        issue_type, "", display_family.get(family, family), "", system, component, "",
                        detail, "La demanda historica se conserva, pero el costo futuro queda pendiente.",
                    ])
            elif reference_price <= 0:
                alert_key = (family, system, component, reference_code)
                if alert_key not in historical_price_alerts and alert_key not in price_alert_keys:
                    historical_price_alerts.add(alert_key)
                    price_alert_keys.add(alert_key)
                    quality.append([
                        "CODIGO_NUEVO_SIN_PRECIO", "", display_family.get(family, family), "", system, component, reference_code,
                        f"El codigo nuevo {reference_code} fue identificado, pero no tiene un precio referencial positivo. La cantidad se proyecta y el costo queda pendiente.",
                        "Completar el Precio Referencial del codigo nuevo en el maestro.",
                    ])
            historical_rows.append([
                display_family.get(family, family), system, component, unit, months, start_date, cutoff,
                event_count, len({e["padron"] for e in selected}), families_count or len({e["family"] for e in selected}),
                round(km_hist, 3), round(rate, 6), round(median_qty, 6), round(daily_km_family.get(family, 0) * 90, 3),
                round(rate * daily_km_family.get(family, 0) * 90 / 100000.0, 6),
                round(demands[30], 6), round(demands[60], 6), round(demands[90], 6), round(demands[180], 6),
                round(daily_demand, 9), source, confidence, ", ".join(codes), max(e["date"] for e in selected),
                "Tasa de eventos externos; no incluye salidas asociadas a MP.",
                round(median_price, 6) if median_price > 0 else "", "PEN", ", ".join(priced_codes), ", ".join(unpriced_codes),
                round(price_coverage, 6), round(costs[30], 6), round(costs[60], 6), round(costs[90], 6),
                round(costs[180], 6), round(daily_cost, 9), "SI" if reference_price > 0 else "NO",
                reference_code, reference_source, round(reference_price, 6) if reference_price > 0 else "",
                "SI" if reference_price > 0 else "NO",
            ])

    def discrete_unit(unit: str) -> bool:
        discrete_tokens = {
            "UN", "UND", "UNID", "UNIDAD", "UNIDADES", "PZA", "PZ", "EA",
            "JGO", "JUEGO", "KIT", "SERVICIO",
        }
        tokens = [token.strip() for token in re.split(r"\s*\|\s*|[,/]", upper_key(unit)) if token.strip()]
        return bool(tokens) and all(token in discrete_tokens for token in tokens)

    default_end = cutoff + timedelta(days=89)
    consolidated: dict[tuple[str, str, str, str], dict[str, Any]] = defaultdict(lambda: {
        "preventive": 0.0, "historical": 0.0, "pads": set(), "mps": set(), "dates": [],
        "source": set(), "events": 0, "km": 0.0, "rate": 0.0, "confidence": set(), "observations": [],
        "projected_preventive_events": 0.0, "projected_historical_events": 0.0,
        "preventive_cost": 0.0, "historical_cost": 0.0,
        "priced_preventive_events": 0.0, "priced_historical_events": 0.0,
    })
    for row in projected_preventive_rows:
        if row[8] > default_end:
            continue
        k = (upper_key(row[1]), upper_key(row[14]), upper_key(row[15]), upper_key(row[20]))
        a = consolidated[k]; a["preventive"] += num(row[19]); a["projected_preventive_events"] += 1
        if num(row[27]) > 0:
            a["preventive_cost"] += num(row[27]); a["priced_preventive_events"] += 1
        a["pads"].add(row[0]); a["mps"].add(row[3]); a["dates"].append(row[8])
    for row in historical_rows:
        k = (upper_key(row[0]), upper_key(row[1]), upper_key(row[2]), upper_key(row[3]))
        a = consolidated[k]; a["historical"] += num(row[17]); a["projected_historical_events"] += num(row[14])
        if num(row[32]) > 0:
            a["historical_cost"] += num(row[32]); a["priced_historical_events"] += num(row[14])
        a["source"].add(row[20]); a["events"] += int(num(row[7])); a["km"] += num(row[10]); a["rate"] = num(row[11]); a["confidence"].add(row[21])

    demand_headers = [
        "FAMILIA", "SISTEMA", "COMPONENTE", "UNIDAD", "DEMANDA_PREVENTIVA",
        "DEMANDA_HISTORICA", "DEMANDA_TOTAL", "CANTIDAD_PREPARAR", "PADRONES", "MPS",
        "PRIMERA_FECHA", "ULTIMA_FECHA_HORIZONTE", "FUENTE_HISTORICA", "EVENTOS_HISTORICOS",
        "KM_HISTORICOS", "TASA_EVENTOS_100K", "CONFIANZA", "OBSERVACION",
        "EVENTOS_PROY_PREVENTIVOS", "EVENTOS_PROY_HISTORICOS", "EVENTOS_PROY_TOTAL",
        "COSTO_PREVENTIVO_ESTIMADO", "COSTO_HISTORICO_ESTIMADO", "COSTO_TOTAL_ESTIMADO",
        "EVENTOS_CON_PRECIO", "EVENTOS_SIN_PRECIO", "COBERTURA_COSTO_PCT", "MONEDA",
    ]
    demand_rows: list[list[Any]] = []
    for k, a in sorted(consolidated.items()):
        total = a["preventive"] + a["historical"]
        total_projected_events = a["projected_preventive_events"] + a["projected_historical_events"]
        priced_events = a["priced_preventive_events"] + a["priced_historical_events"]
        unpriced_events = max(0.0, total_projected_events - priced_events)
        cost_coverage = priced_events / total_projected_events if total_projected_events > 0 else 0
        prepare = math.ceil(total - 1e-9) if discrete_unit(k[3]) else round(total, 1)
        demand_rows.append([
            *k, round(a["preventive"], 6), round(a["historical"], 6), round(total, 6), prepare,
            len(a["pads"]), ", ".join(sorted(a["mps"])), min(a["dates"]) if a["dates"] else "", default_end,
            ", ".join(sorted(a["source"])), a["events"], round(a["km"], 3), round(a["rate"], 6),
            ", ".join(sorted(a["confidence"])), "Horizonte predeterminado de 90 dias.",
            round(a["projected_preventive_events"], 6), round(a["projected_historical_events"], 6),
            round(a["projected_preventive_events"] + a["projected_historical_events"], 6),
            round(a["preventive_cost"], 6), round(a["historical_cost"], 6),
            round(a["preventive_cost"] + a["historical_cost"], 6), round(priced_events, 6),
            round(unpriced_events, 6), round(cost_coverage, 6), "PEN",
        ])

    code_headers = [
        "FAMILIA", "COMPONENTE", "CODIGO_PLANIFICADO", "DESCRIPCION", "MPS_APLICA",
        "CANTIDAD_PREVENTIVA_90D", "UNIDAD", "ACTIVO_EN_FICHA", "CODIGOS_HISTORICOS",
        "ULTIMA_FECHA_CODIGO", "PARTICIPACION_HISTORICA", "ESTADO_CODIGO", "OBSERVACION",
        "EVENTOS_PREVENTIVOS_90D", "PRECIO_REFERENCIAL", "MONEDA", "COSTO_PREVENTIVO_90D",
        "PRECIO_DISPONIBLE",
        "CODIGO_NUEVO_SUGERIDO", "FUENTE_CODIGO_SUGERIDO", "ESTADO_CODIGO_SUGERIDO",
        "ACTIVO_CODIGO_PLAN", "ACTIVO_CODIGO_SUGERIDO",
    ]
    code_agg: dict[tuple[str, str, str, str], dict[str, Any]] = defaultdict(lambda: {
        "qty": 0.0, "events": 0, "mps": set(), "dates": [], "description": "",
        "active": "NO", "price": 0.0, "currency": "PEN", "observation": "",
        "suggested_codes": set(), "suggested_sources": set(), "suggested_states": set(),
        "active_plan_codes": set(), "active_suggested_codes": set(),
    })
    for row in projected_preventive_rows:
        if row[8] <= default_end:
            k = (upper_key(row[1]), upper_key(row[15]), upper_key(row[16]), upper_key(row[20]))
            code_agg[k]["qty"] += num(row[19]); code_agg[k]["events"] += 1
            code_agg[k]["mps"].add(row[3]); code_agg[k]["dates"].append(row[8])
            code_agg[k]["description"] = key(row[17])
            code_agg[k]["active"] = key(row[21]) or "NO"
            code_agg[k]["price"] = num(row[25])
            code_agg[k]["currency"] = key(row[26]) or "PEN"
            code_agg[k]["observation"] = key(row[24])
            if key(row[31]): code_agg[k]["suggested_codes"].add(key(row[31]))
            if key(row[32]): code_agg[k]["suggested_sources"].add(key(row[32]))
            if key(row[33]): code_agg[k]["suggested_states"].add(key(row[33]))
            if key(row[34]): code_agg[k]["active_plan_codes"].add(key(row[34]))
            if key(row[35]): code_agg[k]["active_suggested_codes"].add(key(row[35]))
    hist_by_dim: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for ev in external_events:
        hist_by_dim[(ev["family"], upper_key(ev["component"]))].append(ev)
    code_rows: list[list[Any]] = []
    for (fam, comp, code, unit), a in sorted(code_agg.items()):
        hist = hist_by_dim.get((normalized_family_key(fam), comp), [])
        counts = Counter(e["code"] for e in hist); total_events = sum(counts.values())
        history_codes = ", ".join(sorted(counts))
        participation = counts.get(code, 0) / total_events if total_events else 0
        unit_price = num(a["price"])
        requires_new_code = code.endswith(".R") and "FALTA DEFINIR" in upper_key(a["observation"])
        code_rows.append([
            fam, comp, code, a["description"], ", ".join(sorted(a["mps"])),
            round(a["qty"], 6), unit, a["active"], history_codes,
            max((e["date"] for e in hist if e["code"] == code), default=""), round(participation, 6),
            "Requiere codigo nuevo" if requires_new_code else ("Vigente en maestro" if a["active"] == "SI" else "Incluido por plan MP"),
            (a["observation"] + " | " if a["observation"] else "") + "La participacion es informativa; no reparte demanda historica.",
            a["events"], round(unit_price, 6) if unit_price > 0 else "", a["currency"],
            round(a["qty"] * unit_price, 6) if unit_price > 0 else "", "SI" if unit_price > 0 else "NO",
            ", ".join(sorted(a["suggested_codes"])), ", ".join(sorted(a["suggested_sources"])),
            ", ".join(sorted(a["suggested_states"])), ", ".join(sorted(a["active_plan_codes"])),
            ", ".join(sorted(a["active_suggested_codes"])),
        ])

    methodology_rows = [
        ["FECHA_CORTE", cutoff, "Fecha base de todos los calculos"],
        ["HORIZONTE_PREDETERMINADO_DIAS", 90, "Opciones visibles: 30, 60, 90, 180 y personalizado"],
        ["HORIZONTE_TECNICO_MAXIMO_DIAS", max_horizon_days, "Limite interno para fechas personalizadas"],
        ["VENTANA_HISTORICA_1_MESES", 12, "Familia con minimo 4 eventos externos"],
        ["VENTANA_HISTORICA_2_MESES", 24, "Respaldo familiar con minimo 4 eventos"],
        ["RESPALDO_FLOTA", "24 meses; 8 eventos; 3 familias", "Solo si el componente aplica a la familia"],
        ["ASOCIACION_PREVENTIVA", "OT exacta o motivo preventivo +/-3 dias con un solo MP", "Se excluye del historico externo"],
        ["CONDICION_PROYECCION", "Nuevo", "El historico combina codigos nuevos y reparados; toda reposicion futura se expresa como nueva"],
        ["DEMANDA_TOTAL", "Preventiva + historica externa", "Sin stock ni compras en transito"],
        ["COSTO_PREVENTIVO", "Cantidad planificada por precio del codigo nuevo resuelto", "Nunca valora una compra futura con precio de codigo reparado"],
        ["COSTO_HISTORICO", "Cantidad proyectada por ultimo codigo nuevo elegible de la familia", "No reparte demanda entre marcas"],
        ["SELECCION_CODIGO_NUEVO", "Mayor cantidad de eventos entre los codigos de la ultima fecha", "Cantidad inferior al minimo identifica codigo, pero no aumenta demanda"],
        ["UNIDAD_FALTANTE", "Completar UN/UND con el valor mas comun del mismo codigo", "La decision queda como observacion; sin evidencia se excluye"],
        ["ALERTAS_PROYECCION", "Una causa raiz por problema", "Las decisiones automaticas se publican como observaciones"],
        ["COBERTURA_COSTO", "Eventos proyectados con precio / eventos proyectados totales", "Los faltantes no se valorizan como cero"],
        ["REDONDEO", "UN/UND/JGO/KIT y otros discretos al entero superior; divisibles a 1 decimal", ""],
        ["PROMEDIO_DIARIO", "Hasta 90 dias calendario terminados en la ultima lectura real", "Incluye dias con recorrido cero; minimo 60 dias continuos"],
        ["PROYECCION_MP", "Solo el siguiente MP desde el ultimo registro real", "Una proyeccion nunca reinicia el ciclo ni genera MPs posteriores"],
        ["MP_ESPECIALES", "Reemplazan MP4 sin mover KM objetivo", "Luego regresan a MP1 segun secuencia"],
        ["VERSION", os.environ.get("ALLIN_RUN_VERSION", ""), ""],
    ]

    return {
        "PR Preventivos": (preventive_headers, projected_preventive_rows),
        "PR Historica": (historical_headers, historical_rows),
        "PR Demanda 90": (demand_headers, demand_rows),
        "PR Codigos": (code_headers, code_rows),
        "PR Asociaciones": (["FECHA", "OT", "PADRON", "FAMILIA", "CODIGO", "COMPONENTE", "SISTEMA", "CONDICION", "CANTIDAD", "UNIDAD", "RAZON", "CLASIFICACION", "MP_ASOCIADO"], association_rows),
        "PR Calidad": (["TIPO", "PADRON", "FAMILIA", "MP", "SISTEMA", "COMPONENTE", "CODIGO", "DETALLE", "ACCION_SUGERIDA"], quality),
        "PR Metodologia": (["PARAMETRO", "VALOR", "DESCRIPCION"], methodology_rows),
    }


def period_keys(d: date) -> list[tuple[str, str, int]]:
    iso_year, iso_week, _ = d.isocalendar()
    return [
        ("DIARIO", d.strftime("%Y-%m-%d"), d.toordinal()),
        ("SEMANAL", f"{iso_year}-W{iso_week:02d}", iso_year * 100 + iso_week),
        ("MENSUAL", d.strftime("%Y-%m"), d.year * 100 + d.month),
        ("ANUAL", str(d.year), d.year),
    ]


def build_dash_filtros(ana_salidas: list[list[Any]], flota_rows: list[list[Any]]) -> tuple[list[str], list[list[Any]]]:
    rows = []

    def add(contexto: str, filtro: str, valor: Any, orden: int) -> None:
        value = key(valor)
        if value:
            rows.append([contexto, filtro, value, orden])

    fechas = sorted({date_text(r[0]) for r in ana_salidas if date_text(r[0])})
    if fechas:
        add("GLOBAL", "FECHA_INICIO_DATOS", fechas[0], 1)
        add("GLOBAL", "FECHA_FIN_DATOS", fechas[-1], 2)

    familias = {r[4] for r in ana_salidas if r[4]} | {r[3] for r in flota_rows if len(r) > 3 and r[3]}
    sistemas = {r[10] for r in ana_salidas if r[10]}
    padrones = {r[3] for r in ana_salidas if r[3]} | {r[0] for r in flota_rows if r and r[0]}
    componentes = {r[9] for r in ana_salidas if r[9]}

    for idx, value in enumerate(sorted(familias), 1):
        add("GLOBAL", "FAMILIA", value, idx)
    for idx, value in enumerate(sorted(sistemas), 1):
        add("GLOBAL", "SISTEMA", value, idx)
    for idx, value in enumerate(sorted(padrones, key=lambda x: (len(str(x)), str(x))), 1):
        add("GLOBAL", "PADRON", value, idx)
    for idx, value in enumerate(sorted(componentes), 1):
        add("COMPONENTES", "COMPONENTE", value, idx)

    static_options = [
        ("SECCION", "PERIODO", ["Diario", "Semanal", "Mensual", "Anual"]),
        ("SECCION", "METRICA_BASE", ["Salidas", "Cantidad", "Costo"]),
        ("SECCION", "METRICA_RANKING", ["Salidas", "Cantidad", "Costo", "Padrones afectados"]),
        ("SECCION", "DESGLOSE_AG", ["Sin desglose", "Por sistema", "Por familia"]),
        ("SECCION", "AGRUPAR_AG", ["Sistema", "Familia", "Padron", "Codigo ERP", "Componente"]),
        ("SECCION", "AGRUPAR_AC", ["Padron", "Familia", "Codigo ERP", "Sistema"]),
        ("SECCION", "TIPO_GRAFICO", ["Linea", "Columnas", "Columnas apiladas", "Barras"]),
        ("SECCION", "NORMALIZACION", ["Total", "Por padron", "Por 10000 km"]),
        ("SECCION", "TOP_N", ["5", "10", "15", "20", "Todos"]),
        ("COMPONENTES", "VISTA", ["General", "Por padron", "Por familia"]),
    ]
    for contexto, filtro, values in static_options:
        for idx, value in enumerate(values, 1):
            add(contexto, filtro, value, idx)

    return ["CONTEXTO", "FILTRO", "VALOR", "ORDEN"], rows


def build_ag_evolucion_v5(ana_salidas: list[list[Any]]) -> tuple[list[str], list[list[Any]]]:
    evolucion = defaultdict(lambda: [0, 0.0, 0.0])
    for r in ana_salidas:
        d = as_date(r[0])
        if d is None:
            continue
        _fecha, _mes, _ot, _p, fam, _code, _desc, qty, _movs, _comp, sistema, _freq, _price, _currency, cost, _km = r
        for tipo_periodo, periodo, orden in period_keys(d):
            for desglose, grupo in [("SIN_DESGLOSE", "TOTAL"), ("SISTEMA", sistema), ("FAMILIA", fam)]:
                if not grupo:
                    continue
                vals = evolucion[(tipo_periodo, periodo, orden, desglose, grupo)]
                vals[0] += 1
                vals[1] += num(qty)
                vals[2] += num(cost)
    rows = [
        [tipo_periodo, periodo, desglose, grupo, vals[0], vals[1], vals[2] or "", orden]
        for (tipo_periodo, periodo, orden, desglose, grupo), vals in evolucion.items()
    ]
    return (
        ["TIPO_PERIODO", "PERIODO", "DESGLOSE", "GRUPO", "SALIDAS", "CANTIDAD", "COSTO", "ORDEN_PERIODO"],
        sorted(rows, key=lambda x: (x[0], x[7], x[2], x[3])),
    )


def build_ag_ranking_v5(ana_salidas: list[list[Any]]) -> tuple[list[str], list[list[Any]]]:
    rankings = defaultdict(lambda: [0, 0.0, 0.0, set(), ""])
    for r in ana_salidas:
        fecha, _mes, _ot, p, fam, code, _desc, qty, _movs, comp, sistema, _freq, _price, _currency, cost, _km = r
        for dimension, grupo in [
            ("SISTEMA", sistema),
            ("FAMILIA", fam),
            ("PADRON", p),
            ("CODIGO_ERP", code),
            ("COMPONENTE", comp),
        ]:
            if not grupo:
                continue
            vals = rankings[(dimension, grupo)]
            vals[0] += 1
            vals[1] += num(qty)
            vals[2] += num(cost)
            vals[3].add(p)
            vals[4] = max(vals[4], fecha)

    rows = []
    for dimension in ["SISTEMA", "FAMILIA", "PADRON", "CODIGO_ERP", "COMPONENTE"]:
        dim_rows = [
            [dimension, grupo, vals[0], vals[1], vals[2] or "", len(vals[3]), vals[4]]
            for (dim, grupo), vals in rankings.items()
            if dim == dimension
        ]
        rank_salidas = {id(row): idx for idx, row in enumerate(sorted(dim_rows, key=lambda x: (-x[2], x[1])), 1)}
        rank_cantidad = {id(row): idx for idx, row in enumerate(sorted(dim_rows, key=lambda x: (-num(x[3]), x[1])), 1)}
        rank_costo = {id(row): idx for idx, row in enumerate(sorted(dim_rows, key=lambda x: (-num(x[4]), x[1])), 1)}
        rank_padrones = {id(row): idx for idx, row in enumerate(sorted(dim_rows, key=lambda x: (-x[5], x[1])), 1)}
        for row in dim_rows:
            rows.append(row + [rank_salidas[id(row)], rank_cantidad[id(row)], rank_costo[id(row)], rank_padrones[id(row)]])

    return (
        [
            "DIMENSION", "GRUPO", "SALIDAS", "CANTIDAD", "COSTO", "PADRONES_AFECTADOS",
            "ULTIMA_SALIDA", "RANK_SALIDAS", "RANK_CANTIDAD", "RANK_COSTO", "RANK_PADRONES",
        ],
        sorted(rows, key=lambda x: (x[0], x[7], x[1])),
    )


def build_kpi_contexto(headers: list[str], rows: list[list[Any]], contexto: str, ana_salidas: list[list[Any]]) -> tuple[list[str], list[list[Any]]]:
    fechas = sorted({date_text(r[0]) for r in ana_salidas if date_text(r[0])})
    fecha_inicio = fechas[0] if fechas else ""
    fecha_fin = fechas[-1] if fechas else ""
    if headers == ["METRICA", "VALOR"]:
        out = [[contexto, "GLOBAL", r[0], r[1], fecha_inicio, fecha_fin] for r in rows]
        return ["DASHBOARD", "CONTEXTO_FILTRO", "METRICA", "VALOR", "FECHA_INICIO_DATOS", "FECHA_FIN_DATOS"], out

    out = []
    for r in rows:
        registro = {h: r[idx] if idx < len(r) else "" for idx, h in enumerate(headers)}
        filtro = registro.get("COMPONENTE") or "TODOS"
        out.append([contexto, filtro, fecha_inicio, fecha_fin] + r)
    return ["DASHBOARD", "CONTEXTO_FILTRO", "FECHA_INICIO_DATOS", "FECHA_FIN_DATOS"] + headers, out


def build_v5_cache_outputs(
    ana_salidas: list[list[Any]],
    flota_rows: list[list[Any]],
    analisis_general_outputs: dict[str, tuple[list[str], list[list[Any]]]],
    analisis_outputs: dict[str, tuple[list[str], list[list[Any]]]],
) -> dict[str, tuple[list[str], list[list[Any]]]]:
    ag_kpi_headers, ag_kpi_rows = analisis_general_outputs["AG KPIs"]
    ac_kpi_headers, ac_kpi_rows = analisis_outputs["AC KPIs"]
    ac_ranking_headers, ac_ranking_rows = analisis_outputs["AC Ranking Impacto"]

    return {
        "Dash Filtros": build_dash_filtros(ana_salidas, flota_rows),
        "AG Kpi Contexto": build_kpi_contexto(ag_kpi_headers, ag_kpi_rows, "ANALISIS_GENERAL", ana_salidas),
        "AG Evolucion Final": build_ag_evolucion_v5(ana_salidas),
        "AG Ranking Final": build_ag_ranking_v5(ana_salidas),
        "AC Kpi Contexto": build_kpi_contexto(ac_kpi_headers, ac_kpi_rows, "ANALISIS_COMPONENTES", ana_salidas),
        "AC Ranking Final": (ac_ranking_headers, ac_ranking_rows),
    }


def build_v5_caches(ana_salidas: list[list[Any]], intervalos: list[list[Any]], flota_by_padron: dict[str, list[Any]]) -> dict[str, tuple[list[str], list[list[Any]]]]:
    """Caches agregados para dashboards V5.

    La granularidad conserva dimensiones de filtro, pero evita que las macros
    lean salidas ERP crudas. Cuando pandas esta disponible se usa groupby;
    si no, los acumuladores nativos conservan el mismo resultado.
    """
    fact_rows = []
    for r in ana_salidas:
        labels = period_labels(r[0])
        fact_rows.append({
            "FECHA": r[0],
            "DIA": labels["DIA"],
            "SEMANA": labels["SEMANA"],
            "MES": labels["MES"],
            "ANIO": labels["ANIO"],
            "OT": r[2],
            "PADRON": r[3],
            "FAMILIA_BUS": r[4],
            "CODIGO_PRODUCTO": r[5],
            "DESCRIPCION": r[6],
            "CANTIDAD": num(r[7]),
            "COMPONENTE": r[9],
            "SISTEMA": r[10],
            "FRECUENCIA_KM": r[11],
            "COSTO": num(r[14]),
            "KM_SALIDA": r[15],
            "SALIDAS": 1,
        })

    def grouped(rows: list[dict[str, Any]], dims: list[str], extra_distinct: list[str] | None = None) -> list[list[Any]]:
        extra_distinct = extra_distinct or []
        if not rows:
            return []
        if pd is not None:
            df = pd.DataFrame(rows)
            agg = {"SALIDAS": "sum", "CANTIDAD": "sum", "COSTO": "sum", "FECHA": "max"}
            for col in extra_distinct:
                agg[col] = "nunique"
            out_df = df.groupby(dims, dropna=False, sort=True).agg(agg).reset_index()
            result = []
            for row in out_df.itertuples(index=False):
                vals = list(row)
                cost_idx = len(dims) + 2
                if vals[cost_idx] == 0:
                    vals[cost_idx] = ""
                result.append(vals)
            return result

        acc: dict[tuple[Any, ...], list[Any]] = {}
        distinct_maps: dict[tuple[Any, ...], dict[str, set[Any]]] = {}
        for row in rows:
            k = tuple(row.get(dim, "") for dim in dims)
            vals = acc.setdefault(k, [0, 0.0, 0.0, ""])
            vals[0] += 1
            vals[1] += num(row.get("CANTIDAD"))
            vals[2] += num(row.get("COSTO"))
            vals[3] = max(vals[3], row.get("FECHA") or "")
            dmap = distinct_maps.setdefault(k, {col: set() for col in extra_distinct})
            for col in extra_distinct:
                if row.get(col) not in (None, ""):
                    dmap[col].add(row.get(col))
        result = []
        for k, vals in acc.items():
            result.append(list(k) + [vals[0], vals[1], vals[2] or "", vals[3]] + [len(distinct_maps[k][c]) for c in extra_distinct])
        return sorted(result)

    filtros = []
    filter_sets = {
        "PADRON": {r["PADRON"] for r in fact_rows},
        "FAMILIA": {r["FAMILIA_BUS"] for r in fact_rows},
        "SISTEMA": {r["SISTEMA"] for r in fact_rows},
        "COMPONENTE": {r["COMPONENTE"] for r in fact_rows},
        "PERIODO": {"DIA", "SEMANA", "MES", "ANIO"},
        "METRICA": {"SALIDAS", "CANTIDAD", "COSTO"},
        "METRICA_RANKING": {"SALIDAS", "CANTIDAD", "COSTO", "PADRONES_AFECTADOS"},
        "RANKING_GENERAL": {"COMPONENTE", "SISTEMA", "FAMILIA", "PADRON", "CODIGO_ERP"},
        "RANKING_COMPONENTE": {"PADRON", "FAMILIA", "SISTEMA", "CODIGO_ERP"},
        "TOP_N": {"10", "15", "20"},
        "TIPO_GRAFICO": {"COLUMNAS", "LINEA"},
        "NORMALIZACION": {"TOTAL", "POR_PADRON", "POR_10000KM"},
    }
    for tipo, values in filter_sets.items():
        if tipo != "COMPONENTE":
            filtros.append([tipo, "TODOS"])
        for value in sorted(v for v in values if v):
            filtros.append([tipo, value])

    kpi_dims = ["MES", "FAMILIA_BUS", "SISTEMA", "PADRON", "COMPONENTE", "CODIGO_PRODUCTO"]
    ag_kpi = grouped(fact_rows, kpi_dims, ["OT"])

    evolucion_rows = []
    for period_type in ["DIA", "SEMANA", "MES", "ANIO"]:
        for row in grouped(fact_rows, [period_type, "FAMILIA_BUS", "SISTEMA", "PADRON"]):
            periodo, fam, sistema, padron, salidas, cantidad, costo, ultima = row
            evolucion_rows.append([period_type, periodo, fam, sistema, padron, "TOTAL", "TOTAL", salidas, cantidad, costo, ultima])
            if sistema:
                evolucion_rows.append([period_type, periodo, fam, sistema, padron, "SISTEMA", sistema, salidas, cantidad, costo, ultima])
            if fam:
                evolucion_rows.append([period_type, periodo, fam, sistema, padron, "FAMILIA", fam, salidas, cantidad, costo, ultima])

    ranking_rows = []
    for dimension, group_col in [("COMPONENTE", "COMPONENTE"), ("SISTEMA", "SISTEMA"), ("FAMILIA", "FAMILIA_BUS"), ("PADRON", "PADRON"), ("CODIGO_ERP", "CODIGO_PRODUCTO")]:
        for row in grouped(fact_rows, ["MES", "FAMILIA_BUS", "SISTEMA", "PADRON", group_col], ["PADRON"]):
            mes, fam, sistema, padron, grupo, salidas, cantidad, costo, ultima, padrones_afectados = row
            ranking_rows.append([mes, fam, sistema, padron, dimension, grupo, salidas, cantidad, costo, padrones_afectados, ultima])

    pareto_rows = grouped(fact_rows, ["MES", "FAMILIA_BUS", "SISTEMA", "PADRON", "COMPONENTE"], ["PADRON"])
    matriz_rows = grouped(fact_rows, ["MES", "FAMILIA_BUS", "SISTEMA"], ["PADRON"])
    ac_kpi = grouped(fact_rows, ["MES", "COMPONENTE", "SISTEMA", "FAMILIA_BUS", "PADRON"], ["CODIGO_PRODUCTO", "OT"])

    ac_consumo = []
    for period_type in ["DIA", "SEMANA", "MES", "ANIO"]:
        for row in grouped(fact_rows, ["COMPONENTE", "SISTEMA", "FAMILIA_BUS", "PADRON", period_type]):
            comp, sistema, fam, padron, periodo, salidas, cantidad, costo, ultima = row
            ac_consumo.append([comp, sistema, fam, padron, period_type, periodo, salidas, cantidad, costo, ultima])

    ac_ranking = []
    for dimension, group_col in [("PADRON", "PADRON"), ("FAMILIA", "FAMILIA_BUS"), ("SISTEMA", "SISTEMA"), ("CODIGO_ERP", "CODIGO_PRODUCTO")]:
        for row in grouped(fact_rows, ["MES", "COMPONENTE", "SISTEMA", "FAMILIA_BUS", "PADRON", group_col], ["PADRON"]):
            mes, comp, sistema, fam, padron, grupo, salidas, cantidad, costo, ultima, padrones_afectados = row
            ac_ranking.append([mes, comp, sistema, fam, padron, dimension, grupo, salidas, cantidad, costo, padrones_afectados, ultima])

    by_component_detail = defaultdict(list)
    for r in sorted(ana_salidas, key=lambda x: x[0], reverse=True):
        by_component_detail[(r[9], r[10])].append(r)
    detalle_rows = []
    for (_comp, _sistema), rows in by_component_detail.items():
        for rank, r in enumerate(rows[:200], 1):
            detalle_rows.append([r[0], r[2], r[3], r[4], r[5], r[6], r[7], r[9], r[10], r[14] or "", r[15], rank])

    alertas = []
    for comp, sistema, fam, padron, _agrupacion, _grupo, intervalos_n, _prom_dias, prom_km, _min_dias, min_km, _max_dias, _max_km, ultima in recurrencia_rows:
        if isinstance(prom_km, (int, float)) and prom_km < 30000 and intervalos_n >= 3:
            alertas.append([comp, sistema, fam, padron, "Alta recurrencia", f"Promedio {prom_km} km entre salidas", intervalos_n, ultima])
        if isinstance(min_km, (int, float)) and min_km < 10000:
            alertas.append([comp, sistema, fam, padron, "Intervalo muy bajo", f"Minimo {min_km} km entre salidas", intervalos_n, ultima])

    return {
        "Dash Filtros": (["TIPO", "VALOR"], filtros),
        "AG Kpi Contexto": (kpi_dims + ["SALIDAS", "CANTIDAD", "COSTO", "ULTIMA_SALIDA", "OTS"], ag_kpi),
        "AG Evolucion V5": (["PERIODO_TIPO", "PERIODO", "FAMILIA_BUS", "SISTEMA", "PADRON", "DESGLOSE", "GRUPO", "SALIDAS", "CANTIDAD", "COSTO", "ULTIMA_SALIDA"], sorted(evolucion_rows, key=lambda x: (x[0], x[1], x[5], x[6]))),
        "AG Ranking V5": (["MES", "FAMILIA_BUS", "SISTEMA", "PADRON", "DIMENSION", "GRUPO", "SALIDAS", "CANTIDAD", "COSTO", "PADRONES_AFECTADOS", "ULTIMA_SALIDA"], sorted(ranking_rows, key=lambda x: (x[4], x[0], x[5]))),
        "AG Pareto V5": (["MES", "FAMILIA_BUS", "SISTEMA", "PADRON", "COMPONENTE", "SALIDAS", "CANTIDAD", "COSTO", "ULTIMA_SALIDA", "PADRONES_AFECTADOS"], sorted(pareto_rows, key=lambda x: (x[0], x[4]))),
        "AG Matriz V5": (["MES", "FAMILIA_BUS", "SISTEMA", "SALIDAS", "CANTIDAD", "COSTO", "ULTIMA_SALIDA", "PADRONES_AFECTADOS"], sorted(matriz_rows, key=lambda x: (x[1], x[2], x[0]))),
        "AC Kpi Contexto": (["MES", "COMPONENTE", "SISTEMA", "FAMILIA_BUS", "PADRON", "SALIDAS", "CANTIDAD", "COSTO", "ULTIMA_SALIDA", "CODIGOS_ERP", "OTS"], ac_kpi),
        "AC Consumo V5": (["COMPONENTE", "SISTEMA", "FAMILIA_BUS", "PADRON", "PERIODO_TIPO", "PERIODO", "SALIDAS", "CANTIDAD", "COSTO", "ULTIMA_SALIDA"], sorted(ac_consumo, key=lambda x: (x[0], x[4], x[5]))),
        "AC Ranking V5": (["MES", "COMPONENTE", "SISTEMA", "FAMILIA_BUS", "PADRON", "DIMENSION", "GRUPO", "SALIDAS", "CANTIDAD", "COSTO", "PADRONES_AFECTADOS", "ULTIMA_SALIDA"], sorted(ac_ranking, key=lambda x: (x[1], x[5], x[6]))),
        "AC Detalle V5": (["FECHA", "OT", "PADRON", "FAMILIA_BUS", "CODIGO_PRODUCTO", "DESCRIPCION", "CANTIDAD", "COMPONENTE", "SISTEMA", "COSTO", "KM_SALIDA", "RANK_RECIENTE_COMPONENTE"], sorted(detalle_rows, key=lambda x: (x[7], x[11]))),
        "AC Alertas V5": (["COMPONENTE", "SISTEMA", "FAMILIA_BUS", "PADRON", "ALERTA", "DETALLE", "INTERVALOS", "ULTIMA_SALIDA"], sorted(alertas, key=lambda x: (x[0], x[4], x[3]))),
    }


def build_v5_fast_button_caches(
    ana_salidas: list[list[Any]],
    analisis_outputs: dict[str, tuple[list[str], list[list[Any]]]],
) -> dict[str, tuple[list[str], list[list[Any]]]]:
    """Caches optimizados para que VBA no recorra la fact clasificada completa."""
    records: list[dict[str, Any]] = []
    for r in ana_salidas:
        d = as_date(r[0])
        dia = date_text(d) if d else date_text(r[0])
        if not dia:
            continue
        labels = period_labels(dia)
        records.append({
            "DIA": dia,
            "FECHA_ULTIMA": dia,
            "SEMANA": labels["SEMANA"],
            "MES": labels["MES"],
            "ANIO": labels["ANIO"],
            "OT": key(r[2]),
            "PADRON": key(r[3]),
            "FAMILIA_BUS": key(r[4]),
            "CODIGO_PRODUCTO": key(r[5]),
            "DESCRIPCION": key(r[6]),
            "CANTIDAD": num(r[7]),
            "COMPONENTE": key(r[9]),
            "SISTEMA": key(r[10]),
            "CONDICION": upper_key(condition_from_code(r[5])),
            "COSTO": num(r[14]),
            "KM_SALIDA": num(r[15]),
            "SALIDAS": 1,
        })

    if not records:
        return {
            "Cache AG Kpi Dia": (["DIA", "FAMILIA_BUS", "SISTEMA", "PADRON", "COMPONENTE", "CONDICION", "CODIGO_PRODUCTO", "SALIDAS", "CANTIDAD", "COSTO", "ULTIMA_SALIDA", "OTS"], []),
            "Cache AC Detalle": analisis_outputs["AC Detalle Reciente"],
            "Cache AC Alertas": analisis_outputs["Ana Alertas"],
        }

    if pd is not None:
        df = pd.DataFrame(records)
        for col in ["PADRON", "FAMILIA_BUS", "SISTEMA", "COMPONENTE", "CONDICION", "CODIGO_PRODUCTO", "OT"]:
            df[col] = df[col].astype("category")

        def grouped(dims: list[str], distinct: list[str] | None = None) -> list[list[Any]]:
            dims = list(dict.fromkeys(dims))
            distinct = distinct or []
            agg: dict[str, Any] = {
                "SALIDAS": "sum",
                "CANTIDAD": "sum",
                "COSTO": "sum",
                "FECHA_ULTIMA": "max",
            }
            for col in distinct:
                if col not in dims:
                    agg[col] = "nunique"
            out = df.groupby(dims, dropna=False, observed=True, sort=True).agg(agg).reset_index()
            out = out.rename(columns={"FECHA_ULTIMA": "ULTIMA_SALIDA"})
            rows = out.astype(object).where(pd.notna(out), "").values.tolist()
            for row in rows:
                cost_pos = len(dims) + 2
                if row[cost_pos] == 0:
                    row[cost_pos] = ""
                for col in distinct:
                    if col in dims:
                        row.append(1)
            return rows

        kpi_dims = ["DIA", "FAMILIA_BUS", "SISTEMA", "PADRON", "COMPONENTE", "CONDICION", "CODIGO_PRODUCTO"]
        ag_kpi = grouped(kpi_dims, ["OT"])

    else:
        def dict_group(dims: list[str], distinct: list[str] | None = None) -> list[list[Any]]:
            distinct = distinct or []
            acc: dict[tuple[Any, ...], list[Any]] = {}
            distinct_maps: dict[tuple[Any, ...], dict[str, set[Any]]] = {}
            for row in records:
                k = tuple(row.get(dim, "") for dim in dims)
                vals = acc.setdefault(k, [0, 0.0, 0.0, ""])
                vals[0] += row["SALIDAS"]
                vals[1] += num(row["CANTIDAD"])
                vals[2] += num(row["COSTO"])
                vals[3] = max(vals[3], row["DIA"])
                dmap = distinct_maps.setdefault(k, {col: set() for col in distinct})
                for col in distinct:
                    if row.get(col):
                        dmap[col].add(row[col])
            out = []
            for k, vals in acc.items():
                out.append(list(k) + [vals[0], vals[1], vals[2] or "", vals[3]] + [len(distinct_maps[k][col]) for col in distinct])
            return sorted(out)

        ag_kpi = dict_group(["DIA", "FAMILIA_BUS", "SISTEMA", "PADRON", "COMPONENTE", "CONDICION", "CODIGO_PRODUCTO"], ["OT"])

    detalle_headers, detalle_rows = analisis_outputs["AC Detalle Reciente"]
    alert_headers, alert_rows = analisis_outputs["Ana Alertas"]

    return {
        "Cache AG Kpi Dia": (["DIA", "FAMILIA_BUS", "SISTEMA", "PADRON", "COMPONENTE", "CONDICION", "CODIGO_PRODUCTO", "SALIDAS", "CANTIDAD", "COSTO", "ULTIMA_SALIDA", "OTS"], ag_kpi),
        "Cache AC Detalle": (detalle_headers, detalle_rows),
        "Cache AC Alertas": (alert_headers, alert_rows),
    }


def build_overhaul(rows):
    return [[
        key(r.get("TIPO_OVH")), key(r.get("OT")), key(r.get("PADRON")),
        date_text(r.get("FECHA_INGRESO")), date_text(r.get("FECHA_OPERATIVO")),
        key(r.get("TRABAJO_REALIZADO")), key(r.get("LUGAR")), key(r.get("ESTADO")), key(r.get("OBSERVACION")),
    ] for r in rows]


def add_table(ws, name: str, headers: list[str], rows: list[list[Any]], start_row: int = 1, start_col: int = 1):
    body_rows = rows if rows else [["" for _ in headers]]
    if start_col == 1:
        for j, h in enumerate(headers, start_col):
            ws.cell(start_row, j, h)
        for row in body_rows:
            ws.append(row)
    else:
        for j, h in enumerate(headers, start_col):
            ws.cell(start_row, j, h)
        for i, row in enumerate(body_rows, start_row + 1):
            for j, val in enumerate(row, start_col):
                ws.cell(i, j, val)

    for j, h in enumerate(headers, start_col):
        cell = ws.cell(start_row, j)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(horizontal="center")
    end_row = start_row + len(body_rows)
    end_col = start_col + len(headers) - 1
    ref = f"{ws.cell(start_row, start_col).coordinate}:{ws.cell(end_row, end_col).coordinate}"
    tab = Table(displayName=name, ref=ref)
    tab.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True, showFirstColumn=False, showLastColumn=False)
    ws.add_table(tab)
    for col in range(start_col, end_col + 1):
        ws.column_dimensions[ws.cell(1, col).column_letter].width = 16
    if end_col >= 5:
        ws.column_dimensions[ws.cell(1, 5).column_letter].width = 36
    ws.freeze_panes = ws.cell(start_row + 1, start_col).coordinate


def style_title(ws, cell: str, text: str):
    ws[cell] = text
    ws[cell].font = Font(bold=True, size=16, color="1F4E78")


TABLE_NAMES = {
    "Control Actualizacion": "tblControlActualizacion",
    "Resumen Preventivos": "tblPrevResumen",
    "Seguimiento Padron": "tblPrevProximoDetalle",
    "Seguimiento Familia": "tblPrevFamilia",
    "Historial Preventivos": "tblPrevEventos",
    "Detalle Preventivos": "tblPrevDetalle",
    "Pendientes Verificacion": "tblPrevPendientes",
    "Flota": "tblOutFlota",
    "Preventivo": "tblOutPreventivo",
    "Salidas": "tblOutSalidas",
    "Pendientes de Clasificar": "tblOutPendientes",
    "Seguimiento Vencimiento": "tblOutSeguimiento",
    "Overhaul": "tblOutOverhaul",
    "Conciliacion Anulaciones": "tblConciliacionAnulaciones",
    "Eventos Cambio": "tblOutEventosCambio",
    "Historial Intervalos": "tblOutHistorial",
    "FC Salidas Clasif": "tblAnaFactSalidasClasificadas",
    "FC Eventos Cambio": "tblFCEventosCambio",
    "FC Historial Intervalos": "tblFCHistorialIntervalos",
    "Dash Filtros": "tblDashFiltros",
    "AG Kpi Contexto": "tblAGKpiContexto",
    "AG Evolucion Final": "tblAGEvolucion",
    "AG Ranking Final": "tblAGRanking",
    "AC Kpi Contexto": "tblACKpiContexto",
    "AC Ranking Final": "tblACRanking",
    "Ana Dim Filtros": "tblAnaDimFiltros",
    "Ana Dim Componentes": "tblAnaDimComponentes",
    "Ana Dim Padrones": "tblAnaDimPadrones",
    "Ficha Comp Catalogo": "tblFichaCompCatalogo",
    "AC Component Catalogo": "tblACComponentCatalogo",
    "AG KPIs": "tblAGKpis",
    "AG Evolucion": "tblAGEvolucionPeriodo",
    "AG Ranking Impacto": "tblAGRankingImpacto",
    "AG Pareto Comp": "tblAGParetoComponentes",
    "AG Matriz Fam Sist": "tblAGMatrizFamiliaSistema",
    "AC KPIs": "tblACKpis",
    "AC Consumo": "tblACConsumoPeriodo",
    "AC Ranking Impacto": "tblACRankingImpacto",
    "AC Detalle Reciente": "tblACDetalleReciente",
    "AC Alertas": "tblACAlertas",
    "Cache AG Kpi Dia": "tblCacheAGKpiDia",
    "Cache AC Detalle": "tblCacheACDetalle",
    "Cache AC Alertas": "tblCacheACAlertas",
    "Cache AC Desempeno": "tblCacheACDesempeno",
    "Cache AC Intervalos Vida": "tblCacheACIntervalosVida",
    "SR Casos": "tblSRCasos",
    "SR Calidad": "tblSRCalidad",
    "SR Parametros": "tblSRParametros",
    "SR Vista Casos": "tblSRVistaCasos",
    "SR Vista Detalle": "tblSRVistaDetalle",
    "SR Listas": "tblSRListas",
    "PR Asociaciones": "tblProyAsociaciones",
    "Demanda Componentes": "tblProyDemandaComponentes",
    "Detalle Codigos": "tblProyDetalleCodigos",
    "Preventivos Proyectados": "tblProyPreventivos",
    "Demanda Historica": "tblProyHistorica",
    "Calidad y Exclusiones": "tblProyCalidad",
    "Metodologia": "tblProyMetodologia",
    "Ana Salidas Clasificadas": "tblAnaSalidasClasificadas",
    "Ana Resumen Componente": "tblAnaResumenComponente",
    "Ana Resumen Padron": "tblAnaResumenPadron",
    "Ana Resumen Familia": "tblAnaResumenFamilia",
    "Ana Mes": "tblAnaMes",
    "Ana Codigo ERP": "tblAnaCodigoERP",
    "Ana Intervalos": "tblAnaIntervalos",
    "Ana Alertas": "tblAnaAlertas",
    "Ana Listas Filtros": "tblAnaListasFiltros",
}


def _finish_workbook(wb: Workbook) -> None:
    wb.calculation.calcMode = "auto"
    wb.calculation.fullCalcOnLoad = False
    wb.calculation.forceFullCalc = False
    wb.calculation.calcOnSave = False
    wb.save(OUT)


def build_profile_workbook(
    outputs: dict[str, tuple[list[str], list[list[Any]]]], validations, logs, scope: str
) -> None:
    """Escribe directamente el libro final de un unico perfil.

    Los calculos ya vienen recortados por alcance. Esta funcion evita crear
    hojas o tablas de otros perfiles y, por tanto, evita escribir millones de
    celdas que luego Excel eliminaria.
    """
    wb = Workbook()
    wb.remove(wb.active)

    if scope in {"FICHA", "ANALISIS"}:
        ws = wb.create_sheet("Validaciones")
        style_title(ws, "A1", "Validaciones de carga local")
        ws["A3"], ws["B3"] = "Carpeta", str(BASE)
        add_table(ws, "tblOutValidaciones", ["Archivo", "Tabla", "Estado", "Filas", "Detalle", "ColumnasEncontradas", "FechaValidacion"], validations, 5, 1)
        ws.sheet_state = "hidden"

    visible_tables: set[str] = set()
    if scope in {"ANALISIS", "PROYECCION"}:
        ui = wb.create_sheet("UI Listas")
        ui.sheet_state = "hidden"

    if scope == "FICHA":
        visible_tables = {"Salidas", "Pendientes de Clasificar"}
    elif scope == "PREVENTIVOS":
        visible_tables = {
            "Resumen Preventivos", "Seguimiento Padron", "Seguimiento Familia",
            "Historial Preventivos", "Pendientes Verificacion",
        }
    elif scope == "PROYECCION":
        visible_tables = {
            "Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados",
            "Demanda Historica", "Calidad y Exclusiones", "Metodologia",
        }

    deferred = {
        "Resumen Preventivos", "Seguimiento Padron", "Seguimiento Familia",
        "Historial Preventivos", "Detalle Preventivos", "Pendientes Verificacion",
        "Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados",
        "Demanda Historica", "Calidad y Exclusiones", "Metodologia",
    }
    allowed_outputs = PROFILE_OUTPUT_SHEETS[scope]
    for sheet_name, (headers, rows) in outputs.items():
        if sheet_name not in allowed_outputs:
            continue
        if sheet_name in deferred:
            continue
        ws = wb.create_sheet(sheet_name)
        add_table(ws, TABLE_NAMES[sheet_name], headers, rows)
        if sheet_name not in visible_tables:
            ws.sheet_state = "hidden"

    if scope == "FICHA":
        ui = wb.create_sheet("UI Listas")
        ui.sheet_state = "hidden"
        padrones = [str(r[0]) for r in outputs["Flota"][1]]
        familias = sorted({key(r[3]) for r in outputs["Flota"][1] if key(r[3])})
        sistemas = sorted({key(r[3]) for r in outputs.get("Seguimiento Vencimiento", ([], []))[1] if key(r[3])})
        for row_index, value in enumerate(["PADRON"] + padrones, 1):
            ui.cell(row_index, 1, value)
        for column, values, range_name in (
            (2, ["TODOS"] + familias, "lstV5Familias"),
            (3, ["TODOS"] + sistemas, "lstV5Sistemas"),
        ):
            for row_index, value in enumerate(values, 1):
                ui.cell(row_index, column, value)
            letter = ui.cell(1, column).column_letter
            wb.defined_names.add(DefinedName(range_name, attr_text=f"'UI Listas'!${letter}$1:${letter}${len(values)}"))
        ws = wb.create_sheet("Ficha Preventivo", 0)
        style_title(ws, "A1", "Ficha Preventivo Allin - Local V1")
        ws["A3"] = "Padron"
        first_padron = outputs["Flota"][1][0][0] if outputs["Flota"][1] else "513"
        ws["B3"] = first_padron
        ws["A5"], ws["D5"] = "Datos del bus", "Preventivo"
        ws = wb.create_sheet("Ficha Componente", 1)
        style_title(ws, "A1", "Ficha de Componente - Flota Allin")
        ws["A2"] = "Estado del componente seleccionado en todos los padrones"
        ws["A4"], ws["E4"], ws["H4"], ws["K4"] = "Componente", "Familia", "Estado", "Sistema"
        default_component = outputs.get("_Ficha Default Component", ([], [[""]]))[1]
        ws["B5"] = default_component[0][0] if default_component else ""
        ws["F5"], ws["I5"], ws["L5"] = "TODOS", "TODOS", "TODOS"
        ws["A25"] = "Detalle del componente por padron"

    elif scope == "ANALISIS":
        ws = wb.create_sheet("Analisis General", 0)
        style_title(ws, "A1", "Analisis General")
        ws["A2"] = "Exploracion global de salidas clasificadas"
        for cell, label in {"A3": "Fecha inicio", "C3": "Fecha fin", "E3": "Familia", "G3": "Sistema", "I3": "Padron"}.items():
            ws[cell] = label
        ws = wb.create_sheet("Analisis Componentes", 1)
        style_title(ws, "A1", "Analisis Componentes")
        for cell, label in {"A3": "Padron", "C3": "Familia", "E3": "Sistema", "G3": "Componente", "I3": "Fecha inicio", "K3": "Fecha fin", "M3": "Vista"}.items():
            ws[cell] = label
        ws["N3"] = "General"
        ws = wb.create_sheet("Salidas Repetidas", 2)
        ws.sheet_view.showGridLines = False
        style_title(ws, "A1", "Salidas Repetidas")
        for cell, label in {"A3": "Padron", "C3": "Componente", "E3": "Fecha inicio", "G3": "Fecha fin"}.items():
            ws[cell] = label
        ws["A12"] = "PADRON"

    elif scope == "PREVENTIVOS":
        titles = {
            "Resumen Preventivos": ("Resumen de Preventivos - Flota Allin", "Estado del proximo MP, ejecucion del ultimo preventivo y engrase por padron."),
            "Seguimiento Padron": ("Seguimiento Preventivo por Padron", "Componentes y actividades que corresponden al siguiente MP de cada bus."),
            "Seguimiento Familia": ("Seguimiento Preventivo por Familia", "Estado agregado, cumplimiento y omisiones recurrentes por familia de buses."),
            "Historial Preventivos": ("Historial de Preventivos", "Una fila por MP registrado, con su nivel de verificacion y cumplimiento."),
            "Detalle Preventivos": ("Detalle Esperado frente a Entregado", "Comparacion por repuesto entre el paquete planificado y las salidas ERP asociadas."),
            "Pendientes Verificacion": ("Pendientes de Verificacion Preventiva", "Casos que requieren completar OT, codigo, paquete familiar o evidencia de salida."),
        }
        for position, sheet_name in enumerate(titles):
            headers, rows = outputs[sheet_name]
            ws = wb.create_sheet(sheet_name, position)
            ws.sheet_view.showGridLines = False
            title, subtitle = titles[sheet_name]
            style_title(ws, "A1", title)
            ws["A2"] = subtitle
            ws["A2"].font = Font(name="Aptos", size=10, color="7A8585")
            start_row = 10 if sheet_name == "Resumen Preventivos" else 5
            if sheet_name == "Resumen Preventivos":
                states = Counter(upper_key(row[21]) for row in rows)
                evaluated = [float(row[15]) for row in rows if row[15] not in {None, ""}]
                cards = [
                    ("A4:D4", "A5:D6", "Buses al dia", states.get("AL DIA", 0)),
                    ("E4:H4", "E5:H6", "Proximos", sum(v for s, v in states.items() if s.startswith("PROXIMO") or s.startswith("CORRESPONDE"))),
                    ("I4:L4", "I5:L6", "Vencidos", sum(v for s, v in states.items() if s.startswith("VENCIDO"))),
                    ("M4:P4", "M5:P6", "Preventivos evaluados", len(evaluated)),
                    ("Q4:T4", "Q5:T6", "Cumplimiento promedio", f"{round(sum(evaluated) / len(evaluated), 1)}%" if evaluated else "Sin datos"),
                    ("U4:X4", "U5:X6", "Pendientes verificar", sum(1 for row in rows if upper_key(row[9]).startswith("NO VERIFICABLE"))),
                ]
                for label_range, value_range, label, value in cards:
                    ws.merge_cells(label_range); ws.merge_cells(value_range)
                    ws[label_range.split(":")[0]] = label
                    ws[value_range.split(":")[0]] = value
                for group_range, group_title in [
                    ("A8:E9", "Identificacion y kilometraje"), ("F8:J9", "Ultimo preventivo"),
                    ("K8:P9", "Cumplimiento del ultimo MP"), ("Q8:V9", "Proximo MP"),
                    ("W8:Y9", "Engrase"), ("Z8:AF9", "Evidencia y alertas"),
                ]:
                    ws.merge_cells(group_range)
                    cell = ws[group_range.split(":")[0]]
                    cell.value = group_title
                    cell.fill = PatternFill("solid", fgColor="FFFFFF")
                    cell.font = Font(name="Aptos Display", bold=True, size=11, color="B42D1C")
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                    cell.border = Border(
                        top=Side(style="medium", color="C55427"),
                        bottom=Side(style="thin", color="D9DEDA"),
                        left=Side(style="medium", color="F8F9F5"),
                        right=Side(style="medium", color="F8F9F5"),
                    )
            add_table(ws, TABLE_NAMES[sheet_name], headers, rows, start_row, 1)
            if sheet_name == "Detalle Preventivos":
                ws.sheet_state = "hidden"
            ws.freeze_panes = f"A{start_row + 1}"

    elif scope == "PROYECCION":
        ws = wb.create_sheet("Consulta Proyeccion", 0)
        ws.sheet_view.showGridLines = False
        style_title(ws, "A1", "Consulta Proyeccion de Repuestos")
        cutoff = next((as_date(r[1]) for r in outputs["Metodologia"][1] if upper_key(r[0]) == "FECHA_CORTE"), date.today()) or date.today()
        for cell, label in {"A3": "Horizonte", "C3": "Fecha inicio", "C4": "Fecha fin", "E3": "Familia", "G3": "Sistema", "I3": "Componente", "K3": "Unidad", "A5": "Fuente", "C5": "Metrica"}.items():
            ws[cell] = label
        ws["B3"], ws["D3"], ws["D4"], ws["F3"], ws["H3"], ws["J3"], ws["L3"], ws["B5"], ws["D5"] = (
            "90 DIAS", cutoff, cutoff + timedelta(days=89), "TODOS", "TODOS", "TODOS", "TODOS", "TODOS", "COSTO"
        )
        ws["D3"].number_format = ws["D4"].number_format = "dd/mm/yyyy"
        for sheet_name in ["Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados", "Demanda Historica", "Calidad y Exclusiones", "Metodologia"]:
            headers, rows = outputs[sheet_name]
            ws = wb.create_sheet(sheet_name)
            ws.sheet_view.showGridLines = False
            style_title(ws, "A1", sheet_name)
            projection_groups = {
                "Demanda Componentes": [
                    ("A4:D4", "Identificacion"), ("E4:H4", "Demanda proyectada"),
                    ("I4:L4", "Programacion preventiva"), ("M4:R4", "Sustento historico"),
                    ("S4:U4", "Eventos proyectados"), ("V4:AB4", "Costos estimados"),
                ],
                "Preventivos Proyectados": [
                    ("A4:L4", "Identificacion y programacion"), ("M4:N4", "Promedio utilizado"),
                    ("O4:V4", "Repuesto proyectado"), ("W4:AC4", "Calidad y costo"),
                    ("AD4:AJ4", "Resolucion de codigo nuevo"),
                ],
            }
            for group_range, group_title in projection_groups.get(sheet_name, []):
                ws.merge_cells(group_range)
                cell = ws[group_range.split(":")[0]]
                cell.value = group_title
                cell.fill = PatternFill("solid", fgColor="B42D1C")
                cell.font = Font(name="Aptos Display", bold=True, size=11, color="FFFFFF")
                cell.alignment = Alignment(horizontal="center", vertical="center")
                for group_row in ws[group_range]:
                    for group_cell in group_row:
                        group_cell.fill = PatternFill("solid", fgColor="B42D1C")
                        group_cell.border = Border(left=Side(style="medium", color="F8F9F5"), right=Side(style="medium", color="F8F9F5"))
            add_table(ws, TABLE_NAMES[sheet_name], headers, rows, 5, 1)
            ws.freeze_panes = "A6"

    ws = wb.create_sheet("Log Local")
    add_table(ws, "tblLogLocal", ["FechaHora", "Proceso", "Estado", "Segundos", "Detalle"], logs)
    ws.sheet_state = "hidden"
    profile_order = {
        "FICHA": ["UI Listas", "Ficha Preventivo", "Ficha Componente", "Validaciones", "Flota", "Preventivo", "Salidas", "Seguimiento Vencimiento", "Pendientes de Clasificar", "Overhaul", "Control Actualizacion", "Ficha Comp Catalogo", "Log Local"],
        "ANALISIS": ["UI Listas", "Analisis General", "Analisis Componentes", "Salidas Repetidas", "Validaciones", "Control Actualizacion", "Ana Dim Filtros", "Ana Dim Componentes", "Ana Dim Padrones", "AC Component Catalogo", "Cache AG Kpi Dia", "Cache AC Detalle", "Cache AC Alertas", "Cache AC Desempeno", "Cache AC Intervalos Vida", "SR Casos", "SR Calidad", "SR Parametros", "SR Vista Casos", "SR Vista Detalle", "SR Listas", "Ana Alertas", "Log Local"],
        "PREVENTIVOS": ["Flota", "Preventivo", "Control Actualizacion", "Resumen Preventivos", "Seguimiento Padron", "Seguimiento Familia", "Historial Preventivos", "Detalle Preventivos", "Pendientes Verificacion", "Log Local"],
        "PROYECCION": ["UI Listas", "Control Actualizacion", "PR Asociaciones", "Consulta Proyeccion", "Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados", "Demanda Historica", "Calidad y Exclusiones", "Metodologia", "Log Local"],
    }[scope]
    order_index = {name: index for index, name in enumerate(profile_order)}
    wb._sheets.sort(key=lambda sheet: order_index.get(sheet.title, len(order_index)))
    _finish_workbook(wb)


def build_workbook(outputs: dict[str, tuple[list[str], list[list[Any]]]], validations, logs, scope: str = "COMPLETO"):
    if scope != "COMPLETO":
        build_profile_workbook(outputs, validations, logs, scope)
        return
    wb = Workbook()
    wb.remove(wb.active)

    ws = wb.create_sheet("Validaciones")
    style_title(ws, "A1", "Validaciones de carga local")
    ws["A3"] = "Carpeta"
    ws["B3"] = str(BASE)
    add_table(ws, "tblOutValidaciones", ["Archivo", "Tabla", "Estado", "Filas", "Detalle", "ColumnasEncontradas", "FechaValidacion"], validations, 5, 1)

    visible_order = ["Flota", "Preventivo", "Salidas", "Seguimiento Vencimiento", "Pendientes de Clasificar", "Overhaul"]
    hidden_order = [
        "Control Actualizacion",
        "Conciliacion Anulaciones", "Eventos Cambio", "Historial Intervalos",
        "FC Salidas Clasif", "FC Eventos Cambio", "FC Historial Intervalos",
        "Dash Filtros",
        "AG Kpi Contexto", "AG Evolucion Final", "AG Ranking Final",
        "AC Kpi Contexto", "AC Ranking Final",
        "Ana Dim Filtros", "Ana Dim Componentes", "Ana Dim Padrones", "Ficha Comp Catalogo", "AC Component Catalogo",
        "Cache AC Desempeno", "Cache AC Intervalos Vida",
        "AG KPIs", "AG Evolucion", "AG Ranking Impacto", "AG Pareto Comp", "AG Matriz Fam Sist",
        "AC KPIs", "AC Consumo", "AC Ranking Impacto", "AC Detalle Reciente", "AC Alertas",
        "Cache AG Kpi Dia", "Cache AC Detalle", "Cache AC Alertas",
        "SR Casos", "SR Calidad", "SR Parametros", "SR Vista Casos", "SR Vista Detalle", "SR Listas",
        "PR Asociaciones",
        "Ana Salidas Clasificadas", "Ana Resumen Componente", "Ana Resumen Padron", "Ana Resumen Familia",
        "Ana Mes", "Ana Codigo ERP", "Ana Intervalos", "Ana Alertas", "Ana Listas Filtros",
    ]
    for sheet_name in visible_order + hidden_order:
        headers, rows = outputs[sheet_name]
        ws = wb.create_sheet(sheet_name)
        add_table(ws, TABLE_NAMES[sheet_name], headers, rows)
        if sheet_name in hidden_order:
            ws.sheet_state = "hidden"

    tracking_sheets = {
        "Resumen Preventivos": (
            "Resumen de Preventivos - Flota Allin",
            "Estado del proximo MP, ejecucion del ultimo preventivo y engrase por padron.",
        ),
        "Seguimiento Padron": (
            "Seguimiento Preventivo por Padron",
            "Componentes y actividades que corresponden al siguiente MP de cada bus.",
        ),
        "Seguimiento Familia": (
            "Seguimiento Preventivo por Familia",
            "Estado agregado, cumplimiento y omisiones recurrentes por familia de buses.",
        ),
        "Historial Preventivos": (
            "Historial de Preventivos",
            "Una fila por MP registrado, con su nivel de verificacion y cumplimiento.",
        ),
        "Detalle Preventivos": (
            "Detalle Esperado frente a Entregado",
            "Comparacion por repuesto entre el paquete planificado y las salidas ERP asociadas.",
        ),
        "Pendientes Verificacion": (
            "Pendientes de Verificacion Preventiva",
            "Casos que requieren completar OT, codigo, paquete familiar o evidencia de salida.",
        ),
    }
    for sheet_name, (title, subtitle) in tracking_sheets.items():
        headers, rows = outputs[sheet_name]
        ws = wb.create_sheet(sheet_name)
        ws.sheet_state = "hidden"
        ws.sheet_view.showGridLines = False
        ws["A1"] = title
        ws["A1"].font = Font(name="Aptos Display", bold=True, size=18, color="B42D1C")
        ws["A2"] = subtitle
        ws["A2"].font = Font(name="Aptos", size=10, color="7A8585")
        table_start_row = 10 if sheet_name == "Resumen Preventivos" else 5
        if sheet_name == "Resumen Preventivos":
            states = Counter(upper_key(row[21]) for row in rows)
            evaluated = [float(row[15]) for row in rows if row[15] not in {None, ""}]
            cards = [
                ("A4:D4", "A5:D6", "Buses al dia", states.get("AL DIA", 0)),
                ("E4:H4", "E5:H6", "Proximos", sum(value for state, value in states.items() if state.startswith("PROXIMO") or state.startswith("CORRESPONDE"))),
                ("I4:L4", "I5:L6", "Vencidos", sum(value for state, value in states.items() if state.startswith("VENCIDO"))),
                ("M4:P4", "M5:P6", "Preventivos evaluados", len(evaluated)),
                ("Q4:T4", "Q5:T6", "Cumplimiento promedio", f"{round(sum(evaluated) / len(evaluated), 1)}%" if evaluated else "Sin datos"),
                ("U4:X4", "U5:X6", "Pendientes verificar", sum(1 for row in rows if upper_key(row[9]).startswith("NO VERIFICABLE"))),
            ]
            card_colors = ["4F8F59", "D7762C", "B42D1C", "7897A2", "505858", "B0BBBB"]
            for card_index, (label_range, value_range, label, value) in enumerate(cards):
                ws.merge_cells(label_range)
                ws.merge_cells(value_range)
                label_cell = ws[label_range.split(":")[0]]
                value_cell = ws[value_range.split(":")[0]]
                label_cell.value = label
                value_cell.value = value
                for row_cells in ws[label_range]:
                    for cell in row_cells:
                        cell.fill = PatternFill("solid", fgColor="FFFFFF")
                        cell.border = Border(
                            top=Side(style="thin", color="C6D0CF"),
                            bottom=Side(style="thin", color="C6D0CF"),
                            left=Side(style="thin", color="C6D0CF"),
                            right=Side(style="thin", color="C6D0CF"),
                        )
                for row_cells in ws[value_range]:
                    for cell in row_cells:
                        cell.fill = PatternFill("solid", fgColor="FFFFFF")
                        cell.border = Border(
                            top=Side(style="thin", color="C6D0CF"),
                            bottom=Side(style="thin", color="C6D0CF"),
                            left=Side(style="thin", color="C6D0CF"),
                            right=Side(style="thin", color="C6D0CF"),
                        )
                label_cell.font = Font(name="Aptos", bold=True, size=9, color="505858")
                label_cell.alignment = Alignment(horizontal="center", vertical="center")
                value_cell.font = Font(name="Aptos Display", bold=True, size=17, color=card_colors[card_index])
                value_cell.alignment = Alignment(horizontal="center", vertical="center")
            ws.row_dimensions[4].height = 20
            ws.row_dimensions[5].height = 20
            ws.row_dimensions[6].height = 20
            column_groups = [
                ("A8:E9", "Identificacion y kilometraje"),
                ("F8:J9", "Ultimo preventivo"),
                ("K8:P9", "Cumplimiento del ultimo MP"),
                ("Q8:V9", "Proximo MP"),
                ("W8:Y9", "Engrase"),
                ("Z8:AF9", "Evidencia y alertas"),
            ]
            for group_range, group_title in column_groups:
                ws.merge_cells(group_range)
                group_cell = ws[group_range.split(":")[0]]
                group_cell.value = group_title
                group_cell.font = Font(name="Aptos Display", bold=True, size=11, color="B42D1C")
                group_cell.fill = PatternFill("solid", fgColor="FFFFFF")
                group_cell.alignment = Alignment(horizontal="center", vertical="center")
                for group_row in ws[group_range]:
                    for cell in group_row:
                        cell.fill = PatternFill("solid", fgColor="FFFFFF")
                        cell.border = Border(
                            top=Side(style="medium", color="C55427"),
                            bottom=Side(style="thin", color="D9DEDA"),
                            left=Side(style="medium", color="F8F9F5"),
                            right=Side(style="medium", color="F8F9F5"),
                        )
            ws.row_dimensions[8].height = 22
            ws.row_dimensions[9].height = 22
        add_table(ws, TABLE_NAMES[sheet_name], headers, rows, table_start_row, 1)
        table = ws.tables[TABLE_NAMES[sheet_name]]
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2", showRowStripes=True, showFirstColumn=False, showLastColumn=False
        )
        for cell in ws[table_start_row]:
            if cell.value is not None:
                cell.fill = PatternFill("solid", fgColor="C55427")
                cell.font = Font(name="Aptos", bold=True, color="FFFFFF", size=9)
                cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.freeze_panes = f"A{table_start_row + 1}"
        ws.row_dimensions[1].height = 26
        ws.row_dimensions[2].height = 20
        ws.row_dimensions[table_start_row].height = 30
        for col_idx, header in enumerate(headers, 1):
            width = 14
            header_key = upper_key(header)
            if any(token in header_key for token in ("DESCRIPCION", "ACTIVIDAD", "OBSERVACION", "DETALLE", "ALERTA", "ACCION")):
                width = 34
            elif any(token in header_key for token in ("FAMILIA", "COMPONENTE", "FUENTE", "VERIFICACION", "ESTADO")):
                width = 22
            elif "FECHA" in header_key:
                width = 13
            ws.column_dimensions[ws.cell(table_start_row, col_idx).column_letter].width = width

    ws = wb.create_sheet("Ficha Preventivo", 0)
    style_title(ws, "A1", "Ficha Preventivo Allin - Local V1")
    ws["A3"] = "Padron"
    first_padron = outputs["Flota"][1][0][0] if outputs["Flota"][1] else "513"
    ws["B3"] = first_padron
    ws["A5"] = "Datos del bus"
    ws["D5"] = "Preventivo"
    for c in ["A5", "D5"]:
        ws[c].font = Font(bold=True, color="1F4E78")
    labels_left = ["Placa", "Status", "Familia", "Marca", "Anio", "Combustible", "Km actual", "Ultimo km"]
    for idx, label in enumerate(labels_left, 6):
        ws.cell(idx, 1, label)
    flota_selected = next((r for r in outputs["Flota"][1] if r[0] == first_padron), None)
    left_values = [
        flota_selected[1] if flota_selected else "",
        flota_selected[2] if flota_selected else "",
        flota_selected[3] if flota_selected else "",
        flota_selected[4] if flota_selected else "",
        flota_selected[5] if flota_selected else "",
        flota_selected[6] if flota_selected else "",
        flota_selected[8] if flota_selected else "",
        flota_selected[9] if flota_selected else "",
    ]
    for idx, value in enumerate(left_values, 6):
        ws.cell(idx, 2, value)
    labels_prev = ["Siguiente MP", "Ultimo MP", "Fecha ultimo MP", "Estado", "Alerta", "Km desde ultimo MP", "Km restante MP", "Km objetivo proximo MP", "Km total"]
    for idx, label in enumerate(labels_prev, 6):
        ws.cell(idx, 4, label)
    prev_selected = next((r for r in outputs["Preventivo"][1] if r[0] == first_padron), None)
    prev_values = [
        prev_selected[4] if prev_selected else "",
        prev_selected[8] if prev_selected else "",
        prev_selected[10] if prev_selected else "",
        prev_selected[11] if prev_selected else "",
        prev_selected[12] if prev_selected else "",
        prev_selected[3] if prev_selected else "",
        prev_selected[7] if prev_selected else "",
        prev_selected[22] if prev_selected else "",
        prev_selected[2] if prev_selected else "",
    ]
    for idx, value in enumerate(prev_values, 6):
        ws.cell(idx, 5, value)
    ws["A16"] = "Componentes"
    ws["A16"].font = Font(bold=True, color="1F4E78")
    seg_headers, seg_rows = outputs["Seguimiento Vencimiento"]
    ficha_componentes = [r for r in seg_rows if r[0] == first_padron]
    add_table(ws, "tblFichaComponentes", seg_headers, ficha_componentes, 17, 1)
    ovh_start = 20 + len(ficha_componentes)
    ws.cell(ovh_start, 1, "Overhaul")
    ws.cell(ovh_start, 1).font = Font(bold=True, color="1F4E78")
    ovh_headers, ovh_rows = outputs["Overhaul"]
    ficha_ovh = [r for r in ovh_rows if r[2] == first_padron]
    add_table(ws, "tblFichaOverhaul", ovh_headers, ficha_ovh, ovh_start + 1, 1)
    for col in range(1, 15):
        ws.column_dimensions[ws.cell(1, col).column_letter].width = 16
    ws.column_dimensions["E"].width = 46
    thin = Side(style="thin", color="D9E2F3")
    for row in ws["A5:E13"]:
        for cell in row:
            cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
            if cell.column in (1, 4):
                cell.fill = PatternFill("solid", fgColor="EAF3F8")
                cell.font = Font(bold=True)
    ws["E10"].alignment = Alignment(wrap_text=True, vertical="top")

    ws = wb.create_sheet("Ficha Componente", 1)
    style_title(ws, "A1", "Ficha de Componente - Flota Allin")
    ws["A2"] = "Estado del componente seleccionado en todos los padrones"
    ws["A4"] = "Componente"
    ws["E4"] = "Familia"
    ws["H4"] = "Estado"
    ws["K4"] = "Sistema"
    first_component = outputs["Ana Dim Componentes"][1][0][0] if outputs["Ana Dim Componentes"][1] else ""
    ws["B5"] = first_component
    ws["F5"] = "TODOS"
    ws["I5"] = "TODOS"
    ws["L5"] = "TODOS"
    ws["A25"] = "Detalle del componente por padron"
    for cell in ["A4", "E4", "H4", "K4", "A25"]:
        ws[cell].font = Font(bold=True, color="1F4E78")
    for col in range(1, 19):
        ws.column_dimensions[ws.cell(1, col).column_letter].width = 11

    ws = wb.create_sheet("Analisis General", 2)
    style_title(ws, "A1", "Analisis General")
    ws["A2"] = "Exploracion global de salidas clasificadas"
    ws["A3"] = "Fecha inicio"
    ws["C3"] = "Fecha fin"
    ws["E3"] = "Familia"
    ws["G3"] = "Sistema"
    ws["I3"] = "Padron"
    for cell in ["A3", "C3", "E3", "G3", "I3"]:
        ws[cell].font = Font(bold=True, color="1F4E78")
    ws["A6"] = "KPIs generales"
    ws["A20"] = "Evolucion general"
    ws["A40"] = "Ranking de impacto"
    ws["A60"] = "Pareto de componentes"
    ws["A80"] = "Matriz familia vs sistema"
    for cell in ["A6", "A20", "A40", "A60", "A80"]:
        ws[cell].font = Font(bold=True, color="1F4E78")
    for col in range(1, 16):
        ws.column_dimensions[ws.cell(1, col).column_letter].width = 15

    ws = wb.create_sheet("Analisis Componentes", 3)
    style_title(ws, "A1", "Analisis Componentes")
    ws["A3"] = "Padron"
    ws["C3"] = "Familia"
    ws["E3"] = "Sistema"
    ws["G3"] = "Componente"
    ws["I3"] = "Fecha inicio"
    ws["K3"] = "Fecha fin"
    ws["M3"] = "Vista"
    ws["N3"] = "General"
    for cell in ["A3", "C3", "E3", "G3", "I3", "K3", "M3"]:
        ws[cell].font = Font(bold=True, color="1F4E78")
    ws["A6"] = "KPIs"
    ws["A20"] = "Graficos y tablas"
    ws["A6"].font = Font(bold=True, color="1F4E78")
    ws["A20"].font = Font(bold=True, color="1F4E78")
    for col in range(1, 16):
        ws.column_dimensions[ws.cell(1, col).column_letter].width = 15

    ws = wb.create_sheet("Salidas Repetidas", 4)
    ws.sheet_view.showGridLines = False
    style_title(ws, "A1", "Salidas Repetidas")
    for cell, label in {
        "A3": "Padron", "C3": "Componente", "E3": "Fecha inicio", "G3": "Fecha fin",
    }.items():
        ws[cell] = label
        ws[cell].font = Font(bold=True, color="1F4E78")
    ws["A12"] = "PADRON"
    for col in range(1, 22):
        ws.column_dimensions[ws.cell(1, col).column_letter].width = 14

    ws = wb.create_sheet("Consulta Proyeccion")
    ws.sheet_view.showGridLines = False
    style_title(ws, "A1", "Consulta Proyeccion de Repuestos")
    cutoff_projection = next(
        (as_date(row[1]) for row in outputs["Metodologia"][1] if upper_key(row[0]) == "FECHA_CORTE"),
        date.today(),
    ) or date.today()
    for cell, label in {
        "A3": "Horizonte", "C3": "Fecha inicio", "C4": "Fecha fin", "E3": "Familia",
        "G3": "Sistema", "I3": "Componente", "K3": "Unidad", "A5": "Fuente", "C5": "Metrica",
    }.items():
        ws[cell] = label
    ws["B3"] = "90 DIAS"
    ws["D3"] = cutoff_projection
    ws["D4"] = cutoff_projection + timedelta(days=89)
    ws["F3"] = ws["H3"] = ws["J3"] = ws["L3"] = ws["B5"] = "TODOS"
    ws["D5"] = "COSTO"
    ws["D3"].number_format = ws["D4"].number_format = "dd/mm/yyyy"

    projection_visible = [
        "Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados",
        "Demanda Historica", "Calidad y Exclusiones", "Metodologia",
    ]
    for sheet_name in projection_visible:
        headers, rows = outputs[sheet_name]
        ws = wb.create_sheet(sheet_name)
        ws.sheet_view.showGridLines = False
        style_title(ws, "A1", sheet_name)
        projection_groups = {
            "Demanda Componentes": [
                ("A4:D4", "Identificacion"),
                ("E4:H4", "Demanda proyectada"),
                ("I4:L4", "Programacion preventiva"),
                ("M4:R4", "Sustento historico"),
                ("S4:U4", "Eventos proyectados"),
                ("V4:AB4", "Costos estimados"),
            ],
            "Preventivos Proyectados": [
                ("A4:L4", "Identificacion y programacion"),
                ("M4:N4", "Promedio utilizado"),
                ("O4:V4", "Repuesto proyectado"),
                ("W4:AC4", "Calidad y costo"),
                ("AD4:AJ4", "Resolucion de codigo nuevo"),
            ],
        }
        for group_range, group_title in projection_groups.get(sheet_name, []):
            for group_row in ws[group_range]:
                for cell in group_row:
                    cell.fill = PatternFill("solid", fgColor="B42D1C")
                    cell.border = Border(
                        top=Side(style="thin", color="F8F9F5"),
                        bottom=Side(style="thin", color="F8F9F5"),
                        left=Side(style="medium", color="F8F9F5"),
                        right=Side(style="medium", color="F8F9F5"),
                    )
            ws.merge_cells(group_range)
            group_cell = ws[group_range.split(":")[0]]
            group_cell.value = group_title
            group_cell.font = Font(name="Aptos Display", bold=True, size=11, color="FFFFFF")
            group_cell.alignment = Alignment(horizontal="center", vertical="center")
        if sheet_name in projection_groups:
            ws.row_dimensions[4].height = 22
        add_table(ws, TABLE_NAMES[sheet_name], headers, rows, 5, 1)
        ws.freeze_panes = "A6"

    ws = wb.create_sheet("Log Local")
    add_table(ws, "tblLogLocal", ["FechaHora", "Proceso", "Estado", "Segundos", "Detalle"], logs)

    # Las hojas tecnicas contienen valores calculados por Python. Evitar forzar
    # una reconstruccion completa del libro al abrirlo reduce el tiempo de
    # conversion a XLSM; Excel conserva calculo automatico para las pocas
    # formulas de interfaz que agrega el paso VBA.
    _finish_workbook(wb)


def main():
    if TRACE.exists():
        TRACE.unlink()
    logs: list[list[Any]] = []
    t0 = time.perf_counter()
    scope = BUILD_SCOPE
    needs = MODE_PIPELINES[scope]
    required_sources = MODE_SOURCES[scope]
    trace(logs, "Constructor externo", "INICIO", 0, f"Modo={scope}; Python/openpyxl, sin abrir Excel")
    load_start = time.perf_counter()
    sources, validations = load_sources(logs, required_sources)
    trace(logs, "Carga de fuentes", "OK", time.perf_counter() - load_start, ", ".join(sorted(required_sources)))

    t = time.perf_counter()
    params = params_dict(sources["Parametros"])
    flota, flota_by_padron, km_by_padron = build_flota(sources, params)
    trace(logs, "Flota y kilometraje", "OK", time.perf_counter() - t, f"{len(flota)} padrones")

    preventivo: list[list[Any]] = []
    if "preventivo" in needs:
        t = time.perf_counter()
        preventivo = build_preventivo(sources, flota, km_by_padron, params)
        trace(logs, "Preventivo ciclo reiniciado", "OK", time.perf_counter() - t, f"{len(preventivo)} padrones")

    t = time.perf_counter()
    net_salidas, conciliacion_precalculada = salidas_netas_por_anulacion(sources["Salidas"], flota_by_padron)
    trace(logs, "Conciliacion salidas compartida", "OK", time.perf_counter() - t, f"SalidasNetas={len(net_salidas)}")

    salidas: list[list[Any]] = []
    pendientes: list[list[Any]] = []
    eventos: list[list[Any]] = []
    components: dict[Any, Any] = {}
    ana_salidas: list[list[Any]] = []
    conciliacion_anulaciones: list[list[Any]] = []
    insufficient_events: list[list[Any]] = []
    if "fact_comun" in needs:
        t = time.perf_counter()
        salidas, pendientes, eventos, components, ana_salidas, conciliacion_anulaciones, insufficient_events = build_fact_comun(
            sources, flota_by_padron, km_by_padron, net_salidas, conciliacion_precalculada
        )
        trace(logs, "Fact comun salidas y eventos", "OK", time.perf_counter() - t,
              f"SalidasNetas={len(salidas)}; Pendientes={len(pendientes)}; Clasificadas={len(ana_salidas)}; Eventos={len(eventos)}")
    elif "eventos_cambio" in needs:
        t = time.perf_counter()
        _salidas, _pendientes, eventos, components, _ana, _conciliacion, insufficient_events = build_salidas_eventos(
            sources, flota_by_padron, km_by_padron, net_salidas, conciliacion_precalculada,
            include_fact_rows=False,
        )
        trace(logs, "Eventos de cambio ligeros", "OK", time.perf_counter() - t, f"Eventos={len(eventos)}")

    historial: list[list[Any]] = []
    vida_sum: dict[Any, Any] = {}
    vida_n: dict[Any, Any] = {}
    if "historial" in needs:
        t = time.perf_counter()
        historial, vida_sum, vida_n = build_historial(eventos, components, params)
        trace(logs, "Historial e intervalos", "OK", time.perf_counter() - t, f"Intervalos={len(historial)}")

    life_refs: dict[Any, Any] = {}
    if "life_references" in needs:
        t = time.perf_counter()
        life_refs = build_life_references(historial, flota_by_padron, params)
        trace(logs, "Referencias historicas", "OK", time.perf_counter() - t, f"Claves={len(life_refs)}")

    preventive_tracking_outputs: dict[str, tuple[list[str], list[list[Any]]]] = {}
    if "seguimiento_preventivo" in needs:
        t = time.perf_counter()
        preventive_tracking_outputs = build_preventive_tracking(
            sources, flota, flota_by_padron, km_by_padron, preventivo, net_salidas,
            eventos, life_refs, params,
        )
        tracking_rows = sum(len(rows) for _headers, rows in preventive_tracking_outputs.values())
        trace(logs, "Seguimiento ejecucion preventivos", "OK", time.perf_counter() - t, f"Tablas={len(preventive_tracking_outputs)}; Filas={tracking_rows}")

    seguimiento: list[list[Any]] = []
    if "seguimiento_componentes" in needs:
        t = time.perf_counter()
        seguimiento = build_seguimiento(
            flota, eventos, components, vida_sum, vida_n, params, life_refs, insufficient_events
        )
        trace(logs, "Seguimiento componentes", "OK", time.perf_counter() - t, f"Filas={len(seguimiento)}")

    salidas_repetidas_outputs: dict[str, tuple[list[str], list[list[Any]]]] = {}
    if "salidas_repetidas" in needs:
        t = time.perf_counter()
        salidas_repetidas_outputs = build_salidas_repetidas(eventos, flota_by_padron, life_refs, params, ana_salidas, net_salidas)
        trace(logs, "Salidas repetidas", "OK", time.perf_counter() - t, f"Casos={len(salidas_repetidas_outputs['SR Casos'][1])}")

    fact_outputs: dict[str, tuple[list[str], list[list[Any]]]] = {}
    if "fact_outputs" in needs:
        fact_outputs = build_fact_comun_outputs(ana_salidas, eventos, historial)

    analisis_general_outputs: dict[str, tuple[list[str], list[list[Any]]]] = {}
    analisis_outputs: dict[str, tuple[list[str], list[list[Any]]]] = {}
    ac_performance_outputs: dict[str, tuple[list[str], list[list[Any]]]] = {}
    v5_outputs: dict[str, tuple[list[str], list[list[Any]]]] = {}
    v5_fast_outputs: dict[str, tuple[list[str], list[list[Any]]]] = {}
    if "analisis_general" in needs:
        t = time.perf_counter()
        analisis_general_outputs = build_analisis_general(ana_salidas, flota_by_padron)
        trace(logs, "Analisis general AG", "OK", time.perf_counter() - t, f"Tablas={len(analisis_general_outputs)}")
    if "analisis_componentes" in needs:
        t = time.perf_counter()
        analisis_outputs = build_analisis_componentes(ana_salidas, flota_by_padron, km_by_padron)
        ac_performance_outputs = build_ac_historical_performance(
            sources, historial, life_refs, flota_by_padron, ana_salidas
        )
        trace(
            logs, "Analisis componentes AC", "OK", time.perf_counter() - t,
            f"Tablas={len(analisis_outputs) + len(ac_performance_outputs)}",
        )
    if "v5_caches" in needs:
        t = time.perf_counter()
        v5_outputs = build_v5_cache_outputs(ana_salidas, flota, analisis_general_outputs, analisis_outputs)
        v5_fast_outputs = build_v5_fast_button_caches(ana_salidas, analisis_outputs)
        trace(logs, "Caches finales V5", "OK", time.perf_counter() - t, f"Tablas={len(v5_outputs) + len(v5_fast_outputs)}")

    projection_outputs: dict[str, tuple[list[str], list[list[Any]]]] = {}
    if "proyeccion" in needs:
        t = time.perf_counter()
        projection_outputs = build_projection_outputs(sources, flota, flota_by_padron, km_by_padron, preventivo, eventos, net_salidas, params)
        trace(logs, "Proyeccion repuestos", "OK", time.perf_counter() - t, f"Preventivos={len(projection_outputs['PR Preventivos'][1])}; Demanda={len(projection_outputs['PR Demanda 90'][1])}")

    outputs: dict[str, tuple[list[str], list[list[Any]]]] = {
        "Flota": (["PADRON", "PLACA", "STATUS", "FAMILIA_BUS", "MARCA_UNIDAD", "ANIO_FABRICACION", "COMBUSTIBLE", "KM_BASE", "KM_TOTAL", "FECHA_ULTIMO_KM", "RECORRIDO_POST_BASE", "PROMEDIO_DIARIO", "PROMEDIO_DIARIO_ESTIMACION", "FUENTE_PROMEDIO_DIARIO", "DIAS_CON_DATO_PROMEDIO", "VENTANA_PROMEDIO_DIAS"], flota),
    }
    if preventivo and scope in {"COMPLETO", "FICHA", "PREVENTIVOS"}:
        outputs["Preventivo"] = (PREVENTIVO_HEADERS, preventivo)
    if "fact_comun" in needs and scope in {"COMPLETO", "FICHA"}:
        outputs.update({
            "Salidas": (["FECHA", "OT", "PADRON", "CODIGO_PRODUCTO", "DESCRIPCION", "CANTIDAD", "MOVIMIENTOS", "CLASIFICACION"], salidas),
            "Conciliacion Anulaciones": (["OT", "PADRON", "CODIGO_PRODUCTO", "CANTIDAD_SALIDA", "CANTIDAD_ANULADA", "CANTIDAD_NETA", "ANULACION_EXCEDENTE", "MOVS_SALIDA", "MOVS_ANULACION", "ESTADO_CONCILIACION"], conciliacion_anulaciones),
            "Pendientes de Clasificar": (["CODIGO_PRODUCTO", "DESCRIPCION", "MOVIMIENTOS", "CANTIDAD_TOTAL", "PADRONES", "ULTIMA_FECHA", "ESTADO"], pendientes),
            "Eventos Cambio": (EVENTOS_CAMBIO_HEADERS, eventos),
        })
    if historial and scope in {"COMPLETO", "FICHA"}:
        outputs["Historial Intervalos"] = (HISTORIAL_INTERVALOS_HEADERS, historial)
    if seguimiento:
        outputs["Seguimiento Vencimiento"] = (["PADRON", "FAMILIA_BUS", "COMPONENTE", "SISTEMA", "FRECUENCIA_KM", "KM_ACTUAL", "FECHA_ULTIMO_CAMBIO", "OT_ULTIMO_CAMBIO", "CODIGO_ULTIMO_CAMBIO", "KM_ULTIMO_CAMBIO", "KM_DESDE_CAMBIO", "KM_RESTANTE", "ESTADO", "VIDA_HISTORICA_PROM_KM", "VIDA_REFERENCIA_KM", "FUENTE_VIDA", "INTERVALOS_REFERENCIA", "CONFIANZA_REFERENCIA", "VIDA_HISTORICA_PADRON_KM", "VIDA_HISTORICA_FAMILIA_KM", "VIDA_HISTORICA_FLOTA_KM", "CONDICION_INSTALADA", "VIDA_HISTORICA_SELECCIONADA_KM", "FUENTE_HISTORICA", "INTERVALOS_HISTORICOS", "INTERVALOS_HIST_PADRON", "INTERVALOS_HIST_FAMILIA", "INTERVALOS_HIST_FLOTA", "PROMEDIO_DIARIO_USADO", "FUENTE_PROMEDIO_DIARIO", "DIAS_ESTIMADOS", "FECHA_ESTIMADA_POR_KM"], seguimiento)
    if "overhaul" in needs:
        outputs["Overhaul"] = (["TIPO_OVH", "OT", "PADRON", "FECHA_INGRESO", "FECHA_OPERATIVO", "TRABAJO_REALIZADO", "LUGAR", "ESTADO", "OBSERVACION"], build_overhaul(sources["Overhaul"]))
    outputs.update(fact_outputs)
    outputs.update(preventive_tracking_outputs)
    outputs.update(analisis_general_outputs)
    outputs.update(analisis_outputs)
    outputs.update(ac_performance_outputs)
    outputs.update(v5_outputs)
    outputs.update(v5_fast_outputs)
    outputs.update(salidas_repetidas_outputs)

    if "ficha_catalogo" in needs:
        outputs["Ficha Comp Catalogo"] = (["OPCION", "COMPONENTE", "CONDICION", "TIENE_REPARADO"], build_ficha_component_catalog(components, sources["Maestro"], eventos))
        component_counts = Counter((key(row[9]), key(row[10])) for row in ana_salidas if len(row) > 10 and key(row[9]))
        ranked_components = sorted(component_counts.items(), key=lambda item: (-item[1], item[0][1], item[0][0]))
        default_component = ranked_components[0][0][0] if ranked_components else ""
        outputs["_Ficha Default Component"] = (["COMPONENTE"], [[default_component]])
    if analisis_outputs:
        outputs["Ana Dim Filtros"] = analisis_outputs["Ana Listas Filtros"]
        outputs["Ana Dim Componentes"] = (["COMPONENTE", "SISTEMA", "FRECUENCIA_TEORICA"], [[r[0], r[1], r[13]] for r in analisis_outputs["Ana Resumen Componente"][1]])
        outputs["Ana Dim Padrones"] = (["PADRON", "FAMILIA_BUS", "STATUS", "KM_TOTAL"], [[r[0], r[3], r[2], r[8]] for r in flota])
        outputs["AC Component Catalogo"] = (["OPCION", "COMPONENTE", "CONDICION", "TIENE_REPARADO"], build_ac_component_catalog(ana_salidas))
        outputs["AC Alertas"] = analisis_outputs["Ana Alertas"]
    if projection_outputs:
        outputs["PR Asociaciones"] = projection_outputs["PR Asociaciones"]
        outputs["Demanda Componentes"] = projection_outputs["PR Demanda 90"]
        outputs["Detalle Codigos"] = projection_outputs["PR Codigos"]
        outputs["Preventivos Proyectados"] = projection_outputs["PR Preventivos"]
        outputs["Demanda Historica"] = projection_outputs["PR Historica"]
        outputs["Calidad y Exclusiones"] = projection_outputs["PR Calidad"]
        outputs["Metodologia"] = projection_outputs["PR Metodologia"]

    _window_days, _min_days, cutoff = projection_parameters(params)
    run_version = os.environ.get(
        "ALLIN_RUN_VERSION", datetime.now().strftime("ALLIN-%Y%m%d-%H%M%S")
    )
    run_timestamp = os.environ.get(
        "ALLIN_RUN_TIMESTAMP", datetime.now().isoformat(timespec="seconds")
    )
    outputs["Control Actualizacion"] = (
        ["CAMPO", "VALOR"],
        [
            ["TIPO_ARCHIVO", "BASE_COMUN" if scope == "COMPLETO" else scope],
            ["VERSION_ACTUALIZACION", run_version],
            ["FECHA_ACTUALIZACION", run_timestamp],
            ["FECHA_CORTE", cutoff.isoformat()],
            ["ORIGEN_CALCULO", "Calculo completo desde las bases" if scope == "COMPLETO" else f"Calculo directo del perfil {scope}"],
            ["LECTURA_BASES", "Unica para los cuatro perfiles" if scope == "COMPLETO" else ", ".join(sorted(required_sources))],
        ],
    )
    executed = sorted(needs)
    omitted = sorted(MODE_PIPELINES["COMPLETO"] - needs)
    trace(logs, "Resumen alcance", "OK", 0, f"Modo={scope}; Ejecutados={','.join(executed)}; Omitidos={','.join(omitted)}")
    t = time.perf_counter()
    build_workbook(outputs, validations, logs, scope)
    emitted_outputs = outputs if scope == "COMPLETO" else {name: value for name, value in outputs.items() if name in PROFILE_OUTPUT_SHEETS[scope]}
    row_count = sum(len(rows) for _headers, rows in emitted_outputs.values())
    trace(logs, "Escritura XLSX", "OK", time.perf_counter() - t, f"Tablas={len(emitted_outputs)}; Filas={row_count}; {OUT}")
    trace(logs, "Constructor externo", "OK", time.perf_counter() - t0, str(OUT))
    print(f"OK|{OUT}")


if __name__ == "__main__":
    main()
