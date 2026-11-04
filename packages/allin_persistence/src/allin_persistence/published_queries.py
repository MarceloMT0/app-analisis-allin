"""Prepare bounded query slices of immutable worker publications."""

import json
from hashlib import sha256

from allin_core.component_fleet_sheet import (
    build_component_fleet_detail,
    build_component_fleet_index,
)
from sqlalchemy import and_, delete, insert, or_, select

from allin_persistence.models import (
    DerivedAnalysisMovement,
    DerivedPreventiveStatus,
    DerivedProjectionSnapshot,
    ImportedVehicle,
)
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.products import product_run_expression, product_run_id

VERSION = "published-queries-v1"


def identity(component, system):
    return sha256((component.strip().upper() + "\0" + system.strip().upper()).encode()).hexdigest()


def get_payload(session, run_id, kind, key=""):
    row = session.get(PublishedQueryData, (run_id, kind, key))
    if row is None and kind.startswith("projection-"):
        source = product_run_id(session, run_id, "projection")
        if source != run_id:
            row = session.get(PublishedQueryData, (source, kind, key))
    return row.payload if row else None


def query_rows(run_id, kind):
    return select(PublishedQueryData).where(
        PublishedQueryData.calculation_run_id
        == (
            product_run_expression(run_id, "projection")
            if kind.startswith("projection-")
            else run_id
        ),
        PublishedQueryData.kind == kind,
    )


def prepare_publication(session, run):
    """Independent backfill or part of the worker's atomic publication transaction."""
    if get_payload(session, run.id, "ready") == {"version": VERSION}:
        return False
    records = []

    def add(kind, key, payload):
        records.append(
            {"calculation_run_id": run.id, "kind": kind, "identity": key, "payload": payload}
        )

    sources = []
    for padron, plate, family, operational_status, sheet in session.execute(
        select(
            ImportedVehicle.padron,
            ImportedVehicle.plate,
            ImportedVehicle.family,
            ImportedVehicle.operational_status,
            DerivedPreventiveStatus.vehicle_component_sheet,
        )
        .join(
            DerivedPreventiveStatus,
            (DerivedPreventiveStatus.padron == ImportedVehicle.padron)
            & (DerivedPreventiveStatus.calculation_run_id == run.id),
        )
        .where(ImportedVehicle.batch_id == run.batch_id)
        .order_by(ImportedVehicle.padron)
    ):
        if not sheet:
            continue
        source = {
            "padron": padron,
            "plate": plate,
            "family": family,
            "operational_status": operational_status,
            "sheet": sheet,
        }
        sources.append(source)
        base = {**source, "sheet": {k: v for k, v in sheet.items() if k != "components"}}
        add("ficha-vehicle", padron, base)
        for component in sheet.get("components", []):
            key = identity(component["component"], component.get("system", ""))
            add(
                "ficha-source",
                key + "|" + padron,
                {**base, "sheet": {**base["sheet"], "components": [component]}},
            )
    for position, item in enumerate(build_component_fleet_index(sources)):
        key = identity(item["component"], item["system"])
        add("ficha-index", f"{position:06}", item)
        detail = build_component_fleet_detail(
            sources, component=item["component"], system=item["system"]
        )
        add("ficha-detail", key, {k: v for k, v in detail.items() if k != "items"})
        for rank, vehicle in enumerate(detail["items"]):
            add("ficha-detail-row", key + f"|{rank:06}", vehicle)
    snapshot = session.scalar(
        select(DerivedProjectionSnapshot).where(
            DerivedProjectionSnapshot.calculation_run_id == run.id,
            DerivedProjectionSnapshot.horizon_days == 90,
        )
    )
    if snapshot and product_run_id(session, run.id, "projection") == run.id:
        projection = snapshot.payload
        vehicles, demand = projection["vehicles"], projection["demand"]
        add(
            "projection-summary",
            "",
            {
                **{k: v for k, v in projection.items() if k not in ("vehicles", "demand")},
                "families": sorted({v["family"] for v in vehicles}),
                "upcoming_count": sum(v["within_horizon"] and not v["issues"] for v in vehicles),
                "review_count": sum(bool(v["issues"]) for v in vehicles),
                "demand_count": len(demand),
                "known_cost": sum(v["known_cost"] for v in demand),
                "missing_price_events": sum(v["missing_price_events"] for v in demand),
                "unresolved_code_events": sum(v["unresolved_code_events"] for v in demand),
            },
        )
        for position, vehicle in enumerate(vehicles):
            lines = vehicle["lines"]
            add(
                "projection-vehicle",
                vehicle["padron"],
                {
                    **{k: v for k, v in vehicle.items() if k != "lines"},
                    "line_count": len(lines),
                    "position": position,
                    "view": "review"
                    if vehicle["issues"]
                    else "upcoming"
                    if vehicle["within_horizon"]
                    else "outside",
                },
            )
            for rank, line in enumerate(lines):
                add("projection-line", vehicle["padron"] + f"|{rank:06}", line)
        for rank, item in enumerate(demand):
            add("projection-demand", f"{rank:06}", item)
    dimensions = {"family": set(), "system": set(), "component": set(), "padron": set()}
    component_options = set()
    min_date = max_date = None
    for family, system, component, padron, movement_date in session.execute(
        select(
            DerivedAnalysisMovement.family,
            DerivedAnalysisMovement.system,
            DerivedAnalysisMovement.component,
            DerivedAnalysisMovement.padron,
            DerivedAnalysisMovement.movement_date,
        )
        .where(
            DerivedAnalysisMovement.calculation_run_id
            == product_run_id(session, run.id, "analysis")
        )
        .distinct()
    ):
        for key, value in zip(dimensions, (family, system, component, padron), strict=True):
            if value:
                dimensions[key].add(value)
        if component and system:
            component_options.add((component, system))
        if movement_date:
            min_date = min(min_date, movement_date) if min_date else movement_date
            max_date = max(max_date, movement_date) if max_date else movement_date
    add(
        "analysis-options",
        "",
        {
            "families": sorted(dimensions["family"]),
            "systems": sorted(dimensions["system"]),
            "components": sorted(dimensions["component"]),
            "padrones": sorted(dimensions["padron"]),
            "min_date": min_date.isoformat() if min_date else None,
            "max_date": max_date.isoformat() if max_date else None,
        },
    )
    add(
        "analysis-components",
        "",
        {"items": [{"component": c, "system": s} for c, s in sorted(component_options)]},
    )
    add("ready", "", {"version": VERSION})
    session.execute(
        delete(PublishedQueryData).where(
            PublishedQueryData.calculation_run_id == run.id,
            PublishedQueryData.kind.not_in(
                (
                    "ficha-small-output",
                    "ficha-small-outputs-ready",
                    "ficha-code-use",
                    "ficha-code-options",
                    "ficha-code-usage-ready",
                    "liquid-consumption-ready",
                )
            ),
        )
    )
    for start in range(0, len(records), 500):
        session.execute(insert(PublishedQueryData), records[start : start + 500])
    return True


