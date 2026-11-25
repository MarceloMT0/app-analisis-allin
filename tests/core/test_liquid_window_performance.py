"""The optimized partition preserves strict windows, quality and evidence order."""

from dataclasses import replace
from datetime import date, timedelta
from random import Random

from allin_core.repeated_outputs import OutputQuotaPolicy, RepeatedOutputEvent, _LiquidWindows


def test_window_matches_original_with_missing_units_resets_duplicates_and_boundaries():
    random = Random(42)
    policy = OutputQuotaPolicy("OIL", "F", "liquid", " gln ", None, 15000)
    base = RepeatedOutputEvent(
        date(2026, 1, 1), "OT", "B", "F", "OIL", "MOTOR", ("X",), (), 1, "GLN", 0, None, ""
    )
    events = [
        replace(
            base,
            movement_date=base.movement_date + timedelta(days=random.randrange(60)),
            work_order=str(random.randrange(10)),
            odometer_km=random.choice([None, 0, 15000, 30000, random.randrange(40000)]),
            unit=random.choice(["GLN", "L", ""]),
            quantity=random.choice([None, 0, 1, 3]),
        )
        for _ in range(200)
    ]
    events.extend(events[:10])
    quantities = {
        id(event): event.quantity
        for event in events
        if event.unit == "GLN" and event.quantity is not None
    }
    windows = _LiquidWindows(events, quantities, policy.window_km)
    for current in events:
        window = [
            item
            for item in events
            if item.odometer_km is not None
            and current.odometer_km is not None
            and 0 <= current.odometer_km - item.odometer_km < policy.window_km
            and (item.movement_date, item.work_order) <= (current.movement_date, current.work_order)
        ]
        valid = [i for i in window if i.unit == "GLN" and i.quantity is not None]
        assert windows.at(current) == (
            valid,
            [i for i in window if i not in valid],
        )
