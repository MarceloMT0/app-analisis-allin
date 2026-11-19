"""Read only prepared stock facts; never evaluate compatibility or read raw ERP here."""

import hashlib
import json
from typing import Annotated, Literal
from uuid import UUID

from allin_persistence import AuditEvent, CalculationRun, RecalculationJob
from allin_persistence.office_models import StockSnapshot
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.stock import stock_origin, stock_publication
from allin_persistence.text_search import search_condition
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, func, or_, select

from allin_api.routes.preventivos import DatabaseSession

router = APIRouter(prefix="/stock", tags=["stock"])
P = PublishedQueryData


def context(session, identity):
    found = stock_publication(session, identity)
    if found is None:
        raise HTTPException(404, "La publicación de stock solicitada no está disponible.")
    return {"calculation_id": str(found[0].id), **found[1]}


def filters(
    session: DatabaseSession,
    calculation_id: UUID,
    site: str = Query("", max_length=200),
    horizon: int = Query(90, ge=30, le=90),
    warehouse: str = Query("", max_length=200),
    sector: str = Query("", max_length=200),
    query: str = Query("", max_length=200),
    component_scope: str | None = Query(None, max_length=1000),
    state: Annotated[
        list[Literal["shortage", "covered", "review", "unknown"]] | None, Query()
    ] = None,
    condition: Literal["", "Nuevo", "Reparado", "Usado", "Otra"] = "",
    demand: Literal["", "yes", "no"] = "",
    no_recent: bool = False,
    reason: str = Query("", max_length=100),
    sort: Literal["priority", "description", "code"] = "priority",
):
    component = None
    if horizon not in (30, 60, 90):
        raise HTTPException(422, "El horizonte debe ser 30, 60 o 90 días.")
    if component_scope is not None:
        try:
            component = json.loads(component_scope)
            if (
                not isinstance(component, list)
                or len(component) != 2
                or not all(isinstance(x, str) and len(x) <= 300 for x in component)
            ):
                raise ValueError
        except (ValueError, TypeError):
            raise HTTPException(
                422, "Componente/sistema debe contener dos cadenas exactas."
            ) from None
    if sector and not warehouse:
        raise HTTPException(422, "Selecciona un depósito antes del sector.")
    scope_warehouse = warehouse
    site_warehouses = None
    metadata = context(session, calculation_id)
    origin = stock_origin(session, calculation_id)
    if site:
        mapping = metadata.get("warehouse_sites")
        if mapping is None:
            raise HTTPException(409, "Sede no disponible en esta publicación de stock.")
        if site != "__none__" and site not in mapping:
            raise HTTPException(422, "Sede de stock no reconocida.")
        mapped = {w for values in mapping.values() for w in values}
        site_warehouses = (
            [w for w in metadata["warehouses"] if w not in mapped]
            if site == "__none__"
            else mapping[site]
        )
        if warehouse and warehouse not in site_warehouses:
            raise HTTPException(422, "El depósito no pertenece a la sede seleccionada.")
        scope_warehouse = warehouse or "@site:" + site
    result = locals()
    result.pop("session")
    return result


Filters = Annotated[dict, Depends(filters)]


def stock_review_scope_exists(metadata, warehouse, sector):
    if not warehouse:
        return not sector
    if warehouse in metadata.get("warehouses", []):
        return not sector or sector in metadata.get("sectors", {}).get(warehouse, [])
    return not sector and any(
        warehouse == "@site:" + site["value"] for site in metadata.get("sites", [])
    )


