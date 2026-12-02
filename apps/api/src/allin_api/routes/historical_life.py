"""Read-only selection of worker-published historical statistics and evidence."""

from collections import defaultdict
from typing import Annotated
from uuid import UUID

from allin_contracts.historical_life import (
    HistoricalCondition,
    HistoricalGrouping,
    HistoricalLifeIntervalsRead,
    HistoricalLifePanelRead,
    HistoricalLifeSummaryRead,
)
from allin_core.historical_life import observation_buckets, observation_metrics
from allin_core.identifiers import normalize_identifier
from allin_core.preventive_status import normalize_family
from allin_persistence import (
    DerivedHistoricalLifeInterval,
    DerivedHistoricalLifeSnapshot,
)
from allin_persistence.erp_summary import preferred_descriptions
from allin_persistence.products import product_run_id
from allin_persistence.publications import published_run
from allin_persistence.sites import evidence_map, participation
from fastapi import APIRouter, HTTPException, Query
from pydantic import StringConstraints
from sqlalchemy import func, select

from allin_api.routes.preventivos import DatabaseSession, vehicle_publication

router = APIRouter(prefix="/analisis/vida-historica", tags=["analisis"])
HistoricalCode = Annotated[str, StringConstraints(max_length=200)]


def _historical_publication(session, calculation_id):
    batch, run = vehicle_publication(session, calculation_id)
    if run is None or run.published_at is None:
        raise HTTPException(503, "No hay cálculo publicado.")
    origin = product_run_id(session, run.id, "historical")
    marker = session.scalar(
        select(DerivedHistoricalLifeSnapshot).where(
            DerivedHistoricalLifeSnapshot.calculation_run_id == origin,
            DerivedHistoricalLifeSnapshot.component == "",
            DerivedHistoricalLifeSnapshot.system == "",
        )
    )
    if marker is None:
        raise HTTPException(503, "La vida histórica está pendiente de cálculo.")
    return batch, run, origin, marker


def _group_dimension(value, selected, *, exact):
    if exact:
        return value == selected
    return bool(value) and (not selected or value == selected)


def _matches_group(row, family, code, group_by):
    return _group_dimension(row["family"], family, exact=group_by == "code") and _group_dimension(
        row["code"], code, exact=group_by == "family"
    )


def _group_items(summaries, family, code, condition, group_by):
    items = [
        row
        for row in summaries
        if (row["valid_intervals"] or row["excluded_intervals"])
        and row["condition"] != "GLOBAL"
        and (condition == "GLOBAL" or row["condition"] == condition)
        and _matches_group(row, family, code, group_by)
    ]
    items.sort(
        key=lambda row: (
            -row["valid_intervals"],
            -row["excluded_intervals"],
            row["family"],
            row["code"],
            row["condition"],
        )
    )
    return items


def _historical_options(session, origin):
    model = DerivedHistoricalLifeSnapshot
    return session.execute(
        select(model.component, model.system)
        .where(model.calculation_run_id == origin, model.component != "")
        .order_by(model.component, model.system)
    ).all()


def _historical_selection(session, origin, component, system, system_selected):
    if component and system_selected:
        snapshot = session.scalar(
            select(DerivedHistoricalLifeSnapshot).where(
                DerivedHistoricalLifeSnapshot.calculation_run_id == origin,
                DerivedHistoricalLifeSnapshot.component == component,
                DerivedHistoricalLifeSnapshot.system == system,
            )
        )
        if snapshot is None:
            raise HTTPException(404, "No hay historial publicado para ese componente y sistema.")
        return snapshot
    elif component or system:
        raise HTTPException(422, "Selecciona componente y sistema juntos.")
    return None


def _selected_codes(codes):
    return {code for raw in codes or [] if (code := normalize_identifier(raw).upper())}


def _observation_buckets(session, run, origin, component, system, site, codes):
    model = DerivedHistoricalLifeInterval
    selected = select(model).where(
        model.calculation_run_id == origin,
        model.component == component,
        model.system == system,
    )
    if site:
        selected = selected.where(participation(session, run.id, "historical", model.id, site))
    if codes:
        selected = selected.where(model.code.in_(sorted(codes)))
    return observation_buckets(session.scalars(selected))


