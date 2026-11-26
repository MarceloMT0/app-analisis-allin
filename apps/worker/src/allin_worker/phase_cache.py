"""Typed JSON artifacts with a closed decoder, immutable origins and phase timings."""

import ctypes
import gzip
import hashlib
import importlib
import inspect
import json
import logging
import os
import zlib
from contextvars import ContextVar
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import lru_cache, wraps
from json.encoder import encode_basestring
from pathlib import Path
from time import perf_counter
from uuid import UUID

from allin_core.historical_life import HistoricalLifeEvent
from allin_persistence.models import CalculationRun
from allin_persistence.performance_models import CalculationProductReference, PhaseArtifact
from allin_persistence.products import product_run_id
from sqlalchemy import select

logger = logging.getLogger("allin.worker.performance")
current_phases = ContextVar("allin_worker_phases", default=None)
REFERENCE_UNSET = object()
_JSON_SCALAR_TYPES = frozenset((str, bool, int, float, type(None)))
_ARTIFACT_SCALAR_PARSERS = {
    "date": date.fromisoformat,
    "datetime": datetime.fromisoformat,
    "Decimal": Decimal,
    "UUID": UUID,
}
CORE = "allin_core."
PERSISTENCE = "allin_persistence."
ERP_RULES = tuple(
    CORE + name
    for name in (
        "erp_events",
        "identifiers",
        "maintenance_package",
        "preventive_status",
        "component_tracking",
        "component_management",
        "sites",
    )
)
PHASE_MODULES = {
    "state": (CORE + "preventive_status", CORE + "identifiers"),
    "erp_reconciliation": (
        CORE + "erp_events",
        CORE + "identifiers",
        CORE + "source_fingerprints",
        "allin_worker.order_reconciliation",
    ),
    "events": (
        *ERP_RULES,
        CORE + "component_progress",
        CORE + "minimum_change",
        "allin_worker.event_artifacts",
        "allin_worker.event_context",
        "allin_worker.vehicle_sales",
    ),
    "analysis_net": (
        *ERP_RULES,
        CORE + "analysis",
        "allin_worker.analysis_artifacts",
        "allin_worker.analysis_incremental",
        "allin_worker.vehicle_sales",
    ),
    "analysis": (CORE + "analysis",),
    "replacement_choices": (
        CORE + "projection",
        CORE + "compatibility",
        "allin_worker.replacement_choices",
    ),
    "repeated": (CORE + "repeated_outputs", *ERP_RULES),
    "historical": (CORE + "historical_life", CORE + "component_management", *ERP_RULES),
    "component_views": (*ERP_RULES, CORE + "component_progress", CORE + "vehicle_sheet"),
    "liquid_consumption": (
        *ERP_RULES,
        CORE + "component_progress",
        CORE + "liquid_consumption",
        PERSISTENCE + "liquid_consumption",
    ),
    "projection": (CORE + "projection", CORE + "compatibility", *ERP_RULES),
    "historical_demand": (
        CORE + "historical_demand",
        CORE + "projection",
        CORE + "compatibility",
        PERSISTENCE + "historical_demand",
        *ERP_RULES,
    ),
    "insufficient_outputs": (),
    "code_usage": (CORE + "component_code_usage",),
    "analysis_queries": (),
    "projection_queries": (),
    "ficha_queries": (CORE + "component_fleet_sheet",),
}
PHASE_MODULES["events_base"] = PHASE_MODULES["events"]
MODULES = (
    "component_progress",
    "component_tracking",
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


def _canonical_map_key(item):
    key, _ = item
    if isinstance(key, str):
        return encode_basestring(key)
    return json.dumps(key, ensure_ascii=False, sort_keys=True)


def _encode_sequence(value):
    if type(value) is HistoricalLifeEvent:
        # Keep the canonical tuple format so existing phase and chain keys still match.
        return {
            "@": "tuple",
            "items": [item if type(item) in _JSON_SCALAR_TYPES else encode(item) for item in value],
        }
    if isinstance(value, tuple):
        return {"@": "tuple", "items": [encode(item) for item in value]}
    return {"@": "set", "items": [encode(item) for item in sorted(value, key=repr)]}


def encode(value):
    if is_dataclass(value) and not isinstance(value, type):
        return {
            "@": "class",
            "name": type(value).__module__ + "." + type(value).__qualname__,
            "fields": {f.name: encode(getattr(value, f.name)) for f in fields(value)},
        }
    if isinstance(value, dict):
        items = [(encode(k), encode(v)) for k, v in value.items()]
        items.sort(key=_canonical_map_key)
        return {"@": "map", "items": items}
    if isinstance(value, (tuple, set, frozenset)):
        return _encode_sequence(value)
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
        attributes = value["fields"]
        if not isinstance(attributes, dict):
            raise ValueError("Invalid dataclass fields in phase artifact")
        return registry()[value["name"]](**{k: decode(v) for k, v in attributes.items()})
    if kind == "map":
        return {decode(k): decode(v) for k, v in value["items"]}
    if kind in ("tuple", "set"):
        return (tuple if kind == "tuple" else set)(decode(v) for v in value["items"])
    return _ARTIFACT_SCALAR_PARSERS[kind](value["value"])


def _read_artifact(payload):
    try:
        return decode(json.loads(gzip.decompress(payload)))
    except zlib.error as error:
        raise gzip.BadGzipFile("Invalid DEFLATE stream in phase artifact") from error
    except InvalidOperation as error:
        raise ValueError("Invalid Decimal in phase artifact") from error


def canonical(value):
    return json.dumps(
        encode(value), ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


@lru_cache
def rules_fingerprint():
    import allin_core

    digest = hashlib.sha256()
    for root in (Path(allin_core.__file__).parent, Path(__file__).parent):
        for path in sorted(root.glob("*.py")):
            digest.update(path.name.encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


@lru_cache
def module_digest(name):
    path = Path(importlib.import_module(name).__file__)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def phase_rules(name, functions):
    modules = PHASE_MODULES.get(name)
    if modules is None:
        return rules_fingerprint()
    return (
        tuple(module_digest(module) for module in modules),
        tuple(inspect.getsource(inspect.unwrap(function)) for function in functions),
    )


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

    def rules(self, name, *functions):
        return phase_rules(name, functions)

    def signature(self, name, dependencies, *functions, across_batches=False, rules=None):
        if rules is None:
            rules = self.rules(name, *functions)
        return hashlib.sha256(
            canonical(
                (
                    "phase-v2",
                    rules,
                    None if across_batches else str(self.run.batch_id),
                    name,
                    dependencies,
                )
            )
        ).hexdigest()

    def _matching_artifact(self, name, signature, *, with_payload):
        if self.force:
            return None
        statement = (
            select(PhaseArtifact)
            if with_payload
            else select(PhaseArtifact.signature, PhaseArtifact.source_run_id)
        )
        statement = statement.join(
            CalculationRun, CalculationRun.id == PhaseArtifact.source_run_id
        ).where(
            PhaseArtifact.signature == signature,
            PhaseArtifact.phase == name,
            CalculationRun.status == "published",
            CalculationRun.published_at.is_not(None),
        )
        if with_payload:
            return self.session.scalar(statement)
        return self.session.execute(statement).first()

    def _cached_result(self, name, signature, reuse_value, restore):
        with_payload = reuse_value is REFERENCE_UNSET
        artifact = self._matching_artifact(name, signature, with_payload=with_payload)
        if artifact is None:
            return None, None, False
        if not with_payload:
            return artifact, reuse_value, False
        try:
            value = _read_artifact(artifact.payload)
            return artifact, restore(value) if restore is not None else value, False
        except (ValueError, OSError, EOFError, KeyError, TypeError, IndexError, AttributeError):
            return None, None, True

    def _save_artifact(self, name, signature, value, transform, compression, metrics):
        # Forced comparison must not overwrite an artifact's immutable origin.
        if (
            self.force
            and self.session.scalar(
                select(PhaseArtifact.signature).where(PhaseArtifact.signature == signature)
            )
            is not None
        ):
            return
        # Some products are read from published rows. Keep only what later
        # worker phases need to load from this artifact.
        payload = value if transform is None else transform(value)
        encode_started = perf_counter()
        raw = canonical(payload)
        compress_started = perf_counter()
        encoded = gzip.compress(raw, compresslevel=compression, mtime=0)
        persist_started = perf_counter()
        record = self.session.merge(
            PhaseArtifact(
                signature=signature, phase=name, source_run_id=self.run.id, payload=encoded
            )
        )
        if metrics is not None:
            self.session.flush([record])
            metrics.update(
                artifact_encode_ms=(compress_started - encode_started) * 1000,
                artifact_compress_ms=(persist_started - compress_started) * 1000,
                artifact_persist_ms=(perf_counter() - persist_started) * 1000,
                artifact_bytes=len(encoded),
            )

    def call(
        self,
        name,
        dependencies,
        function,
        *args,
        product=None,
        reuse_value=REFERENCE_UNSET,
        artifact_value=None,
        artifact_restore=None,
        artifact_compression=5,
        artifact_metrics=None,
        rule_functions=(),
        across_batches=False,
        precomputed_signature=None,
        **kwargs,
    ):
        started = perf_counter()
        signature = precomputed_signature
        if signature is None:
            signature = self.signature(
                name, dependencies, function, *rule_functions, across_batches=across_batches
            )
        artifact, value, damaged = self._cached_result(
            name, signature, reuse_value, artifact_restore
        )
        reused = artifact is not None
        if reused:
            if product:
                self.reused_products.add(product)
                self.session.merge(
                    CalculationProductReference(
                        calculation_run_id=self.run.id,
                        product=product,
                        source_run_id=product_run_id(self.session, artifact.source_run_id, product),
                        signature=signature,
                    )
                )
        else:
            value = function(*args, **kwargs)
            self._save_artifact(
                name, signature, value, artifact_value, artifact_compression, artifact_metrics
            )
        self.metrics[name] = {
            "ms": round((perf_counter() - started) * 1000, 2),
            "reused": reused,
            "status": "reused" if reused else "calculated",
            "reason": (
                "matching signature"
                if reused
                else "forced"
                if self.force
                else "invalid artifact"
                if damaged
                else "new signature"
            ),
            "signature": signature,
        }
        return value

    def reused(self, product):
        return product in self.reused_products

    def previous_payload(
        self, name, *, entry=None, source_run_id=None, timings=None, with_source=False
    ):
        if self.force:
            return None
        started = perf_counter()
        statement = (
            select(PhaseArtifact.payload, PhaseArtifact.source_run_id)
            .join(CalculationRun, CalculationRun.id == PhaseArtifact.source_run_id)
            .where(
                PhaseArtifact.phase == name,
                CalculationRun.status == "published",
                CalculationRun.published_at.is_not(None),
            )
            .order_by(CalculationRun.published_at.desc(), CalculationRun.id)
            .limit(1)
        )
        if source_run_id is not None:
            statement = statement.where(PhaseArtifact.source_run_id == source_run_id)
        row = self.session.execute(statement).first()
        loaded = perf_counter()
        if timings is not None:
            timings["previous_fetch_ms"] = (loaded - started) * 1000
        if row is not None:
            try:
                value = _read_artifact(row.payload)
                if entry is not None:
                    value = value[entry]
                return (row.source_run_id, value) if with_source else value
            except (ValueError, OSError, EOFError, KeyError, TypeError, IndexError):
                return None
            finally:
                if timings is not None:
                    timings["previous_decode_ms"] = (perf_counter() - loaded) * 1000
        return None

    def load(self, name, *, rebuild):
        artifact = self.session.get(PhaseArtifact, self.metrics[name]["signature"])
        try:
            if artifact is not None:
                return _read_artifact(artifact.payload)
        except (ValueError, OSError, EOFError, KeyError, TypeError):
            pass
        value = rebuild()
        if artifact is not None:
            artifact.payload = gzip.compress(canonical(value), compresslevel=5, mtime=0)
        self.metrics[name]["artifact_recovered"] = True
        return value

    def report(self):
        try:
            memory = peak_memory_bytes()
        except (OSError, AttributeError):
            memory = None
        logger.info("run=%s phases=%s peak_memory_bytes=%s", self.run.id, self.metrics, memory)