def statement(f, kind):
    scope = hashlib.sha256(
        json.dumps([f["scope_warehouse"], f["sector"]], ensure_ascii=False).encode()
    ).hexdigest()[:24]
    prefix = f"{f['horizon']:03}|{scope}|"
    location = and_(P.kind == kind, P.identity >= prefix, P.identity < prefix + "~")
    if kind == "stock-review" and stock_review_scope_exists(
        f["metadata"], f["scope_warehouse"], f["sector"]
    ):
        horizon = f"{f['horizon']:03}|"
        location = or_(
            location,
            and_(
                P.kind == "stock-review-global",
                P.identity >= horizon,
                P.identity < horizon + "~",
            ),
        )
    stmt = select(P).where(P.calculation_run_id == f["origin"], location)
    if f["query"].strip():
        stmt = stmt.where(
            or_(
                *(
                    search_condition(P.payload[k].as_string(), f["query"])
                    for k in ("description", "code", "component")
                )
            )
        )
    if f["component"] is not None:
        stmt = stmt.where(
            P.payload["component"].as_string() == f["component"][0],
            P.payload["system"].as_string() == f["component"][1],
        )
    if kind == "stock-product" and f["state"]:
        stmt = stmt.where(P.payload["state"].as_string().in_(f["state"]))
    if kind == "stock-inventory":
        if f["condition"]:
            stmt = stmt.where(P.payload["condition"].as_string() == f["condition"])
        if f["demand"]:
            stmt = stmt.where(P.payload["has_demand"].as_boolean() == (f["demand"] == "yes"))
        if f["no_recent"]:
            stmt = stmt.where(P.payload["recent_movement"].as_boolean().is_(False))
    if kind == "stock-review" and f["reason"]:
        stmt = stmt.where(P.payload["reason_code"].as_string() == f["reason"])
    return stmt


def page(session, stmt, metadata, offset, limit):
    total = session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = session.scalars(stmt.offset(offset).limit(limit)).all()
    return {
        "items": [r.payload for r in rows],
        "total": total,
        "offset": offset,
        "limit": limit,
        **metadata,
    }


@router.get("/opciones")
def options(session: DatabaseSession, calculation_id: UUID | None = None):
    latest = session.scalar(
        select(CalculationRun)
        .where(
            CalculationRun.calculation_type == "stock_coverage",
            CalculationRun.status == "published",
        )
        .order_by(CalculationRun.published_at.desc(), CalculationRun.id)
        .limit(1)
    )
    stock = session.scalar(select(StockSnapshot.id).limit(1))
    job = session.scalar(
        select(RecalculationJob)
        .where(RecalculationJob.job_type == "stock_coverage")
        .order_by(RecalculationJob.requested_at.desc())
        .limit(1)
    )
    metadata = (
        context(session, calculation_id or latest.id)
        if calculation_id or latest
        else {"calculation_id": None, "warehouses": [], "sectors": {}, "components": []}
    )
    return {
        **metadata,
        "latest_calculation_id": str(latest.id) if latest else None,
        "status": "no_stock" if stock is None else job.status if job else "pending",
        "job_id": str(job.id) if job else None,
        "error": "No se pudo preparar la cobertura. Revisa la actualización."
        if job and job.status == "failed"
        else None,
    }


@router.post("/reintentar")
def retry_preparation(session: DatabaseSession, job_id: UUID):
    from allin_api.routes.preventivos import _ensure_actor

    job = session.scalar(
        select(RecalculationJob).where(RecalculationJob.id == job_id).with_for_update()
    )
    if not job or job.job_type != "stock_coverage" or job.status != "failed":
        raise HTTPException(409, "Solo se puede reintentar una preparación de stock fallida.")
    actor = _ensure_actor(session)
    job.status = "pending"
    job.error_message = None
    job.started_at = None
    job.completed_at = None
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="stock_preparation",
            entity_id=str(job.id),
            action="retry_requested",
        )
    )
    session.commit()
    return {"status": "pending"}


@router.get("/resumen")
def summary(session: DatabaseSession, f: Filters):
    metadata = f["metadata"]
    rows = statement(f, "stock-product").subquery()
    state = rows.c.payload["state"].as_string()
    counts = session.execute(
        select(
            func.count(),
            *(
                func.sum(case((state == value, 1), else_=0))
                for value in ("shortage", "covered", "review", "unknown")
            ),
        ).select_from(rows)
    ).one()
    return {
        **metadata,
        "products": counts[0],
        **dict(
            zip(
                ("shortage", "covered", "review", "unknown"),
                (int(x or 0) for x in counts[1:]),
                strict=True,
            )
        ),
    }


