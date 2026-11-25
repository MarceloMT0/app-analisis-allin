"""Prepare stock coverage separately from the expensive preventive calculation."""

import ast
import hashlib
import json
import logging
from datetime import UTC, date, datetime, timedelta
from time import perf_counter
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from allin_core.sites import MISSING_SITE, SITE_WAREHOUSES, site_options
from allin_core.stock import (
    VERSION,
    build_scope,
    compatible_alternatives,
    location_matches,
    normalize_positions,
    prepare_scope_demand,
    scope_complete,
    scope_need_buses,
)
from allin_persistence import CalculationRun, DerivedAnalysisMovement, RecalculationJob
from allin_persistence.job_queue import complete_job
from allin_persistence.office_models import SourceCapture, StockRow, StockSnapshot
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CalculationProductReference,
    PublishedQueryData,
)
from allin_persistence.products import product_run_id
from allin_persistence.published_queries import projection_query_origin
from allin_persistence.stock import content_digest, coverage_signature, stock_origin
from pydantic import BaseModel
from sqlalchemy import insert, select, text


class StockCalculationResult(BaseModel):
    calculation_run_id: UUID
    status: Literal["published", "reused"]


def catalog_snapshot(values):
    result = {}
    fields = {"effective_component", "effective_system", "status", "is_active"}
    for code, value in values.items():
        if isinstance(value, dict):
            result[code] = value
        elif isinstance(value, str):
            # Older input snapshots serialized the dataclass representation. Parse
            # literal keyword values only, never execute a constructor or eval text.
            node = ast.parse(value, mode="eval").body
            if (
                not isinstance(node, ast.Call)
                or not isinstance(node.func, ast.Name)
                or node.func.id != "ComponentCatalogItem"
            ):
                raise ValueError("Catálogo congelado no reconocible.")
            result[code] = {
                kw.arg: ast.literal_eval(kw.value) for kw in node.keywords if kw.arg in fields
            }
    return result


def fact_origin(session, run_id, product):
    return (
        projection_query_origin(session, run_id)
        if product == "projection"
        else product_run_id(session, run_id, product)
    )


def facts(session, run_id, product, kind):
    return list(
        session.scalars(
            select(PublishedQueryData.payload)
            .where(
                PublishedQueryData.calculation_run_id == fact_origin(session, run_id, product),
                PublishedQueryData.kind == kind,
            )
            .order_by(PublishedQueryData.identity)
        )
    )


def scope_key(warehouse, sector):
    return hashlib.sha256(json.dumps([warehouse, sector], ensure_ascii=False).encode()).hexdigest()[
        :24
    ]


def recent_codes(session, analysis_id, cutoff):
    if (
        session.scalar(
            select(DerivedAnalysisMovement.id)
            .where(DerivedAnalysisMovement.calculation_run_id == analysis_id)
            .limit(1)
        )
        is None
    ):
        return None
    return set(
        session.scalars(
            select(DerivedAnalysisMovement.code)
            .where(
                DerivedAnalysisMovement.calculation_run_id == analysis_id,
                DerivedAnalysisMovement.movement_date > cutoff - timedelta(days=90),
                DerivedAnalysisMovement.movement_date <= cutoff,
            )
            .distinct()
        )
    )


def coverage_selection(selection):
    catalog = catalog_snapshot(selection["catalog"])
    return {
        "catalog": {
            code: {
                key: item.get(key)
                for key in (
                    "effective_component",
                    "effective_system",
                    "is_active",
                    "status",
                )
            }
            for code, item in catalog.items()
        },
        "policies": {
            row["code"]: {
                key: row.get(key)
                for key in (
                    "component",
                    "system",
                    "active",
                    "alternatives",
                    "exclusions",
                )
            }
            for row in selection["policies"]
        },
        "profiles": {
            padron: {
                key: (field.get("state"), field.get("value_id"))
                for key, field in profile.get("fields", {}).items()
            }
            for padron, profile in selection["technical_profiles"].items()
        },
    }


def publish_coverage_inputs(
    session,
    run,
    cutoff,
    selection,
    *,
    movements=None,
    projection=None,
    historical=None,
):
    parts = {}
    for product in ("analysis", "projection", "historical_demand"):
        origin = fact_origin(session, run.id, product)
        key = (origin, "stock-input-product", product)
        part = session.get(PublishedQueryData, key)
        if part is None:
            if product == "analysis":
                if movements is None:
                    recent = recent_codes(session, origin, cutoff)
                else:
                    start = cutoff - timedelta(days=90)
                    recent = (
                        {m.code for m in movements if start < m.movement_date <= cutoff}
                        if movements
                        else None
                    )
                value = sorted(recent) if recent is not None else None
            elif product == "projection":
                value = (
                    sorted(projection["needs"], key=lambda row: row["need_id"])
                    if projection is not None
                    else facts(session, origin, product, "projection-need")
                )
            else:
                if historical is not None:
                    ready, rows = True, historical["rows"]
                else:
                    ready = bool(facts(session, origin, product, "historical-demand-ready"))
                    rows = facts(session, origin, product, "historical-demand-row")
                value = [ready, [row for row in rows if row.get("kind") == "need"]]
            part = PublishedQueryData(
                calculation_run_id=origin,
                kind="stock-input-product",
                identity=product,
                payload={"digest": content_digest(value)},
            )
            session.add(part)
        parts[product] = part.payload["digest"]
    session.add(
        PublishedQueryData(
            calculation_run_id=run.id,
            kind="stock-coverage-inputs",
            identity="",
            payload={
                "cutoff": cutoff.isoformat(),
                "products": parts,
                "selection": content_digest(coverage_selection(selection)),
            },
        )
    )


