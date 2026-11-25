"""Small immutable fact adapters for dashboard statistics; never current operations."""

from datetime import date, timedelta

from allin_core.dashboard import MissingDashboardFacts, recurrence
from allin_core.dashboard_cross import (
    compare_life_with_reference,
    component_needs_by_family,
    fleet_maintenance_counts,
)
from allin_core.preventive_filters import filter_state
from allin_persistence import (
    DerivedAnalysisMovement as BaseMovement,
)
from allin_persistence import (
    DerivedHistoricalLifeInterval as Interval,
)
from allin_persistence import (
    DerivedPreventiveStatus as Preventive,
)
from allin_persistence import (
    DerivedProjectionSnapshot as Projection,
)
from allin_persistence import (
    DerivedRepeatedOutputCase as Case,
)
from allin_persistence import (
    ImportedMaintenance,
    ImportedVehicle,
)
from allin_persistence.performance_models import CalculationInputSnapshot as Snapshot
from allin_persistence.performance_models import PublishedQueryData as Published
from allin_persistence.products import product_run_id
from allin_persistence.published_queries import (
    projection_query_origin,
    unresolved_projection_need_ids,
)
from allin_persistence.sites import movement_model, participation
from sqlalchemy import func, select

from allin_api.compiled_read_cache import CompiledReadCache

_cache = CompiledReadCache(capacity=4)
MISSING = {
    "grease": (
        "El ciclo de engrase aún no está publicado en esta copia web. Las salidas de grasa no "
        "lo sustituyen."
    ),
    "overhaul": (
        "Esta copia registra trabajos de componentes, pero no tiene fechas de ingreso/retorno "
        "ni hechos de overhaul. No se infiere duración desde esos trabajos."
    ),
    "verification": (
        "No se han publicado verificaciones de entrega por OT/fecha, cantidades parciales o "
        "instalaciones físicas. El checklist Allin se consulta por separado."
    ),
    "unpublished_history": (
        "El origen y el umbral de suficiencia de una referencia histórica seleccionada no "
        "están publicados. Los tamaños de muestra sí están disponibles."
    ),
    "unpublished_reference": (
        "No hay un desglose publicado separado de maestro y plan familiar para esta "
        "comparación. Puedes consultar la referencia vigente y su rango."
    ),
    "unpublished_detector": (
        "El detector de cantidades atípicas aún no está publicado en esta copia."
    ),
    "unpublished_catalog": (
        "Este indicador requiere un producto congelado de clasificación/validación que esta "
        "publicación no contiene. No se mezcla el catálogo editable actual con el corte."
    ),
}


def clean(value):
    if isinstance(value, (date,)):
        return value.isoformat()
    if hasattr(value, "as_tuple"):
        return float(value)
    return value


def _component_scope_pair(filters):
    from allin_contracts.analysis import AnalysisComponentScope

    raw = filters.get("component_scope")
    return AnalysisComponentScope.model_validate_json(raw).root if raw else None


def scope_conditions(model, filters):
    conditions = []
    for key in ("family", "padron"):
        if filters.get(key):
            conditions.append(getattr(model, key).in_(filters[key]))
    if pair := _component_scope_pair(filters):
        component, system = pair
        conditions.extend([model.component == component, model.system == system])
    if filters.get("system") is not None:
        conditions.append(model.system == filters["system"])
    if filters.get("condition") and hasattr(model, "condition"):
        conditions.append(model.condition == filters["condition"])
    return conditions


def _row_matches_component(row, pair, system):
    current_system = row.get("system", "")
    return (pair is None or (row.get("component"), current_system) == pair) and (
        system is None or current_system == system
    )


def _fleet_filter(filters, *, component=True):
    families = frozenset(filters.get("family") or ())
    vehicles = frozenset(filters.get("padron") or ())
    system = filters.get("system") if component else None
    pair = _component_scope_pair(filters) if component else None

    def matches(row):
        return (
            (not families or row.get("family") in families)
            and (not vehicles or row.get("padron") in vehicles)
            and _row_matches_component(row, pair, system)
        )

    return matches


