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
from dataclasses import dataclass
from datetime import date
from itertools import groupby
from math import isfinite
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


def _historical_change_marker(event):
    if len(event) < 15:
        return None
    event_date = as_date(event[0])
    padron = key(event[2])
    component = upper_key(event[6])
    system = upper_key(event[7])
    event_km = num(event[9])
    historical_condition = upper_key(event[13])
    if event_date is None or not padron or not component or event_km <= 0:
        return None
    if historical_condition not in {"NUEVO", "REPARADO", "GENERAL"}:
        return None
    return (padron, component, system), (event_date, event_km, key(event[1]))


def build_last_change_index(eventos: list[list[Any]]) -> dict[tuple[str, str, str], list[Any]]:
    """Indexa el ultimo cambio historicamente util por padron, componente y sistema."""
    latest: dict[tuple[str, str, str], tuple[tuple[date, float, str], list[Any]]] = {}
    for event in eventos:
        change = _historical_change_marker(event)
        if change is None:
            continue
        lookup_key, marker = change
        previous = latest.get(lookup_key)
        if previous is None or marker > previous[0]:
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


def source_sales_at_cutoff(sales, fleet, cutoff):
    """Keep traceable source rows in scope before reconciling whole orders."""
    for source in sales:
        row = source.values
        day = as_date(row.get("Fecha Movimiento"))
        if day is None or day > cutoff or key(row.get("Padron")) not in fleet:
            continue
        if not isfinite(num(row.get("Cantidad"))):
            raise ValueError(f"Cantidad ERP no finita en fila {source.row_number}.")
        yield {**row, "_source_row": source.row_number}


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


def _master_components_by_code(master_rows):
    components = defaultdict(set)
    for row in master_rows:
        if not is_active(row.get("Activo en Ficha")):
            continue
        code = upper_key(row.get("Codigo Producto"))
        component = upper_key(row.get("Componente Controlado"))
        if code and component:
            components[code].add(component)
    return components


def _plan_change_frequencies(rows):
    for row in rows:
        if not is_active(row.get("ACTIVO_PLAN")):
            continue
        activities = {part.strip() for part in upper_key(row.get("TIPOS_ACTIVIDAD")).split("|")}
        if "CAMBIO" not in activities:
            continue
        family = normalized_family_key(row.get("FAMILIA"))
        code = upper_key(row.get("CODIGO_PRODUCTO"))
        frequency = num(row.get("FRECUENCIA_KM"))
        if family and code:
            yield family, code, frequency if isfinite(frequency) and frequency > 0 else None


def _uniform_component_frequency(values):
    if not values or None in values:
        return None
    distinct = {round(value, 6) for value in values}
    return values[0] if len(distinct) == 1 else None


def build_family_component_frequency_lookup(
    rows: list[dict[str, Any]], master_rows: list[dict[str, Any]]
):
    """Frecuencias del plan; fallback por componente solo con codigos uniformes."""
    exact_values = defaultdict(set)
    component_values = defaultdict(list)
    components_by_code = _master_components_by_code(master_rows)
    for family, code, frequency in _plan_change_frequencies(rows):
        if frequency is not None:
            exact_values[(family, code)].add(frequency)
        for component in components_by_code.get(code, ()):
            component_values[(family, component)].append(frequency)
    exact = {
        lookup_key: next(iter(values))
        for lookup_key, values in exact_values.items()
        if len(values) == 1
    }
    by_component = {
        lookup_key: frequency
        for lookup_key, values in component_values.items()
        if (frequency := _uniform_component_frequency(values)) is not None
    }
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


def _master_record(source):
    frequency = num(source.get("Frecuencia Km"))
    return {
        "code": upper_key(source.get("Codigo Producto")),
        "comp": key(source.get("Componente Controlado")),
        "sistema": key(source.get("Sistema")),
        "freq": frequency if isfinite(frequency) else 0.0,
        "min_qty": num(source.get("Cantidad Minima Cambio"), 1.0) or 1.0,
        "price": num(source.get("Precio Referencial"), 0.0),
        "currency": key(source.get("Moneda")),
        "group": key(source.get("GrupoComponente")),
        "expands_group": is_active(source.get("EXPANDE_GRUPO")),
    }


def _master_record_key(row):
    return (
        row["code"],
        row["comp"].upper(),
        row["sistema"].upper(),
        row["group"].upper(),
        row["freq"],
        row["min_qty"],
        row["price"],
        row["currency"].upper(),
        row["expands_group"],
    )


def _add_master_component(components, row):
    component, system, frequency = row["comp"], row["sistema"], row["freq"]
    if not component:
        return
    scope = component.upper(), system.upper()
    previous = components.get(scope)
    if previous is None:
        components[scope] = [component, system, frequency]
    elif frequency and (not previous[2] or frequency < previous[2]):
        previous[2] = frequency


