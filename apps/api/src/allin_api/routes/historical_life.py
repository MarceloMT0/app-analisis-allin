"""Read-only selection of worker-published historical statistics and evidence."""

from typing import Annotated
from uuid import UUID

from allin_contracts.historical_life import (
    HistoricalCondition,
    HistoricalGrouping,
    HistoricalLifeIntervalsRead,
    HistoricalLifePanelRead,
    HistoricalLifeSummaryRead,
)
from allin_core.identifiers import normalize_identifier
from allin_core.preventive_status import normalize_family
from allin_persistence import (
    CalculationRun,
    DerivedHistoricalLifeInterval,
    DerivedHistoricalLifeSnapshot,
    ImportBatch,
)
from allin_persistence.products import product_run_id
from allin_persistence.sites import evidence_map, participation
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from allin_api.routes.preventivos import DatabaseSession, _latest_batch, _latest_calculation_run

router = APIRouter(prefix="/analisis/vida-historica", tags=["analisis"])


@router.get("", response_model=HistoricalLifePanelRead)
def historical_life(
    session: DatabaseSession,
    component: Annotated[str, Query(max_length=300)] = "",
    system: Annotated[str | None, Query(max_length=300)] = None,
    family: Annotated[str, Query(max_length=200)] = "",
    code: Annotated[str, Query(max_length=200)] = "",
    condition: HistoricalCondition = "GLOBAL",
    group_by: HistoricalGrouping = "family",
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    calculation_id: UUID | None = None,
    site: Annotated[list[str] | None, Query()] = None,
) -> HistoricalLifePanelRead:
    if calculation_id is not None:
        run = session.get(CalculationRun, calculation_id)
        if (
            run is None
            or run.status != "published"
            or run.published_at is None
            or run.calculation_type != "preventive_status"
        ):
            raise HTTPException(404, "La publicación solicitada no está disponible.")
        batch = session.get(ImportBatch, run.batch_id)
    else:
        batch = _latest_batch(session)
        run = _latest_calculation_run(session, batch.id)
    if run is None or run.published_at is None:
        raise HTTPException(503, "No hay cálculo publicado.")
    marker = session.scalar(
        select(DerivedHistoricalLifeSnapshot).where(
            DerivedHistoricalLifeSnapshot.calculation_run_id
            == product_run_id(session, run.id, "historical"),
            DerivedHistoricalLifeSnapshot.component == "",
            DerivedHistoricalLifeSnapshot.system == "",
        )
    )
    if marker is None:
        raise HTTPException(503, "La vida histórica está pendiente de cálculo.")
    system_selected = system is not None
    component, system = (
        normalize_identifier(component).upper(),
        normalize_identifier(system).upper(),
    )
    family, code = normalize_family(family), normalize_identifier(code).upper()
    options = session.execute(
        select(
            DerivedHistoricalLifeSnapshot.component,
            DerivedHistoricalLifeSnapshot.system,
        )
        .where(
            DerivedHistoricalLifeSnapshot.calculation_run_id
            == product_run_id(session, run.id, "historical"),
            DerivedHistoricalLifeSnapshot.component != "",
        )
        .order_by(DerivedHistoricalLifeSnapshot.component, DerivedHistoricalLifeSnapshot.system)
    ).all()
    snapshot = None
    if component and system_selected:
        snapshot = session.scalar(
            select(DerivedHistoricalLifeSnapshot).where(
                DerivedHistoricalLifeSnapshot.calculation_run_id
                == product_run_id(session, run.id, "historical"),
                DerivedHistoricalLifeSnapshot.component == component,
                DerivedHistoricalLifeSnapshot.system == system,
            )
        )
        if snapshot is None:
            raise HTTPException(404, "No hay historial publicado para ese componente y sistema.")
    elif component or system:
        raise HTTPException(422, "Selecciona componente y sistema juntos.")
    payload = snapshot.payload if snapshot else {}
    summaries = payload.get("summaries", [])
    if site:
        from allin_core.historical_life import observation_metrics

        observations = list(
            session.scalars(
                select(DerivedHistoricalLifeInterval).where(
                    DerivedHistoricalLifeInterval.calculation_run_id
                    == product_run_id(session, run.id, "historical"),
                    DerivedHistoricalLifeInterval.component == component,
                    DerivedHistoricalLifeInterval.system == system,
                    participation(
                        session, run.id, "historical", DerivedHistoricalLifeInterval.id, site
                    ),
                )
            )
        )
        summaries = [
            {
                **reference,
                **observation_metrics(
                    [
                        row
                        for row in observations
                        if (not reference["family"] or reference["family"] == row.family)
                        and (not reference["code"] or reference["code"] == row.code)
                        and (
                            reference["condition"] == "GLOBAL"
                            or reference["condition"] == row.condition
                        )
                    ],
                    payload.get("minimum_intervals", 4),
                ),
            }
            for reference in summaries
        ]
    summary = next(
        (
            s
            for s in summaries
            if (s["family"], s["code"], s["condition"]) == (family, code, condition)
        ),
        HistoricalLifeSummaryRead(family=family, code=code, condition=condition).model_dump(),
    )
    items = []
    for row in summaries:
        if not (row["valid_intervals"] or row["excluded_intervals"]):
            continue
        if row["condition"] == "GLOBAL" or (
            condition != "GLOBAL" and row["condition"] != condition
        ):
            continue
        if group_by == "family":
            include = (
                bool(row["family"])
                and row["code"] == code
                and (not family or row["family"] == family)
            )
        elif group_by == "code":
            include = (
                bool(row["code"]) and row["family"] == family and (not code or row["code"] == code)
            )
        else:
            include = (
                bool(row["family"] and row["code"])
                and (not family or row["family"] == family)
                and (not code or row["code"] == code)
            )
        if include:
            items.append(row)
    items.sort(
        key=lambda row: (
            -row["valid_intervals"],
            -row["excluded_intervals"],
            row["family"],
            row["code"],
            row["condition"],
        )
    )
    return HistoricalLifePanelRead.model_validate(
        {
            "rules_version": marker.payload["rules_version"],
            "selection_required": snapshot is None,
            "component": component,
            "system": system,
            "summary": summary,
            "comparisons": [
                r
                for r in summaries
                if r["family"] == family
                and r["code"] == code
                and r["condition"] in {"GLOBAL", "NUEVO", "REPARADO"}
            ],
            "items": items[offset : offset + limit],
            "total": len(items),
            "offset": offset,
            "limit": limit,
            "minimum_intervals": payload.get("minimum_intervals", 4),
            "component_options": [{"component": c, "system": s} for c, s in options],
            "families": sorted({r["family"] for r in summaries if r["family"]}),
            "codes": sorted({r["code"] for r in summaries if r["code"]}),
            "condition": condition,
            "group_by": group_by,
            "cutoff_date": marker.payload["cutoff_date"],
            "batch_key": batch.batch_key,
            "calculation_id": run.id,
            "calculated_at": run.published_at,
        }
    )