def fact_rows(session, run, domain, filters, start, end, cutoff):
    if domain in MISSING:
        raise MissingDashboardFacts(MISSING[domain])
    # Limited cache: at most four compact filtered fact sets, keyed by engine and
    # exact immutable publication. All card types share a domain's same facts.
    scope = {
        k: v
        for k, v in filters.items()
        if k not in ("top", "offset", "query", "code", "work_order")
    }
    key = (session.get_bind(), run.id, domain, repr(sorted(scope.items())), start, end, cutoff)
    return _cache.get(key, lambda: _load(session, run, domain, filters, start, end, cutoff))


def _load(session, run, domain, filters, start, end, cutoff):
    if reader := _SCOPED_READERS.get(domain):
        return reader(session, run, filters)
    if reader := _PERIOD_READERS.get(domain):
        return reader(session, run, domain, filters, start, end)
    if domain == "historical":
        return _read_historical_life(session, run, filters, start, end)
    if domain in _CROSS_DOMAINS:
        return _read_cross_domain(session, run, domain, filters, start, end, cutoff)
    if domain in _FLEET_DOMAINS:
        return _read_fleet(session, run, domain, filters, cutoff)
    if domain in _MAINTENANCE_DOMAINS:
        return _read_maintenance(session, run, domain, filters)
    if domain == "publication":
        return _read_publication(session, run, cutoff)
    raise MissingDashboardFacts(
        "Este producto todavía no dispone del lector necesario; "
        "no se sustituyen sus datos por otro indicador."
    )


def _historical_demand_scope(statement, filters):
    payload = Published.payload
    if filters.get("family"):
        statement = statement.where(payload["family"].as_string().in_(filters["family"]))
    if pair := _component_scope_pair(filters):
        component, system = pair
        statement = statement.where(
            payload["component"].as_string() == component, payload["system"].as_string() == system
        )
    if filters.get("system") is not None:
        statement = statement.where(payload["system"].as_string() == filters["system"])
    return statement


def _historical_demand_evidence_scope(statement, source, selected_buses):
    payload = Published.payload
    scopes = select(payload["support_id"].as_string()).where(
        Published.calculation_run_id == source,
        Published.kind == "historical-demand-row",
        payload["kind"].as_string() == "need",
        payload["padron"].as_string().in_(selected_buses),
    )
    return statement.where(payload["support_id"].as_string().in_(scopes))


def _historical_demand_with_family_support(rows, selected_buses):
    scopes = {
        row["support_id"]
        for row in rows
        if row["kind"] == "need" and row["padron"] in selected_buses
    }
    # Filters on target buses preserve the entire family denominator.
    return [
        row
        for row in rows
        if row.get("padron") in selected_buses
        or row["kind"] in ("support", "exposure")
        and row["support_id"] in scopes
    ]


def _read_historical_demand(session, run, filters):
    source = product_run_id(session, run.id, "historical_demand")
    if session.get(Published, (source, "historical-demand-ready", "")) is None:
        raise MissingDashboardFacts(
            "Esta publicación es anterior a la demanda histórica. Actualiza los datos "
            "cuando el cálculo nuevo esté publicado; no se mezcla con otra versión."
        )
    evidence = filters.get("evidence")
    selected_buses = set(filters.get("padron") or [])
    statement = select(Published.payload).where(
        Published.calculation_run_id == source,
        Published.kind == ("historical-demand-event" if evidence else "historical-demand-row"),
    )
    statement = _historical_demand_scope(statement, filters)
    if evidence and selected_buses:
        statement = _historical_demand_evidence_scope(statement, source, selected_buses)
    rows = list(session.scalars(statement.order_by(Published.identity)))
    if evidence or not selected_buses:
        return rows
    return _historical_demand_with_family_support(rows, selected_buses)


