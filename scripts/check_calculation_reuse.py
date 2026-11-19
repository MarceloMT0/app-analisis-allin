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
    CalculationRun,
    DerivedAnalysisMovement,
    DerivedCompatibility,
    DerivedHistoricalLifeInterval,
    DerivedHistoricalLifeSnapshot,
    DerivedPreventiveStatus,
    DerivedProjectionSnapshot,
    DerivedRepeatedOutputCase,
    ImportBatch,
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
from allin_worker.calculate_preventivos import calculate_preventivos
from allin_worker.compatibility import calculate_compatibility
from sqlalchemy import func, select, text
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
            rows = [
                dict(row)
                for row in session.execute(
                    select(*columns).where(model.calculation_run_id == origin)
                ).mappings()
            ]
            keys = sorted(digest(row) for row in rows)
            result[name] = {
                "count": len(rows),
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


def main():
    import logging

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    url = get_settings().database_url
    parsed = make_url(url)
    if (
        parsed.host not in {"localhost", "127.0.0.1"}
        or parsed.port != 5434
        or parsed.database != "allin_analisis"
    ):
        raise RuntimeError("Only allin_analisis on localhost:5434 is supported")
    engine = build_engine(url)
    factory = build_session_factory(engine)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    report = {"started_at": datetime.now(UTC).isoformat(), "runs": []}
    try:
        with engine.connect() as guard:
            if not guard.scalar(text("SELECT pg_try_advisory_lock(856710321)")):
                raise RuntimeError("Worker busy; no verification was started")
            try:
                with factory() as session:
                    if session.scalar(
                        select(RecalculationJob.id)
                        .where(RecalculationJob.status.in_(["pending", "running"]))
                        .limit(1)
                    ):
                        raise RuntimeError(
                            "Pending operational jobs; finish them before this verification"
                        )
                    batch = session.scalar(
                        select(ImportBatch)
                        .where(ImportBatch.status == "published")
                        .order_by(ImportBatch.published_at.desc())
                        .limit(1)
                    )
                    original = session.scalar(
                        select(CalculationRun)
                        .where(
                            CalculationRun.batch_id == batch.id,
                            CalculationRun.calculation_type == "preventive_status",
                            CalculationRun.status == "published",
                        )
                        .order_by(CalculationRun.published_at.desc())
                        .limit(1)
                    )
                    report["original_run_id"] = str(original.id)
                    report["original_products"] = products(factory, original.id)
                for label, forced in (("full", True), ("reused", False)):
                    print("Starting", label, "calculation", flush=True)
                    start = perf_counter()
                    calculation = calculate_preventivos(url, batch.id, force_full=forced)
                    entry = {
                        "label": label,
                        "run_id": str(calculation.calculation_run_id),
                        "seconds": perf_counter() - start,
                        "products": products(factory, calculation.calculation_run_id),
                    }
                    report["runs"].append(entry)
                    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
                    print(label, round(entry["seconds"], 2), "seconds", flush=True)
                full, reused = report["runs"]
                report["equivalent"] = all(
                    full["products"][key]["digest"] == reused["products"][key]["digest"]
                    for key in full["products"]
                    if key != "inputs"
                )
                report["same_inputs"] = full["products"]["inputs"] == reused["products"]["inputs"]
                with factory() as session:
                    refs = list(
                        session.scalars(
                            select(CalculationProductReference).where(
                                CalculationProductReference.calculation_run_id
                                == calculation.calculation_run_id
                            )
                        )
                    )
                    report["reused_products"] = [r.product for r in refs]
                    old = session.scalar(
                        select(CalculationRun)
                        .where(
                            CalculationRun.batch_id == batch.id,
                            CalculationRun.calculation_type == "component_compatibility",
                            CalculationRun.status == "published",
                        )
                        .order_by(CalculationRun.published_at.desc())
                        .limit(1)
                    )
                    old_payloads = list(
                        session.scalars(
                            select(DerivedCompatibility)
                            .where(DerivedCompatibility.calculation_run_id == old.id)
                            .order_by(DerivedCompatibility.padron, DerivedCompatibility.code)
                        )
                    )
                    old_digest = digest(expanded_payloads(session, old_payloads))
                    report["old_compatibility_payload_bytes"] = session.scalar(
                        select(func.sum(func.pg_column_size(DerivedCompatibility.payload))).where(
                            DerivedCompatibility.calculation_run_id == old.id
                        )
                    )
                compatibility = calculate_compatibility(url, batch.id)
                with factory() as session:
                    rows = list(
                        session.scalars(
                            select(DerivedCompatibility)
                            .where(
                                DerivedCompatibility.calculation_run_id
                                == compatibility.calculation_run_id
                            )
                            .order_by(DerivedCompatibility.padron, DerivedCompatibility.code)
                        )
                    )
                    report["compatibility_equivalent"] = old_digest == digest(
                        expanded_payloads(session, rows)
                    )
                    report["new_compatibility_payload_bytes"] = session.scalar(
                        select(func.sum(func.pg_column_size(DerivedCompatibility.payload))).where(
                            DerivedCompatibility.calculation_run_id
                            == compatibility.calculation_run_id
                        )
                    )
                OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
                if (
                    not report["equivalent"]
                    or not report["same_inputs"]
                    or not report["compatibility_equivalent"]
                    or {r.product for r in refs}
                    != {
                        "analysis",
                        "code_usage",
                        "historical",
                        "historical_demand",
                        "insufficient_outputs",
                        "liquid_consumption",
                        "projection",
                        "repeated",
                    }
                ):
                    raise RuntimeError("Verification mismatch; inspect private worker report")
                print("Full/reused outputs and compact compatibility match.", flush=True)
            finally:
                guard.execute(text("SELECT pg_advisory_unlock(856710321)"))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
