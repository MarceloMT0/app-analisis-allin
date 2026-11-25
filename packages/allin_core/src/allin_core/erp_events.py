"""Reusable ERP event rules extracted from the frozen Allin generator.

Source: legacy/source/crear_ficha_local_v1.py (SHA-256 documented in docs/06).
Cancellation reconciliation, minimum quantities, group expansion, direct-event
precedence are preserved. DEC-058 updates condition: .R/.U repaired, otherwise
new, and any repaired code dominates a consolidated event. Production does not import
legacy. List-shaped compatibility results are wrapped by component_progress.
"""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict, deque
from datetime import date
from itertools import groupby
from operator import itemgetter
from typing import Any

from allin_core.identifiers import normalize_identifier as key
from allin_core.identifiers import parse_excel_date as as_date
from allin_core.preventive_status import is_active
from allin_core.preventive_status import normalize_family as normalized_family_key

TXT_PENDIENTE = "Pendiente por clasificar"
TXT_SIN_FRECUENCIA = "Sin frecuencia"
ERP_CONDITION_VERSION = "erp-condition-v2"
_QUANTITY_TOLERANCE = 0.000001

event_order = itemgetter(2, 6, 0, 1)


def upper_key(value: Any) -> str:
    return key(value).upper()


def date_text(value: Any) -> str:
    parsed = as_date(value)
    return parsed.isoformat() if parsed else ""


def num(v: Any, default: float = 0.0) -> float:
    if v is None or v == "":
        return default
    if isinstance(v, (int, float)):
        return float(v)
    text = str(v).replace("%", "").replace(",", ".").strip()
    try:
        val = float(text)
    except ValueError:
        return default
    if "%" in str(v):
        val /= 100.0
    return val


def build_last_change_index(eventos: list[list[Any]]) -> dict[tuple[str, str, str], list[Any]]:
    """Indexa el ultimo cambio historicamente util por padron, componente y sistema."""
    latest: dict[tuple[str, str, str], tuple[tuple[date, float, str], list[Any]]] = {}
    for event in eventos:
        if len(event) < 15:
            continue
        event_date = as_date(event[0])
        padron = key(event[2])
        component = upper_key(event[6])
        system = upper_key(event[7])
        event_km = num(event[9])
        historical_condition = upper_key(event[13])
        if (
            event_date is None
            or not padron
            or not component
            or event_km <= 0
            or historical_condition not in {"NUEVO", "REPARADO", "GENERAL"}
        ):
            continue
        lookup_key = (padron, component, system)
        marker = (event_date, event_km, key(event[1]))
        if lookup_key not in latest or marker > latest[lookup_key][0]:
            latest[lookup_key] = (marker, event)
    return {lookup_key: value[1] for lookup_key, value in latest.items()}


def build_km_lookup(
    km_by_padron: dict[str, list[tuple[date, float, float]]],
) -> dict[str, tuple[list[date], list[float]]]:
    return {
        p: ([row[0] for row in rows], [row[2] for row in rows]) for p, rows in km_by_padron.items()
    }


def km_at_date_fast(km_lookup: dict[str, tuple[list[date], list[float]]], p: str, d: date) -> float:
    dates, totals = km_lookup.get(p, ([], []))
    idx = bisect_right(dates, d) - 1
    return totals[idx] if idx >= 0 else 0.0


def add_unique(current: str, token: str) -> str:
    token = key(token)
    if not token:
        return current
    values = [x for x in current.split(" | ") if x]
    if token not in values:
        values.append(token)
    return " | ".join(values)


def condition_from_code(code: Any) -> str:
    """Clasifica la condicion del repuesto usando el sufijo del codigo ERP."""
    code_u = upper_key(code)
    if not code_u:
        return "Sin identificar"
    if code_u.endswith((".R", ".U")):
        return "Reparado"
    return "Nuevo"