def ficha_sources(session, run_id, selections):
    """Only requested components, with small fleet metadata retained for filter options."""
    sources = {
        row.identity: {**row.payload, "sheet": {**row.payload["sheet"], "components": []}}
        for row in session.scalars(query_rows(run_id, "ficha-vehicle"))
    }
    ranges = [
        and_(PublishedQueryData.identity >= key + "|", PublishedQueryData.identity < key + "~")
        for key in {identity(component, system) for component, system in selections}
    ]
    if ranges:
        for row in session.scalars(
            query_rows(run_id, "ficha-source")
            .where(or_(*ranges))
            .order_by(PublishedQueryData.identity)
        ):
            sources[row.payload["padron"]]["sheet"]["components"].extend(
                row.payload["sheet"]["components"]
            )
    return list(sources.values())


def prepare_insufficient_outputs(session, run, outputs):
    """Publish rejected ERP groups from the captured calculation inputs.

    Independent of generic backfills: old publications must never acquire
    evidence evaluated against today's minimums or classifications.
    """
    if get_payload(session, run.id, "ficha-small-outputs-ready"):
        return False
    records = []
    seen = set()
    ordered = sorted(
        outputs,
        key=lambda row: (
            row["date"],
            row["work_order"],
            row["code"],
            row["description"],
            row["minimum_quantity"],
            row["component"],
            row["system"],
            row["padron"],
        ),
        reverse=True,
    )
    for rank, row in enumerate(ordered):
        fingerprint = json.dumps(row, sort_keys=True, ensure_ascii=False)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        records.append(
            {
                "calculation_run_id": run.id,
                "kind": "ficha-small-output",
                "identity": identity(row["component"], row["system"])
                + "|"
                + row["padron"]
                + f"|{rank:09}",
                "payload": row,
            }
        )
    records.append(
        {
            "calculation_run_id": run.id,
            "kind": "ficha-small-outputs-ready",
            "identity": "",
            "payload": {"version": "insufficient-outputs-v1"},
        }
    )
    for start in range(0, len(records), 500):
        session.execute(insert(PublishedQueryData), records[start : start + 500])
    return True


def code_usage_identity(component, system, code, padron):
    return identity(component, system) + "|" + sha256(code.encode()).hexdigest() + "|" + padron


def prepare_code_usages(session, run, usages, vehicle_sheets):
    """Exact-code slices from the same captured context as the vehicle sheets."""
    from allin_core.component_code_usage import CODE_USAGE_VERSION

    if get_payload(session, run.id, "ficha-code-usage-ready"):
        return False
    options = {}
    records = []
    for sheet in vehicle_sheets.values():
        for item in sheet.get("components", []):
            key = identity(item["component"], item["system"])
            codes = options.setdefault(key, set())
            codes.update(item.get("catalog_codes", []))
            codes.update(item.get("plan_codes", []))
            codes.update(item.get("last_codes", []))
    for usage in usages:
        options.setdefault(identity(usage["component"], usage["system"]), set()).add(usage["code"])
        records.append(
            {
                "calculation_run_id": run.id,
                "kind": "ficha-code-use",
                "identity": code_usage_identity(
                    usage["component"], usage["system"], usage["code"], usage["padron"]
                ),
                "payload": {k: v for k, v in usage.items() if k not in {"component", "system"}},
            }
        )
    records.extend(
        {
            "calculation_run_id": run.id,
            "kind": "ficha-code-options",
            "identity": key,
            "payload": {"codes": sorted(code for code in codes if code)},
        }
        for key, codes in options.items()
    )
    records.append(
        {
            "calculation_run_id": run.id,
            "kind": "ficha-code-usage-ready",
            "identity": "",
            "payload": {"version": CODE_USAGE_VERSION},
        }
    )
    for start in range(0, len(records), 500):
        session.execute(insert(PublishedQueryData), records[start : start + 500])
    return True
