"""Read-only Ficha module over published, versioned vehicle results."""

from typing import Annotated, Literal
from uuid import UUID

from allin_contracts import (
    FichaComponentDetailRead,
    FichaComponentPanelRead,
    FichaCriticalComparisonRead,
    FichaPanelRead,
    FichaVehicleDetailRead,
    FichaVehicleRead,
    VehicleComponentSheetRead,
)
from allin_contracts.ficha import (
    FichaInsufficientOutputsRead,
    FichaRecentOutputsRead,
    FichaVehicleOutputsRead,
)
from allin_core import (
    CRITICAL_SORT_LABELS,
    CRITICAL_STATE_LABELS,
    CriticalComponentSort,
    CriticalComponentState,
    build_component_fleet_detail,
    build_component_fleet_index,
    build_critical_component_comparison,
    normalize_identifier,
)
from allin_core.component_code_usage import empty_code_usage
from allin_core.preventive_status import overdue_special_progress
from allin_core.text_search import text_search
from allin_persistence import (
    CalculationRun,
    DerivedPreventiveStatus,
    ImportBatch,
    ImportedVehicle,
)
from allin_persistence.erp_summary import preferred_descriptions
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.products import product_run_id
from allin_persistence.published_queries import (
    code_usage_identity,
    ficha_sources,
    get_payload,
    identity,
    query_rows,
)
from allin_persistence.sites import movement_model, output_sites
from allin_persistence.text_search import search_condition, search_fields_condition
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import Field
from sqlalchemy import func, select

from allin_api.routes.preventivos import (
    DatabaseSession,
    _latest_batch,
    _latest_calculation_run,
    _preventive_status_read,
    _rounded_optional,
)

router = APIRouter(prefix="/ficha", tags=["ficha"])


@router.get("/padrones/{padron}/salidas-bajo-minimo", response_model=FichaInsufficientOutputsRead)
def get_insufficient_outputs(
    padron: str,
    session: DatabaseSession,
    calculation_id: UUID,
    component: Annotated[str, Query(min_length=1, max_length=200)],
    system: Annotated[str, Query(max_length=200)] = "",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> FichaInsufficientOutputsRead:
    run = session.get(CalculationRun, calculation_id)
    if not run or run.status != "published" or run.calculation_type != "preventive_status":
        raise HTTPException(404, "Publicación de Ficha no encontrada.")
    batch = session.get(ImportBatch, run.batch_id)
    normalized_padron = normalize_identifier(padron)
    if not session.scalar(
        select(ImportedVehicle.id).where(
            ImportedVehicle.batch_id == run.batch_id,
            ImportedVehicle.padron == normalized_padron,
        )
    ):
        raise HTTPException(404, "Padrón no encontrado en esta publicación.")
    available = bool(get_payload(session, run.id, "ficha-small-outputs-ready"))
    prefix = identity(component, system) + "|" + normalized_padron + "|"
    statement = query_rows(run.id, "ficha-small-output").where(
        PublishedQueryData.identity >= prefix,
        PublishedQueryData.identity < prefix + "~",
    )
    total = (
        session.scalar(select(func.count()).select_from(statement.subquery())) if available else 0
    )
    rows = (
        session.scalars(statement.order_by(PublishedQueryData.identity).offset(offset).limit(limit))
        if available
        else []
    )
    return FichaInsufficientOutputsRead(
        items=[row.payload for row in rows],
        total=total,
        offset=offset,
        limit=limit,
        available=available,
        batch_key=batch.batch_key,
        calculation_id=run.id,
        calculated_at=run.published_at,
    )


def _fleet_source_rows(session: DatabaseSession, batch_id: UUID, run_id: UUID) -> list[dict]:
    rows = session.execute(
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
            & (DerivedPreventiveStatus.calculation_run_id == run_id),
        )
        .where(ImportedVehicle.batch_id == batch_id)
        .order_by(ImportedVehicle.padron)
    )
    return [
        {
            "padron": padron,
            "plate": plate,
            "family": family,
            "operational_status": operational_status,
            "sheet": sheet,
        }
        for padron, plate, family, operational_status, sheet in rows
        if sheet
    ]


def _attention_count(sheet: dict | None) -> int:
    counts = (sheet or {}).get("state_counts", {})
    return sum(int(counts.get(state, 0)) for state in ("Vencido", "Proximo", "Revisar"))