def _read_cross_domain(session, run, domain, filters, start, end, cutoff):
    if domain == "bus_timeline":
        result = []
        for source in ("outputs", "maintenance_history", "interventions"):
            result.extend(
                {**r, "origin": source}
                for r in fact_rows(session, run, source, filters, start, end, cutoff)
            )
        return result
    parts = fact_rows(session, run, "parts", filters, None, None, cutoff)
    if domain == "life_reference":
        history = fact_rows(session, run, "historical", filters, start, end, cutoff)
        return compare_life_with_reference(history, parts)
    needs = fact_rows(session, run, "demand", filters, None, None, cutoff)
    if domain == "cross_parts":
        return component_needs_by_family(parts, needs)
    preventive = fact_rows(
        session,
        run,
        "preventive",
        {k: v for k, v in filters.items() if k not in ("component_scope", "system", "condition")},
        None,
        None,
        cutoff,
    )
    cases = fact_rows(session, run, "cases", filters, start, end, cutoff)
    return fleet_maintenance_counts(preventive, parts, needs, cases)


def _read_movements(session, run, domain, filters, start, end):
    Movement = movement_model(session, run.id, filters.get("site"))
    fields = [
        "id",
        "movement_date",
        "padron",
        "family",
        "component",
        "system",
        "code",
        "description",
        "work_order",
        "condition",
        "quantity",
        "unit",
        "estimated_cost",
        "odometer_km",
    ]
    statement = select(*(getattr(Movement, f) for f in fields)).where(
        Movement.calculation_run_id == product_run_id(session, run.id, "analysis"),
        *scope_conditions(Movement, filters),
    )
    if start and domain != "recurrence":
        statement = statement.where(Movement.movement_date >= date.fromisoformat(start))
    if end:
        statement = statement.where(Movement.movement_date <= date.fromisoformat(end))
    aliases = {"movement_date": "date", "estimated_cost": "cost", "odometer_km": "odometer"}
    rows = [
        {aliases.get(k, k): clean(v) for k, v in r.items()}
        for r in session.execute(statement).mappings()
    ]
    return recurrence(rows) if domain == "recurrence" else rows


def _read_historical_life(session, run, filters, start, end):
    statement = select(Interval).where(
        Interval.calculation_run_id == product_run_id(session, run.id, "historical"),
        *scope_conditions(Interval, filters),
        Interval.valid.is_(True),
    )
    if filters.get("site"):
        statement = statement.where(
            participation(session, run.id, "historical", Interval.id, filters["site"])
        )
    if start:
        statement = statement.where(Interval.end_date >= date.fromisoformat(start))
    if end:
        statement = statement.where(Interval.end_date <= date.fromisoformat(end))
    return [
        dict(
            date=str(r.end_date),
            start=str(r.start_date),
            padron=r.padron,
            family=r.family,
            component=r.component,
            system=r.system,
            code=r.code,
            condition=r.condition,
            distance=clean(r.distance_km),
        )
        for r in session.scalars(statement)
    ]


def _part_publication(session, run, filters):
    p = Published.payload
    statement = select(p).where(
        Published.calculation_run_id == product_run_id(session, run.id, "ficha_queries"),
        Published.kind == "ficha-source",
    )
    for key in ("padron", "family"):
        if filters.get(key):
            statement = statement.where(p[key].as_string().in_(filters[key]))
    if not session.scalar(
        select(Published.calculation_run_id)
        .where(Published.calculation_run_id == run.id, Published.kind == "ready")
        .limit(1)
    ):
        raise MissingDashboardFacts(
            "Esta publicación no tiene fichas preparadas. Actualiza los datos."
        )
    return session.scalars(statement)


def _part_row(source, item):
    progress = item.get("progress") or {}
    evidence = progress.get("evidence") or {}
    state = item.get("state")
    row = dict(
        padron=source["padron"],
        family=source.get("family", ""),
        component=item["component"],
        system=item.get("system", ""),
        state=state,
        date=evidence.get("date"),
        work_order=evidence.get("work_order"),
        code=" · ".join(evidence.get("codes", [])),
        condition=evidence.get("condition", ""),
        frequency=progress.get("frequency_km"),
        frequency_source=progress.get("frequency_source"),
        remaining=progress.get("remaining_km"),
        percent=progress.get("percent"),
        distance=progress.get("distance_km"),
        overdue=state == "Vencido",
        evaluable=state in ("Vigente", "Vencido", "Proximo", "Próximo"),
    )
    row["excess"] = max(0, -(row["remaining"] or 0)) if row["remaining"] is not None else None
    return row


