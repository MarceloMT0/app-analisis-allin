import importlib.util
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[2] / "Scripts" / "crear_ficha_local_v1.py"
SPEC = importlib.util.spec_from_file_location("allin_builder", MODULE_PATH)
allin = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(allin)


def event(day, km, code, visible_condition, historical_condition, resolution):
    return [
        day, "OT", "500", code, "Descripcion", 1, "COMPONENTE", "SISTEMA", "", km,
        visible_condition, "", "", historical_condition, resolution,
    ]


class MulticodeHistoryTests(unittest.TestCase):
    def test_uniform_repaired_multicode_starts_next_interval(self):
        events = [
            event("2026-01-01", 100, "A.N", "Nuevo", "Nuevo", "Codigo unico"),
            event("2026-01-02", 200, "B1.R | B2.R", "Doble salida, revisar", "Reparado", "Multicodigo uniforme"),
            event("2026-01-03", 300, "C.N", "Nuevo", "Nuevo", "Codigo unico"),
        ]
        history, _, _ = allin.build_historial(events, {}, {})
        self.assertEqual([row[12] for row in history], ["Nuevo", "Reparado"])
        self.assertTrue(all(row[10] for row in history))

    def test_mixed_multicode_starts_general_interval(self):
        events = [
            event("2026-01-01", 100, "A.N", "Nuevo", "Nuevo", "Codigo unico"),
            event("2026-01-02", 200, "B.N | B.R", "Doble salida, revisar", "General", "Multicodigo mixto"),
            event("2026-01-03", 300, "C.N", "Nuevo", "Nuevo", "Codigo unico"),
        ]
        history, _, _ = allin.build_historial(events, {}, {})
        self.assertEqual([row[12] for row in history], ["Nuevo", "General"])
        self.assertTrue(all(row[10] for row in history))

    def test_unresolved_multicode_does_not_start_valid_interval(self):
        events = [
            event("2026-01-01", 100, "A.N", "Nuevo", "Nuevo", "Codigo unico"),
            event("2026-01-02", 200, "", "Doble salida, revisar", "No resuelta", "Multicodigo no resuelto"),
            event("2026-01-03", 300, "C.N", "Nuevo", "Nuevo", "Codigo unico"),
        ]
        history, _, _ = allin.build_historial(events, {}, {})
        self.assertTrue(history[0][10])
        self.assertFalse(history[1][10])
        self.assertEqual(history[1][9], "Revisar condicion")

    def test_single_code_without_explicit_condition_is_unresolved(self):
        condition, resolution = allin.resolve_historical_event_condition([
            {"code": "0206.0531.U", "condition": "Nuevo"},
        ])
        self.assertEqual((condition, resolution), ("No resuelta", "Codigo unico no resuelto"))


if __name__ == "__main__":
    unittest.main()
