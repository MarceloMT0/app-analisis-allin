"""Prepare stock coverage separately from the expensive preventive calculation."""

import ast
import logging
from collections import defaultdict
from dataclasses import dataclass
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
from allin_persistence.stock import stock_scope_key as scope_key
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
            value = _coverage_product_input(
                session, origin, product, cutoff, movements, projection, historical
            )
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


def _analysis_coverage_input(session, origin, cutoff, movements):
    if movements is None:
        recent = recent_codes(session, origin, cutoff)
    elif not movements:
        recent = None
    else:
        start = cutoff - timedelta(days=90)
        recent = {m.code for m in movements if start < m.movement_date <= cutoff}
    return sorted(recent) if recent is not None else None


def _coverage_product_input(session, origin, product, cutoff, movements, projection, historical):
    if product == "analysis":
        return _analysis_coverage_input(session, origin, cutoff, movements)
    if product == "projection":
        if projection is not None:
            return sorted(projection["needs"], key=lambda row: row["need_id"])
        return facts(session, origin, product, "projection-need")
    if historical is not None:
        ready, rows = True, historical["rows"]
    else:
        ready = bool(facts(session, origin, product, "historical-demand-ready"))
        rows = facts(session, origin, product, "historical-demand-row")
    return [ready, [row for row in rows if row.get("kind") == "need"]]


def _matching_stock_coverage(session, signature):
    if session.get_bind().dialect.name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:signature, 0))"),
            {"signature": signature},
        )
    return session.execute(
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


def _associate_stock_coverage(session, materialized, payload, preventive, signature):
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
    metadata = {**payload, "preventive_calculation_id": str(preventive.id)}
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


@dataclass
class _StockInputs:
    catalog: dict
    positions: list
    historical: list
    projection: list
    history_ready: bool
    recent: set | None
    cutoff: date
    capture: SourceCapture
    scope: dict
    policies: list
    profiles: dict


def _stock_inputs(session, stock, preventive_id):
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
        dict(row_number=row.row_number, quantity=row.quantity, payload=row.payload)
        for row in session.scalars(
            select(StockRow).where(StockRow.snapshot_id == stock.id).order_by(StockRow.row_number)
        )
    ]
    historical = [
        row
        for row in facts(session, preventive_id, "historical_demand", "historical-demand-row")
        if row.get("kind") == "need"
    ]
    return _StockInputs(
        catalog=catalog,
        positions=normalize_positions(raw, catalog),
        historical=historical,
        projection=facts(session, preventive_id, "projection", "projection-need"),
        history_ready=bool(
            facts(session, preventive_id, "historical_demand", "historical-demand-ready")
        ),
        recent=recent_codes(session, product_run_id(session, preventive_id, "analysis"), cutoff),
        cutoff=cutoff,
        capture=capture,
        scope=scope,
        policies=inputs.get("policies", []),
        profiles=inputs.get("technical_profiles", {}),
    )


def _stock_locations(positions, scope):
    sectors = defaultdict(set)
    for position in positions:
        warehouse, sector = position["warehouse"], position["sector"]
        if warehouse:
            warehouse_sectors = sectors[warehouse]
            if sector:
                warehouse_sectors.add(sector)
    if warehouse := scope.get("warehouse"):
        sectors.setdefault(warehouse, set())
    locations = {("", "")}
    for warehouse, values in sectors.items():
        locations.add((warehouse, ""))
        locations.update((warehouse, sector) for sector in values)
    locations.update(("@site:" + site, "") for site in [*SITE_WAREHOUSES, MISSING_SITE])
    return sorted(locations), sectors


def _stock_metadata(stock, preventive_id, inputs, sectors):
    warehouses = sorted(name for name in sectors if not name.startswith("@site:"))
    timezone = inputs.capture.manifest.get("evidence", {}).get("timezone", "America/Lima")
    captured_day = (
        stock.captured_at.replace(tzinfo=stock.captured_at.tzinfo or UTC)
        .astimezone(ZoneInfo(timezone))
        .date()
    )
    sites = site_options([*SITE_WAREHOUSES, MISSING_SITE])
    return {
        "warehouse_sites": SITE_WAREHOUSES,
        "sites": [
            {
                **item,
                "label": "Sin sede asignada" if item["value"] == MISSING_SITE else item["label"],
            }
            for item in sites
        ],
        "stock_snapshot_id": str(stock.id),
        "preventive_calculation_id": str(preventive_id),
        "captured_at": stock.captured_at.isoformat(),
        "cutoff": str(inputs.cutoff),
        "scope": inputs.scope,
        "different_dates": captured_day != inputs.cutoff,
        "history_available": inputs.history_ready,
        "families": sorted(
            {n.get("family", "") for n in inputs.historical + inputs.projection if n.get("family")}
        ),
        "row_count": stock.row_count,
        "warehouses": warehouses,
        "sectors": {warehouse: sorted(sectors[warehouse]) for warehouse in warehouses},
        "components": _stock_components(inputs.positions, inputs.historical),
    }


def _stock_components(positions, historical):
    return sorted(
        {(row["component"], row["system"]) for row in positions if row["component"]}
        | {
            (row.get("component", ""), row.get("system", ""))
            for row in historical
            if row.get("component")
        }
    )


