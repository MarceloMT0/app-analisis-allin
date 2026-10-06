import sys
import unittest
from collections import Counter
from datetime import date
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parents[2] / "Scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import crear_ficha_local_v1 as builder  # noqa: E402


class ProjectionRootAlertsTests(unittest.TestCase):
    def test_candidate_uses_most_events_among_codes_on_latest_date(self):
        events = [
            {"code": "A.N", "date": date(2026, 1, 1), "source_order": 10},
            {"code": "A.N", "date": date(2026, 2, 1), "source_order": 20},
            {"code": "B.N", "date": date(2026, 2, 1), "source_order": 21},
        ]
        selected = builder.select_projection_new_candidate(events)
        self.assertEqual("A.N", selected["code"])
        self.assertEqual(2, selected["event_count"])
        self.assertIn("A.N (2 eventos)", selected["selection_note"])

    def test_candidate_tie_uses_last_source_record(self):
        events = [
            {"code": "A.N", "date": date(2026, 2, 1), "source_order": 20},
            {"code": "B.N", "date": date(2026, 2, 1), "source_order": 21},
        ]
        selected = builder.select_projection_new_candidate(events)
        self.assertEqual("B.N", selected["code"])

    def test_missing_unit_uses_most_common_un_or_und(self):
        self.assertEqual("UND", builder.preferred_projection_unit(Counter({"UND": 5, "UN": 2})))
        self.assertEqual("UN", builder.preferred_projection_unit(Counter({"UND": 3, "UN": 3})))
        self.assertEqual("", builder.preferred_projection_unit(Counter({"LTR": 8})))

    def test_sequence_causes_are_separated(self):
        sequence = {("FAMILIA A", "MP1"): ("MP2", 10000.0)}
        self.assertEqual(
            "FAMILIA_SIN_SECUENCIA_MP",
            builder.projection_sequence_issue("FAMILIA B", "MP1", 1000, 11000, sequence)[0],
        )
        self.assertEqual(
            "BUS_SIN_ULTIMO_MP",
            builder.projection_sequence_issue("FAMILIA A", "SINREGISTRO", 0, 0, sequence)[0],
        )
        self.assertEqual(
            "KM_ANCLA_ULTIMO_MP_INVALIDO",
            builder.projection_sequence_issue("FAMILIA A", "MP1", 0, 11000, sequence)[0],
        )

    def test_master_conflict_names_each_classification(self):
        detail = builder.projection_master_conflict_detail("3001.0274.R", [
            {"component": "CAMPANA DE MOTOR", "raw_system": "", "active": False, "price": 0},
            {"component": "MOTOR", "raw_system": "SISTEMAS GENERALES", "active": True, "price": 3658},
        ])
        self.assertIn("CAMPANA DE MOTOR", detail)
        self.assertIn("MOTOR", detail)
        self.assertIn("SISTEMAS GENERALES", detail)


if __name__ == "__main__":
    unittest.main()
