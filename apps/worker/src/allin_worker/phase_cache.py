"""Typed JSON artifacts with a closed decoder, immutable origins and phase timings."""

import ctypes
import gzip
import hashlib
import importlib
import json
import logging
import os
from contextvars import ContextVar
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache, wraps
from pathlib import Path
from time import perf_counter
from uuid import UUID

from allin_persistence.performance_models import CalculationProductReference, PhaseArtifact
from sqlalchemy import select

logger = logging.getLogger("allin.worker.performance")
current_phases = ContextVar("allin_worker_phases", default=None)
REFERENCE_UNSET = object()
MODULES = (
    "component_progress",
    "component_management",
    "maintenance_package",
    "preventive_status",
    "analysis",
    "historical_life",
    "repeated_outputs",
)


def timed_phase(name):
    def decorate(function):
        @wraps(function)
        def measured(*args, **kwargs):
            started = perf_counter()
            try:
                return function(*args, **kwargs)
            finally:
                phases = current_phases.get()
                if phases is not None:
                    metric = phases.metrics.setdefault(name, {"ms": 0, "calls": 0})
                    metric["ms"] += (perf_counter() - started) * 1000
                    metric["calls"] += 1

        return measured

    return decorate


@lru_cache
def registry():
    result = {}
    for name in MODULES:
        for item in vars(importlib.import_module("allin_core." + name)).values():
            if (
                isinstance(item, type)
                and is_dataclass(item)
                and item.__module__.startswith("allin_core.")
            ):
                result[item.__module__ + "." + item.__qualname__] = item
    return result


def encode(value):
    if is_dataclass(value) and not isinstance(value, type):
        return {
            "@": "class",
            "name": type(value).__module__ + "." + type(value).__qualname__,
            "fields": {f.name: encode(getattr(value, f.name)) for f in fields(value)},
        }
    if isinstance(value, dict):
        return {"@": "map", "items": [[encode(k), encode(v)] for k, v in value.items()]}
    if isinstance(value, (tuple, set, frozenset)):
        values = sorted(value, key=repr) if isinstance(value, (set, frozenset)) else value
        return {
            "@": "tuple" if isinstance(value, tuple) else "set",
            "items": [encode(v) for v in values],
        }
    if isinstance(value, list):
        return [encode(v) for v in value]
    if isinstance(value, (date, datetime, Decimal, UUID)):
        return {"@": type(value).__name__, "value": str(value)}
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise TypeError("Unsupported artifact value: " + type(value).__name__)


def decode(value):
    if isinstance(value, list):
        return [decode(v) for v in value]
    if not isinstance(value, dict):
        return value
    kind = value["@"]
    if kind == "class":
        return registry()[value["name"]](**{k: decode(v) for k, v in value["fields"].items()})
    if kind == "map":
        return {decode(k): decode(v) for k, v in value["items"]}
    if kind in ("tuple", "set"):
        return (tuple if kind == "tuple" else set)(decode(v) for v in value["items"])
    parsers = {
        "date": date.fromisoformat,
        "datetime": datetime.fromisoformat,
        "Decimal": Decimal,
        "UUID": UUID,
    }
    return parsers[kind](value["value"])


def canonical(value):
    return json.dumps(
        encode(value), ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


@lru_cache
def rules_fingerprint():
    import allin_core

    root = Path(allin_core.__file__).parent
    digest = hashlib.sha256()
    for path in sorted(root.glob("*.py")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    for path in (Path(__file__), Path(__file__).with_name("calculate_preventivos.py")):
        digest.update(path.read_bytes())
    return digest.hexdigest()


def peak_memory_bytes():
    if os.name != "nt":
        import resource

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (name, ctypes.c_size_t)
            for name in (
                "PeakWorkingSetSize",
                "WorkingSetSize",
                "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage",
                "PagefileUsage",
                "PeakPagefileUsage",
            )
        ]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    process = ctypes.windll.kernel32.GetCurrentProcess
    process.restype = wintypes.HANDLE
    measure = ctypes.windll.psapi.GetProcessMemoryInfo
    measure.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    measure.restype = wintypes.BOOL
    if not measure(process(), ctypes.byref(counters), counters.cb):
        raise ctypes.WinError()
    return counters.PeakWorkingSetSize


class CachedPhases:
    def __init__(self, session, run, *, force=False):
        self.session, self.run, self.force = session, run, force
        self.reused_products = set()
        self.metrics = {}
        self.token = current_phases.set(self)

    def close(self):
        current_phases.reset(self.token)

    def call(
        self,
        name,
        dependencies,
        function,
        *args,
        product=None,
        reuse_value=REFERENCE_UNSET,
        **kwargs,
    ):
        started = perf_counter()
        signature = hashlib.sha256(
            canonical(("phase-v1", rules_fingerprint(), str(self.run.batch_id), name, dependencies))
        ).hexdigest()
        if self.force:
            artifact = None
        elif reuse_value is REFERENCE_UNSET:
            artifact = self.session.get(PhaseArtifact, signature)
        else:
            artifact = self.session.execute(
                select(PhaseArtifact.signature, PhaseArtifact.source_run_id).where(
                    PhaseArtifact.signature == signature
                )
            ).first()
        if artifact is not None:
            value = (
                decode(json.loads(gzip.decompress(artifact.payload)))
                if reuse_value is REFERENCE_UNSET
                else reuse_value
            )
            if product:
                self.reused_products.add(product)
                self.session.merge(
                    CalculationProductReference(
                        calculation_run_id=self.run.id,
                        product=product,
                        source_run_id=artifact.source_run_id,
                        signature=signature,
                    )
                )
        else:
            value = function(*args, **kwargs)
            encoded = gzip.compress(canonical(value), compresslevel=5, mtime=0)
            if self.force:
                # Forced comparison must not overwrite an artifact's immutable origin.
                existing = self.session.get(PhaseArtifact, signature)
            else:
                existing = None
            if existing is None:
                self.session.add(
                    PhaseArtifact(
                        signature=signature, phase=name, source_run_id=self.run.id, payload=encoded
                    )
                )
        self.metrics[name] = {
            "ms": round((perf_counter() - started) * 1000, 2),
            "reused": artifact is not None,
            "signature": signature,
        }
        return value

    def reused(self, product):
        return product in self.reused_products

    def report(self):
        try:
            memory = peak_memory_bytes()
        except (OSError, AttributeError):
            memory = None
        logger.info("run=%s phases=%s peak_memory_bytes=%s", self.run.id, self.metrics, memory)
