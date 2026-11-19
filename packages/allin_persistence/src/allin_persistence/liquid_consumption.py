"""Persistence adapter for worker-prepared calendar liquid facts."""

from decimal import Decimal
from functools import cache
from hashlib import sha256
from itertools import batched

from sqlalchemy import insert

from allin_persistence.bulk_publication import copy_table_rows
from allin_persistence.liquid_models import (
    LiquidDailyDistance,
    LiquidDailyQuantity,
    LiquidOutputEvidence,
)
from allin_persistence.performance_models import PublishedQueryData


def liquid_id(key):
    return sha256(key.encode()).hexdigest()


def _fact_rows(run_id, facts, identifier):
    for raw in facts:
        row = {**raw, "calculation_run_id": run_id}
        if "liquid_key" in row:
            row["liquid_id"] = identifier(row.pop("liquid_key"))
        for key in ("quantity", "distance_km"):
            if key in row:
                row[key] = Decimal(str(row[key]))
        yield row


def publish_facts(session, run_id, facts):
    """Caller owns the publication transaction. No independent commit is allowed."""
    postgres = session.get_bind().dialect.name == "postgresql"
    identifier = cache(liquid_id)
    for model, name in (
        (LiquidDailyQuantity, "quantities"),
        (LiquidDailyDistance, "distances"),
        (LiquidOutputEvidence, "evidence"),
    ):
        if not facts[name]:
            continue
        rows = _fact_rows(run_id, facts[name], identifier)
        if postgres:
            table = model.__table__
            copy_table_rows(session, table, tuple(table.columns.keys()), rows)
        else:
            for batch in batched(rows, 1000):
                session.execute(insert(model), list(batch))
    metadata = {
        "coverage_start": facts["coverage_start"].isoformat() if facts["coverage_start"] else None,
        "coverage_end": facts["coverage_end"].isoformat() if facts["coverage_end"] else None,
        "liquids": [
            {
                "id": identifier(key),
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
