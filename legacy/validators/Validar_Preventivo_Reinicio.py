from __future__ import annotations

import argparse
import importlib.util
import json
import math
from collections import Counter
from datetime import date
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[2]
GENERATOR = Path(__file__).with_name("crear_ficha_local_v1.py")


def load_generator():
    spec = importlib.util.spec_from_file_location("allin_generator", GENERATOR)
    if spec is None or spec.loader is None:
        raise RuntimeError("No se pudo cargar el generador.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_workbook(path: Path) -> dict[str, object]:
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb["Preventivo"]
    iterator = ws.iter_rows(values_only=True)
    headers = list(next(iterator))
    rows = [dict(zip(headers, row)) for row in iterator]

    gen = load_generator()
    assert headers == gen.PREVENTIVO_HEADERS, "Encabezados preventivos desincronizados."
    assert len(rows) == 309, f"Se esperaban 309 padrones y se obtuvieron {len(rows)}."

    calculated = [r for r in rows if r["ESTADO"] != gen.TXT_SIN_PLAN]
    without_plan = [r for r in rows if r["ESTADO"] == gen.TXT_SIN_PLAN]
    assert len(calculated) == 304, f"Cobertura con plan inesperada: {len(calculated)}."
    assert len(without_plan) == 5, f"Cantidad sin plan inesperada: {len(without_plan)}."

    complete_rows = []
    incomplete_rows = []
    numeric_fields = (
        "KM_RESTANTE_MP",
        "INTERVALO_SIGUIENTE_MP",
        "KM_DESDE_ULTIMO_MP",
        "KM_ULTIMO_MP",
        "KM_OBJETIVO_MP",
    )
    for row in calculated:
        if any(row[field] is None for field in numeric_fields):
            incomplete_rows.append(row)
            continue
        complete_rows.append(row)
        remaining = float(row["KM_RESTANTE_MP"])
        interval = float(row["INTERVALO_SIGUIENTE_MP"])
        km_since = float(row["KM_DESDE_ULTIMO_MP"])
        km_anchor = float(row["KM_ULTIMO_MP"])
        km_target = float(row["KM_OBJETIVO_MP"])
        assert math.isclose(remaining, interval - km_since, abs_tol=0.01)
        assert math.isclose(km_target, km_anchor + interval, abs_tol=0.01)
        if remaining < -0.001:
            assert row["FECHA_CRUCE_MP"], f"Vencido sin fecha de cruce: {row['PADRON']}"
            assert row["FUENTE_DESFASE_MP"] == "Cruce real de kilometraje"
            assert int(row["DIAS_ESTIMADOS_MP"]) <= 0

    p500 = next(r for r in rows if str(r["PADRON"]) == "500")
    assert p500["ULTIMO_MP"] == "MP4" and p500["MP_ESPERADO"] == "MP1"
    assert math.isclose(float(p500["INTERVALO_SIGUIENTE_MP"]), 12500, abs_tol=0.01)
    assert math.isclose(
        float(p500["KM_OBJETIVO_MP"]),
        float(p500["KM_ULTIMO_MP"]) + float(p500["INTERVALO_SIGUIENTE_MP"]),
        abs_tol=0.01,
    )
    assert math.isclose(
        float(p500["KM_RESTANTE_MP"]),
        float(p500["KM_OBJETIVO_MP"]) - float(p500["KM_TOTAL"]),
        abs_tol=0.01,
    )

    anchor_sources = Counter(str(r["FUENTE_KM_ULTIMO_MP"] or "Sin plan") for r in rows)
    assert len(complete_rows) > 0, "No se obtuvo ningun ciclo preventivo calculable."

    return {
        "filas": len(rows),
        "con_plan": len(calculated),
        "sin_plan": len(without_plan),
        "ciclos_calculables": len(complete_rows),
        "ciclos_sin_ancla_o_registro": len(incomplete_rows),
        "estados": dict(Counter(str(r["ESTADO"]) for r in rows)),
        "fuentes_ancla": dict(anchor_sources),
        "padron_500": {
            "ultimo_mp": p500["ULTIMO_MP"],
            "siguiente_mp": p500["MP_ESPERADO"],
            "km_restante": p500["KM_RESTANTE_MP"],
            "fecha_cruce": p500["FECHA_CRUCE_MP"],
            "dias": p500["DIAS_ESTIMADOS_MP"],
        },
    }


def validate_sequences() -> None:
    gen = load_generator()
    sources = {
        "PlanSecuencia": [
            {"FAMILIA": "FAMILIA QA", "MP_ACTUAL": "MP1", "MP_SIGUIENTE_BASE": "MP2", "INTERVALO_KM": 9000, "ACTIVO": "SI"},
            {"FAMILIA": "FAMILIA QA", "MP_ACTUAL": "MP2", "MP_SIGUIENTE_BASE": "MP4", "INTERVALO_KM": 24000, "ACTIVO": "SI"},
            {"FAMILIA": "FAMILIA QA", "MP_ACTUAL": "MP4", "MP_SIGUIENTE_BASE": "MP1", "INTERVALO_KM": 15000, "ACTIVO": "SI"},
        ],
        "PlanEspeciales": [],
        "PlanEngrase": [{"FAMILIA": "FAMILIA QA", "FRECUENCIA_KM": 7500, "ACTIVO": "SI"}],
        "HistoricoPreventivo": [{"PADRON": "QA", "FECHA_PREVENTIVO": date(2026, 7, 1), "TIPO_PREVENTIVO": "MP2", "OT": ""}],
        "Parametros": [{"Parametro": "FECHA_CORTE", "Valor": date(2026, 8, 4)}],
        "Kilometraje": [],
    }
    flota = [["QA", "", "OPERATIVO", "  FAMILIA   QA ", "", "", "", 100000, 150000, "2026-08-01", 50000, 100, 100, "Bus - 90 dias", 90, 90]]
    km = {"QA": [(date(2026, 7, 1), 100000, 100000), (date(2026, 8, 1), 50000, 150000)]}
    row = dict(zip(gen.PREVENTIVO_HEADERS, gen.build_preventivo(sources, flota, km)[0]))
    assert row["MP_ESPERADO"] == "MP4", "Se invento un MP inexistente en el plan."
    assert row["INTERVALO_SIGUIENTE_MP"] == 24000
    assert "falta orden 3" in row["ALERTA"]

    sources["HistoricoPreventivo"] = [
        {"PADRON": "QA", "FECHA_PREVENTIVO": date(2026, 8, 1), "TIPO_PREVENTIVO": "MP4", "OT": ""},
        {"PADRON": "QA", "FECHA_PREVENTIVO": date(2026, 8, 3), "TIPO_PREVENTIVO": "MP0", "OT": ""},
    ]
    flota[0][8] = 152000
    flota[0][9] = "2026-08-04"
    km["QA"].append((date(2026, 8, 4), 2000, 152000))
    row = dict(zip(gen.PREVENTIVO_HEADERS, gen.build_preventivo(sources, flota, km)[0]))
    assert row["ULTIMO_MP"] == "MP4", "MP0 no debe desplazar al ultimo MP principal."
    assert row["MP_ESPERADO"] == "MP1"
    assert row["INTERVALO_SIGUIENTE_MP"] == 15000
    assert row["KM_DESDE_ULTIMO_MP"] == 2000
    assert row["KM_RESTANTE_MP"] == 13000


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("workbook", type=Path)
    args = parser.parse_args()
    validate_sequences()
    result = validate_workbook(args.workbook)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
