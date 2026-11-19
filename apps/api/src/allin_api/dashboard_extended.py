"""Read-only advanced dashboard endpoint over shared immutable fact products."""

from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from allin_contracts.analysis import AnalysisComponentScope
from allin_contracts.dashboard import CATALOG, DashboardCardRead
from allin_contracts.sites import SITE_SCOPES
from allin_core.dashboard import MissingDashboardFacts, describe
from allin_persistence.performance_models import CalculationInputSnapshot
from fastapi import APIRouter, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy import select

from allin_api.dashboard_data import fact_rows
from allin_api.published_cache import cached_publication_read
from allin_api.published_context import preventive_publication
from allin_api.routes.preventivos import DatabaseSession

router = APIRouter(prefix="/analisis/panel", tags=["analisis"])


@router.get("/elemento", response_model=DashboardCardRead)
@cached_publication_read
def element(
    session: DatabaseSession,
    calculation_id: UUID,
    card: str,
    site: Annotated[list[str] | None, Query()] = None,
    family: Annotated[list[str] | None, Query()] = None,
    padron: Annotated[list[str] | None, Query()] = None,
    component_scope: str | None = None,
    system: str | None = None,
    condition: str | None = None,
    unit: str | None = None,
    origin: str | None = None,
    maintenance: str | None = Query(None, max_length=200),
    states: Annotated[list[str] | None, Query()] = None,
    case_type: Annotated[list[str] | None, Query()] = None,
    severity: Annotated[list[str] | None, Query()] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    horizon: int = Query(90, ge=30, le=90),
    offset: int = Query(0, ge=0, le=1000000),
    top: int = Query(10, ge=5, le=30),
    case_id: int | None = Query(None, ge=1),
    code: str = Query("", max_length=200),
    work_order: str = Query("", max_length=200),
    query: str = Query("", max_length=200),
    evidence: bool = False,
):

    if card not in CATALOG:
        raise HTTPException(422, "Tarjeta no reconocida.")

    if date_from and date_to and date_from > date_to or horizon not in (30, 60, 90):
        raise HTTPException(422, "Período u horizonte inválido.")

    if component_scope is not None:
        try:
            AnalysisComponentScope.model_validate_json(component_scope)

        except ValidationError:
            raise HTTPException(422, "Componente y sistema inválidos.") from None

    batch, run = preventive_publication(session, calculation_id)

    meta = dict(calculation_id=run.id, batch_key=batch.batch_key)

    spec = CATALOG[card]

    if evidence and spec["domain"] != "historical_demand":
        raise HTTPException(422, "Esta tarjeta no ofrece evidencia de demanda histórica.")

    if (component_scope is not None or system is not None) and spec["domain"] in (
        "fleet",
        "preventive",
        "issues",
        "compliance",
        "maintenance_history",
        "publication",
        "bus_timeline",
    ):
        raise HTTPException(422, "Esta tarjeta no admite un filtro de componente o sistema.")

    start, end = str(date_from) if date_from else None, str(date_to) if date_to else None

    cutoff = session.scalar(
        select(
            CalculationInputSnapshot.payload["preventive_cutoff"]["effective_date"].as_string()
        ).where(CalculationInputSnapshot.calculation_run_id == run.id)
    )

    filters = dict(
        site=site if spec["domain"] in SITE_SCOPES else None,
        family=family,
        padron=padron,
        component_scope=component_scope,
        system=system,
        condition=condition,
        unit=unit,
        origin=origin,
        maintenance=maintenance,
        states=states,
        case_type=case_type,
        severity=severity,
        horizon=horizon,
        offset=offset,
        top=top,
        case_id=case_id,
        code=code,
        work_order=work_order,
        query=query,
        evidence=evidence,
    )

    # Cost completeness needs explicit matching, only for cards that request it.

    filters["need_case_cost"] = spec.get("measure") in (
        "cost",
        "ot_cost",
    ) or "cost_complete" in spec.get("where", {})

    source_start = start

    if spec.get("operation") in ("variation", "comparison") and date_from and date_to:
        source_start = str(date_from - timedelta(days=(date_to - date_from).days + 1))

    context = (
        "Período seleccionado"
        if spec["time"] == "period"
        else f"Próximos {horizon} días"
        if spec["time"] == "horizon"
        else "Al corte"
    )

    if site:
        context += (
            " · Con salidas en " + ", ".join(site)
            if filters["site"]
            else " · Global · Sede no aplica"
        )

    try:
        records = fact_rows(session, run, spec["domain"], filters, source_start, end, cutoff)

        if spec.get("operation") == "events":
            records = [
                {
                    **r,
                    **{
                        k: e.get(k) for k in ("date", "work_order", "quantity", "unit", "condition")
                    },
                    "code": " · ".join(e.get("codes", [])),
                    "description": " · ".join(e.get("descriptions", [])),
                }
                for r in records
                for e in r.get("events", [])
            ]

        if spec["domain"] == "historical_demand":
            from allin_core.historical_demand_dashboard import describe_historical_demand

            result = describe_historical_demand(spec, records, filters)

            context += " · respaldo automático de 12/24 meses al corte"

        else:
            result = describe(spec, records, filters, date_from=start, date_to=end, cutoff=cutoff)

        return DashboardCardRead(**meta, **result, cutoff=cutoff, context=context)

    except MissingDashboardFacts as error:
        return DashboardCardRead(
            **meta, available=False, reason=str(error), cutoff=cutoff, context=context
        )
