from collections import OrderedDict
from contextlib import contextmanager
from datetime import date, timedelta
from types import SimpleNamespace
from uuid import UUID

from allin_persistence import Base, liquid_distance_cache, liquid_windows
from allin_persistence.liquid_distance_cache import DistanceReadCache
from allin_persistence.liquid_models import LiquidDailyDistance
from allin_persistence.telemetry import request_metrics
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

SOURCE_A = UUID(int=1)
SOURCE_B = UUID(int=2)
SOURCE_C = UUID(int=3)


@contextmanager
def _daily_readings(rows):
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            session.add_all(
                LiquidDailyDistance(
                    calculation_run_id=source,
                    padron=padron,
                    day=day,
                    distance_km=km,
                    invalid_count=0,
                )
                for source, padron, day, km in rows
            )
            session.flush()
            yield session
    finally:
        engine.dispose()


def _read(cache, session, source, padrons, end, coverage_start, *, queries):
    metrics = {}
    token = request_metrics.set(metrics)
    engine = session.get_bind()

    def bound_query(*_):
        assert metrics.get("sql_count", 0) < queries

    event.listen(engine, "before_cursor_execute", bound_query)
    try:
        result = cache.windows(
            session, source, [{"padron": p} for p in padrons], end, coverage_start
        )
    finally:
        event.remove(engine, "before_cursor_execute", bound_query)
        request_metrics.reset(token)
    assert metrics.get("sql_count", 0) == queries
    return result, metrics


def test_date_min_distance_window_respects_publication_and_vehicle_and_reuses_full_coverage():
    day = date.min
    rows = [
        (SOURCE_A, "800", day, 16000),
        (SOURCE_A, "801", day, 70),
        (SOURCE_A, "other", day, 4000),
        (SOURCE_B, "800", day, 10),
    ]
    with _daily_readings(rows) as session:
        cache = DistanceReadCache()
        current, metrics = _read(cache, session, SOURCE_A, ["800", "801"], day, day, queries=1)
        assert metrics["liquid_distance_rows_loaded"] == 2
        assert [window["observed_distance_km"] for window in current.values()] == [16000, 70]
        assert all(window["window_start"] == day for window in current.values())
        repeated, metrics = _read(cache, session, SOURCE_A, ["800", "801"], day, day, queries=0)
        assert repeated == current and metrics["liquid_distance_rows_loaded"] == 0

        outside, _ = _read(
            cache, session, SOURCE_B, ["800"], day, day + timedelta(days=1), queries=0
        )
        assert outside["800"]["observed_distance_km"] == 0
        assert outside["800"]["window_start"] is None


def test_exact_distance_target_stops_and_a_newer_cut_appends_only_the_missing_days(monkeypatch):
    day = date(2026, 11, 24)
    later = day + timedelta(days=1)
    coverage_start = date(2026, 1, 1)
    phases = []
    original = liquid_distance_cache.phase

    def observe(name):
        phases.append(name)
        return original(name)

    monkeypatch.setattr(liquid_distance_cache, "phase", observe)
    rows = [(SOURCE_A, "800", day, 15000), (SOURCE_A, "800", later, 500)]
    with _daily_readings(rows) as session:
        cache = DistanceReadCache()
        first, _ = _read(cache, session, SOURCE_A, ["800"], day, coverage_start, queries=1)
        assert first["800"]["observed_distance_km"] == 15000
        assert phases.count("liquid_distance_evaluate") == 3
        assert _read(cache, session, SOURCE_A, ["800"], day, coverage_start, queries=0)[0] == first

        updated, metrics = _read(
            cache, session, SOURCE_A, ["800"], later, coverage_start, queries=1
        )
        assert updated["800"]["observed_distance_km"] == 15500
        assert updated["800"]["window_start"] == day
        assert metrics["liquid_distance_rows_loaded"] == 1


def test_short_window_loads_an_older_range_without_fetching_the_join_boundary_twice():
    end = date(2026, 11, 24)
    first_fetch_day = end - timedelta(days=179)
    older = first_fetch_day - timedelta(days=1)
    rows = [(SOURCE_A, "800", first_fetch_day, 1000), (SOURCE_A, "800", older, 15000)]
    with _daily_readings(rows) as session:
        windows, metrics = _read(
            DistanceReadCache(), session, SOURCE_A, ["800"], end, older, queries=2
        )

    assert windows["800"]["observed_distance_km"] == 16000
    assert windows["800"]["window_start"] == older
    assert metrics["liquid_distance_rows_loaded"] == 2


def test_cache_keeps_the_two_most_recently_accessed_publications():
    day = date(2026, 11, 24)
    rows = [
        (source, "800", day, km)
        for source, km in zip(
            (SOURCE_A, SOURCE_B, SOURCE_C),
            (15000, 16000, 17000),
            strict=True,
        )
    ]
    with _daily_readings(rows) as session:
        cache = DistanceReadCache()
        for source, queries in (
            (SOURCE_A, 1),
            (SOURCE_B, 1),
            (SOURCE_A, 0),
            (SOURCE_C, 1),
            (SOURCE_C, 0),
            (SOURCE_A, 0),
            (SOURCE_B, 1),
        ):
            windows, _ = _read(cache, session, source, ["800"], day, day, queries=queries)
            assert windows["800"]["observed_distance_km"] == 14000 + source.int * 1000


def test_prepared_window_cache_keeps_128_cuts_and_returns_a_copy_for_one_vehicle(monkeypatch):
    calls = []
    coverage = date(2026, 1, 1)
    vehicles = [
        {"padron": padron, "family": "QA", "units": ["GLN"], "minimum_peers": 10}
        for padron in ("800", "801")
    ]

    def windows(_session, _source, vehicles, end, _coverage):
        calls.append(end)
        return {
            vehicle["padron"]: {
                "issues": ["Sin distancia"],
                "distance_km": None,
                "window_start": None,
                "window_end": end,
                "last_distance_ordinal": None,
                "no_distance_in_month": True,
            }
            for vehicle in vehicles
        }

    monkeypatch.setattr(liquid_windows, "distance_cache", SimpleNamespace(windows=windows))
    monkeypatch.setattr(liquid_windows, "_cache", OrderedDict())

    def read(offset, padron=None):
        return liquid_windows.window_rows(
            None,
            SOURCE_A,
            {"coverage_start": coverage.isoformat()},
            {"id": "qa", "vehicles": vehicles},
            "GLN",
            coverage + timedelta(days=offset),
            only_padron=padron,
        )

    for offset in range(128):
        read(offset)
    assert len(calls) == 128
    (row,) = read(0, "801")
    assert row["padron"] == "801"
    row["issues"].append("edición del lector")
    assert [row["padron"] for row in read(0)] == ["800", "801"]
    assert read(0, "801")[0]["issues"] == ["Sin distancia"]
    assert len(calls) == 128

    read(128)
    assert len(calls) == 129
    read(0)
    read(128)
    assert len(calls) == 129
    read(1)
    assert len(calls) == 130