def _event_master_index(master_rows):
    by_code, by_group, components = defaultdict(list), defaultdict(list), {}
    seen = set()
    for source in master_rows:
        if not is_active(source.get("Activo en Ficha")):
            continue
        row = _master_record(source)
        row_key = _master_record_key(row)
        if row_key in seen:
            continue
        seen.add(row_key)
        if row["code"]:
            by_code[row["code"]].append(row)
        if row["group"]:
            by_group[row["group"].upper()].append(row)
        _add_master_component(components, row)
    return by_code, by_group, components


@dataclass(slots=True)
class _NetOutput:
    day: date
    order: str
    padron: str
    code: str
    description: str
    quantity: float = 0.0
    movement_count: int = 0
    evidence: list[dict[str, Any]] | None = None


def _group_net_outputs(rows, fleet, master, collect_evidence):
    grouped = {}
    for row in rows:
        padron = key(row.get("Padron"))
        day = as_date(row.get("Fecha Movimiento"))
        if padron not in fleet or day is None:
            continue
        order = key(row.get("Orden Mantenimiento"))
        code = upper_key(row.get("Codigo Producto"))
        description = key(row.get("Descripcion"))
        output_key = day, order, padron, code, description
        output = grouped.get(output_key)
        if output is None:
            evidence = [] if collect_evidence and code in master else None
            output = _NetOutput(*output_key, evidence=evidence)
            grouped[output_key] = output
        output.quantity += num(row.get("Cantidad"))
        output.movement_count += 1
        if output.evidence is not None:
            output.evidence.append(row)
    return grouped.values()


def _analysis_row(output, master, day_text, family, kilometers):
    price = master["price"]
    return [
        day_text,
        output.day.strftime("%Y-%m"),
        output.order,
        output.padron,
        family,
        output.code,
        output.description,
        output.quantity,
        output.movement_count,
        master["comp"],
        master["sistema"],
        master["freq"] or "",
        price or "",
        master["currency"],
        output.quantity * price if price else "",
        kilometers,
    ]


def _insufficient_evidence(output, master, day_text):
    rows = output.evidence
    return {
        "padron": output.padron,
        "component": master["comp"],
        "system": master["sistema"],
        "date": day_text,
        "work_order": output.order,
        "code": output.code,
        "description": output.description,
        "quantity": output.quantity,
        "minimum_quantity": master["min_qty"],
        "units": sorted({_movement_unit(row) for row in rows}),
        "movement_count": output.movement_count,
        "source_rows": sorted({int(row["_source_row"]) for row in rows if row.get("_source_row")}),
    }


def _insufficient_row(output, master, day_text, kilometers):
    return [
        day_text,
        output.order,
        output.padron,
        output.code,
        output.description,
        output.quantity,
        master["comp"],
        master["sistema"],
        kilometers,
        condition_from_code(output.code),
        master["min_qty"],
    ]


def _expanded_master(master, by_group, expand):
    # A kit expands when the source row has a group and its expansion flag is active.
    if expand and master["group"] and master["expands_group"]:
        return by_group.get(master["group"].upper(), (master,))
    return (master,)


def _event_condition(frequencies):
    if len(frequencies) == 1:
        code, (frequency, source) = next(iter(frequencies.items()))
        return condition_from_code(code), frequency or "", source
    return "Doble salida, revisar", "", "Doble salida, revisar"


def _event_row(event):
    candidates = event["direct"] or event["inherited"]
    frequencies = {}
    descriptions, groups, quantity = "", "", 0.0
    for candidate in candidates.values():
        descriptions = add_unique(descriptions, candidate["desc"])
        groups = add_unique(groups, candidate["group"])
        quantity += candidate["qty"]
        frequencies[candidate["code"]] = candidate["frequency"]
    historical_condition, resolution = resolve_historical_event_condition(list(candidates.values()))
    condition, frequency, source = _event_condition(frequencies)
    return [
        event["date"],
        event["ot"],
        event["padron"],
        " | ".join(frequencies),
        descriptions,
        quantity,
        event["comp"],
        event["sistema"],
        groups,
        event["km"],
        condition,
        frequency,
        source,
        historical_condition,
        resolution,
    ]


