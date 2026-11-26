"""Prepare bounded query slices of immutable worker publications."""

import json
from collections import defaultdict
from hashlib import sha256

from allin_core.component_fleet_sheet import (
    build_component_fleet_detail,
    build_component_fleet_index,
)
from sqlalchemy import delete, func, insert, or_, select

from allin_persistence.models import (
    DerivedAnalysisMovement,
    DerivedPreventiveStatus,
    DerivedProjectionSnapshot,
    ImportedVehicle,
)
from allin_persistence.performance_models import CalculationProductReference, PublishedQueryData
from allin_persistence.products import product_run_expression, product_run_id

VERSION = "published-queries-v1"


def identity(component, system):
    return sha256((component.strip().upper() + "\0" + system.strip().upper()).encode()).hexdigest()


def query_product(kind):
    if kind in {"analysis-options", "analysis-components"}:
        return "analysis_queries"
    if kind.startswith("projection-"):
        return "projection_queries"
    if kind.startswith("ficha-small-output"):
        return "insufficient_outputs"
    if kind.startswith("ficha-code-"):
        return "code_usage"
    if kind.startswith("ficha-"):
        return "ficha_queries"
    return None


def projection_query_origin(session, run_id):
    reference = session.get(CalculationProductReference, (run_id, "projection_queries"))
    return reference.source_run_id if reference else product_run_id(session, run_id, "projection")


def published_identity_prefix(session, prefix: str):
    """Match a structural prefix literally across database collations."""
    column = PublishedQueryData.identity
    if session.get_bind().dialect.name == "postgresql":
        return func.starts_with(column, prefix)
    return func.substr(column, 1, len(prefix)) == prefix


def unresolved_projection_need_ids(session, source, horizon):
    prefix = f"{horizon:03}|"
    # The worker owns resolution, including ambiguous components and units.
    # Read only its prepared identities once. NOT IN over wide JSON rows can
    # otherwise be materialized and rescanned once per projected need in PostgreSQL.
    return list(
        session.scalars(
            select(PublishedQueryData.payload["need_id"].as_string()).where(
                PublishedQueryData.calculation_run_id == source,
                PublishedQueryData.kind == "projection-unresolved",
                published_identity_prefix(session, prefix),
            )
        )
    )


def mark_projection_queries(session, run_id, signature):
    session.merge(
        CalculationProductReference(
            calculation_run_id=run_id,
            product="projection_queries",
            source_run_id=run_id,
            signature=signature,
        )
    )


def get_payload(session, run_id, kind, key=""):
    product = query_product(kind)
    if product == "projection_queries":
        origin = projection_query_origin(session, run_id)
    else:
        origin = product_run_id(session, run_id, product) if product else run_id
    row = session.get(PublishedQueryData, (origin, kind, key))
    return row.payload if row else None


def query_rows(run_id, kind):
    product = query_product(kind)
    origin = (
        product_run_expression(
            run_id, product, fallback=product_run_expression(run_id, "projection")
        )
        if product == "projection_queries"
        else product_run_expression(run_id, product)
        if product
        else run_id
    )
    return select(PublishedQueryData).where(
        PublishedQueryData.calculation_run_id == origin,
        PublishedQueryData.kind == kind,
    )


def _ficha(session, run, add):
    sources = []
    component_sources = defaultdict(list)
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
            component_source = {**base, "sheet": {**base["sheet"], "components": [component]}}
            component_sources[key].append(component_source)
            add("ficha-source", key + "|" + padron, component_source)
    for position, item in enumerate(build_component_fleet_index(sources)):
        key = identity(item["component"], item["system"])
        add("ficha-index", f"{position:06}", item)
        detail = build_component_fleet_detail(
            component_sources[key], component=item["component"], system=item["system"]
        )
        add("ficha-detail", key, {k: v for k, v in detail.items() if k != "items"})
        for rank, vehicle in enumerate(detail["items"]):
            add("ficha-detail-row", key + f"|{rank:06}", vehicle)


def _projection_summary(projection, vehicles, demand):
    return {
        **{k: v for k, v in projection.items() if k not in ("vehicles", "demand")},
        "families": sorted({v["family"] for v in vehicles}),
        "upcoming_count": sum(v["within_horizon"] and not v["issues"] for v in vehicles),
        "review_count": sum(bool(v["issues"]) for v in vehicles),
        "demand_count": len(demand),
        "known_cost": sum(v["known_cost"] for v in demand),
        "missing_price_events": sum(v["missing_price_events"] for v in demand),
        "unresolved_code_events": sum(v["unresolved_code_events"] for v in demand),
        "unresolved_count": len(projection.get("unresolved", [])),
    }


