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


class SalidasRepetidasCostosTests(unittest.TestCase):
    def setUp(self):
        self.padron = "900"
        self.family = "FAMILIA QA"
        self.component = "ARRANCADOR"
        self.system = "SISTEMAS DE ENCENDIDO"
        self.flota = {self.padron: [self.padron, "ABC-123", "OPERATIVO", self.family]}
        self.life_refs = {
            "padron": {}, "familia": {}, "flota": {}, "min_selected": 4,
        }
        self.params = {
            "UMBRAL_SALIDAS_REPETIDAS_DIAS": 30,
            "UMBRAL_SALIDAS_REPETIDAS_KM": 5000,
        }

    def event(self, day, ot, code, km, condition="Nuevo", description=None):
        description = description or f"DESCRIPCION {code}"
        return [
            date(2026, 1, day), ot, self.padron, code, description, 1,
            self.component, self.system, self.component, km, condition, "", "",
            condition.upper(), "CODIGO_UNICO",
        ]

    def movement(self, event, cost, currency="PEN", unit="UN"):
        price = cost if isinstance(cost, (int, float)) else ""
        return [
            event[0], event[0].strftime("%Y-%m"), event[1], event[2], self.family,
            event[3], event[4], event[5], 1, event[6], event[7], "", price,
            currency, cost, event[9],
        ]

    def raw(self, event, unit="UN"):
        return {
            "Fecha Movimiento": event[0], "Orden Mantenimiento": event[1],
            "Padron": event[2], "Codigo Producto": event[3],
            "Descripcion": event[4], "Unidad Medida": unit,
        }

    def build(self, events, movements, raw_rows):
        return MODULE.build_salidas_repetidas(
            events, self.flota, self.life_refs, self.params, movements, raw_rows
        )

    @staticmethod
    def table(outputs, name):
        headers, rows = outputs[name]
        return {header: index for index, header in enumerate(headers)}, rows

    def test_three_event_episode_sums_visible_child_costs_once(self):
        events = [
            self.event(1, "OT-1", "A.R", 100000),
            self.event(10, "OT-2", "A.R", 101000),
            self.event(20, "OT-3", "A.R", 102000),
        ]
        movements = [self.movement(event, 1200.004) for event in events]
        # Un duplicado exacto no debe crear otro hijo ni incrementar el costo.
        movements.append(list(movements[1]))
        outputs = self.build(events, movements, [self.raw(event) for event in events])
        case_idx, cases = self.table(outputs, "SR Vista Casos")
        detail_idx, details = self.table(outputs, "SR Vista Detalle")

        self.assertEqual(1, len(cases))
        self.assertEqual(3, len(details))
        self.assertEqual(3600.0, cases[0][case_idx["COSTO_ESTIMADO_RESUMEN"]])
        self.assertEqual("PEN", cases[0][case_idx["MONEDA_RESUMEN"]])
        self.assertEqual("COMPLETO", cases[0][case_idx["ESTADO_COSTO_RESUMEN"]])
        self.assertEqual([1200.0, 1200.0, 1200.0], [row[detail_idx["COSTO_ESTIMADO"]] for row in details])

    def test_missing_price_keeps_detail_and_marks_parent_incomplete(self):
        events = [
            self.event(1, "OT-1", "A.R", 100000),
            self.event(10, "OT-2", "A.R", 101000),
        ]
        outputs = self.build(
            events,
            [self.movement(events[0], 1200), self.movement(events[1], "")],
            [self.raw(event) for event in events],
        )
        case_idx, cases = self.table(outputs, "SR Vista Casos")
        detail_idx, details = self.table(outputs, "SR Vista Detalle")

        self.assertEqual("", cases[0][case_idx["COSTO_ESTIMADO_RESUMEN"]])
        self.assertEqual("INCOMPLETO", cases[0][case_idx["ESTADO_COSTO_RESUMEN"]])
        self.assertEqual([1200.0, ""], [row[detail_idx["COSTO_ESTIMADO"]] for row in details])

    def test_quantity_without_unit_does_not_invalidate_cost(self):
        events = [
            self.event(1, "OT-1", "A.R", 100000),
            self.event(10, "OT-2", "A.R", 101000),
        ]
        outputs = self.build(
            events,
            [self.movement(events[0], 100), self.movement(events[1], 200)],
            [self.raw(events[0], ""), self.raw(events[1], "")],
        )
        case_idx, cases = self.table(outputs, "SR Vista Casos")

        self.assertEqual("Cantidad incompleta; ver detalle", cases[0][case_idx["CANTIDAD_UNIDAD_RESUMEN"]])
        self.assertEqual(300.0, cases[0][case_idx["COSTO_ESTIMADO_RESUMEN"]])
        self.assertEqual("COMPLETO", cases[0][case_idx["ESTADO_COSTO_RESUMEN"]])

    def test_mixed_currency_is_not_summed(self):
        events = [
            self.event(1, "OT-1", "A.R", 100000),
            self.event(10, "OT-2", "A.R", 101000),
        ]
        outputs = self.build(
            events,
            [self.movement(events[0], 100, "PEN"), self.movement(events[1], 20, "USD")],
            [self.raw(event) for event in events],
        )
        case_idx, cases = self.table(outputs, "SR Vista Casos")

        self.assertEqual("", cases[0][case_idx["COSTO_ESTIMADO_RESUMEN"]])
        self.assertEqual("INCOMPLETO", cases[0][case_idx["ESTADO_COSTO_RESUMEN"]])

    def test_multicode_case_sums_each_code_and_remains_quality_case(self):
        event = self.event(5, "OT-QA", "A.R | B.R", 100000, "Doble salida, revisar", "DOS CODIGOS")
        movement_a = self.event(5, "OT-QA", "A.R", 100000, "Reparado", "CODIGO A")
        movement_b = self.event(5, "OT-QA", "B.R", 100000, "Reparado", "CODIGO B")
        outputs = self.build(
            [event],
            [self.movement(movement_a, 100), self.movement(movement_b, 250)],
            [self.raw(movement_a), self.raw(movement_b)],
        )
        case_idx, cases = self.table(outputs, "SR Vista Casos")
        _detail_idx, details = self.table(outputs, "SR Vista Detalle")

        self.assertEqual(1, len(cases))
        self.assertEqual("MULTIPLES CODIGOS", cases[0][case_idx["TIPO_CASO"]])
        self.assertEqual(2, len(details))
        self.assertEqual(350.0, cases[0][case_idx["COSTO_ESTIMADO_RESUMEN"]])

    def test_cost_presence_does_not_change_case_or_detail_counts(self):
        events = [
            self.event(1, "OT-1", "A.R", 100000),
            self.event(10, "OT-2", "A.R", 101000),
        ]
        raw_rows = [self.raw(event) for event in events]
        with_cost = self.build(events, [self.movement(event, 100) for event in events], raw_rows)
        without_cost = self.build(events, [self.movement(event, "") for event in events], raw_rows)
        self.assertEqual(len(with_cost["SR Vista Casos"][1]), len(without_cost["SR Vista Casos"][1]))
        self.assertEqual(len(with_cost["SR Vista Detalle"][1]), len(without_cost["SR Vista Detalle"][1]))


if __name__ == "__main__":
    unittest.main()
