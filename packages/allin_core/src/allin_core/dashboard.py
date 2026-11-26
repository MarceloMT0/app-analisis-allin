"""Statistical presentation of frozen facts. No maintenance/classification rules here."""

import math
from collections import defaultdict
from datetime import date, timedelta
from itertools import pairwise
from statistics import mean, median

from allin_core.text_search import text_search


class MissingDashboardFacts(ValueError):
    pass


UNITS = {
    "count": "",
    "distinct": "",
    "distinct_bus": "buses",
    "cost": "PEN",
    "quantity": "",
    "distance": "km",
    "frequency": "km",
    "remaining": "km",
    "excess": "km",
    "odometer": "km",
    "target": "km",
    "percent": "%",
    "days": "días",
    "delay_days": "días",
    "reading_age": "días",
    "ratio": "veces",
    "observed": "GLN",
    "reference": "GLN",
    "support": "buses",
    "compliance": "%",
    "coverage": "%",
    "difference": "km",
    "daily_average": "km/día",
    "ot_cost": "PEN",
}


def finite(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)


def quantile(values, fraction):
    if not values:
        return None
    values = sorted(values)
    at = (len(values) - 1) * fraction
    lo, hi = math.floor(at), math.ceil(at)
    return values[lo] + (values[hi] - values[lo]) * (at - lo)


def statistics(values):
    values = [v for v in values if finite(v)]
    if not values:
        return dict(n=0, low=None, q1=None, value=None, q3=None, high=None)
    return dict(
        n=len(values),
        low=min(values),
        q1=quantile(values, 0.25),
        value=median(values),
        q3=quantile(values, 0.75),
        high=max(values),
    )


def _recurrence_events(rows):
    events = {}
    for row in rows:
        if not all(row.get(field) for field in ("date", "component", "padron")):
            continue
        identity = tuple(
            row.get(field, "") for field in ("padron", "component", "system", "date", "work_order")
        )
        event = events.get(identity)
        if event is None:
            event = events[identity] = {
                **row,
                "codes": set(),
                "odometers": set(),
                "conditions": set(),
            }
        event["codes"].add(row.get("code", ""))
        if finite(row.get("odometer")):
            event["odometers"].add(row["odometer"])
        event["conditions"].add(row.get("condition", ""))
    return events.values()


def _event_odometer(event):
    readings = event["odometers"]
    return next(iter(readings)) if len(readings) == 1 else None


def _recurrence_distance(previous, current):
    before, after = _event_odometer(previous), _event_odometer(current)
    return after - before if before is not None and after is not None and after >= before else None


def _recurrence_row(previous, current):
    row = {
        key: value
        for key, value in current.items()
        if key not in ("codes", "odometers", "conditions")
    }
    start, end = date.fromisoformat(previous["date"]), date.fromisoformat(current["date"])
    conditions = previous["conditions"]
    row.update(
        start=previous["date"],
        days=(end - start).days,
        distance=_recurrence_distance(previous, current),
        code=" · ".join(sorted(current["codes"])),
        condition=next(iter(conditions)) if len(conditions) == 1 else "Mixto",
    )
    return row


def _ordered_recurrence(group):
    group.sort(key=lambda row: (row["date"], row.get("work_order", ""), sorted(row["codes"])))
    return pairwise(group)


def recurrence(rows):
    """One ERP event per bus, exact component, date and work order."""
    groups = defaultdict(list)
    for event in _recurrence_events(rows):
        groups[tuple(event[key] for key in ("padron", "component", "system"))].append(event)
    return [
        _recurrence_row(previous, current)
        for group in groups.values()
        for previous, current in _ordered_recurrence(group)
    ]


_GROUPED_DIMENSIONS = {
    "component": ("component", "system"),
    "padron_component": ("padron", "component", "system"),
    "code_unit": ("code", "unit"),
}


def _calendar_dimension(raw, field):
    if not raw:
        return "Sin fecha"
    day = date.fromisoformat(str(raw)[:10])
    if field == "month":
        return day.isoformat()[:7]
    if field == "week":
        return str(day - timedelta(days=day.weekday()))
    return str(day)


