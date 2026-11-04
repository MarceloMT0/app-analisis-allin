"""Explicit, idempotent oil initialization. Writes only an optional private report."""

import argparse
import json
from pathlib import Path

from allin_worker.compatibility import seed_oils
from allin_worker.config import get_worker_settings

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
parser.add_argument("--report", type=Path)
args = parser.parse_args()
if args.report:
    workspace = Path(__file__).resolve().parents[1]
    target = args.report.resolve()
    if not target.is_relative_to(workspace / "data/local"):
        raise ValueError("El informe debe permanecer en data/local.")
report = seed_oils(get_worker_settings().database_url, apply=args.apply)
if args.report:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print(
    json.dumps(
        {"proposals": len(report["proposals"]), "applied": len(report["applied"])},
        ensure_ascii=False,
    )
)
