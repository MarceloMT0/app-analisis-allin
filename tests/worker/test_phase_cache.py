from datetime import date
from decimal import Decimal

from allin_core.historical_life import HistoricalLifeEvent
from allin_worker.phase_cache import canonical


def test_historical_event_fast_path_keeps_the_canonical_tuple_bytes():
    events = [
        HistoricalLifeEvent(
            date(2026, 11, 17),
            "OT-001",
            "01",
            "C1 | C2",
            "Revisión",
            "FILTRO",
            "MOTOR",
            Decimal("125.500"),
            None,
            {"revisada": True},
        ),
        HistoricalLifeEvent(
            "17/11/2026",
            "OT-002",
            1,
            "C2",
            "",
            "FILTRO",
            "MOTOR",
            -0.0,
            "NUEVO",
            False,
        ),
    ]
    assert canonical(("historical", events)) == canonical(("historical", list(map(tuple, events))))