def dimension(row, field):
    if field in ("month", "week", "day"):
        return _calendar_dimension(row.get("date"), field)
    fields = _GROUPED_DIMENSIONS.get(field)
    if fields is not None:
        return tuple(str(row.get(k) or "") for k in fields)
    value = row.get(field)
    return str(value) if value is not None else "Sin dato"


def label(key):
    return (
        " · ".join(v or "Sin sistema" for v in key) if isinstance(key, tuple) else key or "Sin dato"
    )


_NUMERIC_MEASURES = {
    "median": median,
    "mean": mean,
    "min": min,
    "max": max,
    "q1": lambda v: quantile(v, 0.25),
    "q3": lambda v: quantile(v, 0.75),
    "spread": lambda v: quantile(v, 0.75) - quantile(v, 0.25),
}


def _date_measure(rows, field, operation):
    values = [r[field] for r in rows if r.get(field)]
    if not values:
        return None
    return min(values) if operation == "min" else max(values)


def _numeric_measure(rows, field, operation):
    values = [value for row in rows if finite(value := row.get(field))]
    return _NUMERIC_MEASURES.get(operation, sum)(values) if values else None


def measure(rows, field, operation="sum"):
    if field == "count":
        return len(rows)
    if field == "distinct_bus":
        return len({r.get("padron") for r in rows if r.get("padron")})
    if field == "coverage":
        return sum(bool(r.get("evaluated")) for r in rows) / len(rows) * 100 if rows else None
    if field in ("date", "reading_date"):
        return _date_measure(rows, field, operation)
    return _numeric_measure(rows, field, operation)


def _matches_dashboard_scope(row, where, unit, maintenance, condition, case):
    return (
        all(row.get(key) == value for key, value in where.items())
        and (unit is None or row.get("unit", "") == unit)
        and (not maintenance or row.get("maintenance") == maintenance)
        and (not condition or str(row.get("condition", "")).upper() == condition)
        and (not case or str(row.get("case")) == case)
    )


def _matches_dashboard_search(row, query, code, order):
    if not query.unrestricted:
        searchable = ("padron", "component", "description", "family", "maintenance")
        if not query.matches(" ".join(str(row.get(key, "")) for key in searchable)):
            return False
    if not code.unrestricted:
        if not code.matches(str(row.get("code") or "") + " " + str(row.get("description") or "")):
            return False
    return order.matches(row.get("work_order", ""))


def filtered(rows, spec, filters):
    where = spec.get("where", {})
    query = text_search(filters.get("query", ""))
    code = text_search(filters.get("code", ""))
    order = text_search(filters.get("work_order", ""))
    unit = None if spec["domain"] in ("cross", "cross_parts") else filters.get("unit")
    maintenance = filters.get("maintenance")
    condition = filters.get("condition")
    case = filters.get("case_id")
    scope = (
        where,
        unit,
        maintenance,
        condition.upper() if condition else "",
        str(case) if case else "",
    )
    return [
        row
        for row in rows
        if _matches_dashboard_scope(row, *scope)
        and _matches_dashboard_search(row, query, code, order)
    ]


def _require_case_selection(filters, single):
    if filters.get("case_id"):
        return
    if single:
        raise MissingDashboardFacts(
            "Selecciona un caso para consultar su ventana sin sumar episodios superpuestos."
        )
    raise MissingDashboardFacts(
        "Selecciona un caso en los filtros locales; sus ventanas no se suman."
    )


def _validate_selection(spec, rows, filters, op, field):
    single = spec.get("single") or op == "single"
    if spec.get("single_case"):
        _require_case_selection(filters, single)
    elif single and len({r.get("padron") for r in rows}) != 1:
        raise MissingDashboardFacts("Selecciona un único padrón en los filtros globales.")
    if field in ("cost", "ot_cost") and spec["domain"] in ("cases", "liquids") and len(rows) > 1:
        raise MissingDashboardFacts(
            "El costo se consulta por caso para no duplicar ventanas superpuestas."
        )