def prepare_stock(session, snapshot_id, preventive_id):
    signature = coverage_signature(session, snapshot_id, preventive_id)
    if session.get_bind().dialect.name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:signature, 0))"),
            {"signature": signature},
        )
    existing = session.execute(
        select(CalculationRun, CalculationInputSnapshot.payload)
        .join(CalculationInputSnapshot)
        .where(
            CalculationRun.calculation_type == "stock_coverage",
            CalculationRun.status == "published",
            CalculationRun.published_at.is_not(None),
            CalculationInputSnapshot.signature == signature,
        )
        .order_by(CalculationRun.published_at, CalculationRun.id)
    ).all()
    for run, payload in existing:
        if payload.get("preventive_calculation_id") == str(preventive_id):
            return run.id
    stock = session.get(StockSnapshot, snapshot_id)
    preventive = session.get(CalculationRun, preventive_id)
    if (
        not stock
        or not preventive
        or preventive.status != "published"
        or preventive.published_at is None
        or preventive.calculation_type != "preventive_status"
    ):
        raise ValueError("Las fuentes fijadas de stock y demanda no están disponibles.")
    if existing:
        materialized, payload = existing[0]
        association = CalculationRun(
            batch_id=preventive.batch_id,
            calculation_type="stock_coverage",
            status="published",
            rules_version=VERSION,
            operations_cutoff_at=preventive.operations_cutoff_at,
            published_at=datetime.now(UTC),
            row_count=materialized.row_count,
        )
        session.add(association)
        session.flush()
        metadata = {**payload, "preventive_calculation_id": str(preventive_id)}
        session.add_all(
            (
                CalculationInputSnapshot(
                    calculation_run_id=association.id, signature=signature, payload=metadata
                ),
                CalculationProductReference(
                    calculation_run_id=association.id,
                    product="stock_coverage",
                    source_run_id=stock_origin(session, materialized.id),
                    signature=signature,
                ),
                PublishedQueryData(
                    calculation_run_id=association.id,
                    kind="stock-ready",
                    identity="",
                    payload=metadata,
                ),
            )
        )
        return association.id
    source = session.get(CalculationInputSnapshot, preventive_id)
    if not source or "projection_selection_inputs" not in source.payload:
        raise ValueError(
            "Actualiza la demanda: esta publicación no conserva los datos de selección."
        )
    inputs = source.payload["projection_selection_inputs"]
    catalog = catalog_snapshot(inputs["catalog"])
    capture = session.get(SourceCapture, stock.capture_id)
    scope = capture.manifest.get("evidence", {}).get("scope", {"kind": "partial"})
    cutoff = date.fromisoformat(source.payload["preventive_cutoff"]["effective_date"])
    raw = [
        dict(row_number=r.row_number, quantity=r.quantity, payload=r.payload)
        for r in session.scalars(
            select(StockRow)
            .where(StockRow.snapshot_id == snapshot_id)
            .order_by(StockRow.row_number)
        )
    ]
    positions = normalize_positions(raw, catalog)
    historical = [
        r
        for r in facts(session, preventive_id, "historical_demand", "historical-demand-row")
        if r.get("kind") == "need"
    ]
    projection = facts(session, preventive_id, "projection", "projection-need")
    history_ready = bool(
        facts(session, preventive_id, "historical_demand", "historical-demand-ready")
    )
    recent = recent_codes(session, product_run_id(session, preventive_id, "analysis"), cutoff)
    locations = (
        {("", "")}
        | {(p["warehouse"], "") for p in positions if p["warehouse"]}
        | {(p["warehouse"], p["sector"]) for p in positions if p["warehouse"] and p["sector"]}
    )
    if scope.get("warehouse"):
        locations.add((scope["warehouse"], ""))
    run = CalculationRun(
        batch_id=preventive.batch_id,
        calculation_type="stock_coverage",
        status="calculating",
        rules_version=VERSION,
        operations_cutoff_at=preventive.operations_cutoff_at,
    )
    session.add(run)
    session.flush()
    locations.update(("@site:" + site, "") for site in [*SITE_WAREHOUSES, MISSING_SITE])
    metadata = {
        "warehouse_sites": SITE_WAREHOUSES,
        "sites": [
            {
                **item,
                "label": "Sin sede asignada" if item["value"] == MISSING_SITE else item["label"],
            }
            for item in site_options([*SITE_WAREHOUSES, MISSING_SITE])
        ],
        "stock_snapshot_id": str(snapshot_id),
        "preventive_calculation_id": str(preventive_id),
        "captured_at": stock.captured_at.isoformat(),
        "cutoff": str(cutoff),
        "scope": scope,
        "different_dates": stock.captured_at.replace(tzinfo=stock.captured_at.tzinfo or UTC)
        .astimezone(ZoneInfo(capture.manifest.get("evidence", {}).get("timezone", "America/Lima")))
        .date()
        != cutoff,
        "history_available": history_ready,
        "families": sorted(
            {n.get("family", "") for n in historical + projection if n.get("family")}
        ),
        "row_count": stock.row_count,
        "warehouses": sorted({w for w, _ in locations if w and not w.startswith("@site:")}),
        "sectors": {
            w: sorted({p["sector"] for p in positions if p["warehouse"] == w and p["sector"]})
            for w, _ in locations
            if w and not w.startswith("@site:")
        },
        "components": sorted(
            {(p["component"], p["system"]) for p in positions if p["component"]}
            | {
                (n.get("component", ""), n.get("system", ""))
                for n in historical
                if n.get("component")
            }
        ),
    }
    session.add(
        CalculationInputSnapshot(calculation_run_id=run.id, signature=signature, payload=metadata)
    )
    buffer = []
    count = 0
    compatibility_cache = {}

    def add(kind, identity, payload):
        nonlocal count
        buffer.append(
            dict(calculation_run_id=run.id, kind=kind, identity=identity, payload=payload)
        )
        count += 1
        if len(buffer) >= 500:
            session.execute(insert(PublishedQueryData), buffer)
            buffer.clear()

    for p in positions:
        add("stock-position", f"{p['row_number']:09}", p)
    for horizon in (30, 60, 90):
        needs = [n for n in historical if n["horizon"] == horizon]
        # Historic products missing in old publications retain the known MP and
        # explicitly flag the unknown additional demand. Never silently omit MP.
        represented = {need for n in needs for need in n.get("preventive_needs", [])}
        for p in projection:
            if (
                p.get("projected_date", "9999") > str(cutoff + timedelta(days=horizon))
                or p["need_id"] in represented
            ):
                continue
            needs.append(
                {
                    **p,
                    "horizon": horizon,
                    "origin": p.get("selection_origin"),
                    "maintenance": p.get("maintenance_type"),
                    "preventive_quantity": p.get("quantity"),
                    "additional_quantity": None,
                    "total_quantity": p.get("quantity"),
                    "unit_price": (
                        str(p["estimated_cost"] / p["quantity"])
                        if p.get("estimated_cost") is not None and p.get("quantity")
                        else None
                    ),
                    "reason": "Demanda histórica adicional no disponible para esta necesidad.",
                }
            )
        for i, need in enumerate(needs):
            add("stock-need", f"{horizon:03}|{i:09}", need)
        demand = prepare_scope_demand(needs)
        global_review = demand[1]
        for i, row in enumerate(global_review):
            add("stock-review-global", f"{horizon:03}|{i:09}", row)
        need_buses = scope_need_buses(needs)
        for warehouse, sector in sorted(locations):
            scoped = [p for p in positions if location_matches(p, warehouse, sector)]
            data = build_scope(
                positions,
                needs,
                scope,
                warehouse,
                sector,
                recent,
                prepared_demand=demand,
                include_global_review=False,
            )
            prefix = f"{horizon:03}|{scope_key(warehouse, sector)}|"
            for name, kind in (
                ("coverage", "stock-product"),
                ("inventory", "stock-inventory"),
                ("review", "stock-review"),
            ):
                offset = len(global_review) if name == "review" else 0
                for i, row in enumerate(data[name], start=offset):
                    add(kind, prefix + f"{i:09}", row)
            alternatives = compatible_alternatives(
                data["coverage"],
                scoped,
                needs,
                catalog,
                inputs.get("policies", []),
                inputs.get("technical_profiles", {}),
                scope_complete(scope, warehouse, sector),
                compatibility_cache,
                need_buses=need_buses,
            )
            for i, row in enumerate(alternatives):
                add("stock-alternative", prefix + f"{i:09}", row)
    if buffer:
        session.execute(insert(PublishedQueryData), buffer)
        buffer.clear()
    add("stock-ready", "", metadata)
    if buffer:
        session.execute(insert(PublishedQueryData), buffer)
    run.status = "published"
    run.published_at = datetime.now(UTC)
    run.row_count = count
    return run.id


def calculate_stock(database_url, job_id) -> StockCalculationResult:
    started = perf_counter()
    from allin_worker.calculate_preventivos import worker_resources

    with worker_resources(database_url)[1]() as session:
        job = session.get(RecalculationJob, job_id)
        snapshot_id, preventive_id = map(UUID, job.trigger_entity_id.split(":"))
        identity = prepare_stock(session, snapshot_id, preventive_id)
        reused = stock_origin(session, identity) != identity
        complete_job(session, job_id, identity)
        session.commit()
        logging.getLogger("allin.worker.performance").info(
            "stock_run=%s ms=%.2f reused_coverage=%s",
            identity,
            (perf_counter() - started) * 1000,
            reused,
        )
        return StockCalculationResult(
            calculation_run_id=identity, status="reused" if reused else "published"
        )