def _vehicle_read(
    vehicle: ImportedVehicle,
    result: DerivedPreventiveStatus | None,
) -> FichaVehicleRead:
    return FichaVehicleRead(
        padron=vehicle.padron,
        plate=vehicle.plate,
        operational_status=vehicle.operational_status,
        family=vehicle.family,
        brand=vehicle.brand,
        manufacture_year=vehicle.manufacture_year,
        fuel=vehicle.fuel,
        preventive_state=result.display_state if result else None,
        next_maintenance_type=result.next_maintenance_type if result else None,
        remaining_km=_rounded_optional(result.remaining_km) if result else None,
        overdue_special=overdue_special_progress(result) if result else None,
        component_attention_count=(
            _attention_count(result.vehicle_component_sheet) if result else 0
        ),
    )


def _ficha_publication(session, calculation_id=None):
    if calculation_id is None:
        batch = _latest_batch(session)
        return batch, _latest_calculation_run(session, batch.id)
    run = session.get(CalculationRun, calculation_id)
    if not run or run.status != "published" or run.calculation_type != "preventive_status":
        raise HTTPException(404, "La publicación solicitada no está disponible.")
    return session.get(ImportBatch, run.batch_id), run


@router.get("/padrones/{padron}/ultimas-salidas", response_model=FichaRecentOutputsRead)
def get_recent_component_outputs(
    padron: str,
    session: DatabaseSession,
    calculation_id: UUID,
    component: Annotated[str, Query(min_length=1, max_length=200)],
    system: Annotated[str, Query(max_length=200)] = "",
    site: Annotated[list[str] | None, Query()] = None,
) -> FichaRecentOutputsRead:
    batch, run = _ficha_publication(session, calculation_id)
    vehicle = normalize_identifier(padron)
    if not session.scalar(
        select(ImportedVehicle.id).where(
            ImportedVehicle.batch_id == batch.id, ImportedVehicle.padron == vehicle
        )
    ):
        raise HTTPException(404, "Padrón no encontrado en esta publicación.")
    source_id = product_run_id(session, run.id, "analysis")
    DerivedAnalysisMovement = movement_model(session, run.id, site)
    rows = session.scalars(
        select(DerivedAnalysisMovement)
        .where(
            DerivedAnalysisMovement.calculation_run_id == source_id,
            DerivedAnalysisMovement.batch_id == batch.id,
            DerivedAnalysisMovement.padron == vehicle,
            func.upper(DerivedAnalysisMovement.component)
            == normalize_identifier(component).upper(),
            func.upper(DerivedAnalysisMovement.system) == normalize_identifier(system).upper(),
        )
        .order_by(DerivedAnalysisMovement.movement_date.desc(), DerivedAnalysisMovement.id.desc())
        .limit(5)
    )
    rows = list(rows)
    sites = output_sites(session, [r.id for r in rows])
    return FichaRecentOutputsRead(
        items=[
            {
                "sites": sites[row.id],
                "id": row.id,
                "date": row.movement_date,
                "work_order": row.work_order,
                "code": row.code,
                "description": row.description,
                "quantity": float(row.quantity),
                "unit": row.unit,
            }
            for row in rows
        ],
        batch_key=batch.batch_key,
        calculation_id=run.id,
        source_calculation_id=source_id,
        calculated_at=run.published_at,
    )


