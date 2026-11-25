"""Explicit non-ERP work; atomic, idempotent execution and audited cancellation."""

import hashlib
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from allin_contracts.interventions import (
    CampaignWrite,
    InterventionCancel,
    InterventionItem,
    InterventionWrite,
)
from allin_core.campaigns import campaign_bus_coverage
from allin_core.interventions import odometer_reference, renewal_life
from allin_persistence import DerivedPreventiveStatus, ImportedOdometerReading, ImportedVehicle
from allin_persistence.compatibility import audit
from allin_persistence.erp_summary import preferred_descriptions
from allin_persistence.interventions import ComponentCampaign, ComponentIntervention
from allin_persistence.job_queue import enqueue_job
from allin_persistence.text_search import search_condition
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import case, func, or_, select

from allin_api.routes.compatibility import _writer
from allin_api.routes.components import _cached_component_snapshot
from allin_api.routes.preventivos import DatabaseSession, _latest_batch, _latest_calculation_run

router = APIRouter(prefix="/ficha/intervenciones", tags=["Intervenciones y campañas"])


def read(row):
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


def targets(session, batch, items):
    catalog = _cached_component_snapshot(session, batch)[1]
    codes_by_scope = defaultdict(set)
    active_codes = set()
    for row in catalog:
        codes_by_scope[row.effective_component, row.effective_system].add(row.code)
        if row.is_active:
            active_codes.add(row.code)
    selected = {}
    for item in items:
        key = (item.component.strip().upper(), item.system.strip().upper())
        if key in selected:
            raise HTTPException(422, "Un componente no puede repetirse.")
        code = _target_code(item.code, codes_by_scope.get(key), active_codes)
        selected[key] = {
            **item.model_dump(),
            "component": key[0],
            "system": key[1],
            "code": code,
        }
    return selected


def _target_code(raw_code, codes, active_codes):
    code = raw_code.strip().upper()
    if not codes or (raw_code and code not in codes):
        raise HTTPException(422, "El componente, sistema o código ya no corresponde al catálogo.")
    if raw_code and code not in active_codes:
        raise HTTPException(422, "El producto instalado está retirado. Selecciona uno activo.")
    return code


def queue(session, batch, actor, identity):
    enqueue_job(
        session, batch.id, actor.id, "preventive_status", "component_intervention", identity
    )


@router.get("/opciones")
def options(session: DatabaseSession):
    batch = _latest_batch(session)
    items = _cached_component_snapshot(session, batch)[1]
    pairs = sorted(
        {(r.effective_component, r.effective_system) for r in items if r.effective_component}
    )
    active_by_scope = {}
    for row in items:
        if row.is_active:
            active_by_scope.setdefault((row.effective_component, row.effective_system), []).append(
                row.code
            )
    descriptions = preferred_descriptions(
        session, batch.id, sorted({code for codes in active_by_scope.values() for code in codes})
    )
    return {
        "components": [
            {
                "component": c,
                "system": s,
                "codes": sorted(set(active_by_scope.get((c, s), []))),
                "products": [
                    {"code": code, "description": descriptions.get(code, "")}
                    for code in sorted(set(active_by_scope.get((c, s), [])))
                ],
            }
            for c, s in pairs
        ],
        "vehicles": [
            {"padron": r.padron, "family": r.family}
            for r in session.scalars(
                select(ImportedVehicle)
                .where(ImportedVehicle.batch_id == batch.id)
                .order_by(ImportedVehicle.padron)
            )
        ],
    }


@router.get("/referencias/{padron}")
def references(padron: str, session: DatabaseSession):
    batch = _latest_batch(session)
    run = _latest_calculation_run(session, batch.id)
    row = (
        session.scalar(
            select(DerivedPreventiveStatus).where(
                DerivedPreventiveStatus.calculation_run_id == run.id,
                DerivedPreventiveStatus.padron == padron,
            )
        )
        if run
        else None
    )
    sheet = row.vehicle_component_sheet if row else None
    return {
        "calculation_id": run.id if run else None,
        "components": (sheet or {}).get("components", []),
    }


