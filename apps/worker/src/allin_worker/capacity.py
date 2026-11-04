"""Conservative publication/backup reserve and measured daily growth forecast."""

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from allin_persistence import ImportBatch
from sqlalchemy import select, text


def check_capacity(db, shared: Path) -> bool:
    shared.mkdir(parents=True, exist_ok=True)
    report_path = shared / "capacity.json"
    try:
        previous = json.loads(report_path.read_text("utf-8"))
    except (OSError, ValueError):
        previous = {}
    postgres = db.bind.dialect.name == "postgresql"
    size = db.scalar(text("SELECT pg_database_size(current_database())")) if postgres else 0
    batch = db.scalar(
        select(ImportBatch.id)
        .where(ImportBatch.status == "published")
        .order_by(ImportBatch.published_at.desc())
        .limit(1)
    )
    samples = previous.get("samples", [])
    if not samples or samples[-1]["batch"] != str(batch):
        samples.append({"at": datetime.now(UTC).isoformat(), "batch": str(batch), "bytes": size})
    samples = samples[-91:]
    growth = max(0, samples[-1]["bytes"] - samples[-2]["bytes"]) if len(samples) > 1 else None
    free = shutil.disk_usage(shared).free
    reserve = max(16 * 1024**3, size * 2 + 8 * 1024**3)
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