def previous_period_start(begin: date, end: date) -> date:
    """Return the earliest representable day of the equally long prior period."""
    days = (end - begin).days + 1
    return date.fromordinal(max(date.min.toordinal(), begin.toordinal() - days))


def _previous_period(rows, date_from, date_to):
    if not date_from or not date_to:
        raise MissingDashboardFacts("Selecciona un período con fechas para compararlo.")
    begin, end = date.fromisoformat(date_from), date.fromisoformat(date_to)
    start = str(previous_period_start(begin, end))
    return [r for r in rows if start <= str(r.get("date", "")) < date_from]


def _rows_in_period(rows, date_from, date_to):
    result = []
    for row in rows:
        day = str(row.get("date", ""))
        if (not date_from or date_from <= day) and (not date_to or day <= date_to):
            result.append(row)
    return result


def _select_period(spec, rows, op, date_from, date_to):
    previous = (
        _previous_period(rows, date_from, date_to) if op in ("comparison", "variation") else []
    )
    if (
        (date_from or date_to)
        and spec["time"] == "period"
        and spec["domain"] not in ("cases", "liquids")
    ):
        rows = _rows_in_period(rows, date_from, date_to)
    return rows, previous


def _split_history_conditions(spec, rows, field, visual):
    conditions = {r.get("condition") for r in rows if r.get("condition")}
    split_condition = (
        spec["domain"] in ("historical", "life_reference")
        and len(conditions) > 1
        and field not in ("count", "distinct")
    )
    if split_condition and visual == "indicator":
        raise MissingDashboardFacts(
            "Selecciona Nuevo o Reparado para consultar esta medida de vida histórica."
        )
    return split_condition


def _result_with_totals(domain, rows, field):
    warnings = []
    if domain in ("cross", "cross_parts"):
        warnings.append(
            "Estado al corte y demanda del horizonte local; la coincidencia no prueba causalidad."
        )
    if domain == "cross":
        warnings.append(
            "Los casos conservan el período histórico seleccionado; "
            "el estado de MP no se reconstruye."
        )
    if domain in ("cases", "liquids"):
        warnings.append(
            "Los casos intersectan el período. La evidencia puede comenzar antes; "
            "no confirma instalación."
        )
    priced = sum(r.get("cost") is not None for r in rows)
    return dict(
        value=None,
        unit=UNITS.get(field, ""),
        rows=[],
        total=0,
        sample=len(rows),
        warnings=warnings,
        unpriced=len(rows) - priced,
        priced=priced,
    )


def _describe_coverage(result, rows, op):
    evaluable = [r for r in rows if r.get("evaluable")]
    numerator = (
        len(evaluable)
        if op == "evaluation_coverage"
        else sum(r.get("overdue", False) for r in evaluable)
    )
    denominator = len(rows) if op == "evaluation_coverage" else len(evaluable)
    result.update(
        value=numerator / denominator * 100 if denominator else None,
        unit="%",
        rows=[
            dict(
                label="Evaluables" if op == "evaluation_coverage" else "Vencidos evaluables",
                value=numerator,
            ),
            dict(
                label="Sin evaluación" if op == "evaluation_coverage" else "Otros evaluables",
                value=denominator - numerator,
            ),
        ],
    )


def _verified_case_unit(rows):
    units = {row["unit"] for row in rows if row.get("unit")}
    if len(units) != 1:
        raise MissingDashboardFacts("Selecciona un caso con una unidad verificable.")
    return next(iter(units))


def _use_compatible_units(result, rows, field, dim):
    if not rows:
        return
    if field in ("observed", "reference", "limit"):
        result["unit"] = _verified_case_unit(rows)
    elif field == "quantity":
        if not dim and len({row.get("unit") for row in rows}) > 1:
            raise MissingDashboardFacts(
                "Selecciona una unidad o consulta cantidades por producto y unidad."
            )
        result["unit"] = rows[0].get("unit", "")