@router.get("/intervalos", response_model=HistoricalLifeIntervalsRead)
def historical_intervals(
    session: DatabaseSession,
    calculation_id: UUID,
    component: Annotated[str, Query(min_length=1, max_length=300)],
    system: Annotated[str, Query(max_length=300)],
    site: Annotated[list[str] | None, Query()] = None,
    family: Annotated[str, Query(max_length=200)] = "",
    code: Annotated[str, Query(max_length=200)] = "",
    condition: HistoricalCondition = "GLOBAL",
    valid: bool | None = None,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> HistoricalLifeIntervalsRead:
    run = session.get(CalculationRun, calculation_id)
    if (
        run is None
        or run.status != "published"
        or run.published_at is None
        or run.calculation_type != "preventive_status"
    ):
        raise HTTPException(404, "El cálculo consultado no está publicado.")
    model = DerivedHistoricalLifeInterval
    filters = [
        model.calculation_run_id == product_run_id(session, run.id, "historical"),
        model.component == normalize_identifier(component).upper(),
        model.system == normalize_identifier(system).upper(),
    ]
    if family:
        filters.append(model.family == normalize_family(family))
    if code:
        filters.append(model.code == normalize_identifier(code).upper())
    if condition != "GLOBAL":
        filters.append(model.condition == condition)
    if valid is not None:
        filters.append(model.valid.is_(valid))
    if site:
        filters.append(participation(session, run.id, "historical", model.id, site))
    total = session.scalar(select(func.count()).select_from(model).where(*filters)) or 0
    rows = session.scalars(
        select(model)
        .where(*filters)
        .order_by(
            model.end_date.desc(),
            model.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    )
    rows = list(rows)
    sites = evidence_map(session, run.id, "historical", [r.id for r in rows])
    return HistoricalLifeIntervalsRead.model_validate(
        {
            "items": [
                {
                    **{
                        key: getattr(row, key)
                        for key in (
                            "id",
                            "padron",
                            "family",
                            "code",
                            "condition",
                            "start_date",
                            "end_date",
                            "start_km",
                            "end_km",
                            "distance_km",
                            "valid",
                            "issue",
                        )
                    },
                    **row.evidence,
                    **sites.get(str(row.id), {}),
                }
                for row in rows
            ],
            "total": total,
            "offset": offset,
            "limit": limit,
            "calculation_id": calculation_id,
        }
    )
