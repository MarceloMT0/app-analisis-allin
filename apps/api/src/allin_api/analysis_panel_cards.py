"""Bounded aggregates over published results, without recalculating business rules."""

from datetime import date, timedelta

from allin_core.preventive_filters import matching_display_states
from allin_persistence import DerivedHistoricalLifeInterval as Interval
from allin_persistence import DerivedPreventiveStatus as Preventive
from allin_persistence import DerivedProjectionSnapshot as Projection
from allin_persistence.performance_models import PublishedQueryData as Published
from allin_persistence.products import product_run_id
from allin_persistence.published_queries import get_payload, projection_query_origin, query_rows
from fastapi import HTTPException
from sqlalchemy import func, select


def aggregate_card(
    session,
    run,
    domain,
    family,
    padron,
    scope,
    system,
    condition,
    date_from,
    date_to,
    states,
    horizon,
    unit,
    origin,
    site=None,
):
    from allin_api.analysis_panel import scope_filter

    def fleet(base, family_column, padron_column):
        if family:
            base.append(family_column.in_(family))
        if padron:
            base.append(padron_column.in_(padron))
        return base

    if domain == "historical":
        base = fleet(
            [Interval.calculation_run_id == product_run_id(session, run.id, "historical")],
            Interval.family,
            Interval.padron,
        )
        if site:
            from allin_persistence.sites import participation

            base.append(participation(session, run.id, "historical", Interval.id, site))
        base.extend(scope_filter(Interval, scope))
        if system is not None:
            base.append(Interval.system == system)
        if condition:
            base.append(Interval.condition == condition)
        if date_from:
            base.append(Interval.end_date >= date_from)
        if date_to:
            base.append(Interval.end_date <= date_to)
        groups = session.execute(
            select(Interval.valid, func.count()).where(*base).group_by(Interval.valid)
        ).all()
        counts = dict(groups)
        return dict(
            value=counts.get(True, 0),
            excluded=counts.get(False, 0),
            rows=[],
            context="Intervalos finalizados en el período",
        )

    if domain in ("preventive", "composition"):
        base = fleet(
            [Preventive.calculation_run_id == run.id], Preventive.family, Preventive.padron
        )
        if states:
            available = session.scalars(select(Preventive.display_state).where(*base).distinct())
            base.append(Preventive.display_state.in_(matching_display_states(available, states)))
        column = (
            Preventive.display_state if domain == "preventive" else Preventive.operational_status
        )
        groups = session.execute(
            select(column, func.count())
            .where(*base)
            .group_by(column)
            .order_by(func.count().desc(), column)
        ).all()
        attention = matching_display_states(
            [label for label, _ in groups], ["vencido", "proximo", "revisar"]
        )
        return dict(
            value=sum(n for _, n in groups),
            attention=sum(n for label, n in groups if label in attention),
            rows=[dict(label=label or "Sin dato", value=n) for label, n in groups],
            context="Al corte de la publicación",
        )

    if domain == "parts":
        if get_payload(session, run.id, "ready") is None:
            raise HTTPException(409, "Esta publicación no tiene el detalle preparado de piezas.")
        item = Published.payload["sheet"]["components"][0]
        base = list(query_rows(run.id, "ficha-source").whereclause.clauses)
        fleet(
            base, Published.payload["family"].as_string(), Published.payload["padron"].as_string()
        )
        if scope:
            from allin_contracts.analysis import AnalysisComponentScope

            pair = AnalysisComponentScope.model_validate_json(scope).root
            base.extend(
                [item["component"].as_string() == pair[0], item["system"].as_string() == pair[1]]
            )
        if system is not None:
            base.append(item["system"].as_string() == system)
        state = item["state"].as_string()
        if states:
            base.append(state.in_(states))
        groups = session.execute(
            select(state, func.count())
            .where(*base)
            .group_by(state)
            .order_by(func.count().desc(), state)
        ).all()
        return dict(
            value=sum(n for _, n in groups),
            rows=[dict(label=label or "Sin dato", value=n) for label, n in groups],
            context="Posiciones padrón–componente · al corte",
        )

    source = projection_query_origin(session, run.id)
    if (
        session.execute(
            select(Published.identity)
            .where(Published.calculation_run_id == source, Published.kind == "projection-summary")
            .limit(1)
        ).first()
        is None
    ):
        raise HTTPException(409, "La demanda de esta publicación todavía no está preparada.")
    snapshot = session.execute(
        select(
            Projection.payload["cutoff_date"].as_string(),
            Projection.payload["rules_version"].as_string(),
        ).where(
            Projection.calculation_run_id == product_run_id(session, run.id, "projection"),
            Projection.horizon_days == 90,
        )
    ).first()
    if not snapshot or snapshot[1] != "preventive-projection-v2":
        raise HTTPException(
            409, "Esta publicación no contiene necesidades trazables. Actualiza los datos."
        )
    end = (date.fromisoformat(snapshot[0]) + timedelta(days=horizon)).isoformat()
    p = Published.payload
    base = [
        Published.calculation_run_id == source,
        Published.kind == "projection-need",
        p["projected_date"].as_string() <= end,
    ]
    fleet(base, p["family"].as_string(), p["padron"].as_string())
    if scope:
        from allin_contracts.analysis import AnalysisComponentScope

        pair = AnalysisComponentScope.model_validate_json(scope).root
        base.extend([p["component"].as_string() == pair[0], p["system"].as_string() == pair[1]])
    if system is not None:
        base.append(p["system"].as_string() == system)
    if unit is not None:
        base.append(p["unit"].as_string() == unit)
    if origin is not None:
        base.append(p["selection_origin"].as_string() == origin)
    prefix = f"{horizon:03}|"
    # The worker owns resolution, including ambiguous components and units.
    # Read only its prepared identities once. NOT IN over wide JSON rows can
    # otherwise be materialized and rescanned once per projected need in PostgreSQL.
    unresolved_ids = list(
        session.scalars(
            select(p["need_id"].as_string()).where(
                Published.calculation_run_id == source,
                Published.kind == "projection-unresolved",
                Published.identity >= prefix,
                Published.identity < prefix + "~",
            )
        )
    )
    pending = p["need_id"].as_string().in_(unresolved_ids)
    total = session.scalar(select(func.count()).select_from(Published).where(*base)) or 0
    unresolved = (
        session.scalar(select(func.count()).select_from(Published).where(*base, pending)) or 0
    )
    cost, priced = session.execute(
        select(
            func.sum(p["estimated_cost"].as_float()), func.count(p["estimated_cost"].as_float())
        ).where(*base, ~pending)
    ).one()
    return dict(
        value=total,
        unresolved=unresolved,
        cost=float(cost) if cost is not None else None,
        unpriced=total - unresolved - priced,
        rows=[],
        context=f"Próximos {horizon} días · desde {snapshot[0]}",
    )
