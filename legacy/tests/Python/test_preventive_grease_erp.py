from __future__ import annotations

import importlib.util
import sys
import unittest
from datetime import date
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "Scripts" / "crear_ficha_local_v1.py"
SPEC = importlib.util.spec_from_file_location("crear_ficha_local_v1", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class GreaseAnchorTests(unittest.TestCase):
    def test_latest_probable_erp_event_resets_cycle_and_review_does_not(self):
        anchor = MODULE.select_preventive_grease_anchor(
            {"date": date(2026, 1, 1), "ot": "MP-1", "km": 100000},
            [
                {"date": date(2026, 2, 1), "ot": "ERP-1", "km": 105000, "km_source": "Exacta"},
                {"date": date(2026, 3, 1), "ot": "", "km": 110000, "km_source": "Exacta"},
            ],
            115000,
        )
        self.assertEqual(anchor["source"], "Probable por salida ERP")
        self.assertEqual(anchor["evidence"], "Engrase probable por ERP")
        self.assertEqual(anchor["date"], date(2026, 2, 1))
        self.assertEqual(anchor["km"], 105000)
        self.assertIn("sin OT", anchor["observation"])

    def test_review_only_keeps_mp_anchor(self):
        anchor = MODULE.select_preventive_grease_anchor(
            {"date": date(2026, 1, 1), "ot": "MP-1", "km": 100000},
            [{"date": date(2026, 2, 1), "ot": "ERP-1", "km": "", "km_source": "Sin lectura anterior"}],
            115000,
        )
        self.assertEqual(anchor["source"], "Incluido en MP")
        self.assertEqual(anchor["evidence"], "Salida de grasa por revisar")
        self.assertEqual(anchor["km"], 100000)

    def test_movement_on_mp_date_is_not_a_second_reset(self):
        anchor = MODULE.select_preventive_grease_anchor(
            {"date": date(2026, 1, 1), "ot": "MP-1", "km": 100000},
            [{"date": date(2026, 1, 1), "ot": "ERP-1", "km": 100000, "km_source": "Exacta"}],
            115000,
        )
        self.assertEqual(anchor["source"], "Incluido en MP")
        self.assertEqual(anchor["observation"], "")

    def test_only_plan_activity_engrase_is_used_in_tracking(self):
        family = "FAMILIA TEST"
        padron = "900"
        flota = [[padron, "", "OPERATIVO", family, "", "", "", "", 115000, date(2026, 4, 1)]]
        flota_by_padron = {padron: flota[0]}
        km_by_padron = {
            padron: [
                (date(2026, 1, 1), 0, 100000),
                (date(2026, 2, 1), 0, 105000),
                (date(2026, 3, 1), 0, 110000),
                (date(2026, 4, 1), 0, 115000),
            ]
        }
        preventive_row = [""] * 23
        preventive_row[0] = padron
        preventive_row[4] = "MP2"
        preventive_row[7] = 5000
        preventive_row[8] = "MP1"
        preventive_row[10] = date(2026, 1, 1)
        preventive_row[11] = "Al dia"
        preventive_row[15] = 30
        preventive_row[16] = date(2026, 5, 1)
        preventive_row[17] = 100000
        preventive_row[20] = 10000
        preventive_row[22] = 120000

        sources = {
            "Parametros": [],
            "Maestro": [],
            "PlanSecuencia": [{"FAMILIA": family, "ACTIVO": "SI"}],
            "PlanEngrase": [{"FAMILIA": family, "FRECUENCIA_KM": 15000, "ACTIVO": "SI"}],
            "PlanComponentes": [
                {
                    "FAMILIA": family, "CODIGO_PRODUCTO": "2806.0002.N",
                    "TIPOS_ACTIVIDAD": "ENGRASE", "ACTIVO_PLAN": "SI", "MP_APLICA": "MP0",
                },
                {
                    "FAMILIA": family, "CODIGO_PRODUCTO": "2806.0004.N",
                    "TIPOS_ACTIVIDAD": "CAMBIO", "ACTIVO_PLAN": "SI", "MP_APLICA": "MP2",
                },
            ],
            "HistoricoPreventivo": [
                {"PADRON": padron, "FECHA_PREVENTIVO": date(2026, 1, 1), "TIPO_PREVENTIVO": "MP1", "OT": "MP-1"}
            ],
            "Salidas": [],
        }
        net_outputs = [
            {
                "_padron": padron, "_fecha": date(2026, 2, 1), "_ot": "ERP-1",
                "_code": "2806.0002.N", "Codigo Producto": "2806.0002.N", "Cantidad": 1,
            },
            {
                "_padron": padron, "_fecha": date(2026, 2, 1), "_ot": "ERP-1",
                "_code": "2806.0002.N", "Codigo Producto": "2806.0002.N", "Cantidad": 2,
            },
            {
                "_padron": padron, "_fecha": date(2026, 3, 1), "_ot": "ERP-WHEEL",
                "_code": "2806.0004.N", "Codigo Producto": "2806.0004.N", "Cantidad": 1,
            },
        ]

        outputs = MODULE.build_preventive_tracking(
            sources, flota, flota_by_padron, km_by_padron, [preventive_row], net_outputs, [], {}, {}
        )
        headers, rows = outputs["Resumen Preventivos"]
        summary = dict(zip(headers, rows[0]))
        self.assertEqual(summary["FUENTE_ANCLA_ENGRASE"], "Probable por salida ERP")
        self.assertEqual(summary["FECHA_ANCLA_ENGRASE"], "01/02/2026")
        self.assertEqual(summary["KM_ANCLA_ENGRASE"], 105000)
        self.assertEqual(summary["KM_RESTANTE_ENGRASE"], 5000)


if __name__ == "__main__":
    unittest.main()