def historical_condition_from_code(code: Any) -> str:
    """.R/.U son reparados; cualquier otro codigo presente se asume nuevo."""
    return condition_from_code(code).upper() if key(code) else "NO RESUELTA"


def resolve_historical_event_condition(candidates: list[dict[str, Any]]) -> tuple[str, str]:
    """Cualquier pieza reparada prevalece, sin asignar un codigo unico ficticio."""
    conditions = {historical_condition_from_code(candidate.get("code")) for candidate in candidates}
    if len(candidates) == 1:
        condition = next(iter(conditions), "SIN IDENTIFICAR")
        if condition in {"NUEVO", "REPARADO"}:
            return condition.title(), "Codigo unico"
        return "No resuelta", "Codigo unico no resuelto"
    if "REPARADO" in conditions:
        return "Reparado", (
            "Multicodigo uniforme"
            if conditions == {"REPARADO"}
            else "Multicodigo; prevalece reparado"
        )
    if conditions == {"NUEVO"}:
        return "Nuevo", "Multicodigo uniforme"
    return "No resuelta", "Multicodigo no resuelto"


def is_anulacion_salida(r: dict[str, Any]) -> bool:
    form = upper_key(r.get("Descripcion Formulario")).replace("\xa0", " ")
    return "ANUL" in form


def _consume_cancellation(eligible, future, remaining):
    while remaining > _QUANTITY_TOLERANCE:
        # The latest future date remains the fallback when earlier stock is exhausted.
        dates = eligible or future
        if not dates:
            return remaining
        rows = dates[-1][1]
        output = rows[0]
        applied = min(output["_qty_neta"], remaining)
        output["_qty_neta"] -= applied
        remaining -= applied
        if not output["_qty_neta"] > _QUANTITY_TOLERANCE:
            rows.popleft()
            if not rows:
                dates.pop()
    return 0.0


def _apply_cancellations(outputs, cancellations):
    cancellable = (row for row in outputs if row["_qty_neta"] > _QUANTITY_TOLERANCE)
    # Both inputs are chronological. Their existing same-day order is preserved.
    future = deque(
        (day, deque(rows)) for day, rows in groupby(cancellable, key=itemgetter("_fecha"))
    )
    eligible = []
    excess = 0.0
    for cancellation in cancellations:
        while future and future[0][0] <= cancellation["_fecha"]:
            eligible.append(future.popleft())
        excess += _consume_cancellation(eligible, future, cancellation["_qty_original"])
    return excess


def _movement_unit(row):
    return upper_key(row.get("Unidad") or row.get("Unidad Medida"))


def _group_reconciliation_rows(
    rows: list[dict[str, Any]],
    flota_by_padron: dict[str, list[Any]],
    separate_units: bool,
):
    salidas_by_key: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    anulaciones_by_key: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)

    for r in rows:
        p = key(r.get("Padron"))
        d = as_date(r.get("Fecha Movimiento"))
        if p not in flota_by_padron or d is None:
            continue
        code = upper_key(r.get("Codigo Producto"))
        if not code:
            continue
        ot = key(r.get("Orden Mantenimiento"))
        qty = num(r.get("Cantidad"))
        is_cancellation = is_anulacion_salida(r)
        # Las anulaciones pueden llegar con signo positivo o negativo. El
        # formulario define el sentido del movimiento; el signo no debe hacer
        # que se descarte antes de conciliarlo.
        if is_cancellation:
            qty = abs(qty)
        elif qty <= 0:
            continue
        item = dict(r)
        item["_fecha"] = d
        item["_ot"] = ot
        item["_padron"] = p
        item["_code"] = code
        item["_qty_original"] = qty
        item["_qty_neta"] = qty
        match_key = (ot, p, code)
        if separate_units:
            match_key += (_movement_unit(r),)
        if is_cancellation:
            anulaciones_by_key[match_key].append(item)
        else:
            salidas_by_key[match_key].append(item)
    return salidas_by_key, anulaciones_by_key