@router.get("/kilometraje")
def odometer_preview(
    session: DatabaseSession,
    performed_on: Annotated[date, Query()],
    padron: str = Query(min_length=1, max_length=50),
):
    batch = _latest_batch(session)
    identity = padron.strip().upper()
    if not session.scalar(
        select(ImportedVehicle.padron).where(
            ImportedVehicle.batch_id == batch.id, ImportedVehicle.padron == identity
        )
    ):
        raise HTTPException(404, "Padrón no encontrado.")
    if performed_on > date.today():
        raise HTTPException(422, "La fecha de intervención no puede ser futura.")
    total, reading_date = session.execute(
        select(
            func.sum(ImportedOdometerReading.distance_km),
            func.max(ImportedOdometerReading.reading_date),
        ).where(
            ImportedOdometerReading.batch_id == batch.id,
            ImportedOdometerReading.padron == identity,
            ImportedOdometerReading.reading_date <= performed_on,
        )
    ).one()
    return {
        "batch_key": batch.batch_key,
        "padron": identity,
        "performed_on": performed_on,
        **odometer_reference(total, reading_date, performed_on),
    }


@router.get("/campanas")
def campaigns(session: DatabaseSession):
    return [
        read(r) for r in session.scalars(select(ComponentCampaign).order_by(ComponentCampaign.name))
    ]


@router.post("/campanas", status_code=201)
def create_campaign(payload: CampaignWrite, session: DatabaseSession):
    actor, batch = _writer(session), _latest_batch(session)
    items = list(targets(session, batch, payload.items).values())
    row = ComponentCampaign(
        name=payload.name.strip(), notes=payload.notes, items=items, updated_by=actor.id
    )
    session.add(row)
    session.flush()
    audit(session, actor.id, "component_campaign", row.id, "campaign_created", None, read(row))
    session.commit()
    return read(row)


def _campaign(session, identity):
    row = session.get(ComponentCampaign, identity)
    if row is None:
        raise HTTPException(404, "Campaña no encontrada.")
    return row


