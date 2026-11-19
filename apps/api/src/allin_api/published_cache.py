"""Bounded immutable-response cache keyed by the exact published calculation and filters."""

import inspect
import json
from collections import OrderedDict
from copy import deepcopy
from functools import wraps
from threading import Lock

from allin_persistence.telemetry import annotate


def cached_publication_read(function):
    signature = inspect.signature(function)
    cache = OrderedDict()
    lock = Lock()

    @wraps(function)
    def read(*args, **kwargs):
        from allin_api.routes.preventivos import _latest_batch, _latest_calculation_run

        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        session = bound.arguments["session"]
        if bound.arguments.get("calculation_id") is not None:
            from allin_api.published_context import preventive_publication

            batch, run = preventive_publication(session, bound.arguments["calculation_id"])
        else:
            batch = _latest_batch(session)
            run = _latest_calculation_run(session, batch.id)
        # Only immutable publications are cached; an empty/missing run keeps original handling.
        if run is None:
            return function(*args, **kwargs)
        filters = {k: v for k, v in bound.arguments.items() if k != "session"}
        key = (batch.id, run.id, json.dumps(filters, default=str, sort_keys=True))
        with lock:
            if key in cache:
                cache.move_to_end(key)
                annotate(publication_cache="hit", calculation=str(run.id))
                return deepcopy(cache[key])
        result = function(*args, **kwargs)
        if getattr(result, "calculation_id", None) != run.id:
            return result
        with lock:
            cache[key] = deepcopy(result)
            cache.move_to_end(key)
            while len(cache) > 64:
                cache.popitem(last=False)
        annotate(publication_cache="build", calculation=str(run.id))
        return result

    return read
