"""Small immutable fact adapters for dashboard statistics; never current operations."""

from datetime import date, timedelta

from allin_core.dashboard import MissingDashboardFacts, recurrence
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
from allin_persistence.published_queries import projection_query_origin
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


def scope_conditions(model, filters):
    conditions = []
    for key in ("family", "padron"):
        if filters.get(key):
            conditions.append(getattr(model, key).in_(filters[key]))
    if filters.get("component_scope"):
        from allin_contracts.analysis import AnalysisComponentScope

        component, system = AnalysisComponentScope.model_validate_json(
            filters["component_scope"]
        ).root
        conditions.extend([model.component == component, model.system == system])
    if filters.get("system") is not None:
        conditions.append(model.system == filters["system"])
    if filters.get("condition") and hasattr(model, "condition"):
        conditions.append(model.condition == filters["condition"])
    return conditions


def fleet_filter(row, filters, component=True):
    from allin_contracts.analysis import AnalysisComponentScope

    if any(filters.get(k) and row.get(k) not in filters[k] for k in ("family", "padron")):
        return False
    if component and filters.get("component_scope"):
        pair = AnalysisComponentScope.model_validate_json(filters["component_scope"]).root
        if (row.get("component"), row.get("system", "")) != pair:
            return False
    return (
        not component or filters.get("system") is None or row.get("system", "") == filters["system"]
    )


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
    from allin_persistence.sites import movement_model, participation

    Movement = (
        movement_model(session, run.id, filters.get("site"))
        if domain in ("outputs", "recurrence")
        else BaseMovement
    )
    if domain == "historical_demand":
        source = product_run_id(session, run.id, "historical_demand")
        if session.get(Published, (source, "historical-demand-ready", "")) is None:
            raise MissingDashboardFacts(
                "Esta publicación es anterior a la demanda histórica. Actualiza los datos "
                "cuando el cálculo nuevo esté publicado; no se mezcla con otra versión."
            )
        statement = select(Published.payload).where(
            Published.calculation_run_id == source,
            Published.kind
            == ("historical-demand-event" if filters.get("evidence") else "historical-demand-row"),
        )
        if filters.get("family"):
            statement = statement.where(
                Published.payload["family"].as_string().in_(filters["family"])
            )
        if filters.get("component_scope"):
            from allin_contracts.analysis import AnalysisComponentScope

            component, system = AnalysisComponentScope.model_validate_json(
                filters["component_scope"]
            ).root
            statement = statement.where(
                Published.payload["component"].as_string() == component,
                Published.payload["system"].as_string() == system,
            )
        if filters.get("system") is not None:
            statement = statement.where(
                Published.payload["system"].as_string() == filters["system"]
            )
        selected_buses = set(filters.get("padron") or [])
        if selected_buses and filters.get("evidence"):
            scopes = select(Published.payload["support_id"].as_string()).where(
                Published.calculation_run_id == source,
                Published.kind == "historical-demand-row",
                Published.payload["kind"].as_string() == "need",
                Published.payload["padron"].as_string().in_(selected_buses),
            )
            statement = statement.where(Published.payload["support_id"].as_string().in_(scopes))
        loaded = list(session.scalars(statement.order_by(Published.identity)))
        if not selected_buses or filters.get("evidence"):
            return loaded
        scopes = {
            r["support_id"] for r in loaded if r["kind"] == "need" and r["padron"] in selected_buses
        }
        # Target filters never shrink the denominator to buses with a movement.
        # Keep their full family backing, including zero-event buses.
        return [
            r
            for r in loaded
            if r.get("padron") in selected_buses
            or r["kind"] in ("support", "exposure")
            and r["support_id"] in scopes
        ]
    if domain in ("cross", "cross_parts", "life_reference", "bus_timeline"):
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
            reference = {}
            for row in parts:
                reference.setdefault((row["padron"], row["component"], row["system"]), set()).add(
                    row["frequency"]
                )
            return [
                {
                    **row,
                    "frequency": next(iter(values)) if len(values) == 1 else None,
                    "difference": row["distance"] - next(iter(values))
                    if len(values) == 1
                    and next(iter(values)) is not None
                    and row["distance"] is not None
                    else None,
                }
                for row in history
                for values in [
                    reference.get((row["padron"], row["component"], row["system"]), set())
                ]
            ]
        needs = fact_rows(session, run, "demand", filters, None, None, cutoff)
        if domain == "cross_parts":
            counts = {}
            for part in parts:
                key = (part["family"], part["component"], part["system"])
                group = counts.setdefault(
                    key,
                    dict(family=key[0], component=key[1], system=key[2], overdue_parts=0, needs=0),
                )
                group["overdue_parts"] += part["overdue"]
            for need in needs:
                key = (need["family"], need["component"], need["system"])
                group = counts.setdefault(
                    key,
                    dict(family=key[0], component=key[1], system=key[2], overdue_parts=0, needs=0),
                )
                group["needs"] += 1
            return list(counts.values())
        preventive = fact_rows(
            session,
            run,
            "preventive",
            {
                k: v
                for k, v in filters.items()
                if k not in ("component_scope", "system", "condition")
            },
            None,
            None,
            cutoff,
        )
        cases = fact_rows(session, run, "cases", filters, start, end, cutoff)
        result = []
        by_bus = {r["padron"]: dict(overdue_parts=0, needs=0, cases=0) for r in preventive}
        for sources, field in ((parts, "overdue_parts"), (needs, "needs"), (cases, "cases")):
            for row in sources:
                if row["padron"] in by_bus:
                    by_bus[row["padron"]][field] += (
                        row.get("overdue", False) if field == "overdue_parts" else 1
                    )
        for row in preventive:
            counts = by_bus[row["padron"]]
            result.append(
                {**row, **counts, "both_overdue": row["overdue"] and counts["overdue_parts"] > 0}
            )
        return result
    if domain in ("outputs", "recurrence"):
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
    if domain == "historical":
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
    if domain == "parts":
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
        rows = []
        for source in session.scalars(statement):
            for item in source.get("sheet", {}).get("components", []):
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
                row["excess"] = (
                    max(0, -(row["remaining"] or 0)) if row["remaining"] is not None else None
                )
                if fleet_filter(row, filters) and (
                    not filters.get("states") or state in filters["states"]
                ):
                    rows.append(row)
        return rows
    if domain in ("fleet", "preventive", "issues", "package"):
        predicates = [Preventive.calculation_run_id == run.id]
        for field in ("family", "padron"):
            if filters.get(field):
                predicates.append(getattr(Preventive, field).in_(filters[field]))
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
            Preventive.next_maintenance_package["status"].as_string(),
        ]
        if domain in ("issues", "package"):
            columns.append(
                Preventive.issues if domain == "issues" else Preventive.next_maintenance_package
            )
        rows = []
        for values in session.execute(select(*columns).where(*predicates)):
            (
                p,
                family,
                op,
                km,
                reading,
                last_mp,
                last_date,
                anchor,
                maintenance,
                target,
                remaining,
                state,
            ) = values[:12]
            forecast, vehicle = projections.get(p, {}), metadata.get(p)
            projected = forecast.get("projected_date")
            row = dict(
                padron=p,
                family=family,
                state=op if domain == "fleet" else state,
                state_group=filter_state(state),
                date=projected,
                reading_date=str(reading) if reading else None,
                odometer=clean(km),
                last_mp=f"{last_mp} · {last_date}" if last_date else last_mp,
                maintenance=maintenance,
                target=clean(target),
                remaining=clean(remaining),
                excess=max(0, -float(remaining)) if remaining is not None else None,
                daily_average=forecast.get("daily_average_km"),
                days=(date.fromisoformat(projected) - date.fromisoformat(cutoff)).days
                if projected and cutoff
                else None,
                delay_days=max(0, (date.fromisoformat(cutoff) - date.fromisoformat(projected)).days)
                if projected and cutoff
                else None,
                reading_age=(date.fromisoformat(cutoff) - reading).days
                if reading and cutoff
                else None,
                missing_anchor=not last_date or anchor is None,
                overdue=filter_state(state) == "vencido",
                evaluable=filter_state(state) in ("vencido", "proximo", "al_dia"),
                plate=vehicle.plate if vehicle else None,
                brand=vehicle.brand if vehicle else None,
                fuel=vehicle.fuel if vehicle else None,
                year=vehicle.manufacture_year if vehicle else None,
                missing_package=bool(maintenance) and values[12] not in ("ready", "review"),
            )
            if filters.get("states") and str(row["state_group"]) not in filters["states"]:
                continue
            if domain == "issues":
                for issue in values[13] or []:
                    rows.append(
                        {
                            **row,
                            "issue": issue.get("code", "Sin código"),
                            "reason": issue.get("message", ""),
                        }
                    )
            elif domain == "package":
                package = values[13] or {}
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
                        if fleet_filter(part, filters):
                            rows.append(part)
            else:
                rows.append(row)
        return rows
    if domain == "demand":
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
                .where(
                    Published.calculation_run_id == source, Published.kind == "projection-summary"
                )
                .limit(1)
            )
        ):
            raise MissingDashboardFacts(
                "Esta publicación no tiene necesidades trazables por producto. Actualiza los datos."
            )
        until = str(date.fromisoformat(info[0]) + timedelta(days=filters.get("horizon", 90)))
        prefix = f"{filters.get('horizon', 90):03}|"
        unresolved = set(
            session.scalars(
                select(Published.payload["need_id"].as_string()).where(
                    Published.calculation_run_id == source,
                    Published.kind == "projection-unresolved",
                    Published.identity >= prefix,
                    Published.identity < prefix + "~",
                )
            )
        )
        rows = []
        for need in session.scalars(
            select(Published.payload).where(
                Published.calculation_run_id == source,
                Published.kind == "projection-need",
                Published.payload["projected_date"].as_string() <= until,
            )
        ):
            pending = need.get("need_id") in unresolved
            row = {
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
                "immediate": need.get("projected_date", "") <= info[0],
                "reason": " · ".join(need.get("issues", [])),
                "problem": pending or need.get("estimated_cost") is None,
            }
            if (
                fleet_filter(row, filters)
                and (not filters.get("unit") or filters["unit"] == row["unit"])
                and (not filters.get("origin") or filters["origin"] == row["origin"])
            ):
                rows.append(row)
        return rows
    if domain in ("cases", "liquids"):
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
        # Match each evidence event to frozen net movements once. Never sum costs
        # across overlapping cases; describe() requires a selected case for cost.
        cost_index, order_costs = {}, {}
        movement_source = product_run_id(session, run.id, "analysis")
        if filters.get("case_id") or filters.get("need_case_cost"):
            for r in session.execute(
                select(
                    Movement.id,
                    Movement.padron,
                    Movement.movement_date,
                    Movement.work_order,
                    Movement.code,
                    Movement.estimated_cost,
                ).where(Movement.calculation_run_id == movement_source)
            ):
                order_costs.setdefault((r.padron, str(r.movement_date), r.work_order), []).append(
                    clean(r.estimated_cost)
                )
                cost_index.setdefault(
                    (r.padron, str(r.movement_date), r.work_order, r.code), []
                ).append((r.id, clean(r.estimated_cost)))
        result = []
        for case in session.scalars(select(Case).where(*predicate)):
            conditions = {e.get("condition") for e in case.events if e.get("condition")}
            matched, complete = {}, bool(case.events)
            for event in case.events:
                for code in event.get("codes", []):
                    matches = cost_index.get(
                        (case.padron, event.get("date"), event.get("work_order") or "", code), []
                    )
                    if not matches:
                        complete = False
                    matched.update(matches)
            complete = complete and bool(matched) and all(v is not None for v in matched.values())
            last_order = (
                order_costs.get(
                    (case.padron, str(case.end_date), case.events[-1].get("work_order") or ""), []
                )
                if case.events
                else []
            )
            result.append(
                dict(
                    ot_cost=sum(last_order)
                    if last_order and all(v is not None for v in last_order)
                    else None,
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
                    cost_complete=complete,
                    cost=sum(matched.values()) if complete else None,
                    multiplicity="Doble"
                    if case.event_count == 2
                    else "Triple"
                    if case.event_count == 3
                    else "Múltiple",
                )
            )
        return result
    if domain in ("interventions", "compliance", "compliance_items", "maintenance_history"):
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
        if domain == "interventions":
            return [
                {
                    **{
                        k: r.get(k)
                        for k in ("padron", "component", "system", "code", "quantity", "notes")
                    },
                    "date": r.get("performed_on"),
                    "family": families.get(r["padron"], ""),
                    "condition": "Nuevo" if r.get("condition") == "new" else "Reparado",
                    "state": "Activo" if r.get("is_active") else "Anulado",
                }
                for r in ops.get("operation_component_interventions", [])
                if fleet_filter({**r, "family": families.get(r["padron"], "")}, filters)
            ]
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
        items = {}
        for item in ops.get("operation_maintenance_execution_items", []):
            items.setdefault(item["maintenance_record_id"], []).append(item)
        result = []
        for record in records.values():
            if not fleet_filter(record, filters, component=False):
                continue
            checklist = items.get(record["record_id"], [])
            record.update(
                evaluated=bool(checklist),
                compliance=sum(i["completed"] for i in checklist) / len(checklist) * 100
                if checklist
                else None,
            )
            if domain == "compliance_items":
                for item in checklist:
                    row = {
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
                    if fleet_filter(row, filters):
                        result.append(row)
            else:
                result.append(record)
        return result
    if domain == "publication":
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
    raise MissingDashboardFacts(
        "Este producto todavía no dispone del lector necesario; "
        "no se sustituyen sus datos por otro indicador."
    )