def _projection_vehicle_rows(add, vehicles):
    for position, vehicle in enumerate(vehicles):
        padron, lines = vehicle["padron"], vehicle["lines"]
        add(
            "projection-vehicle",
            padron,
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
            add("projection-line", padron + f"|{rank:06}", line)


def _projection_period_rows(add, kind, periods):
    for period, items in periods.items():
        for rank, item in enumerate(items):
            add(kind, f"{int(period):03}|{rank:06}", item)


def _projection(session, run, add):
    snapshot = session.scalar(
        select(DerivedProjectionSnapshot).where(
            DerivedProjectionSnapshot.calculation_run_id
            == product_run_id(session, run.id, "projection"),
            DerivedProjectionSnapshot.horizon_days == 90,
        )
    )
    if snapshot is None:
        return
    projection = snapshot.payload
    vehicles, demand = projection["vehicles"], projection["demand"]
    add("projection-summary", "", _projection_summary(projection, vehicles, demand))
    _projection_vehicle_rows(add, vehicles)
    for need in projection.get("needs", []):
        add("projection-need", need["need_id"], need)
    _projection_period_rows(
        add, "projection-demand", projection.get("demand_periods", {"90": demand})
    )
    _projection_period_rows(add, "projection-unresolved", projection.get("unresolved_periods", {}))


def _analysis_dimension_rows(session, run_id):
    movement = DerivedAnalysisMovement
    dimensions = (movement.family, movement.system, movement.component, movement.padron)
    return session.execute(
        select(*dimensions, func.min(movement.movement_date), func.max(movement.movement_date))
        .where(movement.calculation_run_id == product_run_id(session, run_id, "analysis"))
        .group_by(*dimensions)
    )


def _analysis_options(rows):
    dimensions = {"families": set(), "systems": set(), "components": set(), "padrones": set()}
    component_options = set()
    min_date = max_date = None
    for family, system, component, padron, start, end in rows:
        for key, value in zip(dimensions, (family, system, component, padron), strict=True):
            if value:
                dimensions[key].add(value)
        if component and system:
            component_options.add((component, system))
        if min_date is None:
            min_date, max_date = start, end
        else:
            min_date, max_date = min(min_date, start), max(max_date, end)
    options = {
        **{key: sorted(values) for key, values in dimensions.items()},
        "min_date": min_date.isoformat() if min_date else None,
        "max_date": max_date.isoformat() if max_date else None,
    }
    components = [{"component": c, "system": s} for c, s in sorted(component_options)]
    return options, components


def _analysis(session, run, add):
    options, components = _analysis_options(_analysis_dimension_rows(session, run.id))
    add("analysis-options", "", options)
    add("analysis-components", "", {"items": components})


GROUPS = {"ficha": _ficha, "projection": _projection, "analysis": _analysis}
GROUP_DEPENDENCIES = {
    "analysis": (_analysis_dimension_rows, _analysis_options),
    "projection": (_projection_summary, _projection_vehicle_rows, _projection_period_rows),
}


def prepare_group(session, run, group):
    records = []
    count = 0

    def add(kind, key, payload):
        nonlocal count
        records.append(
            {"calculation_run_id": run.id, "kind": kind, "identity": key, "payload": payload}
        )
        count += 1
        if len(records) == 500:
            session.execute(insert(PublishedQueryData), records)
            records.clear()

    GROUPS[group](session, run, add)
    if records:
        session.execute(insert(PublishedQueryData), records)
    return count


def mark_prepared(session, run):
    session.merge(
        PublishedQueryData(
            calculation_run_id=run.id, kind="ready", identity="", payload={"version": VERSION}
        )
    )


def prepare_publication(session, run):
    """Independent maintenance backfill for previously unprepared publications."""
    if get_payload(session, run.id, "ready") == {"version": VERSION}:
        return False
    kinds = (
        "ficha-vehicle",
        "ficha-source",
        "ficha-index",
        "ficha-detail",
        "ficha-detail-row",
        "projection-summary",
        "projection-vehicle",
        "projection-line",
        "projection-need",
        "projection-demand",
        "projection-unresolved",
        "analysis-options",
        "analysis-components",
    )
    session.execute(
        delete(PublishedQueryData).where(
            PublishedQueryData.calculation_run_id == run.id, PublishedQueryData.kind.in_(kinds)
        )
    )
    for group in GROUPS:
        count = prepare_group(session, run, group)
        if group == "projection" and count:
            mark_projection_queries(session, run.id, VERSION)
    mark_prepared(session, run)
    return True


def ficha_sources(session, run_id, selections):
    """Only requested components, with small fleet metadata retained for filter options."""
    sources = {
        row.identity: {**row.payload, "sheet": {**row.payload["sheet"], "components": []}}
        for row in session.scalars(query_rows(run_id, "ficha-vehicle"))
    }
    prefixes = [
        published_identity_prefix(session, key + "|")
        for key in {identity(component, system) for component, system in selections}
    ]
    if prefixes:
        for row in session.scalars(
            query_rows(run_id, "ficha-source")
            .where(or_(*prefixes))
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