def _indicator_variation(result, rows, previous, field):
    current, prior = measure(rows, field), measure(previous, field)
    result.update(
        value=(current - prior) / abs(prior) * 100 if prior and current is not None else None,
        unit="%",
        rows=[dict(label="Actual", value=current), dict(label="Anterior", value=prior)],
    )
    if prior in (None, 0):
        result["warnings"].append("Sin base anterior comparable para calcular un porcentaje.")


def _indicator_single(result, rows, field):
    values = {row[field] for row in rows if row.get(field) is not None}
    result["value"] = next(iter(values)) if len(values) == 1 else None
    if len(values) > 1:
        result["warnings"].append("Hay varios valores; consulta su desglose.")


def _evaluation_indicator(rows, field):
    known = [row for row in rows if row.get("evaluated")]
    if field == "evaluated":
        return len(known)
    if field == "unverifiable":
        return len(rows) - len(known)
    if field == "coverage":
        return len(known) / len(rows) * 100 if rows else None
    return mean([row["compliance"] for row in known]) if known else None


def _indicator_groups(rows, dim):
    return len({dimension(row, dim) for row in rows if dim == "component" or row.get(dim)})


def _describe_indicator(result, rows, previous, spec, field, op, dim):
    if dim:
        result["value"] = _indicator_groups(rows, dim)
    elif op in ("variation", "comparison"):
        _indicator_variation(result, rows, previous, field)
    elif field == "distinct":
        result["value"] = len({dimension(row, spec["dimension"]) for row in rows})
    elif op == "single":
        _indicator_single(result, rows, field)
    elif field in ("compliance", "coverage", "evaluated", "unverifiable"):
        result["value"] = _evaluation_indicator(rows, field)
    else:
        result["value"] = measure(rows, field, op)
    return result


def _describe_table(result, rows, spec):
    output = sorted(
        rows,
        key=lambda r: (
            str(r.get("date") or ""),
            str(r.get("padron", "")),
            str(r.get("code", "")),
        ),
        reverse=True,
    )
    columns = spec.get("columns") or [
        k
        for k in (
            "date",
            "padron",
            "family",
            "component",
            "system",
            "code",
            "description",
            "quantity",
            "unit",
            "cost",
            "state",
            "maintenance",
            "work_order",
            "remaining",
            "distance",
            "reason",
            "result",
            "origin",
        )
        if any(k in r for r in output)
    ]
    if not columns:
        columns = list(dict.fromkeys(k for r in output for k in r))
    result.update(rows=[{k: r.get(k) for k in columns} for r in output], columns=columns)


def _describe_histogram(result, rows, field):
    result["x_unit"] = result["unit"]
    result["unit"] = "observaciones"
    values = [r[field] for r in rows if finite(r.get(field))]
    n = min(15, max(1, math.ceil(math.sqrt(len(values)))))
    if values:
        low, high = min(values), max(values)
        width = (high - low) / n if high != low else 1
        bins = [0] * n
        for value in values:
            bins[min(n - 1, int((value - low) / width))] += 1
        result["rows"] = [
            dict(
                label=f"{low + i * width:,.1f}–{low + (i + 1) * width:,.1f}",
                value=count,
                low=low + i * width,
                high=low + (i + 1) * width,
            )
            for i, count in enumerate(bins)
        ]


def _describe_date_scatter(result, rows, field):
    result["rows"] = [
        dict(
            label=f"{r.get('padron', '')} · {r.get('date', '')}",
            x=r.get("date"),
            value=r.get(field),
        )
        for r in rows
        if r.get("date") and finite(r.get(field))
    ]
    result["x_unit"] = "fecha"


def _add_group_dimension(key, value):
    return (*key, value) if isinstance(key, tuple) else (key, value)


def _separate_group_dimensions(field, dim, split_condition):
    return split_condition and dim != "condition", field == "quantity" and dim != "code_unit"


