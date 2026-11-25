from datetime import date

from allin_persistence import liquid_windows
from allin_persistence.liquid_consumption import liquid_id
from test_compatibility_api import db as db
from test_liquid_consumption_api import KEY, setup


def test_window_cache_copies_outside_lock_and_keeps_returned_rows_independent(db, monkeypatch):
    factory, _, batch = db
    run = setup(factory, batch)
    liquid = {
        "id": liquid_id(KEY),
        "vehicles": [
            {
                "padron": str(i),
                "family": "A" if i < 3 else "B",
                "minimum_peers": 2,
                "units": ["GLN"],
            }
            for i in range(1, 5)
        ],
    }
    copies = []
    deepcopy = liquid_windows.deepcopy

    def record_copy(rows):
        copies.append((len(rows), liquid_windows._lock.locked()))
        return deepcopy(rows)

    monkeypatch.setattr(liquid_windows, "deepcopy", record_copy)

    def read(session, padron=None):
        return liquid_windows.window_rows(
            session,
            run,
            {"coverage_start": "2026-01-01"},
            liquid,
            "GLN",
            date(2026, 10, 28),
            only_padron=padron,
        )

    with factory() as session:
        cold = read(session, "1")
        assert [row["padron"] for row in cold] == ["1"]
        assert cold[0]["quantity"] == 7
        cold[0]["issues"].append("injected")
        warm = read(session, "1")
        assert "injected" not in warm[0]["issues"]
        warm[0]["quantity"] = 999
        warm_all = read(session)
        assert len(warm_all) == 4
        assert next(row for row in warm_all if row["padron"] == "1")["quantity"] == 7

    assert copies == [(4, False), (1, False), (4, False)]
