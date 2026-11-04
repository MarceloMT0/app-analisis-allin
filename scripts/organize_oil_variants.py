"""Review/apply named variants for untouched initial oil declarations; private report only."""

import argparse
import json
from pathlib import Path

from allin_worker.compatibility import organize_seeded_oils
from allin_worker.config import get_worker_settings

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
parser.add_argument("--report", type=Path, required=True)
args = parser.parse_args()
target = args.report.resolve()
if not target.is_relative_to(Path(__file__).resolve().parents[1] / "data/local"):
    raise ValueError("El informe debe permanecer en data/local.")
report = organize_seeded_oils(get_worker_settings().database_url, apply=args.apply)
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps({"variants": len(report["proposals"]), "codes_applied": len(report["applied"])}))
