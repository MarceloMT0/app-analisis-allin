"""Shared prepared-fact reads for HTTP and the alert worker; no source-row reads."""

from collections import OrderedDict
from copy import deepcopy
from datetime import date
from threading import Lock

from allin_core.liquid_consumption import (
    VOLUME_VERSION,
    WINDOW_VERSION,
    evaluate_distance_windows,
    gallon_totals,
)
from sqlalchemy import Date, String, case, column, func, select, values

from allin_persistence.liquid_distance_cache import distance_cache
from allin_persistence.liquid_models import LiquidDailyQuantity as Quantity
from allin_persistence.liquid_models import LiquidOutputEvidence as Evidence

_cache = OrderedDict()
_lock = Lock()


def window_rows(session, source, metadata, liquid, unit, end, *, only_padron=None):
    key = (WINDOW_VERSION, VOLUME_VERSION, source, liquid["id"], unit, end)
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            cached = _cache[key]
            return deepcopy(
                [r for r in cached if r["padron"] == only_padron]
                if only_padron is not None
                else cached
            )
    windows = distance_cache.windows(
        session,
        source,
        liquid["vehicles"],
        end,
        date.fromisoformat(metadata["coverage_start"]),
    )
    bounds = (
        values(column("padron", String), column("start_day", Date), column("end_day", Date))
        .data(
            [
                (p, w["window_start"], w["window_end"])
                for p, w in windows.items()
                if w["window_start"]
            ]
        )
        .cte("liquid_window_bounds")
    )
    qty, known_evidence = [], {}
    if any(w["window_start"] for w in windows.values()):
        qty = list(
            session.execute(
                select(
                    Quantity.padron,
                    Quantity.unit,
                    func.sum(case((Quantity.issue == "", Quantity.quantity), else_=0)),
                    func.sum(case(((Quantity.issue != "") | (Quantity.unit == ""), 1), else_=0)),
                )
                .join(
                    bounds,
                    (Quantity.padron == bounds.c.padron)
                    & Quantity.day.between(bounds.c.start_day, bounds.c.end_day),
                )
                .where(Quantity.calculation_run_id == source, Quantity.liquid_id == liquid["id"])
                .group_by(Quantity.padron, Quantity.unit)
            )
        )
        incomplete = sorted({p for p, _, _, issue in qty if issue})
        if incomplete:
            known_evidence = {p: [] for p in incomplete}
            for p, original_unit, amount in session.execute(
                select(Evidence.padron, Evidence.unit, func.sum(Evidence.quantity))
                .join(
                    bounds,
                    (Evidence.padron == bounds.c.padron)
                    & Evidence.day.between(bounds.c.start_day, bounds.c.end_day),
                )
                .where(
                    Evidence.calculation_run_id == source,
                    Evidence.liquid_id == liquid["id"],
                    Evidence.padron.in_(incomplete),
                    Evidence.payload["issue"].as_string() == "",
                )
                .group_by(Evidence.padron, Evidence.unit)
            ):
                known_evidence[p].append((original_unit, amount))
    totals = gallon_totals(liquid["vehicles"], {}, qty, known_evidence)
    result = evaluate_distance_windows(liquid["vehicles"], windows, totals)
    with _lock:
        _cache[key] = deepcopy(result)
        while len(_cache) > 128:
            _cache.popitem(last=False)
    return (
        deepcopy([r for r in result if r["padron"] == only_padron])
        if only_padron is not None
        else result
    )