def _supplemental_stock_need(projected, horizon):
    return {
        **projected,
        "horizon": horizon,
        "origin": projected.get("selection_origin"),
        "maintenance": projected.get("maintenance_type"),
        "preventive_quantity": projected.get("quantity"),
        "additional_quantity": None,
        "total_quantity": projected.get("quantity"),
        "unit_price": (
            str(projected["estimated_cost"] / projected["quantity"])
            if projected.get("estimated_cost") is not None and projected.get("quantity")
            else None
        ),
        "reason": "Demanda histórica adicional no disponible para esta necesidad.",
    }


def _stock_needs(inputs, horizon):
    needs = [row for row in inputs.historical if row["horizon"] == horizon]
    represented = {need for row in needs for need in row.get("preventive_needs", [])}
    end = str(inputs.cutoff + timedelta(days=horizon))
    # Old publications still contribute known MP needs even without historical demand.
    needs.extend(
        _supplemental_stock_need(projected, horizon)
        for projected in inputs.projection
        if projected.get("projected_date", "9999") <= end
        and projected["need_id"] not in represented
    )
    return needs


class _StockWriter:
    def __init__(self, session, run_id):
        self.session = session
        self.run_id = run_id
        self.buffer = []
        self.count = 0

    def add(self, kind, identity, payload):
        self.buffer.append(
            dict(calculation_run_id=self.run_id, kind=kind, identity=identity, payload=payload)
        )
        self.count += 1
        if len(self.buffer) >= 500:
            self.flush()

    def flush(self):
        if self.buffer:
            self.session.execute(insert(PublishedQueryData), self.buffer)
            self.buffer.clear()

    def numbered(self, kind, prefix, rows, offset=0):
        for index, row in enumerate(rows, start=offset):
            self.add(kind, prefix + f"{index:09}", row)


def _write_stock_scope(writer, inputs, horizon, location, positions, needs, demand, buses, cache):
    warehouse, sector = location
    data = build_scope(
        positions,
        needs,
        inputs.scope,
        warehouse,
        sector,
        inputs.recent,
        prepared_demand=demand,
        include_global_review=False,
    )
    prefix = f"{horizon:03}|{scope_key(warehouse, sector)}|"
    for name, kind in (
        ("coverage", "stock-product"),
        ("inventory", "stock-inventory"),
        ("review", "stock-review"),
    ):
        offset = len(demand[1]) if name == "review" else 0
        writer.numbered(kind, prefix, data[name], offset)
    alternatives = compatible_alternatives(
        data["coverage"],
        positions,
        needs,
        inputs.catalog,
        inputs.policies,
        inputs.profiles,
        scope_complete(inputs.scope, warehouse, sector),
        cache,
        need_buses=buses,
    )
    writer.numbered("stock-alternative", prefix, alternatives)


def _write_stock_rows(session, run_id, inputs, locations, metadata):
    writer = _StockWriter(session, run_id)
    for position in inputs.positions:
        writer.add("stock-position", f"{position['row_number']:09}", position)
    scoped = {
        (warehouse, sector): [
            row for row in inputs.positions if location_matches(row, warehouse, sector)
        ]
        for warehouse, sector in locations
    }
    cache = {}
    for horizon in (30, 60, 90):
        needs = _stock_needs(inputs, horizon)
        prefix = f"{horizon:03}|"
        writer.numbered("stock-need", prefix, needs)
        demand = prepare_scope_demand(needs)
        writer.numbered("stock-review-global", prefix, demand[1])
        buses = scope_need_buses(needs)
        for location, positions in scoped.items():
            _write_stock_scope(
                writer, inputs, horizon, location, positions, needs, demand, buses, cache
            )
    writer.flush()
    writer.add("stock-ready", "", metadata)
    writer.flush()
    return writer.count


def _stock_sources(session, snapshot_id, preventive_id):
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
    return stock, preventive


def prepare_stock(session, snapshot_id, preventive_id):
    signature = coverage_signature(session, snapshot_id, preventive_id)
    existing = _matching_stock_coverage(session, signature)
    for run, payload in existing:
        if payload.get("preventive_calculation_id") == str(preventive_id):
            return run.id
    stock, preventive = _stock_sources(session, snapshot_id, preventive_id)
    if existing:
        materialized, payload = existing[0]
        return _associate_stock_coverage(session, materialized, payload, preventive, signature)
    inputs = _stock_inputs(session, stock, preventive_id)
    locations, sectors = _stock_locations(inputs.positions, inputs.scope)
    run = CalculationRun(
        batch_id=preventive.batch_id,
        calculation_type="stock_coverage",
        status="calculating",
        rules_version=VERSION,
        operations_cutoff_at=preventive.operations_cutoff_at,
    )
    session.add(run)
    session.flush()
    metadata = _stock_metadata(stock, preventive_id, inputs, sectors)
    session.add(
        CalculationInputSnapshot(calculation_run_id=run.id, signature=signature, payload=metadata)
    )
    run.row_count = _write_stock_rows(session, run.id, inputs, locations, metadata)
    run.status = "published"
    run.published_at = datetime.now(UTC)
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
