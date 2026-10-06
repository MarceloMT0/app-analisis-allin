from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[2] / "Scripts" / "crear_ficha_local_v1.py"
SPEC = importlib.util.spec_from_file_location("allin_builder_preventivos", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def event(date_text, ot, km, condition="Nuevo", resolution="Codigo unico", code="3004.0069.N"):
    return [
        date_text, ot, "500", code, "FILTRO", 1, "FILTRO ACEITE", "SISTEMAS GENERAL",
        "", km, condition, 20000, "Frecuencia oficial", condition, resolution,
    ]


class PreventiveLastChangeTests(unittest.TestCase):
    def setUp(self):
        self.item = {
            "code": "3004.0069.N",
            "component": "FILTRO ACEITE",
            "system": "SISTEMAS GENERAL",
            "master_frequency": 20000,
        }
        self.life_refs = {
            "padron": {}, "familia": {}, "flota": {}, "min_selected": 4,
        }

    def test_recommendation_thresholds(self):
        self.assertEqual(MODULE.preventive_change_recommendation(75), "Corresponde cambiar")
        self.assertEqual(MODULE.preventive_change_recommendation(50), "Revisar necesidad")
        self.assertEqual(MODULE.preventive_change_recommendation(49.9), "Cambio reciente")
        self.assertEqual(
            MODULE.preventive_change_recommendation("", False),
            "Sin evidencia; mantener plan",
        )

    def test_index_keeps_latest_valid_event(self):
        valid_old = event("2026-01-01", "100", 100000)
        invalid = event("2026-03-01", "200", 120000, "No resuelta", "Multicodigo no resuelto")
        valid_new = event("2026-02-01", "150", 110000)
        index = MODULE.build_last_change_index([valid_old, invalid, valid_new])
        selected = index[("500", "FILTRO ACEITE", "SISTEMAS GENERAL")]
        self.assertEqual(selected[1], "150")

    def test_projected_life_uses_target_mp(self):
        values = MODULE.evaluate_preventive_last_change(
            event("2026-01-01", "100", 100000),
            "500", "VW 17210", self.item, 110000, 118000,
            self.life_refs, {}, {}, {},
        )
        self.assertEqual(values[6], 10000)
        self.assertEqual(values[7], 20000)
        self.assertEqual(values[9], 90.0)
        self.assertEqual(values[10], "Corresponde cambiar")

    def test_recent_change_is_not_removed_only_flagged(self):
        values = MODULE.evaluate_preventive_last_change(
            event("2026-01-01", "100", 110000),
            "500", "VW 17210", self.item, 112000, 118000,
            self.life_refs, {}, {}, {},
        )
        self.assertEqual(values[9], 40.0)
        self.assertEqual(values[10], "Cambio reciente")

    def test_mixed_multicode_is_conservative(self):
        mixed = event(
            "2026-01-01", "100", 100000, "General", "Multicodigo mixto",
            "3004.0069.N | 3004.0069.R",
        )
        values = MODULE.evaluate_preventive_last_change(
            mixed, "500", "VW 17210", self.item, 110000, 118000,
            self.life_refs, {}, {}, {},
        )
        self.assertEqual(values[9], "")
        self.assertEqual(values[10], "Sin evidencia; mantener plan")

    def test_missing_event_keeps_plan(self):
        values = MODULE.evaluate_preventive_last_change(
            None, "500", "VW 17210", self.item, 110000, 118000,
            self.life_refs, {}, {}, {},
        )
        self.assertEqual(values[-1], "Sin evidencia; mantener plan")


if __name__ == "__main__":
    unittest.main()