def _combined_code_references(references):
    groups = defaultdict(list)
    for row in references:
        groups[row["family"], row["condition"]].append(row)
    return [
        {
            "family": family,
            "code": "",
            "condition": condition,
            "metric_kind": (
                "output_interval"
                if any(row.get("metric_kind") == "output_interval" for row in rows)
                else "observed_life"
            ),
            "frequency_min_km": min(
                (
                    row["frequency_min_km"]
                    for row in rows
                    if row.get("frequency_min_km") is not None
                ),
                default=None,
            ),
            "frequency_max_km": max(
                (
                    row["frequency_max_km"]
                    for row in rows
                    if row.get("frequency_max_km") is not None
                ),
                default=None,
            ),
            "missing_references": sum(row.get("missing_references", 0) for row in rows),
        }
        for (family, condition), rows in groups.items()
    ]


def _filtered_summaries(session, run, origin, component, system, site, codes, payload):
    references = payload.get("summaries", [])
    multiple_codes = len(codes) > 1
    if not site and not multiple_codes:
        return references
    if multiple_codes:
        references = [row for row in references if row["code"] in codes]
    buckets = _observation_buckets(
        session, run, origin, component, system, site, codes if multiple_codes else set()
    )
    minimum = payload.get("minimum_intervals", 4)

    def with_metrics(row):
        scope = (component, system, row["family"], row["code"], row["condition"])
        return {**row, **observation_metrics(buckets.get(scope, []), minimum)}

    summaries = [with_metrics(row) for row in references] if site else references
    if multiple_codes:
        summaries.extend(with_metrics(row) for row in _combined_code_references(references))
    return summaries


@router.get("", response_model=HistoricalLifePanelRead)
def historical_life(
    session: DatabaseSession,
    component: Annotated[str, Query(max_length=300)] = "",
    system: Annotated[str | None, Query(max_length=300)] = None,
    family: Annotated[str, Query(max_length=200)] = "",
    code: Annotated[list[HistoricalCode] | None, Query()] = None,
    condition: HistoricalCondition = "GLOBAL",
    group_by: HistoricalGrouping = "family",
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    calculation_id: UUID | None = None,
    site: Annotated[list[str] | None, Query()] = None,
    include_options: bool = True,
) -> HistoricalLifePanelRead:
    batch, run, origin, marker = _historical_publication(session, calculation_id)
    system_selected = system is not None
    component, system = (
        normalize_identifier(component).upper(),
        normalize_identifier(system).upper(),
    )
    codes = _selected_codes(code)
    family = normalize_family(family)
    exact_code = next(iter(codes)) if len(codes) == 1 else ""
    snapshot = _historical_selection(session, origin, component, system, system_selected)
    payload = snapshot.payload if snapshot else {}
    summaries = _filtered_summaries(session, run, origin, component, system, site, codes, payload)
    references = payload.get("summaries", [])
    options = _historical_options(session, origin) if include_options else []
    available_codes = (
        sorted({r["code"] for r in references if r["code"]}) if include_options else []
    )
    summary = next(
        (
            s
            for s in summaries
            if (s["family"], s["code"], s["condition"]) == (family, exact_code, condition)
        ),
        HistoricalLifeSummaryRead(family=family, code=exact_code, condition=condition).model_dump(),
    )
    items = _group_items(summaries, family, exact_code, condition, group_by)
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
                and r["code"] == exact_code
                and r["condition"] in {"GLOBAL", "NUEVO", "REPARADO"}
            ],
            "items": items[offset : offset + limit],
            "total": len(items),
            "offset": offset,
            "limit": limit,
            "minimum_intervals": payload.get("minimum_intervals", 4),
            "component_options": [{"component": c, "system": s} for c, s in options],
            "families": sorted({r["family"] for r in references if r["family"]})
            if include_options
            else [],
            "codes": available_codes,
            "code_descriptions": (
                preferred_descriptions(session, batch.id, available_codes)
                if available_codes
                else {}
            ),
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
    code: Annotated[list[HistoricalCode] | None, Query()] = None,
    condition: HistoricalCondition = "GLOBAL",
    valid: bool | None = None,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> HistoricalLifeIntervalsRead:
    run = published_run(session, calculation_id, "preventive_status")
    if run is None:
        raise HTTPException(404, "El cálculo consultado no está publicado.")
    model = DerivedHistoricalLifeInterval
    filters = [
        model.calculation_run_id == product_run_id(session, run.id, "historical"),
        model.component == normalize_identifier(component).upper(),
        model.system == normalize_identifier(system).upper(),
    ]
    if family:
        filters.append(model.family == normalize_family(family))
    if codes := _selected_codes(code):
        filters.append(model.code.in_(sorted(codes)))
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