def _read_parts(session, run, filters):
    matches = _fleet_filter(filters)
    states = frozenset(filters.get("states") or ())
    rows = []
    for source in _part_publication(session, run, filters):
        for item in source.get("sheet", {}).get("components", []):
            if states and item.get("state") not in states:
                continue
            row = _part_row(source, item)
            if matches(row):
                rows.append(row)
    return rows


def _fleet_statement(run, domain, filters):
    predicates = [Preventive.calculation_run_id == run.id]
    for field in ("family", "padron"):
        if filters.get(field):
            predicates.append(getattr(Preventive, field).in_(filters[field]))
    columns = [
        Preventive.padron,
        Preventive.family,
        Preventive.operational_status,
        Preventive.current_odometer_km,
        Preventive.last_odometer_date,
        Preventive.last_maintenance_type,
        Preventive.last_maintenance_date,
        Preventive.last_maintenance_odometer_km,
        Preventive.next_maintenance_type,
        Preventive.target_odometer_km,
        Preventive.remaining_km,
        Preventive.display_state,
        Preventive.next_maintenance_package["status"].as_string().label("package_status"),
    ]
    if domain in ("issues", "package"):
        columns.append(
            Preventive.issues if domain == "issues" else Preventive.next_maintenance_package
        )
    return select(*columns).where(*predicates)


def _fleet_metadata(session, run):
    projection_source = projection_query_origin(session, run.id)
    projections = {
        r["padron"]: r
        for r in session.scalars(
            select(Published.payload).where(
                Published.calculation_run_id == projection_source,
                Published.kind == "projection-vehicle",
            )
        )
    }
    metadata = {
        r.padron: r
        for r in session.scalars(
            select(ImportedVehicle).where(ImportedVehicle.batch_id == run.batch_id)
        )
    }
    return projections, metadata


def _fleet_dates(cutoff, forecast, reading):
    projected = forecast.get("projected_date")
    days = (date.fromisoformat(projected) - cutoff).days if projected and cutoff else None
    return {
        "date": projected,
        "reading_date": clean(reading),
        "days": days,
        "delay_days": max(0, -days) if days is not None else None,
        "reading_age": (cutoff - reading).days if reading and cutoff else None,
    }


def _fleet_fact(status, forecast, vehicle, domain, cutoff):
    state_group = filter_state(status.display_state)
    return dict(
        padron=status.padron,
        family=status.family,
        state=status.operational_status if domain == "fleet" else status.display_state,
        state_group=state_group,
        odometer=clean(status.current_odometer_km),
        last_mp=f"{status.last_maintenance_type} · {status.last_maintenance_date}"
        if status.last_maintenance_date
        else status.last_maintenance_type,
        maintenance=status.next_maintenance_type,
        target=clean(status.target_odometer_km),
        remaining=clean(status.remaining_km),
        excess=max(0, -float(status.remaining_km)) if status.remaining_km is not None else None,
        daily_average=forecast.get("daily_average_km"),
        **_fleet_dates(cutoff, forecast, status.last_odometer_date),
        missing_anchor=not status.last_maintenance_date
        or status.last_maintenance_odometer_km is None,
        overdue=state_group == "vencido",
        evaluable=state_group in ("vencido", "proximo", "al_dia"),
        plate=getattr(vehicle, "plate", None),
        brand=getattr(vehicle, "brand", None),
        fuel=getattr(vehicle, "fuel", None),
        year=getattr(vehicle, "manufacture_year", None),
        missing_package=bool(status.next_maintenance_type)
        and status.package_status not in ("ready", "review"),
    )


def _fleet_rows(status, row, domain, matches):
    if domain == "issues":
        for issue in status.issues or []:
            yield {
                **row,
                "issue": issue.get("code", "Sin código"),
                "reason": issue.get("message", ""),
            }
    elif domain == "package":
        package = status.next_maintenance_package or {}
        for name in ("changes", "tasks", "pending"):
            for item in package.get(name, []):
                part = {
                    **row,
                    **{
                        k: item.get(k)
                        for k in (
                            "code",
                            "description",
                            "component",
                            "system",
                            "quantity",
                            "unit",
                        )
                    },
                    "kind": name,
                }
                if matches(part):
                    yield part
    else:
        yield row