@router.get("/padrones/{padron}/salidas", response_model=FichaVehicleOutputsRead)
def get_vehicle_outputs(
    padron: str,
    session: DatabaseSession,
    calculation_id: UUID,
    query: Annotated[str, Query(max_length=100)] = "",
    site: Annotated[list[str] | None, Query()] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> FichaVehicleOutputsRead:
    batch, run = _ficha_publication(session, calculation_id)
    vehicle = normalize_identifier(padron)
    if not session.scalar(
        select(ImportedVehicle.id).where(
            ImportedVehicle.batch_id == batch.id, ImportedVehicle.padron == vehicle
        )
    ):
        raise HTTPException(404, "Padrón no encontrado en esta publicación.")
    source_id = product_run_id(session, run.id, "analysis")
    DerivedAnalysisMovement = movement_model(session, run.id, site)
    statement = select(DerivedAnalysisMovement).where(
        DerivedAnalysisMovement.calculation_run_id == source_id,
        DerivedAnalysisMovement.batch_id == batch.id,
        DerivedAnalysisMovement.padron == vehicle,
    )
    if query.strip():
        statement = statement.where(
            search_fields_condition(
                (
                    DerivedAnalysisMovement.description,
                    DerivedAnalysisMovement.code,
                    DerivedAnalysisMovement.work_order,
                    DerivedAnalysisMovement.component,
                    DerivedAnalysisMovement.system,
                ),
                query,
                joined=True,
            )
        )
    total = session.scalar(select(func.count()).select_from(statement.subquery()))
    rows = session.scalars(
        statement.order_by(
            DerivedAnalysisMovement.movement_date.desc(), DerivedAnalysisMovement.id.desc()
        )
        .offset(offset)
        .limit(limit)
    )
    rows = list(rows)
    sites = output_sites(session, [r.id for r in rows])
    return FichaVehicleOutputsRead(
        items=[
            {
                "sites": sites[row.id],
                "id": row.id,
                "date": row.movement_date,
                "work_order": row.work_order,
                "code": row.code,
                "description": row.description,
                "quantity": float(row.quantity),
                "unit": row.unit,
                "component": row.component,
                "system": row.system,
                "odometer_km": float(row.odometer_km) if row.odometer_km is not None else None,
            }
            for row in rows
        ],
        total=total,
        offset=offset,
        limit=limit,
        batch_key=batch.batch_key,
        calculation_id=run.id,
        source_calculation_id=source_id,
        calculated_at=run.published_at,
    )


@router.get("/componentes", response_model=FichaComponentPanelRead)
def list_ficha_components(
    session: DatabaseSession,
    query: Annotated[str, Query(max_length=100)] = "",
    search_codes: bool = False,
    calculation_id: UUID | None = None,
    system: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None, Query(max_length=500)
    ] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> FichaComponentPanelRead:
    batch, run = _ficha_publication(session, calculation_id)
    if search_codes:
        from allin_api.fleet_parts import search_parts

        filtered, systems, available = (
            search_parts(
                session,
                run,
                lambda: _fleet_source_rows(session, batch.id, run.id),
                query,
                system or [],
            )
            if run
            else ([], [], False)
        )
        return FichaComponentPanelRead(
            items=filtered[offset : offset + limit],
            total=len(filtered),
            offset=offset,
            limit=limit,
            systems=systems,
            code_search_available=available,
            batch_key=batch.batch_key,
            calculated_at=run.published_at if run else None,
            calculation_id=run.id if run else None,
        )
    prepared = run and get_payload(session, run.id, "ready")
    if prepared:
        statement = query_rows(run.id, "ficha-index")
        needle = normalize_identifier(query).upper()
        if needle:
            statement = statement.where(
                search_fields_condition(
                    (
                        PublishedQueryData.payload["component"].as_string(),
                        PublishedQueryData.payload["system"].as_string(),
                    ),
                    needle,
                    joined=True,
                )
            )
        systems_filter = [
            normalize_identifier(v).upper() for v in system or [] if normalize_identifier(v)
        ]
        if systems_filter:
            statement = statement.where(
                func.upper(PublishedQueryData.payload["system"].as_string()).in_(systems_filter)
            )
        total = session.scalar(select(func.count()).select_from(statement.subquery()))
        system_option = PublishedQueryData.payload["system"].as_string().label("system_option")
        options = list(
            session.scalars(
                select(system_option)
                .where(
                    PublishedQueryData.calculation_run_id
                    == product_run_id(session, run.id, "ficha_queries"),
                    PublishedQueryData.kind == "ficha-index",
                )
                .distinct()
                .order_by(system_option)
            )
        )
        return FichaComponentPanelRead(
            items=[
                r.payload
                for r in session.scalars(
                    statement.order_by(PublishedQueryData.identity).offset(offset).limit(limit)
                )
            ],
            total=total,
            offset=offset,
            limit=limit,
            systems=[v for v in options if v],
            batch_key=batch.batch_key,
            calculated_at=run.published_at,
            calculation_id=run.id,
        )
    index = (
        [
            row.payload
            for row in session.scalars(
                query_rows(run.id, "ficha-index").order_by(PublishedQueryData.identity)
            )
        ]
        if prepared
        else build_component_fleet_index(_fleet_source_rows(session, batch.id, run.id))
        if run
        else []
    )
    systems = sorted({item["system"] for item in index if item["system"]})
    needle = normalize_identifier(query).upper()
    system_key = {
        normalize_identifier(value).upper() for value in system or [] if normalize_identifier(value)
    }
    filtered = [
        item
        for item in index
        if text_search(needle).matches_fields((item["component"], item["system"]), joined=True)
        and (not system_key or item["system"].upper() in system_key)
    ]
    return FichaComponentPanelRead(
        items=filtered[offset : offset + limit],
        total=len(filtered),
        offset=offset,
        limit=limit,
        systems=systems,
        batch_key=batch.batch_key,
        calculated_at=run.published_at if run else None,
        calculation_id=run.id if run else None,
    )


@router.get("/componentes/comparacion", response_model=FichaCriticalComparisonRead)
def compare_ficha_components(
    session: DatabaseSession,
    calculation_id: UUID | None = None,
    scope: Literal["manual", "preventive_plan"] = "manual",
    components: Annotated[list[str] | None, Query(alias="component", max_length=20)] = None,
    systems: Annotated[list[str] | None, Query(alias="system", max_length=20)] = None,
    states: Annotated[
        list[CriticalComponentState] | None,
        Query(max_length=3),
    ] = None,
    family: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None, Query(max_length=500)
    ] = None,
    operational_status: Annotated[
        list[Annotated[str, Field(max_length=100)]] | None, Query(max_length=500)
    ] = None,
    sort: CriticalComponentSort = CriticalComponentSort.PRIORITY,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> FichaCriticalComparisonRead:
    selected_components = components or []
    selected_systems = systems or []
    if scope == "preventive_plan" and (selected_components or selected_systems):
        raise HTTPException(422, "Elige planes preventivos o componentes individuales.")
    if scope == "manual" and not selected_components:
        raise HTTPException(422, "Selecciona al menos un componente.")
    if len(selected_components) != len(selected_systems):
        raise HTTPException(422, "Cada componente debe incluir su sistema.")
    if any(len(value) > 200 for value in [*selected_components, *selected_systems]):
        raise HTTPException(422, "El nombre del componente o sistema es demasiado largo.")

    batch, run = _ficha_publication(session, calculation_id)
    prepared = run and get_payload(session, run.id, "ready")
    legacy_sources = _fleet_source_rows(session, batch.id, run.id) if run and not prepared else []
    if scope == "preventive_plan":
        from allin_core.component_fleet_sheet import planned_component_selections

        index = (
            [row.payload for row in session.scalars(query_rows(run.id, "ficha-index"))]
            if prepared
            else build_component_fleet_index(legacy_sources)
        )
        selections = planned_component_selections(index)
    else:
        selections = list(zip(selected_components, selected_systems, strict=True))
    source_rows = ficha_sources(session, run.id, selections) if prepared else legacy_sources
    comparison = build_critical_component_comparison(
        source_rows,
        selections=selections,
        included_states=states,
        sort=sort,
    )
    family_key = {
        normalize_identifier(value).upper() for value in family or [] if normalize_identifier(value)
    }
    status_key = {
        normalize_identifier(value).upper()
        for value in operational_status or []
        if normalize_identifier(value)
    }
    filtered = [
        item
        for item in comparison["items"]
        if (not family_key or (item["family"] or "").upper() in family_key)
        and (not status_key or (item["operational_status"] or "").upper() in status_key)
    ]
    page = filtered[offset : offset + limit]
    return FichaCriticalComparisonRead(
        **{key: value for key, value in comparison.items() if key != "items"},
        items=page,
        code_descriptions=preferred_descriptions(
            session,
            batch.id,
            {
                code
                for vehicle in page
                for item in vehicle["components"]
                for code in (item.get("progress", {}).get("evidence") or {}).get("codes", [])
            },
        ),
        total=len(filtered),
        offset=offset,
        limit=limit,
        families=sorted(
            {
                normalize_identifier(item.get("family"))
                for item in source_rows
                if normalize_identifier(item.get("family"))
            }
        ),
        operational_statuses=sorted(
            {
                normalize_identifier(item.get("operational_status"))
                for item in source_rows
                if normalize_identifier(item.get("operational_status"))
            }
        ),
        state_options=[
            {"value": value.value, "label": label} for value, label in CRITICAL_STATE_LABELS.items()
        ],
        sort_options=[
            {"value": value.value, "label": label} for value, label in CRITICAL_SORT_LABELS.items()
        ],
        batch_key=batch.batch_key,
        calculated_at=run.published_at if run else None,
        calculation_id=run.id if run else None,
    )


def _component_code_slice(session, run, component, system, code, items):
    options = get_payload(session, run.id, "ficha-code-options", identity(component, system)) or {}
    available = bool(get_payload(session, run.id, "ficha-code-usage-ready"))
    selected = normalize_identifier(code).upper() or None
    codes = options.get("codes", [])
    if selected and not available:
        raise HTTPException(503, "Esta publicación todavía no dispone de usos por código.")
    if selected and selected not in codes:
        raise HTTPException(422, "El código no pertenece al componente de esta publicación.")
    if selected:
        identities = [
            code_usage_identity(component, system, selected, item["padron"]) for item in items
        ]
        usages = (
            {
                row.payload["padron"]: row.payload
                for row in session.scalars(
                    query_rows(run.id, "ficha-code-use").where(
                        PublishedQueryData.identity.in_(identities)
                    )
                )
            }
            if identities
            else {}
        )
        items = [
            {**item, "code_usage": usages.get(item["padron"], empty_code_usage(selected))}
            for item in items
        ]
    return {
        "items": items,
        "code_options": codes,
        "code_descriptions": preferred_descriptions(session, run.batch_id, codes),
        "selected_code": selected,
        "code_usage_available": available,
    }


@router.get("/componentes/detalle", response_model=FichaComponentDetailRead)
def get_ficha_component(
    session: DatabaseSession,
    component: Annotated[str, Query(min_length=1, max_length=200)],
    system: Annotated[str, Query(max_length=200)] = "",
    code: Annotated[str, Query(max_length=100)] = "",
    calculation_id: UUID | None = None,
    family: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None, Query(max_length=500)
    ] = None,
    component_state: Annotated[
        list[Annotated[str, Field(max_length=100)]] | None, Query(alias="state", max_length=500)
    ] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> FichaComponentDetailRead:
    batch, run = _ficha_publication(session, calculation_id)
    prepared = (
        get_payload(session, run.id, "ficha-detail", identity(component, system)) if run else None
    )
    if prepared is not None:
        key = identity(component, system)
        statement = query_rows(run.id, "ficha-detail-row").where(
            PublishedQueryData.identity >= key + "|", PublishedQueryData.identity < key + "~"
        )
        families = [
            normalize_identifier(v).upper() for v in family or [] if normalize_identifier(v)
        ]
        states = [
            normalize_identifier(v).upper()
            for v in component_state or []
            if normalize_identifier(v)
        ]
        if families:
            statement = statement.where(
                func.upper(PublishedQueryData.payload["family"].as_string()).in_(families)
            )
        if states:
            statement = statement.where(
                func.upper(PublishedQueryData.payload["state"].as_string()).in_(states)
            )
        total = session.scalar(select(func.count()).select_from(statement.subquery()))
        rows = session.scalars(
            statement.order_by(PublishedQueryData.identity).offset(offset).limit(limit)
        )
        return FichaComponentDetailRead(
            **prepared,
            **_component_code_slice(
                session, run, component, system, code, [r.payload for r in rows]
            ),
            total=total,
            offset=offset,
            limit=limit,
            batch_key=batch.batch_key,
            calculated_at=run.published_at,
            calculation_id=run.id,
        )
    detail = (
        build_component_fleet_detail(
            _fleet_source_rows(session, batch.id, run.id),
            component=component,
            system=system,
        )
        if run
        else None
    )
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Componente no encontrado en la ficha publicada.",
        )
    family_key = {
        normalize_identifier(value).upper() for value in family or [] if normalize_identifier(value)
    }
    state_key = {
        normalize_identifier(value).upper()
        for value in component_state or []
        if normalize_identifier(value)
    }
    filtered = [
        item
        for item in detail["items"]
        if (not family_key or (item["family"] or "").upper() in family_key)
        and (not state_key or item["state"].upper() in state_key)
    ]
    return FichaComponentDetailRead(
        **{key: value for key, value in detail.items() if key != "items"},
        **_component_code_slice(
            session, run, component, system, code, filtered[offset : offset + limit]
        ),
        total=len(filtered),
        offset=offset,
        limit=limit,
        batch_key=batch.batch_key,
        calculated_at=run.published_at,
        calculation_id=run.id,
    )


