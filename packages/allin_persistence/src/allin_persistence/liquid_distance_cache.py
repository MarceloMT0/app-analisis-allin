"""Bounded per-source index over immutable daily facts, shared by liquids and cuts."""

from collections import OrderedDict
from datetime import timedelta
from itertools import groupby
from threading import Lock

from allin_core.liquid_consumption import RATE_DISTANCE_KM, DailyDistanceIndex
from sqlalchemy import Date, String, column, select, values

from allin_persistence.liquid_models import LiquidDailyDistance as Distance
from allin_persistence.telemetry import annotate, phase


class SourceDistanceIndex:
    def __init__(self):
        self.lock = Lock()
        self.buses = {}


class DistanceReadCache:
    """Two origins, compact arrays, no global lock while querying or calculating."""

    def __init__(self):
        self.lock = Lock()
        self.sources = OrderedDict()

    def windows(self, session, source, vehicles, end, coverage_start):
        with self.lock:
            if source not in self.sources:
                self.sources[source] = SourceDistanceIndex()
            entry = self.sources[source]
            self.sources.move_to_end(source)
            while len(self.sources) > 2:
                self.sources.popitem(last=False)
        loaded = 0
        with phase("liquid_distance_wait"):
            entry.lock.acquire()
        try:
            pending = [v["padron"] for v in vehicles]
            for p in pending:
                if p not in entry.buses:
                    entry.buses[p] = DailyDistanceIndex()
            span = 180
            while pending and end >= coverage_start:
                requests = []
                for p in pending:
                    index = entry.buses[p]
                    if index.loaded_from is None:
                        lower, upper = max(coverage_start, end - timedelta(days=179)), end
                    elif end > index.loaded_to:
                        lower, upper = index.loaded_to + timedelta(days=1), end
                    elif (
                        index.window(end, coverage_start)["observed_distance_km"] < RATE_DISTANCE_KM
                        and index.loaded_from > coverage_start
                    ):
                        upper = index.loaded_from - timedelta(days=1)
                        lower = max(coverage_start, min(end, upper) - timedelta(days=span - 1))
                    else:
                        continue
                    requests.append((p, lower, upper))
                if not requests:
                    break
                bounds = values(column("p", String), column("lo", Date), column("hi", Date))
                bounds = bounds.data(requests).cte("distance_fetch_bounds")
                query = (
                    select(
                        Distance.padron, Distance.day, Distance.distance_km, Distance.invalid_count
                    )
                    .join(
                        bounds,
                        (Distance.padron == bounds.c.p)
                        & Distance.day.between(bounds.c.lo, bounds.c.hi),
                    )
                    .where(Distance.calculation_run_id == source)
                    .order_by(Distance.padron, Distance.day)
                )
                with phase("liquid_distance_read"):
                    with session.execute(query) as rows:
                        for p, records in groupby(rows, key=lambda row: row[0]):
                            index = entry.buses[p]
                            before = len(index.days)
                            index.extend((d, km, invalid) for _, d, km, invalid in records)
                            loaded += len(index.days) - before
                for p, lower, upper in requests:
                    index = entry.buses[p]
                    index.loaded_from = min(index.loaded_from or lower, lower)
                    index.loaded_to = max(index.loaded_to or upper, upper)
                pending = [
                    p
                    for p in pending
                    if entry.buses[p].window(end, coverage_start)["observed_distance_km"]
                    < RATE_DISTANCE_KM
                ]
                span *= 2
            with phase("liquid_distance_evaluate"):
                result = {
                    v["padron"]: entry.buses[v["padron"]].window(end, coverage_start)
                    for v in vehicles
                }
            annotate(
                liquid_distance_rows_loaded=loaded,
                liquid_distance_index_bytes=sum(i.storage_bytes for i in entry.buses.values()),
            )
            return result
        except Exception:
            # A failed read may have appended some buses without completing
            # coverage metadata. Do not let a partial index poison future reads.
            entry.buses.clear()
            raise
        finally:
            entry.lock.release()


distance_cache = DistanceReadCache()