def _read_fleet(session, run, domain, filters, cutoff):
    matches = _fleet_filter(filters)
    projections, vehicles = _fleet_metadata(session, run)
    cutoff_day = date.fromisoformat(cutoff) if cutoff else None
    states = filters.get("states")
    rows = []
    for status in session.execute(_fleet_statement(run, domain, filters)):
        row = _fleet_fact(
            status,
            projections.get(status.padron, {}),
            vehicles.get(status.padron),
            domain,
            cutoff_day,
        )
        if not states or row["state_group"] in states:
            rows.extend(_fleet_rows(status, row, domain, matches))
    return rows


def _projected_need_publication(session, run):
    source = projection_query_origin(session, run.id)
    info = session.execute(
        select(
            Projection.payload["cutoff_date"].as_string(),
            Projection.payload["rules_version"].as_string(),
        ).where(
            Projection.calculation_run_id == product_run_id(session, run.id, "projection"),
            Projection.horizon_days == 90,
        )
    ).first()
    if (
        not info
        or info[1] != "preventive-projection-v2"
        or not session.scalar(
            select(Published.calculation_run_id)
            .where(Published.calculation_run_id == source, Published.kind == "projection-summary")
            .limit(1)
        )
    ):
        raise MissingDashboardFacts(
            "Esta publicación no tiene necesidades trazables por producto. Actualiza los datos."
        )
    return source, info[0]


def _projected_need_row(need, unresolved, cutoff):
    pending = need.get("need_id") in unresolved
    return {
        **{
            k: need.get(k)
            for k in (
                "padron",
                "family",
                "component",
                "system",
                "code",
                "description",
                "original_code",
                "unit",
            )
        },
        "date": need.get("projected_date"),
        "maintenance": need.get("maintenance_type"),
        "quantity": None if pending else need.get("quantity"),
        "cost": None if pending else need.get("estimated_cost"),
        "origin": need.get("selection_origin"),
        "resolution": "Por resolver" if pending else "Resuelta",
        "price_status": "Con precio"
        if not pending and need.get("estimated_cost") is not None
        else "Sin precio",
        "immediate": need.get("projected_date", "") <= cutoff,
        "reason": " · ".join(need.get("issues", [])),
        "problem": pending or need.get("estimated_cost") is None,
    }


def _read_projected_demand(session, run, filters):
    matches = _fleet_filter(filters)
    source, cutoff = _projected_need_publication(session, run)
    horizon = filters.get("horizon", 90)
    until = str(date.fromisoformat(cutoff) + timedelta(days=horizon))
    unresolved = set(unresolved_projection_need_ids(session, source, horizon))
    needs = session.scalars(
        select(Published.payload).where(
            Published.calculation_run_id == source,
            Published.kind == "projection-need",
            Published.payload["projected_date"].as_string() <= until,
        )
    )
    rows = []
    unit, origin = filters.get("unit"), filters.get("origin")
    for need in needs:
        if unit and unit != need.get("unit"):
            continue
        if origin and origin != need.get("selection_origin"):
            continue
        row = _projected_need_row(need, unresolved, cutoff)
        if matches(row):
            rows.append(row)
    return rows


def _repeated_case_predicates(session, run, domain, filters, start, end):
    predicate = [
        Case.calculation_run_id == product_run_id(session, run.id, "repeated"),
        *scope_conditions(Case, filters),
    ]
    if filters.get("site"):
        predicate.append(participation(session, run.id, "repeated", Case.id, filters["site"]))
    if domain == "liquids":
        predicate.append(Case.case_type == "LIQUID_OVERUSE")
    if start:
        predicate.append(Case.end_date >= date.fromisoformat(start))
    if end:
        predicate.append(Case.start_date <= date.fromisoformat(end))
    if filters.get("case_id"):
        predicate.append(Case.id == filters["case_id"])
    for field in ("case_type", "severity"):
        if filters.get(field):
            predicate.append(getattr(Case, field).in_(filters[field]))
    return predicate