@router.get("/productos")
def products(
    session: DatabaseSession,
    f: Filters,
    view: Literal["coverage", "inventory"] = "coverage",
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=50),
):
    metadata = f["metadata"]
    stmt = statement(f, "stock-product" if view == "coverage" else "stock-inventory")
    priority = case(
        (P.payload["state"].as_string() == "shortage", 0),
        (P.payload["state"].as_string() == "review", 1),
        (P.payload["state"].as_string() == "unknown", 2),
        else_=3,
    )
    order = [priority] if f["sort"] == "priority" and view == "coverage" else []
    order += (
        [P.payload["code"].as_string()]
        if f["sort"] == "code"
        else [P.payload["description"].as_string(), P.payload["code"].as_string()]
    )
    return page(session, stmt.order_by(*order, P.identity), metadata, offset, limit)


@router.get("/por-revisar")
def review(
    session: DatabaseSession,
    f: Filters,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=25),
):
    return page(
        session,
        statement(f, "stock-review").order_by(
            case((P.kind == "stock-review-global", 0), else_=1), P.identity
        ),
        f["metadata"],
        offset,
        limit,
    )


@router.get("/detalle")
def detail(
    session: DatabaseSession,
    f: Filters,
    code: str = Query(max_length=200),
    unit: str = Query(max_length=50),
):
    metadata = f["metadata"]
    # Detail ignores list search/state, while retaining the frozen location/horizon.
    clean = {
        **f,
        "query": "",
        "component": None,
        "state": [],
        "condition": "",
        "demand": "",
        "no_recent": False,
    }
    for kind in ("stock-product", "stock-inventory"):
        item = session.scalar(
            statement(clean, kind)
            .where(P.payload["code"].as_string() == code, P.payload["unit"].as_string() == unit)
            .limit(1)
        )
        if item:
            return {**metadata, "item": item.payload}
    raise HTTPException(404, "Producto no encontrado en este alcance.")


@router.get("/detalle/necesidades")
def needs(
    session: DatabaseSession,
    f: Filters,
    code: str = Query(max_length=200),
    unit: str = Query(max_length=50),
    family: Annotated[list[str] | None, Query()] = None,
    query_padron: str = Query("", max_length=100),
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=25),
):
    prefix = f"{f['horizon']:03}|"
    stmt = select(P).where(
        P.calculation_run_id == f["origin"],
        P.kind == "stock-need",
        P.identity >= prefix,
        P.identity < prefix + "~",
        P.payload["code"].as_string() == code,
        P.payload["unit"].as_string() == unit,
    )
    if family:
        stmt = stmt.where(P.payload["family"].as_string().in_(family))
    if query_padron:
        stmt = stmt.where(search_condition(P.payload["padron"].as_string(), query_padron))
    return page(session, stmt.order_by(P.identity), f["metadata"], offset, limit)


@router.get("/detalle/posiciones")
def positions(
    session: DatabaseSession,
    f: Filters,
    code: str = Query(max_length=200),
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=25),
):
    stmt = select(P).where(
        P.calculation_run_id == f["origin"],
        P.kind == "stock-position",
        P.payload["code"].as_string() == code,
    )
    if f["site_warehouses"] is not None:
        stmt = stmt.where(P.payload["warehouse"].as_string().in_(f["site_warehouses"]))
    for key, value in (("warehouse", f["warehouse"]), ("sector", f["sector"])):
        if value:
            stmt = stmt.where(P.payload[key].as_string() == value)
    return page(session, stmt.order_by(P.identity), f["metadata"], offset, limit)


@router.get("/detalle/alternativas")
def alternatives(
    session: DatabaseSession,
    f: Filters,
    code: str = Query(max_length=200),
    unit: str = Query(max_length=50),
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=25),
):
    clean = {**f, "query": "", "component": None}
    stmt = statement(clean, "stock-alternative").where(
        P.payload["target_code"].as_string() == code, P.payload["target_unit"].as_string() == unit
    )
    return page(session, stmt.order_by(P.identity), f["metadata"], offset, limit)
