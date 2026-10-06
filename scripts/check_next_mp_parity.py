"""Read-only comparison with the Excel generator using exactly the imported plan.

Only next-MP planned changes are compared, not ERP compliance or grease cycles.
No original workbook is opened or written; no operational rows are printed.
"""

import hashlib
import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path

from allin_api.config import get_settings
from allin_persistence import (
    CalculationRun,
    DerivedPreventiveStatus,
    ImportBatch,
    ImportedSourceRow,
    build_engine,
    build_session_factory,
)
from sqlalchemy import select

LEGACY_PATH = Path(__file__).resolve().parents[1] / "legacy/source/crear_ficha_local_v1.py"
FIELDS = ("system", "component", "code", "description", "activity", "quantity", "unit")


def load_reference():
    spec = importlib.util.spec_from_file_location("allin_package_reference", LEGACY_PATH)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def expected_packages(reference, sources, vehicles):
    fleet, preventive = [], []
    for padron, family, mp in vehicles:
        fleet.append([padron, "", "OPERATIVO", family, "", "", "", "", 0, ""])
        row = [""] * 25
        row[0], row[4], row[11] = padron, mp, "Al dia"
        preventive.append(row)
    output = reference.build_preventive_tracking(
        sources,
        fleet,
        {row[0]: row for row in fleet},
        {},
        preventive,
        net_outputs=[],
        eventos=[],
        params={},
    )
    expected = defaultdict(list)
    for row in output["Seguimiento Padron"][1]:
        # Excel's stable plan projection is columns SISTEMA through UNIDAD.
        values = list(row[9:16])
        if values[5] == "":
            values[5] = None
        expected[row[0]].append(tuple(values))
    return expected


def main():
    engine = build_engine(get_settings().database_url)
    try:
        with build_session_factory(engine)() as session:
            batch = session.scalar(
                select(ImportBatch)
                .where(ImportBatch.status == "published")
                .order_by(ImportBatch.published_at.desc())
                .limit(1)
            )
            run = session.scalar(
                select(CalculationRun)
                .where(CalculationRun.batch_id == batch.id, CalculationRun.status == "published")
                .order_by(CalculationRun.published_at.desc())
                .limit(1)
            )
            rows = list(
                session.scalars(
                    select(DerivedPreventiveStatus)
                    .where(DerivedPreventiveStatus.calculation_run_id == run.id)
                    .order_by(DerivedPreventiveStatus.padron)
                )
            )
            sources = {}
            for alias in ("PlanComponentes", "Maestro", "PlanSecuencia"):
                sources[alias] = list(
                    session.scalars(
                        select(ImportedSourceRow.payload)
                        .where(
                            ImportedSourceRow.batch_id == batch.id,
                            ImportedSourceRow.source_alias == alias,
                        )
                        .order_by(ImportedSourceRow.source_row_number)
                    )
                )
            reference = load_reference()
            expected = expected_packages(
                reference,
                sources,
                [(row.padron, row.family, row.next_maintenance_type) for row in rows],
            )
            mismatches = missing = item_count = task_count = pending_count = 0
            for row in rows:
                package = row.next_maintenance_package
                if package is None:
                    missing += 1
                    continue
                actual = [tuple(item[field] for field in FIELDS) for item in package["changes"]]
                item_count += len(actual)
                task_count += len(package["tasks"])
                pending_count += len(package["pending"])
                mismatches += actual != expected[row.padron]
            report = {
                "batch_key": batch.batch_key,
                "calculation_id": str(run.id),
                "legacy_sha256": hashlib.sha256(LEGACY_PATH.read_bytes()).hexdigest(),
                "vehicles": len(rows),
                "planned_changes": item_count,
                "additional_plan_tasks": task_count,
                "pending_plan_codes": pending_count,
                "missing_packages": missing,
                "different_packages": mismatches,
                "fields_compared": list(FIELDS),
            }
            print(json.dumps(report, indent=2))
            if missing or mismatches:
                raise SystemExit(1)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