def _case_movement_costs(session, run, predicate):
    # Match each evidence event to frozen net movements once. Never sum costs
    # across overlapping cases; describe() requires a selected case for cost.
    cost_index, order_costs = {}, {}
    movement_source = product_run_id(session, run.id, "analysis")
    for r in session.execute(
        select(
            BaseMovement.id,
            BaseMovement.padron,
            BaseMovement.movement_date,
            BaseMovement.work_order,
            BaseMovement.code,
            BaseMovement.estimated_cost,
        ).where(
            BaseMovement.calculation_run_id == movement_source,
            BaseMovement.padron.in_(select(Case.padron).where(*predicate)),
        )
    ):
        order_costs.setdefault((r.padron, str(r.movement_date), r.work_order), []).append(
            clean(r.estimated_cost)
        )
        cost_index.setdefault((r.padron, str(r.movement_date), r.work_order, r.code), []).append(
            (r.id, clean(r.estimated_cost))
        )
    return cost_index, order_costs


def _case_evidence_cost(case, cost_index):
    matched = {}
    for event in case.events:
        for code in event.get("codes", []):
            matches = cost_index.get(
                (case.padron, event.get("date"), event.get("work_order") or "", code), []
            )
            if not matches:
                return None
            matched.update(matches)
    if matched and None not in matched.values():
        return sum(matched.values())
    return None


def _last_case_order_total(case, order_costs):
    last_order = (
        order_costs.get(
            (case.padron, str(case.end_date), case.events[-1].get("work_order") or ""), []
        )
        if case.events
        else []
    )
    order_total = sum(last_order) if last_order and all(v is not None for v in last_order) else None
    return order_total


def _repeated_case_row(case, cost_index, order_costs):
    conditions = {event.get("condition") for event in case.events if event.get("condition")}
    cost = _case_evidence_cost(case, cost_index) if cost_index else None
    return dict(
        ot_cost=_last_case_order_total(case, order_costs),
        case=str(case.id),
        date=str(case.end_date),
        start=str(case.start_date),
        padron=case.padron,
        family=case.family,
        component=case.component,
        system=case.system,
        case_type=case.case_type,
        severity=case.severity,
        reason=case.reason_code,
        code=" · ".join(case.codes),
        condition=next(iter(conditions)) if len(conditions) == 1 else "Mixto",
        days=case.days_between,
        distance=clean(case.km_between),
        percent=clean(case.life_percent),
        observed=clean(case.quantity_total),
        limit=clean(case.effective_limit),
        reference=clean(case.median_quantity),
        ratio=float(case.quantity_total / case.median_quantity)
        if case.quantity_total is not None and case.median_quantity
        else None,
        support=case.median_sample_count,
        origin=case.median_scope,
        unit=case.unit,
        incomplete=case.incomplete,
        events=case.events,
        cost_complete=cost is not None,
        cost=cost,
        multiplicity="Doble"
        if case.event_count == 2
        else "Triple"
        if case.event_count == 3
        else "Múltiple",
    )


def _read_repeated_cases(session, run, domain, filters, start, end):
    predicate = _repeated_case_predicates(session, run, domain, filters, start, end)
    cost_index, order_costs = (
        _case_movement_costs(session, run, predicate)
        if filters.get("case_id") or filters.get("need_case_cost")
        else ({}, {})
    )
    return [
        _repeated_case_row(case, cost_index, order_costs)
        for case in session.scalars(select(Case).where(*predicate))
    ]


def _maintenance_publication(session, run):
    ops = session.scalar(
        select(Snapshot.payload["operations"]).where(Snapshot.calculation_run_id == run.id)
    )
    if not isinstance(ops, dict):
        raise MissingDashboardFacts(
            "Esta publicación no contiene una instantánea de registros operativos."
        )
    families = dict(
        session.execute(
            select(ImportedVehicle.padron, ImportedVehicle.family).where(
                ImportedVehicle.batch_id == run.batch_id
            )
        ).all()
    )
    return ops, families


def _intervention_rows(ops, families, matches):
    return [
        {
            **{k: r.get(k) for k in ("padron", "component", "system", "code", "quantity", "notes")},
            "date": r.get("performed_on"),
            "family": families.get(r["padron"], ""),
            "condition": "Nuevo" if r.get("condition") == "new" else "Reparado",
            "state": "Activo" if r.get("is_active") else "Anulado",
        }
        for r in ops.get("operation_component_interventions", [])
        if matches({**r, "family": families.get(r["padron"], "")})
    ]


