"""Disk reserves for office work and maintenance, with a daily growth forecast."""

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from allin_persistence import ImportBatch
from allin_persistence.publications import latest_batch_statement
from sqlalchemy import text

GIB = 1024**3
OPERATIONAL_RESERVE = 16 * GIB


def _valid_sample(sample):
    return (
        isinstance(sample, dict)
        and isinstance(sample.get("at"), str)
        and isinstance(sample.get("batch"), str)
        and type(sample.get("bytes")) is int
        and sample["bytes"] >= 0
    )


def _read_samples(report_path):
    try:
        previous = json.loads(report_path.read_text("utf-8"))
    except (OSError, ValueError):
        return []
    samples = previous.get("samples") if isinstance(previous, dict) else None
    if not isinstance(samples, list):
        return []
    return [sample for sample in samples if _valid_sample(sample)]


def check_capacity(db, shared: Path, *, operational: bool = False) -> bool:
    shared.mkdir(parents=True, exist_ok=True)
    report_path = shared / "capacity.json"
    samples = _read_samples(report_path)
    postgres = db.bind.dialect.name == "postgresql"
    size = db.scalar(text("SELECT pg_database_size(current_database())")) if postgres else 0
    batch = db.scalar(latest_batch_statement().with_only_columns(ImportBatch.id))
    if not samples or samples[-1]["batch"] != str(batch):
        samples.append({"at": datetime.now(UTC).isoformat(), "batch": str(batch), "bytes": size})
    samples = samples[-91:]
    growth = max(0, samples[-1]["bytes"] - samples[-2]["bytes"]) if len(samples) > 1 else None
    free = shutil.disk_usage(shared).free
    reserve = OPERATIONAL_RESERVE if operational else max(OPERATIONAL_RESERVE, size * 2 + 8 * GIB)
    report = {
        "checked_at": datetime.now(UTC).isoformat(),
        "database_bytes": size,
        "free_bytes": free,
        "required_reserve_bytes": reserve,
        "ingestion_allowed": free >= reserve,
        "samples": samples,
        "last_measured_publication_growth_bytes": growth,
        "database_forecast_90_days_bytes": size + growth * 90 if growth is not None else None,
        "forecast_basis": "one measured complete publication per day; not retention cleanup",
    }
    pending = report_path.with_suffix(".pending")
    pending.write_text(json.dumps(report, indent=2), "utf-8")
    pending.replace(report_path)
    return report["ingestion_allowed"]