@router.get("/padrones", response_model=FichaPanelRead)
def list_ficha_vehicles(
    session: DatabaseSession,
    query: Annotated[str, Query(max_length=100)] = "",
    family: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None, Query(max_length=500)
    ] = None,
    operational_status: Annotated[
        list[Annotated[str, Field(max_length=100)]] | None, Query(max_length=500)
    ] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> FichaPanelRead:
    batch = _latest_batch(session)
    run = _latest_calculation_run(session, batch.id)
    run_id = run.id if run else UUID(int=0)
    statement = (
        select(ImportedVehicle, DerivedPreventiveStatus)
        .outerjoin(
            DerivedPreventiveStatus,
            (DerivedPreventiveStatus.padron == ImportedVehicle.padron)
            & (DerivedPreventiveStatus.calculation_run_id == run_id),
        )
        .where(ImportedVehicle.batch_id == batch.id)
    )
    if query.strip():
        statement = statement.where(
            search_condition(ImportedVehicle.padron, normalize_identifier(query), exact=True)
        )
    if family and any(family):
        statement = statement.where(ImportedVehicle.family.in_(family))
    if operational_status and any(operational_status):
        statement = statement.where(ImportedVehicle.operational_status.in_(operational_status))
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = session.execute(statement.order_by(ImportedVehicle.padron).offset(offset).limit(limit))
    return FichaPanelRead(
        items=[_vehicle_read(vehicle, result) for vehicle, result in rows],
        total=total,
        offset=offset,
        limit=limit,
        families=list(
            session.scalars(
                select(ImportedVehicle.family)
                .where(
                    ImportedVehicle.batch_id == batch.id,
                    ImportedVehicle.family.is_not(None),
                    ImportedVehicle.family != "",
                )
                .distinct()
                .order_by(ImportedVehicle.family)
            )
        ),
        operational_statuses=list(
            session.scalars(
                select(ImportedVehicle.operational_status)
                .where(
                    ImportedVehicle.batch_id == batch.id,
                    ImportedVehicle.operational_status.is_not(None),
                    ImportedVehicle.operational_status != "",
                )
                .distinct()
                .order_by(ImportedVehicle.operational_status)
            )
        ),
        batch_key=batch.batch_key,
        calculated_at=run.published_at if run else None,
        calculation_id=run.id if run else None,
    )