def _reconciliation_state(output_quantity, cancel_quantity, net_quantity, excess):
    if cancel_quantity <= _QUANTITY_TOLERANCE:
        return "ANULACION_CANTIDAD_CERO"
    if output_quantity <= 0:
        return "ANULACION_SIN_SALIDA"
    if excess > _QUANTITY_TOLERANCE:
        return "ANULACION_EXCEDE_SALIDA"
    if net_quantity <= _QUANTITY_TOLERANCE:
        return "SALIDA_TOTALMENTE_ANULADA"
    return "SALIDA_PARCIALMENTE_ANULADA"


def salidas_netas_por_anulacion(
    rows: list[dict[str, Any]],
    flota_by_padron: dict[str, list[Any]],
    *,
    separate_units: bool = False,
) -> tuple[list[dict[str, Any]], list[list[Any]]]:
    """Reconcile cancellations; liquid quantity statistics require matching original units."""
    salidas_by_key, anulaciones_by_key = _group_reconciliation_rows(
        rows, flota_by_padron, separate_units
    )
    netas: list[dict[str, Any]] = []
    conciliacion: list[list[Any]] = []
    all_keys = set(salidas_by_key) | set(anulaciones_by_key)
    for match_key in sorted(all_keys):
        salida_items = sorted(
            salidas_by_key.get(match_key, []),
            key=lambda x: (x["_fecha"], key(x.get("Descripcion"))),
        )
        anul_items = sorted(anulaciones_by_key.get(match_key, []), key=lambda x: x["_fecha"])
        salida_qty = sum(item["_qty_original"] for item in salida_items)
        anul_qty = sum(item["_qty_original"] for item in anul_items)
        anul_excedente = _apply_cancellations(salida_items, anul_items) if anul_items else 0.0

        net_qty = 0.0
        for item in salida_items:
            if item["_qty_neta"] > _QUANTITY_TOLERANCE:
                out = dict(item)
                out["Cantidad"] = item["_qty_neta"]
                net_qty += item["_qty_neta"]
                netas.append(out)

        if anul_items:
            ot, p, code = match_key[:3]
            conciliacion.append(
                [
                    ot,
                    p,
                    code,
                    round(salida_qty, 6),
                    round(anul_qty, 6),
                    round(net_qty, 6),
                    round(anul_excedente, 6),
                    len(salida_items),
                    len(anul_items),
                    _reconciliation_state(salida_qty, anul_qty, net_qty, anul_excedente),
                ]
            )

    return netas, conciliacion


def build_family_component_frequency_lookup(
    rows: list[dict[str, Any]], master_rows: list[dict[str, Any]]
):
    """Frecuencias del plan; fallback por componente solo con codigos uniformes."""
    exact_values: dict[tuple[str, str], set[float]] = defaultdict(set)
    component_values: dict[tuple[str, str], list[float | None]] = defaultdict(list)
    components_by_code: dict[str, set[str]] = defaultdict(set)
    for master_row in master_rows:
        if not is_active(master_row.get("Activo en Ficha")):
            continue
        master_code = upper_key(master_row.get("Codigo Producto"))
        master_component = upper_key(master_row.get("Componente Controlado"))
        if master_code and master_component:
            components_by_code[master_code].add(master_component)

    for r in rows:
        if not is_active(r.get("ACTIVO_PLAN")):
            continue
        activity_types = {
            part.strip() for part in upper_key(r.get("TIPOS_ACTIVIDAD")).split("|") if part.strip()
        }
        if "CAMBIO" not in activity_types:
            continue
        family = normalized_family_key(r.get("FAMILIA"))
        code = upper_key(r.get("CODIGO_PRODUCTO"))
        raw_frequency = r.get("FRECUENCIA_KM")
        frequency = num(raw_frequency) if raw_frequency not in {None, ""} else 0.0
        if not family or not code:
            continue
        if frequency > 0:
            exact_values[(family, code)].add(float(frequency))
        for component in components_by_code.get(code, set()):
            component_values[(family, component)].append(
                float(frequency) if frequency > 0 else None
            )

    exact = {
        lookup_key: next(iter(values))
        for lookup_key, values in exact_values.items()
        if len(values) == 1
    }
    by_component = {}
    for lookup_key, values in component_values.items():
        numeric = [value for value in values if value is not None]
        if len(numeric) != len(values) or not numeric:
            continue
        unique_values = {round(value, 6) for value in numeric}
        if len(unique_values) == 1:
            by_component[lookup_key] = numeric[0]
    return exact, by_component