def _group_current_rows(rows, field, dim, split_condition):
    grouped = defaultdict(list)
    by_condition, by_unit = _separate_group_dimensions(field, dim, split_condition)
    for row in rows:
        key = dimension(row, dim) if dim else "Muestra"
        if by_condition:
            key = _add_group_dimension(key, str(row.get("condition") or "Sin condición"))
        if by_unit:
            key = _add_group_dimension(key or "Sin dato", str(row.get("unit") or "Sin unidad"))
        grouped[key].append(row)
    return grouped


def _add_latest_code(item, group, key):
    latest = max(
        group,
        key=lambda row: (
            str(row.get("date") or ""),
            str(row.get("work_order") or ""),
            str(row.get("description") or ""),
        ),
        default={},
    )
    item.update(
        code=latest.get("code"), unit=latest.get("unit"), description=latest.get("description")
    )
    if latest.get("description"):
        item["label"] = str(latest["description"]) + " · " + label(key)


def _group_summary(group, key, field, op, dim):
    item = dict(label=label(key), value=measure(group, field, op), n=len(group))
    if field == "cost":
        priced = sum(r.get("cost") is not None for r in group)
        item.update(priced=priced, unpriced=len(group) - priced)
    if dim in ("code", "code_unit"):
        _add_latest_code(item, group, key)
    if dim == "component":
        item.update(component=key[0], system=key[1])
    elif dim == "padron":
        item["padron"] = key[0] if isinstance(key, tuple) else key
    return item


def _group_range(group, field):
    values = sorted({r[field] for r in group if finite(r.get(field))})
    return {
        "low": values[0] if values else None,
        "high": values[-1] if values else None,
        "values": values,
        "value": values[0] if len(values) == 1 else None,
    }


def _add_group_statistics(item, group, visual, field, op, warnings):
    if visual == "box" or op == "statistics":
        item.update(statistics([r.get(field) for r in group]))
    if op == "range":
        item.update(_group_range(group, field))
    if op == "support":
        # Display the count, not a new unapproved sufficiency threshold.
        item["value"] = len(group)
        warnings.append("Se muestra el tamaño de muestra; no se inventa un umbral de suficiencia.")
    if op == "latest":
        item.update(max(group, key=lambda r: r.get("date", "")))
    if op == "case_dates":
        item["label"] = str(group[0].get("date", "")) + " · " + str(group[0].get("padron", ""))


def _add_scatter_x(item, group, spec, warnings):
    x_field = spec.get("x", "count")
    item["x"] = measure(group, x_field, "median" if x_field != "count" else "sum")
    if (
        x_field == "frequency"
        and len({r.get(x_field) for r in group if finite(r.get(x_field))}) > 1
    ):
        item["x"] = None
        warnings.append("Referencias múltiples: se conserva el rango, sin escoger una sola.")


def _group_series(item, group, field, op, series):
    if series in ("reference", "limit", "needs", "frequency"):
        item["series"] = [
            {"label": field, "value": item["value"]},
            {
                "label": series,
                "value": measure(group, series, "median" if series != "needs" else "sum"),
            },
        ]
    else:
        sub = defaultdict(list)
        for row in group:
            sub[dimension(row, series)].append(row)
        item["series"] = [
            dict(
                label=label(k),
                value=" · ".join(sorted({str(r.get("state") or "Sin dato") for r in v}))
                if op == "states"
                else measure(v, field, op),
                n=len(v),
            )
            for k, v in sorted(sub.items(), key=lambda p: label(p[0]))
        ]


def _compare_group(item, previous, field):
    before = measure(previous, field)
    item.update(
        previous=before,
        current=item["value"],
        value=(item["value"] or 0) - (before or 0),
    )
    if before is None or item["current"] is None:
        item["value"] = None


def _sort_groups(output, dim, op):
    time_axis = dim in ("month", "week", "day", "date") or op == "case_dates"
    output.sort(
        key=(lambda r: r["label"])
        if time_axis
        else lambda r: (
            r["value"] is None,
            -(r["value"] or 0) if finite(r["value"]) else 0,
            r["label"],
        )
    )


def _period_after(cursor, dimension):
    if dimension == "month":
        year, month = divmod(cursor.year * 12 + cursor.month, 12)
        return date(year, month + 1, 1)
    return cursor + timedelta(days=7 if dimension == "week" else 1)


