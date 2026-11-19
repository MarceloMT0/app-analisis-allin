"""Frozen, matched-exposure demand. ERP outputs are evidence, not installations.

Cancellation reconciliation belongs to the caller's AnalysisMovement product.
Quantities include new AND repaired outputs. Preparation always selects a new,
active product confirmed compatible with the destination, using projection's
shared selection/conversion contract. No current database state is read here.
"""

from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal
from statistics import median
from types import SimpleNamespace

from allin_core.compatibility import normalized
from allin_core.liquid_consumption import gallon_factor
from allin_core.projection import (
    _COUNT_UNITS,
    _compatible_candidate,
    _convert_quantity,
    _daily_average,
    _master_index,
    _policy_index,
    _selected_description,
    _selected_price,
    _selection_indexes,
    _unit_key,
    select_compatible_replacement,
)

RULES_VERSION = "historical-demand-v1"
PERIODS = (30, 60, 90)
MIN_EVENTS = 5
MIN_BUSES = 3


def demand_projection(projection):
    """The ordered MP inputs consumed by historical demand, including its provenance."""
    fields = (
        "need_id",
        "padron",
        "family",
        "component",
        "system",
        "maintenance_type",
        "projected_date",
        "planned_quantity",
        "planned_unit",
    )
    return {"needs": [{key: row[key] for key in fields} for row in projection["needs"]]}