@router.get("/campanas/lista")
def campaign_list(
    session: DatabaseSession,
    query: str = Query("", max_length=200),
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    statement = select(ComponentCampaign)
    if query.strip():
        statement = statement.where(
            or_(
                search_condition(ComponentCampaign.name, query),
                search_condition(ComponentCampaign.notes, query),
            )
        )
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = session.scalars(
        statement.order_by(ComponentCampaign.name, ComponentCampaign.id).offset(offset).limit(limit)
    ).all()
    ids = [row.id for row in rows]
    counts = (
        {
            identity: (buses, active, last)
            for identity, buses, active, last in session.execute(
                select(
                    ComponentIntervention.campaign_id,
                    func.count(func.distinct(ComponentIntervention.padron)),
                    func.sum(case((ComponentIntervention.is_active.is_(True), 1), else_=0)),
                    func.max(ComponentIntervention.performed_on),
                )
                .where(ComponentIntervention.campaign_id.in_(ids))
                .group_by(ComponentIntervention.campaign_id)
            )
        }
        if ids
        else {}
    )
    return {
        "items": [
            {
                "id": row.id,
                "name": row.name,
                "component_total": len(row.items),
                "bus_total": counts.get(row.id, (0, 0, None))[0],
                "active_records": counts.get(row.id, (0, 0, None))[1],
                "last_performed_on": counts.get(row.id, (0, 0, None))[2],
            }
            for row in rows
        ],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@router.get("/campanas/{identity}")
def campaign_detail(identity: UUID, session: DatabaseSession):
    row = _campaign(session, identity)
    buses, active = session.execute(
        select(
            func.count(func.distinct(ComponentIntervention.padron)),
            func.sum(case((ComponentIntervention.is_active.is_(True), 1), else_=0)),
        ).where(ComponentIntervention.campaign_id == identity)
    ).one()
    batch = _latest_batch(session)
    codes = sorted({item["code"] for item in row.items if item.get("code")})
    return {
        "campaign": read(row),
        "bus_total": buses,
        "active_records": active or 0,
        "code_descriptions": preferred_descriptions(session, batch.id, codes) if codes else {},
    }


@router.get("/campanas/{identity}/buses")
def campaign_buses(
    identity: UUID,
    session: DatabaseSession,
    query: str = Query("", max_length=100),
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    campaign = _campaign(session, identity)
    statement = select(ComponentIntervention.padron).where(
        ComponentIntervention.campaign_id == identity
    )
    if query.strip():
        statement = statement.where(search_condition(ComponentIntervention.padron, query))
    statement = statement.distinct()
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    padrones = session.scalars(
        statement.order_by(ComponentIntervention.padron).offset(offset).limit(limit)
    ).all()
    # Fetch only the page's records, then evaluate the same rule as the bus detail.
    rows = (
        session.scalars(
            select(ComponentIntervention).where(
                ComponentIntervention.campaign_id == identity,
                ComponentIntervention.padron.in_(padrones),
            )
        ).all()
        if padrones
        else []
    )
    by_bus = {}
    for row in rows:
        by_bus.setdefault(row.padron, []).append(read(row))
    items = []
    for padron in padrones:
        coverage = campaign_bus_coverage(campaign.items, by_bus.get(padron, []))
        coverage.pop("coverage")
        items.append({"padron": padron, **coverage})
    return {"items": items, "total": total, "offset": offset, "limit": limit}


@router.get("/campanas/{identity}/buses/{padron}")
def campaign_bus_detail(identity: UUID, padron: str, session: DatabaseSession):
    campaign = _campaign(session, identity)
    rows = session.scalars(
        select(ComponentIntervention).where(
            ComponentIntervention.campaign_id == identity, ComponentIntervention.padron == padron
        )
    ).all()
    if not rows:
        raise HTTPException(404, "Este padrón no tiene registros en la campaña.")
    return {"padron": padron, **campaign_bus_coverage(campaign.items, [read(row) for row in rows])}


@router.put("/campanas/{identity}")
def update_campaign(identity: UUID, payload: CampaignWrite, session: DatabaseSession):
    actor, batch = _writer(session), _latest_batch(session)
    row = session.get(ComponentCampaign, identity, with_for_update=True)
    if not row:
        raise HTTPException(404, "Campaña no encontrada.")
    if row.version != payload.expected_version:
        raise HTTPException(409, "La campaña cambió. Actualiza la vista.")
    before = read(row)
    row.items = list(targets(session, batch, payload.items).values())
    row.name, row.notes, row.updated_by = payload.name.strip(), payload.notes, actor.id
    row.version += 1
    session.flush()
    audit(session, actor.id, "component_campaign", row.id, "campaign_updated", before, read(row))
    session.commit()
    return read(row)


def _filter_intervention_history(statement, padron, query, component, system, condition, status):
    if padron:
        statement = statement.where(
            search_condition(ComponentIntervention.padron, padron, exact=True)
        )
    if query.strip():
        statement = statement.where(
            or_(
                *[
                    search_condition(column, query)
                    for column in (
                        ComponentIntervention.padron,
                        ComponentIntervention.component,
                        ComponentIntervention.system,
                        ComponentIntervention.code,
                        ComponentIntervention.notes,
                        ComponentIntervention.campaign_name,
                    )
                ]
            )
        )
    for column, value in (
        (ComponentIntervention.component, component),
        (ComponentIntervention.system, system),
        (ComponentIntervention.condition, condition),
    ):
        if value is not None:
            statement = statement.where(column == value)
    if status != "all":
        statement = statement.where(ComponentIntervention.is_active.is_(status == "active"))
    return statement


@router.get("")
def history(
    session: DatabaseSession,
    padron: str = "",
    campaign_id: UUID | None = None,
    query: str = Query("", max_length=200),
    component: str | None = Query(None, max_length=300),
    system: str | None = Query(None, max_length=300),
    condition: Literal["new", "repair"] | None = None,
    status: Literal["active", "voided", "all"] = "all",
    date_from: date | None = None,
    date_to: date | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "La fecha inicial debe ser anterior a la final.")
    statement = select(ComponentIntervention)
    if campaign_id is not None:
        _campaign(session, campaign_id)
        statement = statement.where(ComponentIntervention.campaign_id == campaign_id)
    statement = _filter_intervention_history(
        statement, padron, query, component, system, condition, status
    )
    if date_from:
        statement = statement.where(ComponentIntervention.performed_on >= date_from)
    if date_to:
        statement = statement.where(ComponentIntervention.performed_on <= date_to)
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = session.scalars(
        statement.order_by(
            ComponentIntervention.performed_on.desc(),
            ComponentIntervention.updated_at.desc(),
            ComponentIntervention.id,
        )
        .offset(offset)
        .limit(limit + 1)
    ).all()
    scopes = session.execute(
        select(ComponentIntervention.component, ComponentIntervention.system)
        .distinct()
        .order_by(ComponentIntervention.component, ComponentIntervention.system)
    )
    return {
        "items": [read(r) for r in rows[:limit]],
        "has_more": len(rows) > limit,
        "total": total,
        "offset": offset,
        "limit": limit,
        "components": [{"component": c, "system": s} for c, s in scopes],
    }


@router.get("/registros/{identity}")
def intervention_detail(identity: UUID, session: DatabaseSession):
    row = session.get(ComponentIntervention, identity)
    if row is None:
        raise HTTPException(404, "Trabajo no encontrado.")
    return read(row)


def _frequency_context(session, batch, selected, padrones):
    from allin_persistence.compatibility import profiles
    from allin_persistence.component_workspace import operational_frequencies

    run = _latest_calculation_run(session, batch.id)
    catalog = {
        r.code: r
        for r in _cached_component_snapshot(session, batch)[1]
        if (r.effective_component, r.effective_system) in selected
    }
    technical = profiles(session, batch.id)
    current = operational_frequencies(
        session,
        batch.id,
        catalog=catalog,
        technical_profiles={p: technical[p] for p in technical if p in padrones},
    )
    sheets = (
        {
            row.padron: row.vehicle_component_sheet or {}
            for row in session.scalars(
                select(DerivedPreventiveStatus).where(
                    DerivedPreventiveStatus.calculation_run_id == run.id,
                    DerivedPreventiveStatus.padron.in_(padrones),
                )
            )
        }
        if run
        else {}
    )
    return run, catalog, technical, current, sheets


def _published_component_frequency(sheet, key):
    published = next(
        (row for row in sheet.get("components", []) if (row["component"], row["system"]) == key),
        None,
    )
    if published is None:
        return None, ()
    progress = published["progress"]
    evidence = progress.get("evidence") or {}
    base = (
        evidence.get("base_frequency_km")
        if evidence.get("kind") == "manual_intervention"
        else progress["frequency_km"]
    )
    return base, evidence.get("codes", [])


def _catalog_entry_matches(entry, key):
    return (entry.effective_component, entry.effective_system) == key


def _frequency_candidate_codes(code, key, catalog, evidence_codes):
    if code:
        return [code]
    candidates = [
        code
        for code in evidence_codes
        if code in catalog and _catalog_entry_matches(catalog[code], key)
    ]
    if len(candidates) == 1:
        return candidates
    return [code for code, entry in catalog.items() if _catalog_entry_matches(entry, key)]


def _family_plan_frequency(entry, family):
    from allin_core.component_workspace import uniform_frequency
    from allin_core.preventive_status import normalize_family

    return uniform_frequency(
        [
            usage.frequency_km
            for usage in entry.plan_usages
            if normalize_family(usage.family) == family and "CAMBIO" in usage.activity_types
        ]
    )


def _base_frequency(padron, key, item, catalog, technical, current, sheet):
    from allin_core.component_workspace import uniform_frequency
    from allin_core.preventive_status import normalize_family

    base, evidence_codes = _published_component_frequency(sheet, key)
    candidates = _frequency_candidate_codes(item["code"], key, catalog, evidence_codes)
    family = normalize_family(
        technical.get(padron, {}).get("fields", {}).get("family", {}).get("value", "")
    )
    resolved = []
    has_current = False
    for code in candidates:
        operational = current.get((padron, code), current.get(code))
        if operational is not None:
            has_current = True
            resolved.append(operational[0])
        else:
            resolved.append(_family_plan_frequency(catalog[code], family))
    return uniform_frequency(resolved) if has_current or item["code"] else base


@router.get("/frecuencias")
def frequency_preview(
    session: DatabaseSession,
    component: str = Query(min_length=1, max_length=300),
    system: str = Query(max_length=300),
    code: str = Query(default="", max_length=200),
    padron: Annotated[list[str] | None, Query(max_length=100)] = None,
):
    batch = _latest_batch(session)
    selected = targets(
        session, batch, [InterventionItem(component=component, system=system, code=code)]
    )
    padrones = {p.strip().upper() for p in padron or [] if p.strip()}
    if not padrones:
        return {"items": []}
    run, catalog, technical, current, sheets = _frequency_context(
        session, batch, selected, padrones
    )
    key, item = next(iter(selected.items()))
    result = []
    for identity in sorted(padrones):
        if identity not in technical:
            raise HTTPException(422, "Padrón no encontrado.")
        base = _base_frequency(
            identity, key, item, catalog, technical, current, sheets.get(identity, {})
        )
        result.append(
            {
                "padron": identity,
                "base_frequency_km": base,
                "new_km": renewal_life(base, "new") if base else None,
                "repair_km": renewal_life(base, "repair") if base else None,
            }
        )
    return {"items": result, "calculation_id": run.id if run else None}


def _execution_signature(values):
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def _matches_legacy_execution(payload, signature):
    # Existing requests were signed before quantity was introduced (implicit one).
    if any(item.quantity != 1 for item in payload.items):
        return False
    legacy = payload.model_dump(mode="json")
    for item in legacy["items"]:
        item.pop("quantity", None)
    return signature == _execution_signature(legacy)


def _execution_campaign(session, payload):
    if payload.campaign_id is None:
        return None
    campaign = session.get(ComponentCampaign, payload.campaign_id)
    if campaign is None or campaign.version != payload.campaign_version:
        raise HTTPException(409, "La campaña cambió. Actualiza antes de ejecutarla.")
    return campaign


def _execution_targets(session, batch, payload):
    campaign = _execution_campaign(session, payload)
    items = payload.items or ([InterventionItem(**r) for r in campaign.items] if campaign else [])
    if not items:
        raise HTTPException(422, "Añade un componente a la intervención.")
    selected = targets(session, batch, items)
    if campaign and set(selected) - {(r["component"], r["system"]) for r in campaign.items}:
        raise HTTPException(422, "La ejecución contiene componentes ajenos a la campaña.")
    return campaign, selected


def _saved_execution(session, payload, signature):
    previous = session.scalars(
        select(ComponentIntervention).where(ComponentIntervention.request_id == payload.request_id)
    ).all()
    if not previous:
        return None
    saved_signature = previous[0].request_signature
    if saved_signature != signature and not _matches_legacy_execution(payload, saved_signature):
        raise HTTPException(409, "Esta ejecución ya se guardó con otros datos.")
    return {"items": [read(row) for row in previous], "already_saved": True}


def _new_intervention(payload, actor, campaign, vehicle, padron, key, item, base, signature):
    try:
        life = renewal_life(base, item["condition"], item["life_km"])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    row = ComponentIntervention(
        request_id=payload.request_id,
        request_signature=signature,
        campaign_id=campaign.id if campaign else None,
        campaign_name=campaign.name if campaign else "",
        padron=padron,
        performed_on=vehicle.performed_on,
        odometer_km=Decimal(str(vehicle.odometer_km)),
        base_frequency_km=Decimal(str(base)) if base else None,
        life_km=Decimal(str(life)),
        component=key[0],
        system=key[1],
        code=item["code"],
        condition=item["condition"],
        quantity=item["quantity"],
        notes="\n".join(t for t in (payload.notes, item["notes"]) if t),
        updated_by=actor.id,
    )
    if len(row.notes) > 2000:
        raise HTTPException(422, "La observación combinada supera 2000 caracteres.")
    return row


def _record_intervention(session, actor, row, run, payload):
    session.add(row)
    session.flush()
    audit(
        session,
        actor.id,
        "component_intervention",
        row.id,
        "intervention_registered",
        None,
        {
            **read(row),
            "campaign_version": payload.campaign_version,
            "base_calculation_id": run.id if run else None,
        },
    )


@router.post("", status_code=201)
def execute(payload: InterventionWrite, session: DatabaseSession):
    actor, batch = _writer(session), _latest_batch(session)
    signature = _execution_signature(payload.model_dump(mode="json"))
    if previous := _saved_execution(session, payload, signature):
        return previous
    campaign, selected = _execution_targets(session, batch, payload)
    requested = {vehicle.padron.strip().upper() for vehicle in payload.vehicles}
    fleet = set(
        session.scalars(
            select(ImportedVehicle.padron).where(
                ImportedVehicle.batch_id == batch.id, ImportedVehicle.padron.in_(requested)
            )
        )
    )
    run, catalog, technical, current, sheets = _frequency_context(
        session, batch, selected, requested
    )
    created = []
    for vehicle in payload.vehicles:
        padron = vehicle.padron.strip().upper()
        if padron not in fleet or vehicle.performed_on > date.today():
            raise HTTPException(422, "Revisa el padrón o la fecha de ejecución.")
        sheet = sheets.get(padron, {})
        for key, item in selected.items():
            base = _base_frequency(padron, key, item, catalog, technical, current, sheet)
            row = _new_intervention(
                payload, actor, campaign, vehicle, padron, key, item, base, signature
            )
            _record_intervention(session, actor, row, run, payload)
            created.append(row)
    queue(session, batch, actor, payload.request_id)
    session.commit()
    return {"items": [read(row) for row in created], "already_saved": False}


@router.post("/{identity}/anular")
def cancel(identity: UUID, payload: InterventionCancel, session: DatabaseSession):
    actor, batch = _writer(session), _latest_batch(session)
    row = session.get(ComponentIntervention, identity, with_for_update=True)
    if not row:
        raise HTTPException(404, "Intervención no encontrada.")
    if row.version != payload.expected_version or not row.is_active:
        raise HTTPException(409, "La intervención cambió. Actualiza la vista.")
    before = read(row)
    row.is_active, row.updated_by = False, actor.id
    row.version += 1
    session.flush()
    audit(
        session,
        actor.id,
        "component_intervention",
        row.id,
        "intervention_cancelled",
        before,
        {**read(row), "reason": payload.reason},
    )
    queue(session, batch, actor, row.id)
    session.commit()
    return read(row)
