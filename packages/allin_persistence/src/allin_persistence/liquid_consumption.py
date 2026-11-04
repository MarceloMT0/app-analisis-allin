"""Persistence adapter for worker-prepared calendar liquid facts."""

from decimal import Decimal
from hashlib import sha256

from sqlalchemy import insert

from allin_persistence.liquid_models import (
    LiquidDailyDistance,
    LiquidDailyQuantity,
    LiquidOutputEvidence,
)
from allin_persistence.performance_models import PublishedQueryData


def liquid_id(key):
    return sha256(key.encode()).hexdigest()


def publish_facts(session, run_id, facts):
    """Caller owns the publication transaction. No independent commit is allowed."""
    for model, name in (
        (LiquidDailyQuantity, "quantities"),
        (LiquidDailyDistance, "distances"),
        (LiquidOutputEvidence, "evidence"),
    ):
        for start in range(0, len(facts[name]), 1000):
            rows = []
            for raw in facts[name][start : start + 1000]:
                row = {**raw, "calculation_run_id": run_id}
                if "liquid_key" in row:
                    row["liquid_id"] = liquid_id(row.pop("liquid_key"))
                for key in ("quantity", "distance_km"):
                    if key in row:
                        row[key] = Decimal(str(row[key]))
                rows.append(row)
            session.execute(insert(model), rows)
    metadata = {
        "coverage_start": facts["coverage_start"].isoformat() if facts["coverage_start"] else None,
        "coverage_end": facts["coverage_end"].isoformat() if facts["coverage_end"] else None,
        "liquids": [
            {
                "id": liquid_id(key),
                **value,
                "vehicles": list(value["vehicles"].values()),
                "units": sorted(
                    {unit for v in value["vehicles"].values() for unit in v["units"] if unit}
                ),
            }
            for key, value in sorted(facts["liquids"].items())
        ],
    }
    session.add(
        PublishedQueryData(
            calculation_run_id=run_id,
            kind="liquid-consumption-ready",
            identity="",
            payload=metadata,
        )
    )
    return metadata