def resolve_component_frequency(
    family: Any,
    code: Any,
    component: Any,
    master_frequency: float,
    exact_plan: dict[tuple[str, str], float],
    component_plan: dict[tuple[str, str], float],
) -> tuple[float, str]:
    family_key = normalized_family_key(family)
    code_key = upper_key(code)
    component_key = upper_key(component)
    exact_frequency = exact_plan.get((family_key, code_key))
    if exact_frequency:
        return exact_frequency, "Plan familiar por codigo"
    component_frequency = component_plan.get((family_key, component_key))
    if component_frequency:
        return component_frequency, "Plan familiar por componente uniforme"
    if master_frequency:
        return master_frequency, "Frecuencia oficial del codigo"
    return 0.0, TXT_SIN_FRECUENCIA


def build_salidas_eventos(
    sources: dict[str, list[dict[str, Any]]],
    flota_by_padron: dict[str, list[Any]],
    km_by_padron: dict[str, list[tuple[date, float, float]]],
    salidas_limpias: list[dict[str, Any]] | None = None,
    conciliacion_anulaciones: list[list[Any]] | None = None,
    include_fact_rows: bool = True,
    apply_minimum_quantities: bool = True,
    expand_groups: bool = True,
    insufficient_outputs: list[dict[str, Any]] | None = None,
):
    """Build ERP events; liquid output statistics opt out of change quantity/group rules."""
    km_lookup = build_km_lookup(km_by_padron)
    exact_plan_frequency, component_plan_frequency = build_family_component_frequency_lookup(
        sources.get("PlanComponentes", []), sources.get("Maestro", [])
    )
    master_by_code = defaultdict(list)
    group_rows = defaultdict(list)
    components = {}
    seen_master_rows = set()
    for r in sources["Maestro"]:
        if not is_active(r.get("Activo en Ficha")):
            continue
        code = upper_key(r.get("Codigo Producto"))
        comp = key(r.get("Componente Controlado"))
        sistema = key(r.get("Sistema"))
        group = key(r.get("GrupoComponente"))
        row = {
            "code": code,
            "comp": comp,
            "sistema": sistema,
            "freq": num(r.get("Frecuencia Km")),
            "min_qty": num(r.get("Cantidad Minima Cambio"), 1.0) or 1.0,
            "price": num(r.get("Precio Referencial"), 0.0),
            "currency": key(r.get("Moneda")),
            "group": group,
            "expands_group": is_active(r.get("EXPANDE_GRUPO")),
        }
        master_key = (
            code,
            comp.upper(),
            sistema.upper(),
            group.upper(),
            row["freq"],
            row["min_qty"],
            row["price"],
            row["currency"].upper(),
            row["expands_group"],
        )
        if master_key in seen_master_rows:
            continue
        seen_master_rows.add(master_key)
        if code:
            master_by_code[code].append(row)
        if group:
            group_rows[group.upper()].append(row)
        if comp:
            ckey = (comp.upper(), sistema.upper())
            old = components.get(ckey)
            if old is None:
                components[ckey] = [comp, sistema, row["freq"]]
            else:
                if row["freq"] and (not old[2] or row["freq"] < old[2]):
                    old[2] = row["freq"]

    if salidas_limpias is None or conciliacion_anulaciones is None:
        salidas_limpias, conciliacion_anulaciones = salidas_netas_por_anulacion(
            sources["Salidas"], flota_by_padron
        )

    grouped = {}
    grouped_evidence = defaultdict(list)
    for r in salidas_limpias:
        p = key(r.get("Padron"))
        d = as_date(r.get("Fecha Movimiento"))
        if p not in flota_by_padron or d is None:
            continue
        code = upper_key(r.get("Codigo Producto"))
        desc = key(r.get("Descripcion"))
        ot = key(r.get("Orden Mantenimiento"))
        gkey = (d, ot, p, code, desc)
        if gkey not in grouped:
            grouped[gkey] = [d, ot, p, code, desc, 0.0, 0]
        grouped[gkey][5] += num(r.get("Cantidad"))
        grouped[gkey][6] += 1
        if insufficient_outputs is not None and code in master_by_code:
            grouped_evidence[gkey].append(r)

    salidas = []
    ana_salidas = []
    pendientes_map = {}
    event_candidates = {}
    insufficient_by_component: dict[tuple[str, str, str], list[Any]] = {}
    for d, ot, p, code, desc, qty, movs in grouped.values():
        clas = "Clasificado" if code in master_by_code else TXT_PENDIENTE
        if include_fact_rows:
            salidas.append([date_text(d), ot, p, code, desc, qty, movs, clas])
        if code not in master_by_code:
            if include_fact_rows:
                rec = pendientes_map.setdefault(code, [code, desc, 0, 0.0, "", "", TXT_PENDIENTE])
                rec[2] += 1
                rec[3] += qty
                rec[4] = add_unique(rec[4], p)
                if not rec[5] or date_text(d) > rec[5]:
                    rec[5] = date_text(d)
            continue
        flota = flota_by_padron.get(p, [])
        familia = flota[3] if len(flota) > 3 else ""
        km_salida = km_at_date_fast(km_lookup, p, d)
        for mr in master_by_code[code]:
            comp = mr["comp"]
            sistema = mr["sistema"]
            if not comp:
                continue
            price = mr["price"]
            currency = mr["currency"]
            cost = qty * price if price else ""
            if include_fact_rows:
                ana_salidas.append(
                    [
                        date_text(d),
                        d.strftime("%Y-%m"),
                        ot,
                        p,
                        familia,
                        code,
                        desc,
                        qty,
                        movs,
                        comp,
                        sistema,
                        mr["freq"] or "",
                        price or "",
                        currency,
                        cost,
                        km_salida,
                    ]
                )
        for mr in master_by_code[code]:
            if apply_minimum_quantities and abs(qty) < mr["min_qty"]:
                if insufficient_outputs is not None and mr["comp"]:
                    rows = grouped_evidence[(d, ot, p, code, desc)]
                    units = sorted(
                        {upper_key(r.get("Unidad") or r.get("Unidad Medida")) for r in rows}
                    )
                    insufficient_outputs.append(
                        {
                            "padron": p,
                            "component": mr["comp"],
                            "system": mr["sistema"],
                            "date": d.isoformat(),
                            "work_order": ot,
                            "code": code,
                            "description": desc,
                            "quantity": qty,
                            "minimum_quantity": mr["min_qty"],
                            "units": units,
                            "movement_count": movs,
                            "source_rows": sorted(
                                {int(r["_source_row"]) for r in rows if r.get("_source_row")}
                            ),
                        }
                    )
                insufficient_key = (p, mr["comp"].upper(), mr["sistema"].upper())
                insufficient_row = [
                    date_text(d),
                    ot,
                    p,
                    code,
                    desc,
                    qty,
                    mr["comp"],
                    mr["sistema"],
                    km_salida,
                    condition_from_code(code),
                    mr["min_qty"],
                ]
                previous = insufficient_by_component.get(insufficient_key)
                if previous is None or (
                    as_date(insufficient_row[0]),
                    num(insufficient_row[8]),
                    key(insufficient_row[1]),
                ) > (as_date(previous[0]), num(previous[8]), key(previous[1])):
                    insufficient_by_component[insufficient_key] = insufficient_row
                continue
            # GrupoComponente define pertenencia. Solo el componente padre con
            # EXPANDE_GRUPO=SI genera cambios heredados en los demas miembros.
            # Una salida individual de disco/plato/collarin no cambia el kit.
            expanded = (
                group_rows.get(mr["group"].upper(), [mr])
                if expand_groups and mr["group"] and mr["expands_group"]
                else [mr]
            )
            for item in expanded:
                comp = item["comp"]
                sistema = item["sistema"]
                if not comp:
                    continue
                ekey = (d, ot, p, comp.upper(), sistema.upper())
                rec = event_candidates.setdefault(
                    ekey,
                    {
                        "date": date_text(d),
                        "ot": ot,
                        "padron": p,
                        "comp": comp,
                        "sistema": sistema,
                        "km": km_salida,
                        "direct": {},
                        "inherited": {},
                    },
                )
                is_direct = (
                    comp.upper() == mr["comp"].upper() and sistema.upper() == mr["sistema"].upper()
                )
                bucket = rec["direct"] if is_direct else rec["inherited"]
                candidate_key = (code, desc)
                if candidate_key not in bucket:
                    installed_frequency, frequency_source = resolve_component_frequency(
                        familia,
                        code,
                        comp,
                        mr["freq"],
                        exact_plan_frequency,
                        component_plan_frequency,
                    )
                    bucket[candidate_key] = {
                        "code": code,
                        "desc": desc,
                        "qty": qty,
                        "condition": condition_from_code(code),
                        "freq": installed_frequency,
                        "frequency_source": frequency_source,
                        "group": item["group"],
                    }

    events = []
    for rec in event_candidates.values():
        candidates = rec["direct"] if rec["direct"] else rec["inherited"]
        distinct_codes = []
        descriptions = ""
        groups = ""
        qty_total = 0.0
        frequency_by_code = {}
        frequency_source_by_code = {}
        for candidate in candidates.values():
            code_value = candidate["code"]
            if code_value not in distinct_codes:
                distinct_codes.append(code_value)
            descriptions = add_unique(descriptions, candidate["desc"])
            groups = add_unique(groups, candidate["group"])
            qty_total += candidate["qty"]
            frequency_by_code[code_value] = candidate["freq"]
            frequency_source_by_code[code_value] = candidate["frequency_source"]

        code_text = " | ".join(distinct_codes)
        historical_condition, event_resolution = resolve_historical_event_condition(
            list(candidates.values())
        )
        if len(distinct_codes) == 1:
            condition = condition_from_code(distinct_codes[0])
            installed_frequency = frequency_by_code.get(distinct_codes[0], 0) or ""
            installed_frequency_source = frequency_source_by_code.get(distinct_codes[0], "")
        else:
            condition = "Doble salida, revisar"
            installed_frequency = ""
            installed_frequency_source = "Doble salida, revisar"

        events.append(
            [
                rec["date"],
                rec["ot"],
                rec["padron"],
                code_text,
                descriptions,
                qty_total,
                rec["comp"],
                rec["sistema"],
                groups,
                rec["km"],
                condition,
                installed_frequency,
                installed_frequency_source,
                historical_condition,
                event_resolution,
            ]
        )

    salidas.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    ana_salidas.sort(key=lambda x: (x[0], x[3], x[9], x[5]))
    pendientes = sorted(pendientes_map.values(), key=lambda x: (-x[2], x[0]))
    eventos = sorted(events, key=lambda x: (x[2], x[6], x[0], x[1]))
    insufficient = sorted(
        insufficient_by_component.values(),
        key=lambda x: (x[2], upper_key(x[7]), upper_key(x[6]), x[0], x[1]),
    )
    return (
        salidas,
        pendientes,
        eventos,
        components,
        ana_salidas,
        conciliacion_anulaciones,
        insufficient,
    )