class _OutputEventBuilder:
    def __init__(
        self,
        by_code,
        by_group,
        fleet,
        km_lookup,
        frequencies,
        *,
        include_facts,
        apply_minimum,
        expand_groups,
        insufficient_evidence,
    ):
        self.by_code = by_code
        self.by_group = by_group
        self.fleet = fleet
        self.km_lookup = km_lookup
        self.frequencies = frequencies
        self.vehicle_families = {}
        self.resolved_frequencies = {}
        self.include_facts = include_facts
        self.apply_minimum = apply_minimum
        self.expand_groups = expand_groups
        self.insufficient_evidence = insufficient_evidence
        self.raw = []
        self.analysis = []
        self.pending = {}
        self.events = {}
        self.insufficient = {}

    def _add_raw(self, output, day_text, classified):
        classification = "Clasificado" if classified else TXT_PENDIENTE
        self.raw.append(
            [
                day_text,
                output.order,
                output.padron,
                output.code,
                output.description,
                output.quantity,
                output.movement_count,
                classification,
            ]
        )

    def _add_pending(self, output, day_text):
        pending = self.pending.get(output.code)
        if pending is None:
            pending = [output.code, output.description, 0, 0.0, "", "", TXT_PENDIENTE]
            self.pending[output.code] = pending
        pending[2] += 1
        pending[3] += output.quantity
        pending[4] = add_unique(pending[4], output.padron)
        if day_text > pending[5]:
            pending[5] = day_text

    def _add_insufficient(self, output, master, day_text, kilometers):
        if self.insufficient_evidence is not None and master["comp"]:
            self.insufficient_evidence.append(_insufficient_evidence(output, master, day_text))
        scope = output.padron, master["comp"].upper(), master["sistema"].upper()
        marker = output.day, num(kilometers), output.order
        previous = self.insufficient.get(scope)
        if previous is None or marker > previous[0]:
            row = _insufficient_row(output, master, day_text, kilometers)
            self.insufficient[scope] = marker, row

    def _add_event(self, output, day_text, family, kilometers, trigger, target):
        component, system = target["comp"], target["sistema"]
        if not component:
            return
        scope = component.upper(), system.upper()
        event_key = output.day, output.order, output.padron, *scope
        event = self.events.get(event_key)
        if event is None:
            event = {
                "date": day_text,
                "ot": output.order,
                "padron": output.padron,
                "comp": component,
                "sistema": system,
                "km": kilometers,
                "direct": {},
                "inherited": {},
            }
            self.events[event_key] = event
        direct = scope == (trigger["comp"].upper(), trigger["sistema"].upper())
        bucket = event["direct"] if direct else event["inherited"]
        candidate_key = output.code, output.description
        if candidate_key in bucket:
            return
        bucket[candidate_key] = {
            "code": output.code,
            "desc": output.description,
            "qty": output.quantity,
            "frequency": self._event_frequency(
                output.padron, family, output.code, scope[0], trigger["freq"]
            ),
            "group": target["group"],
        }

    def _event_frequency(self, padron, family, code, component, fallback):
        if padron not in self.vehicle_families:
            self.vehicle_families[padron] = normalized_family_key(family)
        family_key = self.vehicle_families[padron]
        lookup = family_key, code, component, fallback
        if lookup not in self.resolved_frequencies:
            self.resolved_frequencies[lookup] = resolve_component_frequency(
                family_key, code, component, fallback, *self.frequencies
            )
        return self.resolved_frequencies[lookup]

    def add(self, output):
        day_text = output.day.isoformat()
        masters = self.by_code.get(output.code)
        if self.include_facts:
            self._add_raw(output, day_text, masters is not None)
        if masters is None:
            if self.include_facts:
                self._add_pending(output, day_text)
            return
        vehicle = self.fleet[output.padron]
        family = vehicle[3] if len(vehicle) > 3 else ""
        kilometers = km_at_date_fast(self.km_lookup, output.padron, output.day)
        for master in masters:
            self._add_master_output(output, master, day_text, family, kilometers)

    def _add_master_output(self, output, master, day_text, family, kilometers):
        if self.include_facts and master["comp"]:
            self.analysis.append(_analysis_row(output, master, day_text, family, kilometers))
        if self.apply_minimum and abs(output.quantity) < master["min_qty"]:
            self._add_insufficient(output, master, day_text, kilometers)
            return
        for target in _expanded_master(master, self.by_group, self.expand_groups):
            self._add_event(output, day_text, family, kilometers, master, target)

    def result(self, components, audit):
        self.raw.sort(key=itemgetter(0, 1, 2, 3))
        self.analysis.sort(key=itemgetter(0, 3, 9, 5))
        pending = sorted(self.pending.values(), key=lambda row: (-row[2], row[0]))
        events = sorted(map(_event_row, self.events.values()), key=event_order)
        insufficient = sorted(
            (row for _, row in self.insufficient.values()),
            key=lambda row: (row[2], upper_key(row[7]), upper_key(row[6]), row[0], row[1]),
        )
        return self.raw, pending, events, components, self.analysis, audit, insufficient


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
    frequencies = build_family_component_frequency_lookup(
        sources.get("PlanComponentes", []), sources.get("Maestro", [])
    )
    by_code, by_group, components = _event_master_index(sources["Maestro"])
    if salidas_limpias is None or conciliacion_anulaciones is None:
        salidas_limpias, conciliacion_anulaciones = salidas_netas_por_anulacion(
            sources["Salidas"], flota_by_padron
        )
    outputs = _group_net_outputs(
        salidas_limpias, flota_by_padron, by_code, insufficient_outputs is not None
    )
    builder = _OutputEventBuilder(
        by_code,
        by_group,
        flota_by_padron,
        km_lookup,
        frequencies,
        include_facts=include_fact_rows,
        apply_minimum=apply_minimum_quantities,
        expand_groups=expand_groups,
        insufficient_evidence=insufficient_outputs,
    )
    for output in outputs:
        builder.add(output)
    return builder.result(components, conciliacion_anulaciones)
