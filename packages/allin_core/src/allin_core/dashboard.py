"""Statistical presentation of frozen facts. No maintenance/classification rules here."""

import math
from collections import defaultdict
from datetime import date, timedelta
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


def recurrence(rows):
    """One ERP event per bus/exact component/date/OT, even with multiple codes.

    These are separations between ERP outputs, not recognised component changes.
    A missing/negative odometer delta is absent, not a valid zero distance.
    """
    events = {}
    for row in rows:
        if not row.get("date") or not row.get("component") or not row.get("padron"):
            continue
        key = tuple(row.get(k, "") for k in ("padron", "component", "system", "date", "work_order"))
        event = events.setdefault(
            key, {**row, "codes": set(), "odometers": set(), "conditions": set()}
        )
        event["codes"].add(row.get("code", ""))
        if finite(row.get("odometer")):
            event["odometers"].add(row["odometer"])
        event["conditions"].add(row.get("condition", ""))
    groups = defaultdict(list)
    for row in events.values():
        groups[tuple(row[k] for k in ("padron", "component", "system"))].append(row)
    intervals = []
    for group in groups.values():
        group.sort(key=lambda r: (r["date"], r.get("work_order", ""), sorted(r["codes"])))
        for previous, current in zip(group, group[1:], strict=False):
            before = next(iter(previous["odometers"])) if len(previous["odometers"]) == 1 else None
            after = next(iter(current["odometers"])) if len(current["odometers"]) == 1 else None
            distance = (
                after - before
                if before is not None and after is not None and after >= before
                else None
            )
            intervals.append(
                {
                    k: v
                    for k, v in {
                        **current,
                        "start": previous["date"],
                        "days": (
                            date.fromisoformat(current["date"])
                            - date.fromisoformat(previous["date"])
                        ).days,
                        "distance": distance,
                        "code": " · ".join(sorted(current["codes"])),
                        "condition": next(iter(previous["conditions"]))
                        if len(previous["conditions"]) == 1
                        else "Mixto",
                    }.items()
                    if k not in ("codes", "odometers", "conditions")
                }
            )
    return intervals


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
        return day.strftime("%Y-%m")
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


