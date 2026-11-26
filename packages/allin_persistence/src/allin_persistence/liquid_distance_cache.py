"""Bounded per-source index over immutable daily facts, shared by liquids and cuts."""

from collections import OrderedDict
from datetime import timedelta
from itertools import groupby
from threading import Lock

from allin_core.liquid_consumption import RATE_DISTANCE_KM, DailyDistanceIndex, bounded_period_start
from sqlalchemy import Date, String, column, select, values

from allin_persistence.liquid_models import LiquidDailyDistance as Distance
from allin_persistence.telemetry import annotate, phase

INITIAL_SPAN_DAYS = 180


def _window_once(buses, windows, padron, end, coverage_start):
    if padron not in windows:
        windows[padron] = buses[padron].window(end, coverage_start)
    return windows[padron]


def _requested_ranges(buses, windows, pending, end, coverage_start, span):
    for padron in pending:
        index = buses[padron]
        if index.loaded_from is None:
            lower = max(coverage_start, bounded_period_start(end, INITIAL_SPAN_DAYS))
            yield padron, lower, end
        elif end > index.loaded_to:
            yield padron, index.loaded_to + timedelta(days=1), end
        elif index.loaded_from > coverage_start:
            window = _window_once(buses, windows, padron, end, coverage_start)
            if window["observed_distance_km"] < RATE_DISTANCE_KM:
                upper = index.loaded_from - timedelta(days=1)
                lower = max(coverage_start, bounded_period_start(min(end, upper), span))
                yield padron, lower, upper


def _load_ranges(session, source, buses, requests):
    bounds = values(column("p", String), column("lo", Date), column("hi", Date))
    bounds = bounds.data(requests).cte("distance_fetch_bounds")
    query = (
        select(Distance.padron, Distance.day, Distance.distance_km, Distance.invalid_count)
        .join(
            bounds, (Distance.padron == bounds.c.p) & Distance.day.between(bounds.c.lo, bounds.c.hi)
        )
        .where(Distance.calculation_run_id == source)
        .order_by(Distance.padron, Distance.day)
    )
    loaded = 0
    with phase("liquid_distance_read"):
        with session.execute(query) as rows:
            for padron, records in groupby(rows, key=lambda row: row[0]):
                index = buses[padron]
                before = len(index.days)
                index.extend((day, km, invalid) for _, day, km, invalid in records)
                loaded += len(index.days) - before
    return loaded


def _evaluate_loaded_ranges(buses, windows, requests, end, coverage_start):
    pending = []
    for padron, lower, upper in requests:
        index = buses[padron]
        index.loaded_from = min(index.loaded_from or lower, lower)
        index.loaded_to = max(index.loaded_to or upper, upper)
        window = windows[padron] = index.window(end, coverage_start)
        if window["observed_distance_km"] < RATE_DISTANCE_KM:
            pending.append(padron)
    return pending


def _evaluate_windows(session, source, buses, vehicles, end, coverage_start):
    padrons = [vehicle["padron"] for vehicle in vehicles]
    for padron in padrons:
        if padron not in buses:
            buses[padron] = DailyDistanceIndex()
    pending = padrons
    windows = {}
    loaded = 0
    span = INITIAL_SPAN_DAYS
    while pending and end >= coverage_start:
        with phase("liquid_distance_evaluate"):
            requests = list(_requested_ranges(buses, windows, pending, end, coverage_start, span))
        if not requests:
            break
        loaded += _load_ranges(session, source, buses, requests)
        with phase("liquid_distance_evaluate"):
            pending = _evaluate_loaded_ranges(buses, windows, requests, end, coverage_start)
        span *= 2
    with phase("liquid_distance_evaluate"):
        result = {
            padron: _window_once(buses, windows, padron, end, coverage_start) for padron in padrons
        }
    annotate(
        liquid_distance_rows_loaded=loaded,
        liquid_distance_index_bytes=sum(index.storage_bytes for index in buses.values()),
    )
    return result


class SourceDistanceIndex:
    def __init__(self):
        self.lock = Lock()
        self.buses = {}


class DistanceReadCache:
    """Two origins, compact arrays, no global lock while querying or calculating."""

    def __init__(self):
        self.lock = Lock()
        self.sources = OrderedDict()

    def _source_index(self, source):
        with self.lock:
            if source not in self.sources:
                self.sources[source] = SourceDistanceIndex()
            entry = self.sources[source]
            self.sources.move_to_end(source)
            while len(self.sources) > 2:
                self.sources.popitem(last=False)
            return entry

    def windows(self, session, source, vehicles, end, coverage_start):
        entry = self._source_index(source)
        with phase("liquid_distance_wait"):
            entry.lock.acquire()
        try:
            return _evaluate_windows(session, source, entry.buses, vehicles, end, coverage_start)
        except Exception:
            # A failed read may have appended some buses without completing
            # coverage metadata. Do not let a partial index poison future reads.
            entry.buses.clear()
            raise
        finally:
            entry.lock.release()


distance_cache = DistanceReadCache()
