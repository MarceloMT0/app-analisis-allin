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


def _select_rows(rows, padron):
    return rows if padron is None else [row for row in rows if row["padron"] == padron]


def _confirmed_evidence(session, source, liquid_id, bounds, incomplete):
    known = {padron: [] for padron in incomplete}
    for padron, original_unit, amount in session.execute(
        select(Evidence.padron, Evidence.unit, func.sum(Evidence.quantity))
        .join(
            bounds,
            (Evidence.padron == bounds.c.padron)
            & Evidence.day.between(bounds.c.start_day, bounds.c.end_day),
        )
        .where(
            Evidence.calculation_run_id == source,
            Evidence.liquid_id == liquid_id,
            Evidence.padron.in_(incomplete),
            Evidence.payload["issue"].as_string() == "",
        )
        .group_by(Evidence.padron, Evidence.unit)
    ):
        known[padron].append((original_unit, amount))
    return known


def _quantity_buckets(session, source, liquid_id, windows):
    ranges = [
        (padron, window["window_start"], window["window_end"])
        for padron, window in windows.items()
        if window["window_start"]
    ]
    if not ranges:
        return [], {}
    bounds = (
        values(column("padron", String), column("start_day", Date), column("end_day", Date))
        .data(ranges)
        .cte("liquid_window_bounds")
    )
    quantities = list(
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
            .where(Quantity.calculation_run_id == source, Quantity.liquid_id == liquid_id)
            .group_by(Quantity.padron, Quantity.unit)
        )
    )
    incomplete = sorted({padron for padron, _, _, issue in quantities if issue})
    known = (
        _confirmed_evidence(session, source, liquid_id, bounds, incomplete) if incomplete else {}
    )
    return quantities, known


def window_rows(session, source, metadata, liquid, unit, end, *, only_padron=None):
    liquid_id = liquid["id"]
    key = (WINDOW_VERSION, VOLUME_VERSION, source, liquid_id, unit, end)
    with _lock:
        cached = _cache.get(key)
        if cached is not None:
            _cache.move_to_end(key)
    if cached is not None:
        return deepcopy(_select_rows(cached, only_padron))

    vehicles = liquid["vehicles"]
    windows = distance_cache.windows(
        session,
        source,
        vehicles,
        end,
        date.fromisoformat(metadata["coverage_start"]),
    )
    quantities, known_evidence = _quantity_buckets(session, source, liquid_id, windows)
    totals = gallon_totals(vehicles, {}, quantities, known_evidence)
    result = evaluate_distance_windows(vehicles, windows, totals)
    snapshot = deepcopy(result)
    with _lock:
        _cache[key] = snapshot
        while len(_cache) > 128:
            _cache.popitem(last=False)
    return _select_rows(result, only_padron)