def filtered(rows, spec, filters):
    where = spec.get("where", {})
    query = text_search(filters.get("query", ""))
    code = text_search(filters.get("code", ""))
    order = text_search(filters.get("work_order", ""))
    return [
        r
        for r in rows
        if all(r.get(k) == v for k, v in where.items())
        and (
            spec["domain"] in ("cross", "cross_parts")
            or filters.get("unit") is None
            or r.get("unit", "") == filters["unit"]
        )
        and (not filters.get("maintenance") or r.get("maintenance") == filters["maintenance"])
        and (
            not filters.get("condition")
            or str(r.get("condition", "")).upper() == filters["condition"].upper()
        )
        and query.matches(
            " ".join(
                str(r.get(k, ""))
                for k in ("padron", "component", "description", "family", "maintenance")
            )
        )
        and code.matches(str(r.get("code") or "") + " " + str(r.get("description") or ""))
        and order.matches(r.get("work_order", ""))
        and (not filters.get("case_id") or str(r.get("case")) == str(filters["case_id"]))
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


def _previous_period(rows, date_from, date_to):
    if not date_from or not date_to:
        raise MissingDashboardFacts("Selecciona un período con fechas para compararlo.")
    begin, end = date.fromisoformat(date_from), date.fromisoformat(date_to)
    start = str(begin - timedelta(days=(end - begin).days + 1))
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


def _use_compatible_units(result, rows, field, dim):
    if field in ("observed", "reference", "limit") and rows:
        units = {r.get("unit") for r in rows if r.get("unit")}
        if len(units) != 1:
            raise MissingDashboardFacts("Selecciona un caso con una unidad verificable.")
        result["unit"] = next(iter(units))
    if field == "quantity" and not dim and len({r.get("unit") for r in rows}) > 1:
        raise MissingDashboardFacts(
            "Selecciona una unidad o consulta cantidades por producto y unidad."
        )
    if field == "quantity" and rows:
        result["unit"] = rows[0].get("unit", "")


def _describe_indicator(result, rows, previous, spec, field, op, dim):
    warnings = result["warnings"]
    if dim:
        result["value"] = len({dimension(r, dim) for r in rows if dim == "component" or r.get(dim)})
    elif op in ("variation", "comparison"):
        current, prior = measure(rows, field), measure(previous, field)
        result.update(
            value=(current - prior) / abs(prior) * 100 if prior and current is not None else None,
            unit="%",
            rows=[dict(label="Actual", value=current), dict(label="Anterior", value=prior)],
        )
        if prior in (None, 0):
            warnings.append("Sin base anterior comparable para calcular un porcentaje.")
    elif field == "distinct":
        result["value"] = len({dimension(r, spec["dimension"]) for r in rows})
    elif op == "single":
        values = {r.get(field) for r in rows if r.get(field) is not None}
        result["value"] = next(iter(values)) if len(values) == 1 else None
        if len(values) > 1:
            warnings.append("Hay varios valores; consulta su desglose.")
    elif field in ("compliance", "coverage", "evaluated", "unverifiable"):
        known = [r for r in rows if r.get("evaluated")]
        result["value"] = (
            len(known)
            if field == "evaluated"
            else len(rows) - len(known)
            if field == "unverifiable"
            else len(known) / len(rows) * 100
            if field == "coverage" and rows
            else mean([r["compliance"] for r in known])
            if known
            else None
        )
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


def _fill_empty_periods(output, dim, field, warnings):
    indexed = {r["label"]: r for r in output}
    first, last = min(indexed), max(indexed)
    cursor = date.fromisoformat(first + "-01" if dim == "month" else first)
    filled = []
    while (key := cursor.strftime("%Y-%m") if dim == "month" else str(cursor)) <= last:
        filled.append(
            indexed.get(
                key,
                dict(
                    label=key,
                    value=0 if field in ("count", "cost") else None,
                    n=0,
                    priced=0,
                    unpriced=0,
                ),
            )
        )
        cursor = (
            (
                date(cursor.year + 1, 1, 1)
                if cursor.month == 12
                else date(cursor.year, cursor.month + 1, 1)
            )
            if dim == "month"
            else cursor + timedelta(days=7 if dim == "week" else 1)
        )
        if len(filled) >= 500:
            warnings.append(
                "La serie muestra los primeros 500 períodos; "
                "reduce el período para ver más detalle."
            )
            break
    return filled


def _transform_grouped_values(result, output, op):
    if op == "share":
        total = sum(r["value"] for r in output if finite(r.get("value")))
        for item in output:
            item["cost"] = item["value"]
            item["value"] = item["value"] / total * 100 if finite(item["value"]) and total else None
        result["unit"] = "%"
    elif op == "leader":
        result.update(
            value=output[0]["value"] if output else None,
            leader=output[0]["label"] if output else None,
        )
        output = output[:1]
    elif op == "moving_average":
        for i, row in enumerate(output):
            values = [r["value"] for r in output[max(0, i - 2) : i + 1] if finite(r["value"])]
            row["series"] = [
                dict(label="Observado", value=row["value"]),
                dict(label="Media móvil · 3 períodos", value=mean(values) if values else None),
            ]
    elif op == "cumulative":
        cumulative = 0
        for row in output:
            if row["value"] is not None:
                cumulative += row["value"]
                row["value"] = cumulative
    return output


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


def bounded(result, filters, visual):
    output = result["rows"]
    result["total"] = len(output)
    top = filters.get("top", 10)
    if visual == "line" and any(r.get("series") for r in output):
        values = defaultdict(float)
        for row in output:
            for cell in row.get("series", []):
                if finite(cell.get("value")):
                    values[cell["label"]] += abs(cell["value"])
        chosen = set(sorted(values, key=lambda k: (-values[k], k))[:top])
        if len(chosen) < len(values):
            result["warnings"].append(f"Se muestran {len(chosen)} de {len(values)} series.")
        for row in output:
            row["series"] = [s for s in row.get("series", []) if s["label"] in chosen]
    if visual == "pareto":
        total = sum(r["value"] for r in output if finite(r.get("value")) and r["value"] > 0)
        cumulative = 0
        for row in output:
            cumulative += max(0, row.get("value") or 0)
            row["cumulative"] = cumulative / total * 100 if total else None
        if len(output) > top:
            output = output[:top] + [
                dict(
                    label="Otros",
                    value=sum(r.get("value") or 0 for r in output[top:]),
                    cumulative=100 if total else None,
                )
            ]
        result["rows"] = output
    elif visual in ("table", "timeline"):
        offset = filters.get("offset", 0)
        result.update(rows=output[offset : offset + 25], offset=offset, limit=25)
    elif visual in ("histogram", "box", "calendar", "columns", "line", "matrix", "scatter"):
        limit = 500 if visual in ("scatter", "columns", "line", "calendar") else 30
        result["rows"] = output[:limit]
        if len(output) > limit:
            result["warnings"].append(
                f"Visualización limitada a {limit} de {len(output)} grupos/puntos."
            )
        if visual == "matrix":
            for row in result["rows"]:
                row["series"] = row.get("series", [])[:30]
    else:
        result["rows"] = output[:top]
    return result
