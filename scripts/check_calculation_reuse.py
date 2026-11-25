"""Compare complete and reused publications on this isolated local copy.

Creates new immutable calculations; never modifies source Excel, operations, or old results.
Holds the existing worker lock so the background worker cannot race this verification.
"""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from allin_api.config import get_settings
from allin_persistence import (
    DerivedAnalysisMovement,
    DerivedCompatibility,
    DerivedHistoricalLifeInterval,
    DerivedHistoricalLifeSnapshot,
    DerivedPreventiveStatus,
    DerivedProjectionSnapshot,
    DerivedRepeatedOutputCase,
    RecalculationJob,
    build_engine,
    build_session_factory,
)
from allin_persistence.compatibility_snapshots import expanded_payloads
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CalculationProductReference,
)
from allin_persistence.products import product_run_id
from allin_persistence.publications import latest_batch, latest_run
from allin_worker.calculate_preventivos import calculate_preventivos
from allin_worker.compatibility import calculate_compatibility
from allin_worker.worker_lock import worker_lock
from sqlalchemy import func, select
from sqlalchemy.engine import make_url

OUT = Path("data/local/performance-optimization-20261022/worker.json")


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, default=str, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def products(factory, run_id):
    result = {}
    with factory() as session:
        for name, model in (
            ("state", DerivedPreventiveStatus),
            ("analysis", DerivedAnalysisMovement),
            ("historical-intervals", DerivedHistoricalLifeInterval),
            ("historical", DerivedHistoricalLifeSnapshot),
            ("repeated", DerivedRepeatedOutputCase),
            ("projection", DerivedProjectionSnapshot),
        ):
            product = "historical" if name == "historical-intervals" else name
            origin = product_run_id(session, run_id, product)
            columns = [
                c for c in model.__table__.columns if c.name not in {"id", "calculation_run_id"}
            ]
            statement = select(*columns).where(model.calculation_run_id == origin)
            rows = session.execute(statement.execution_options(yield_per=5000)).mappings()
            keys = sorted(digest(dict(row)) for row in rows)
            result[name] = {
                "count": len(keys),
                "digest": digest(keys),
                "source_run_id": str(origin),
            }
        snapshot = session.get(CalculationInputSnapshot, run_id)
        if snapshot:
            result["inputs"] = {
                "operations": digest(snapshot.payload["operations"]),
                "source": snapshot.payload.get("source_signature"),
            }
    return result


EXPECTED_REFERENCES = {
    "analysis",
    "code_usage",
    "historical",
    "historical_demand",
    "insufficient_outputs",
    "liquid_consumption",
    "projection",
    "repeated",
}


def _same_local_copy(url):
    parsed = make_url(url)
    return (
        parsed.host in {"localhost", "127.0.0.1"}
        and parsed.port == 5434
        and parsed.database == "allin_analisis"
    )


def _baseline(factory):
    with factory() as session:
        if session.scalar(
            select(RecalculationJob.id)
            .where(RecalculationJob.status.in_(["pending", "running"]))
            .limit(1)
        ):
            raise RuntimeError("Pending operational jobs; finish them before this verification")
        batch = latest_batch(session)
        if batch is None:
            raise RuntimeError("No published source batch is available")
        original = latest_run(session, "preventive_status", batch.id)
        if original is None:
            raise RuntimeError("No published preventive calculation is available")
        return batch.id, original.id


def _write_report(report):
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")


def _timed_calculations(url, batch_id, factory, report):
    for label, forced in (("full", True), ("reused", False)):
        print("Starting", label, "calculation", flush=True)
        start = perf_counter()
        calculation = calculate_preventivos(url, batch_id, force_full=forced)
        run_id = calculation.calculation_run_id
        seconds = perf_counter() - start
        report["runs"].append(
            {
                "label": label,
                "run_id": str(run_id),
                "seconds": seconds,
                "products": products(factory, run_id),
            }
        )
        _write_report(report)
        print(label, round(seconds, 2), "seconds", flush=True)
    return run_id


def _product_comparison(factory, report, reused_id):
    full, reused = (entry["products"] for entry in report["runs"])
    report["equivalent"] = all(
        full[key]["digest"] == reused[key]["digest"] for key in full if key != "inputs"
    )
    report["same_inputs"] = full["inputs"] == reused["inputs"]
    with factory() as session:
        report["reused_products"] = list(
            session.scalars(
                select(CalculationProductReference.product).where(
                    CalculationProductReference.calculation_run_id == reused_id
                )
            )
        )


def _compatibility_fingerprint(session, run_id):
    source = DerivedCompatibility
    rows = list(
        session.scalars(
            select(source)
            .where(source.calculation_run_id == run_id)
            .order_by(source.padron, source.code)
        )
    )
    payload_bytes = session.scalar(
        select(func.sum(func.pg_column_size(source.payload))).where(
            source.calculation_run_id == run_id
        )
    )
    return digest(expanded_payloads(session, rows)), payload_bytes


def _compatibility_comparison(url, batch_id, factory, report):
    with factory() as session:
        old = latest_run(session, "component_compatibility", batch_id)
        if old is None:
            raise RuntimeError("No published compatibility calculation is available")
        old_digest, report["old_compatibility_payload_bytes"] = _compatibility_fingerprint(
            session, old.id
        )
    calculation = calculate_compatibility(url, batch_id)
    with factory() as session:
        new_digest, report["new_compatibility_payload_bytes"] = _compatibility_fingerprint(
            session, calculation.calculation_run_id
        )
    report["compatibility_equivalent"] = old_digest == new_digest


def _verify_reuse(url, factory):
    batch_id, original_id = _baseline(factory)
    report = {
        "started_at": datetime.now(UTC).isoformat(),
        "runs": [],
        "original_run_id": str(original_id),
        "original_products": products(factory, original_id),
    }
    reused_id = _timed_calculations(url, batch_id, factory, report)
    _product_comparison(factory, report, reused_id)
    _compatibility_comparison(url, batch_id, factory, report)
    _write_report(report)
    if not all(report[key] for key in ("equivalent", "same_inputs", "compatibility_equivalent")):
        raise RuntimeError("Verification mismatch; inspect private worker report")
    if set(report["reused_products"]) != EXPECTED_REFERENCES:
        raise RuntimeError("Verification mismatch; inspect private worker report")
    print("Full/reused outputs and compact compatibility match.", flush=True)


def main():
    url = get_settings().database_url
    if not _same_local_copy(url):
        raise RuntimeError("Only allin_analisis on localhost:5434 is supported")
    engine = build_engine(url)
    try:
        with worker_lock(engine) as acquired:
            if not acquired:
                raise RuntimeError("Worker busy; no verification was started")
            OUT.parent.mkdir(parents=True, exist_ok=True)
            _verify_reuse(url, build_session_factory(engine))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