def _fill_empty_periods(output, dim, field, warnings):
    indexed = {r["label"]: r for r in output}
    first, last = min(indexed), max(indexed)
    cursor = date.fromisoformat(first + "-01" if dim == "month" else first)
    filled = []
    default_value = 0 if field in ("count", "cost") else None
    while (key := cursor.isoformat()[:7] if dim == "month" else str(cursor)) <= last:
        filled.append(
            indexed.get(
                key,
                dict(
                    label=key,
                    value=default_value,
                    n=0,
                    priced=0,
                    unpriced=0,
                ),
            )
        )
        if key == last:
            break
        if len(filled) >= 500:
            warnings.append(
                "La serie muestra los primeros 500 períodos; "
                "reduce el período para ver más detalle."
            )
            break
        cursor = _period_after(cursor, dim)
    return filled


def _group_shares(result, output):
    total = sum(row["value"] for row in output if finite(row.get("value")))
    for row in output:
        value = row["value"]
        row["cost"] = value
        row["value"] = value / total * 100 if finite(value) and total else None
    result["unit"] = "%"
    return output


def _group_leader(result, output):
    leader = output[0] if output else {"value": None, "label": None}
    result.update(value=leader["value"], leader=leader["label"])
    return output[:1]


def _group_moving_average(result, output):
    for index, row in enumerate(output):
        values = [r["value"] for r in output[max(0, index - 2) : index + 1] if finite(r["value"])]
        row["series"] = [
            dict(label="Observado", value=row["value"]),
            dict(label="Media móvil · 3 períodos", value=mean(values) if values else None),
        ]
    return output


def _group_cumulative(result, output):
    cumulative = 0
    for row in output:
        if row["value"] is not None:
            cumulative += row["value"]
            row["value"] = cumulative
    return output


_GROUP_TRANSFORMS = {
    "share": _group_shares,
    "leader": _group_leader,
    "moving_average": _group_moving_average,
    "cumulative": _group_cumulative,
}


def _transform_grouped_values(result, output, op):
    transform = _GROUP_TRANSFORMS.get(op)
    return transform(result, output) if transform else output


def _group_visual_rows(result, grouped, old_groups, spec, op):
    visual = spec["visual"]
    field, dim, series = spec.get("measure", "count"), spec.get("dimension"), spec.get("series")
    warnings = result["warnings"]
    output = []
    for key in sorted(set(grouped) | set(old_groups), key=label):
        group = grouped[key]
        item = _group_summary(group, key, field, op, dim)
        _add_group_statistics(item, group, visual, field, op, warnings)
        if visual == "scatter":
            _add_scatter_x(item, group, spec, warnings)
        if series:
            _group_series(item, group, field, op, series)
        if visual == "waterfall":
            _compare_group(item, old_groups[key], field)
        output.append(item)
    return output


def _describe_groups(result, rows, previous, spec, op, split_condition):
    visual, field = spec["visual"], spec.get("measure", "count")
    dim, series = spec.get("dimension"), spec.get("series")
    grouped = _group_current_rows(rows, field, dim, split_condition)
    old_groups = defaultdict(list)
    for row in previous:
        old_groups[dimension(row, dim)].append(row)
    output = _group_visual_rows(result, grouped, old_groups, spec, op)
    _sort_groups(output, dim, op)
    if dim in ("month", "week", "day") and output and not series:
        output = _fill_empty_periods(output, dim, field, result["warnings"])
    result["rows"] = _transform_grouped_values(result, output, op)
    if visual == "scatter":
        result["x_unit"] = UNITS.get(spec.get("x", "count"), "observaciones")
    if field == "quantity":
        result["unit"] = "Según producto y unidad"


def _dashboard_operation(spec, field):
    default_op = (
        "median"
        if spec["domain"] in ("historical", "recurrence", "life_reference")
        and field not in ("count", "distinct")
        else "sum"
    )
    return spec.get("operation", default_op)