def window_start(cutoff, months):
    at = cutoff.year * 12 + cutoff.month - months
    return date(at // 12, at % 12 + 1, 1)


def canonical_unit(unit):
    key = _unit_key(unit)
    if key in _COUNT_UNITS:
        return "UN"
    return "L" if gallon_factor(key) is not None else key


def daily_exposure(readings, cutoff):
    """The first row is an accumulated baseline; remaining rows are daily travel.

    Missing and invalid days are absent, including days with a negative row.
    A valid zero day is present. Never subtract accumulated odometers over gaps.
    """
    ordered = sorted(
        (r for r in readings if r.reading_date <= cutoff),
        key=lambda r: (r.reading_date, r.source_order),
    )
    days, invalid = defaultdict(Decimal), set()
    for row in ordered[1:]:
        value = Decimal(str(row.distance_km))
        if not value.is_finite() or value < 0:
            invalid.add(row.reading_date)
        else:
            days[row.reading_date] += value
    return {day: km for day, km in days.items() if day not in invalid}


def _exposure_by_bus(days, start):
    """Sum valid travel and count observed days, including days with zero travel."""
    totals = {}
    for padron, distances in days.items():
        valid = [km for day, km in distances.items() if day >= start]
        totals[padron] = (sum(valid, Decimal(0)), len(valid))
    return totals


def aggregate_historical_products(needs):
    """Round count pieces once per selected code/unit, AFTER scope filtering.

    Monetary coverage and physical resolution are separate. Decimal inputs remain
    exact through subtraction and aggregation; JSON fields use decimal strings.
    """
    groups = {}
    for row in needs:
        if not row.get("code") or row.get("total_quantity") is None:
            continue
        if Decimal(str(row["total_quantity"])) <= 0:
            continue
        key = (row["code"], row["unit"])
        group = groups.setdefault(
            key,
            dict(
                code=key[0],
                unit=key[1],
                description=row["description"],
                preventive=Decimal(0),
                additional=Decimal(0),
                total=Decimal(0),
                buses=set(),
                needs=0,
                preventive_cost=Decimal(0),
                additional_cost=Decimal(0),
                total_cost=Decimal(0),
                unpriced=0,
                partial=0,
            ),
        )
        group["buses"].add(row["padron"])
        group["needs"] += 1
        for name, field in (
            ("preventive", "preventive_quantity"),
            ("additional", "additional_quantity"),
            ("total", "total_quantity"),
        ):
            # A known MP remains usable when the additional historical quantity
            # is still unknown. Do not parse None as a decimal or count it as zero.
            if row[field] is None:
                continue
            value = Decimal(str(row[field]))
            group[name] += value
            price = row.get("unit_price")
            if price is not None:
                group[name + "_cost"] += value * Decimal(str(price))
        group["unpriced"] += row.get("unit_price") is None
        group["partial"] += row.get("additional_quantity") is None
    result = []
    for group in groups.values():
        group["buses"] = len(group["buses"])
        group["prepare"] = (
            group["total"].to_integral_value(rounding=ROUND_CEILING)
            if group["unit"] == "UN"
            else group["total"]
        )
        for key, value in list(group.items()):
            if isinstance(value, Decimal):
                group[key] = float(value)
        if group["partial"]:
            group["additional"] = None
            group["additional_cost"] = None
        if group["unpriced"] == group["needs"]:
            for key in ("preventive_cost", "additional_cost", "total_cost"):
                group[key] = None
        result.append(group)
    return sorted(result, key=lambda r: (r["description"], r["code"], r["unit"]))


def build_historical_demand(
    statuses,
    readings,
    cutoff,
    projection,
    *,
    movements,
    catalog,
    technical_profiles,
    compatibility_policies,
    master_rows,
    component_scopes=None,
    resolve_candidate=None,
):
    """Compute a family/exact-component rate, then subtract each bus's own MP.

    12 months, or 24 only if the 5-event/3-bus threshold fails. All confirmed
    applicable buses contribute matching daily km, including zero-event buses.
    The threshold describes operational backing, never statistical confidence.
    """
    by_bus, by_fleet = _selection_indexes(movements, catalog, cutoff)
    policies, masters = _policy_index(compatibility_policies), _master_index(master_rows)
    cache = {}
    fleet = {s.padron: s for s in statuses}
    buses_by_family = defaultdict(list)
    for padron, status in fleet.items():
        buses_by_family[status.family].append(padron)
    tracked = {
        p: {(normalized(c), normalized(s)) for c, s in scopes}
        for p, scopes in (component_scopes or {}).items()
    }
    days = {p: daily_exposure(readings.get(p, []), cutoff) for p in fleet}
    windows = {months: window_start(cutoff, months) for months in (12, 24)}
    exposure_totals = {months: _exposure_by_bus(days, start) for months, start in windows.items()}
    averages = {}
    recent_start = cutoff - timedelta(days=90)
    for padron in fleet:
        avg, _, issue = _daily_average(readings.get(padron, []), cutoff)
        recent = [r for r in readings.get(padron, []) if recent_start <= r.reading_date <= cutoff]
        if any(not Decimal(str(r.distance_km)).is_finite() or r.distance_km < 0 for r in recent):
            avg, issue = None, "Kilometraje reciente no válido"
        # A negative/invalid daily row must not help a future estimate either.
        averages[padron] = (Decimal(str(avg)) if avg is not None and not issue else None, issue)
    start24 = windows[24]
    events, quality = {}, []

    def exclude(reason, **values):
        quality.append({**values, "kind": "quality", "reason": reason})

    for index, m in enumerate(movements):
        if not start24 <= m.movement_date <= cutoff or m.padron not in fleet:
            continue
        component, system = normalized(m.component), normalized(m.system)
        common = dict(
            padron=m.padron,
            family=fleet[m.padron].family,
            component=component,
            system=system,
            date=m.movement_date.isoformat(),
            code=m.code,
            description=m.description,
            work_order=m.work_order,
            source=index,
            unit=canonical_unit(m.unit),
        )
        item = catalog.get(normalized(m.code))
        if (
            not component
            or item is None
            or item.status not in {"correct", "corrected"}
            or normalized(item.effective_component) != component
            or normalized(item.effective_system) != system
        ):
            exclude("Clasificación no inequívoca", **common)
            continue
        if not normalized(m.work_order):
            exclude("Sin OT: evento no identificable", **common)
            continue
        amount, unit, _, issue = _convert_quantity(m.quantity, m.unit, common["unit"])
        if issue:
            exclude("Cantidad o unidad no utilizable", **common)
            continue
        if m.movement_date not in days[m.padron]:
            exclude("Salida en un día sin kilometraje válido", **common)
            continue
        key = (m.padron, component, system, m.movement_date, normalized(m.work_order))
        event = events.setdefault(key, dict(**common, quantities={}, rows=[], codes=set()))
        event["quantities"][unit] = event["quantities"].get(unit, Decimal(0)) + amount
        event["codes"].add(m.code)
        event["rows"].append(
            dict(
                code=m.code,
                description=m.description,
                quantity=str(m.quantity),
                unit=m.unit,
                source=index,
            )
        )

    grouped = defaultdict(list)
    for event in events.values():
        if len(event["quantities"]) != 1:
            exclude(
                "Unidades incompatibles en el mismo evento",
                **{
                    k: v
                    for k, v in event.items()
                    if k not in ("quantities", "rows", "codes", "kind")
                },
            )
            continue
        unit, quantity = next(iter(event.pop("quantities").items()))
        event.update(unit=unit, quantity=str(quantity), codes=sorted(event["codes"]))
        grouped[(event["family"], event["component"], event["system"], unit)].append(event)

    # Include components from the MP even when no usable historical event exists.
    plan = defaultdict(list)
    targets_by_scope = defaultdict(set)
    for need in projection.get("needs", []):
        padron = need["padron"]
        component = normalized(need["component"])
        system = normalized(need.get("system"))
        plan[(padron, component, system)].append(need)
        targets_by_scope[(fleet[padron].family, component, system)].add(padron)
        if need["component"]:
            unit = canonical_unit(need.get("planned_unit", ""))
            grouped.setdefault((need["family"], component, system, unit), [])
    candidates_by_pair = defaultdict(list)
    for code, item in catalog.items():
        if code.endswith(".N") and item.is_active and item.status in {"correct", "corrected"}:
            candidates_by_pair[
                (normalized(item.effective_component), normalized(item.effective_system))
            ].append(SimpleNamespace(code=code))
    # Evaluate applicability once per target/product. History alone is no rule.
    applicable = {}
    for family, component, system, _ in grouped:
        pair = (family, component, system)
        if pair not in applicable:
            applicable[pair] = [
                p
                for p in buses_by_family.get(family, ())
                if (component, system) in tracked.get(p, ())
                or any(
                    _compatible_candidate(
                        candidate, p, technical_profiles, catalog, policies, cache
                    )
                    for candidate in candidates_by_pair[(component, system)]
                )
            ]

    support, exposures, needs, published_events = [], [], [], []
    horizons = [(h, (cutoff + timedelta(days=h)).isoformat()) for h in PERIODS]
    last_horizon = horizons[-1][1]
    cutoff_iso = cutoff.isoformat()
    for (family, component, system, unit), source_events in sorted(grouped.items()):
        scope = (family, component, system)
        buses = applicable[scope]
        eligible = set(buses)
        # Preserve the destinations accumulated by earlier units of this scope.
        scope_targets = targets_by_scope[scope]
        scope_targets.update(eligible)
        scope_targets.update(e["padron"] for e in source_events)
        target_buses = sorted(scope_targets)
        for event in source_events:
            if event["padron"] not in eligible:
                exclude(
                    "Compatibilidad de la población no confirmada",
                    **{k: v for k, v in event.items() if k not in ("rows", "codes", "kind")},
                )
        source_events = [e for e in source_events if e["padron"] in eligible]
        sample = []
        for months, start in windows.items():
            start_date = start.isoformat()
            sample = [e for e in source_events if e["date"] >= start_date]
            event_counts = Counter(e["padron"] for e in sample)
            totals = exposure_totals[months]
            km = sum((totals[p][0] for p in buses), Decimal(0))
            enough = len(sample) >= MIN_EVENTS and len(event_counts) >= MIN_BUSES and km > 0
            if enough:
                break
        observed = [p for p in buses if totals[p][1]]
        quantity = sum((Decimal(e["quantity"]) for e in sample), Decimal(0))
        rate = quantity / km if enough else None
        sid = "|".join((family, component, system, unit))
        published_events.extend(dict(**e, support_id=sid, kind="event") for e in sample)
        backed = dict(
            kind="support",
            support_id=sid,
            family=family,
            component=component,
            system=system,
            unit=unit,
            months=months,
            start=start.isoformat(),
            date=cutoff_iso,
            events=len(sample),
            event_buses=len(event_counts),
            buses=len(observed),
            observed_buses=observed,
            distance=str(km) if observed else None,
            quantity=str(quantity),
            rate=str(rate * 100000) if rate is not None else None,
            median_quantity=str(median([Decimal(e["quantity"]) for e in sample]))
            if sample
            else None,
            latest=max((e["date"] for e in sample), default=None),
            state="Respaldo suficiente" if enough else "Respaldo insuficiente",
            origin="Familia · 12 meses" if months == 12 else "Familia · 24 meses",
        )
        support.append(backed)
        start_iso = start.isoformat()
        window_days = (cutoff - start).days + 1
        for p in target_buses:
            bus_km, observed_days = totals[p]
            applicable_bus = p in eligible
            exposure = dict(
                kind="exposure",
                support_id=sid,
                family=family,
                component=component,
                system=system,
                padron=p,
                unit=unit,
                distance=str(bus_km) if observed_days else None,
                events=event_counts[p],
            )
            if applicable_bus:
                exposures.append(exposure)
            missing = window_days - observed_days
            if missing:
                exclude(
                    "Días sin kilometraje válido",
                    **exposure
                    | {
                        "kind": "quality",
                        "days": missing,
                        "start": start_iso,
                        "date": cutoff_iso,
                    },
                )
            selected, origin = select_compatible_replacement(
                p,
                component,
                system,
                by_bus,
                by_fleet,
                technical_profiles,
                catalog,
                policies,
                cache,
                resolve_candidate,
            )
            base_issues = []
            if not applicable_bus:
                base_issues.append("Compatibilidad de la población no confirmada")
            avg, avg_issue = averages[p]
            if not enough:
                base_issues.append("Respaldo insuficiente: mínimo 5 eventos y 3 buses")
            if normalized(fleet[p].operational_status) != "OPERATIVO":
                avg = None
                base_issues.append("Bus no operativo")
            if avg is None:
                base_issues.append(avg_issue or "Sin estimación de recorrido")
            daily_expected = (
                rate * avg if rate is not None and avg is not None and applicable_bus else None
            )
            planned = [
                (r, _convert_quantity(r["planned_quantity"], r["planned_unit"], unit))
                for r in plan.get((p, component, system), ())
                if r["projected_date"] <= last_horizon
            ]
            target_unit = canonical_unit(selected.unit) if selected else unit
            # Volumes use the explicit L/GLN unit of the selected product.
            selected_gallons = gallon_factor(selected.unit) if selected else None
            if selected_gallons is not None:
                target_unit = "GLN" if selected_gallons == 1 else "L"
            factor, _, conversion, conversion_issue = _convert_quantity(1, unit, target_unit)
            selected_code = selected.code if selected else ""
            selected_master = masters.get(normalized(selected_code), []) if selected else []
            description = _selected_description(selected, selected_master) if selected else ""
            price, price_unit = _selected_price(selected_master)
            unit_price = None
            if price is not None:
                price_factor, _, _, err = _convert_quantity(1, target_unit, price_unit)
                if not err:
                    unit_price = price_factor * Decimal(str(price))
            evidence = (
                dict(
                    date=selected.movement_date.isoformat(),
                    padron=selected.padron,
                    work_order=selected.work_order,
                    code=selected.code,
                    description=selected.description,
                    unit=selected.unit,
                )
                if selected
                else {}
            )
            unit_price_text = str(unit_price) if unit_price is not None else None
            for horizon, until in horizons:
                issues = base_issues.copy()
                expected = daily_expected * horizon if daily_expected is not None else None
                mp_rows = []
                preventive, mp_valid = Decimal(0), True
                for r, (amount, _, _, err) in planned:
                    if r["projected_date"] > until:
                        continue
                    mp_rows.append(r)
                    if err:
                        mp_valid = False
                    else:
                        preventive += amount
                if not mp_valid:
                    issues.append("Cantidad preventiva no convertible; cruce por resolver")
                additional = (
                    max(Decimal(0), expected - preventive)
                    if expected is not None and mp_valid
                    else None
                )
                if selected is None:
                    issues.append("Sin código nuevo activo y compatible")
                converted = {}
                if conversion_issue:
                    issues.append("Unidad por resolver")
                for field, value in (
                    ("expected_quantity", expected),
                    ("preventive_quantity", preventive if mp_valid else None),
                    ("additional_quantity", additional),
                ):
                    if value is None or factor is None:
                        converted[field] = None
                    else:
                        converted[field] = str(value * factor)
                base, extra = converted["preventive_quantity"], converted["additional_quantity"]
                # Lack of backing never erases a known MP. It remains explicitly
                # partial; unknown additional quantity is not declared zero.
                total = (Decimal(base) + Decimal(extra or 0)) if base is not None else None
                needs.append(
                    dict(
                        kind="need",
                        support_id=sid,
                        padron=p,
                        family=family,
                        component=component,
                        system=system,
                        horizon=horizon,
                        unit=target_unit,
                        source_unit=unit,
                        origin=origin,
                        code=selected_code,
                        description=description,
                        **converted,
                        total_quantity=str(total) if total is not None else None,
                        unit_price=unit_price_text,
                        conversion=conversion,
                        selection_evidence=evidence.copy(),
                        preventive_needs=[r["need_id"] for r in mp_rows],
                        maintenance=" · ".join(sorted({r["maintenance_type"] for r in mp_rows})),
                        future_km=str(avg * horizon) if avg is not None else None,
                        months=months,
                        rate=backed["rate"],
                        state="Por resolver" if issues else "Resuelta",
                        reason=" · ".join(issues),
                        date=cutoff_iso,
                    )
                )
    return dict(
        rules_version=RULES_VERSION,
        cutoff=cutoff_iso,
        policy=dict(
            months=[12, 24],
            minimum_events=MIN_EVENTS,
            minimum_buses=MIN_BUSES,
            horizons=list(PERIODS),
            fulfillment="new_only",
        ),
        rows=[*support, *exposures, *needs, *quality],
        events=published_events,
    )