@router.get("/padrones/{padron}", response_model=FichaVehicleDetailRead)
def get_ficha_vehicle(
    padron: str, session: DatabaseSession, calculation_id: UUID | None = None
) -> FichaVehicleDetailRead:
    batch, run = _ficha_publication(session, calculation_id)
    normalized_padron = normalize_identifier(padron)
    vehicle = session.scalar(
        select(ImportedVehicle).where(
            ImportedVehicle.batch_id == batch.id,
            ImportedVehicle.padron == normalized_padron,
        )
    )
    if vehicle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Padron no encontrado.")
    result = (
        session.scalar(
            select(DerivedPreventiveStatus).where(
                DerivedPreventiveStatus.calculation_run_id == run.id,
                DerivedPreventiveStatus.padron == normalized_padron,
            )
        )
        if run
        else None
    )
    sheet = (
        VehicleComponentSheetRead.model_validate(result.vehicle_component_sheet)
        if result and result.vehicle_component_sheet
        else None
    )
    return FichaVehicleDetailRead(
        code_descriptions=preferred_descriptions(
            session,
            batch.id,
            {
                code
                for item in (sheet.components if sheet else [])
                for code in [*item.catalog_codes, *item.last_codes]
            },
        ),
        vehicle=_vehicle_read(vehicle, result),
        preventive_status=(_preventive_status_read(run, result) if run and result else None),
        component_sheet=sheet,
        batch_key=batch.batch_key,
        calculation_id=run.id if run else None,
        calculated_at=run.published_at if run else None,
    )