def _describe_direct_visual(result, rows, previous, spec, field, op):
    visual, dim = spec["visual"], spec.get("dimension")
    if (visual == "table" and not dim) or visual == "timeline":
        _describe_table(result, rows, spec)
    elif visual == "histogram":
        _describe_histogram(result, rows, field)
    elif visual == "scatter" and spec.get("x") == "date":
        _describe_date_scatter(result, rows, field)
    elif op == "comparison" and dim == "period":
        result["rows"] = [
            dict(label="Anterior", value=measure(previous, field)),
            dict(label="Actual", value=measure(rows, field)),
        ]
    else:
        return False
    return True


def describe(spec, rows, filters, *, date_from=None, date_to=None, cutoff=None):
    """Return bounded visual rows plus full-scope totals/coverage before slicing."""
    visual, field, dim = spec["visual"], spec.get("measure", "count"), spec.get("dimension")
    op = _dashboard_operation(spec, field)
    rows = filtered(rows, spec, filters)
    _validate_selection(spec, rows, filters, op, field)
    rows, previous = _select_period(spec, rows, op, date_from, date_to)
    split_condition = _split_history_conditions(spec, rows, field, visual)
    result = _result_with_totals(spec["domain"], rows, field)
    if op in ("evaluation_coverage", "overdue_coverage"):
        _describe_coverage(result, rows, op)
        return bounded(result, filters, visual)

    _use_compatible_units(result, rows, field, dim)
    if visual == "indicator" and (not dim or field == "distinct"):
        return _describe_indicator(result, rows, previous, spec, field, op, dim)
    if not _describe_direct_visual(result, rows, previous, spec, field, op):
        _describe_groups(result, rows, previous, spec, op, split_condition)
    result["warnings"] = list(dict.fromkeys(result["warnings"]))
    return bounded(result, filters, visual)


def _line_series_bounds(output, top, warnings):
    if not any(row.get("series") for row in output):
        return
    values = defaultdict(float)
    for row in output:
        for cell in row.get("series", []):
            if finite(cell.get("value")):
                values[cell["label"]] += abs(cell["value"])
    chosen = set(sorted(values, key=lambda key: (-values[key], key))[:top])
    if len(chosen) < len(values):
        warnings.append(f"Se muestran {len(chosen)} de {len(values)} series.")
    for row in output:
        row["series"] = [cell for cell in row.get("series", []) if cell["label"] in chosen]


def _pareto_rows(output, top):
    total = sum(row["value"] for row in output if finite(row.get("value")) and row["value"] > 0)
    cumulative = 0
    for row in output:
        cumulative += max(0, row.get("value") or 0)
        row["cumulative"] = cumulative / total * 100 if total else None
    if len(output) <= top:
        return output
    return output[:top] + [
        dict(
            label="Otros",
            value=sum(row.get("value") or 0 for row in output[top:]),
            cumulative=100 if total else None,
        )
    ]


_PLOT_LIMITS = {
    "histogram": 30,
    "box": 30,
    "matrix": 30,
    "scatter": 500,
    "columns": 500,
    "line": 500,
    "calendar": 500,
}


def _bounded_plot(result, output, visual):
    limit = _PLOT_LIMITS[visual]
    result["rows"] = output[:limit]
    if len(output) > limit:
        result["warnings"].append(
            f"Visualización limitada a {limit} de {len(output)} grupos/puntos."
        )
    if visual == "matrix":
        for row in result["rows"]:
            row["series"] = row.get("series", [])[:30]


def bounded(result, filters, visual):
    output = result["rows"]
    result["total"] = len(output)
    top = filters.get("top", 10)
    if visual == "line":
        _line_series_bounds(output, top, result["warnings"])
    if visual == "pareto":
        result["rows"] = _pareto_rows(output, top)
    elif visual in ("table", "timeline"):
        offset = filters.get("offset", 0)
        result.update(rows=output[offset : offset + 25], offset=offset, limit=25)
    elif visual in _PLOT_LIMITS:
        _bounded_plot(result, output, visual)
    else:
        result["rows"] = output[:top]
    return result