def _published_maintenance_records(session, run, ops, families):
    records = {}
    for r in session.scalars(
        select(ImportedMaintenance).where(ImportedMaintenance.batch_id == run.batch_id)
    ):
        key = (r.padron, str(r.performed_on), r.maintenance_type, r.work_order or "")
        records[key] = dict(
            padron=r.padron,
            date=str(r.performed_on),
            maintenance=r.maintenance_type,
            work_order=r.work_order or "",
            family=families.get(r.padron, ""),
            origin="Excel · sin checklist",
            record_id=None,
        )
    for r in ops.get("operation_maintenance_records", []):
        if r["status"] != "confirmed":
            continue
        key = (r["padron"], r["performed_on"], r["maintenance_type"], r.get("work_order", ""))
        records[key] = dict(
            padron=r["padron"],
            date=r["performed_on"],
            maintenance=r["maintenance_type"],
            work_order=r.get("work_order", ""),
            family=r.get("plan_family") or families.get(r["padron"], ""),
            origin="Checklist Allin",
            record_id=r["id"],
        )
    return records


def _checklist_row(record, item):
    return {
        **record,
        **{
            k: item.get(k)
            for k in (
                "component",
                "system",
                "code",
                "description",
                "completed",
                "observation",
            )
        },
        "result": "Realizado" if item["completed"] else "No realizado",
    }


def _observed_checklists(records, items, matches_record):
    for record in records:
        if not matches_record(record):
            continue
        checklist = items.get(record["record_id"], [])
        record.update(
            evaluated=bool(checklist),
            compliance=sum(i["completed"] for i in checklist) / len(checklist) * 100
            if checklist
            else None,
        )
        yield record, checklist


def _read_maintenance(session, run, domain, filters):
    matches = _fleet_filter(filters)
    ops, families = _maintenance_publication(session, run)
    if domain == "interventions":
        return _intervention_rows(ops, families, matches)
    records = _published_maintenance_records(session, run, ops, families)
    items = {}
    for item in ops.get("operation_maintenance_execution_items", []):
        items.setdefault(item["maintenance_record_id"], []).append(item)
    observed = _observed_checklists(
        records.values(), items, _fleet_filter(filters, component=False)
    )
    if domain == "compliance_items":
        return [
            row
            for record, checklist in observed
            for item in checklist
            if matches(row := _checklist_row(record, item))
        ]
    return [record for record, _ in observed]


def _read_publication(session, run, cutoff):
    outputs = session.scalar(
        select(Published.payload["max_date"].as_string()).where(
            Published.calculation_run_id == product_run_id(session, run.id, "analysis_queries"),
            Published.kind == "analysis-options",
        )
    )
    mileage = session.scalar(
        select(func.max(Published.payload["sheet"]["last_reading_date"].as_string())).where(
            Published.calculation_run_id == product_run_id(session, run.id, "ficha_queries"),
            Published.kind == "ficha-vehicle",
        )
    )
    return [
        dict(
            source=source,
            through=through,
            cutoff=cutoff,
            generated=run.published_at.isoformat() if run.published_at else None,
        )
        for source, through in (
            ("Salidas ERP", outputs),
            ("Kilometraje", mileage),
            ("Publicación preventiva", cutoff),
        )
    ]


_CROSS_DOMAINS = {"cross", "cross_parts", "life_reference", "bus_timeline"}
_FLEET_DOMAINS = {"fleet", "preventive", "issues", "package"}
_MAINTENANCE_DOMAINS = {"interventions", "compliance", "compliance_items", "maintenance_history"}
_SCOPED_READERS = {
    "historical_demand": _read_historical_demand,
    "parts": _read_parts,
    "demand": _read_projected_demand,
}
_PERIOD_READERS = {
    "outputs": _read_movements,
    "recurrence": _read_movements,
    "cases": _read_repeated_cases,
    "liquids": _read_repeated_cases,
}
