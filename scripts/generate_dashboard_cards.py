"""Build the declarative dashboard catalogue; no operational data or Excel execution.

Each row maps a visual to existing published facts. Missing fact products remain
explicitly unavailable; they must never be replaced by current operations or zero.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    1: "Salidas de repuestos",
    2: "Costos referenciales",
    3: "Recurrencia de salidas ERP",
    4: "Vida histórica",
    5: "Estado de componentes",
    6: "Flota",
    7: "Programación de mantenimiento",
    8: "Cumplimiento y verificación",
    9: "Engrase",
    10: "Repeticiones y casos",
    11: "Consumo elevado de líquidos",
    12: "Demanda de repuestos",
    13: "Respaldo histórico de demanda",
    14: "Intervenciones y overhaul",
    15: "Calidad y cobertura",
    16: "Cruces de información",
}
CARDS = []


def add(section, key, title, domain, visual="indicator", measure="count", dimension=None, **extra):
    card = dict(
        id=f"doc_{section:02}_{key}",
        section=section,
        title=title,
        group=GROUPS[section],
        domain=domain,
        visual=visual,
        measure=measure,
        dimension=dimension,
        time="cutoff"
        if domain
        in (
            "parts",
            "fleet",
            "preventive",
            "issues",
            "package",
            "publication",
            "unpublished_catalog",
            "unpublished_reference",
            "cross",
            "cross_parts",
            "grease",
        )
        else "horizon"
        if domain in ("demand", "historical_demand")
        else "period",
        **extra,
    )
    words = {
        "padron": "padrón",
        "component": "componente",
        "family": "familia",
        "system": "sistema",
        "code": "producto",
        "month": "mes",
        "week": "semana",
        "day": "día",
        "days": "días",
        "distance": "recorrido",
        "condition": "condición",
        "work_order": "OT",
        "mean": "Promedio",
        "median": "Mediana",
        "min": "Mínimo",
        "max": "Máximo",
        "q1": "Primer cuartil",
        "q3": "Tercer cuartil",
        "spread": "Rango intercuartílico",
        "percent": "vida consumida",
        "remaining": "kilómetros restantes",
        "frequency": "referencia",
        "severity": "severidad",
        "case_type": "tipo de caso",
        "date": "fecha",
        "origin": "origen",
        "count": "observaciones",
    }
    import re

    card["title"] = re.sub(r"\b(" + "|".join(words) + r")\b", lambda m: words[m[0]], card["title"])
    CARDS.append(card)


def bars(section, prefix, domain, measure, dimensions, title, **extra):
    labels = dict(
        padron="padrón",
        component="componente",
        family="familia",
        system="sistema",
        code="producto",
        condition="condición",
        work_order="OT",
        state="estado",
        severity="severidad",
        case_type="tipo de caso",
        maintenance="tipo de MP",
        brand="marca",
        fuel="combustible",
        year="año",
        origin="origen",
        unit="unidad",
    )
    for dim in dimensions:
        add(
            section,
            prefix + "_" + dim,
            title + " por " + labels.get(dim, dim),
            domain,
            "bars",
            measure,
            dim,
            **extra,
        )


def distributions(section, prefix, title, domain, measure, **extra):
    add(
        section, prefix + "_hist", "Distribución de " + title, domain, "histogram", measure, **extra
    )
    add(section, prefix + "_box", "Dispersión de " + title, domain, "box", measure, **extra)


# 1. Net ERP movements. Existing six KPIs/rankings remain under their stable IDs.
add(1, "quantity", "Cantidad por producto y unidad", "outputs", "table", "quantity", "code_unit")
for dim in ("padron", "component", "family", "system", "code", "month"):
    add(
        1,
        "leader_" + dim,
        "Mayor número de salidas · " + dim,
        "outputs",
        measure="count",
        dimension=dim,
        operation="leader",
    )
add(1, "variation", "Variación de salidas", "outputs", measure="count", operation="variation")
add(1, "condition", "Nuevos y reparados", "outputs", "coverage", "count", "condition")
bars(1, "outputs", "outputs", "count", ["code"], "Salidas")
add(
    1,
    "comparison",
    "Salidas frente al período anterior",
    "outputs",
    "grouped",
    "count",
    "period",
    operation="comparison",
)
for grain in ("day", "week"):
    add(
        1,
        "evolution_" + grain,
        "Evolución de salidas · " + grain,
        "outputs",
        "columns",
        "count",
        grain,
    )
for dim in ("component", "family"):
    add(1, "trend_" + dim, "Evolución por " + dim, "outputs", "line", "count", "month", series=dim)
    add(
        1,
        "condition_" + dim,
        "Nuevos y reparados por " + dim,
        "outputs",
        "stacked",
        "count",
        dim,
        series="condition",
    )
add(
    1,
    "moving_average",
    "Tendencia y promedio móvil",
    "outputs",
    "line",
    "count",
    "month",
    operation="moving_average",
)
add(
    1,
    "family_system",
    "Sistemas dentro de cada familia",
    "outputs",
    "stacked",
    "count",
    "family",
    series="system",
)
for dim in ("component", "padron"):
    add(1, "pareto_" + dim, "Pareto de salidas · " + dim, "outputs", "pareto", "count", dim)
for x, y in (("family", "system"), ("month", "component"), ("padron", "component")):
    add(1, "matrix_" + x, "Salidas · " + x + " × " + y, "outputs", "matrix", "count", x, series=y)
add(
    1,
    "movements",
    "Detalle de salidas",
    "outputs",
    "table",
    columns=[
        "date",
        "work_order",
        "padron",
        "family",
        "component",
        "system",
        "code",
        "description",
        "condition",
        "quantity",
        "unit",
    ],
)

# 2. Known reference costs; unavailable prices are never numeric zero.
for dim in ("padron", "component", "family", "system", "work_order", "month"):
    add(
        2,
        "leader_" + dim,
        "Mayor costo · " + dim,
        "outputs",
        measure="cost",
        dimension=dim,
        operation="leader",
    )
bars(
    2,
    "cost",
    "outputs",
    "cost",
    ["padron", "component", "family", "system", "code"],
    "Costo conocido",
)
add(
    2,
    "share",
    "Participación en el costo",
    "outputs",
    "coverage",
    "cost",
    "component",
    operation="share",
)
add(
    2, "variation", "Variación del costo conocido", "outputs", measure="cost", operation="variation"
)
add(2, "condition", "Costo de nuevos y reparados", "outputs", "bars", "cost", "condition")
add(2, "monthly", "Evolución del costo conocido", "outputs", "line", "cost", "month")
for dim in ("component", "family"):
    add(
        2,
        "series_" + dim,
        "Evolución de costos por " + dim,
        "outputs",
        "line",
        "cost",
        "month",
        series=dim,
    )
    add(
        2,
        "waterfall_" + dim,
        "Aportes a la variación · " + dim,
        "outputs",
        "waterfall",
        "cost",
        dim,
        operation="comparison",
    )
add(2, "pareto", "Pareto del costo conocido", "outputs", "pareto", "cost", "component")
for dim in ("component", "padron"):
    add(
        2,
        "scatter_" + dim,
        "Salidas frente a costo · " + dim,
        "outputs",
        "scatter",
        "cost",
        dim,
        x="count",
    )
for x, y in (("family", "system"), ("component", "month")):
    add(2, "matrix_" + x, "Costo · " + x + " × " + y, "outputs", "matrix", "cost", x, series=y)
add(
    2,
    "movements",
    "Movimientos valorizados",
    "outputs",
    "table",
    "cost",
    columns=["date", "padron", "component", "description", "quantity", "unit", "cost"],
)

# 3. ERP recurrence, deliberately separate from recognised component changes.
add(3, "count", "Intervalos entre salidas ERP", "recurrence")
for measure in ("days", "distance"):
    for operation in ("mean", "median", "min", "max"):
        add(
            3,
            measure + "_" + operation,
            operation + " entre salidas · " + measure,
            "recurrence",
            measure=measure,
            operation=operation,
        )
    bars(
        3,
        measure,
        "recurrence",
        measure,
        ["padron", "family", "condition"],
        "Recurrencia · " + measure,
        operation="median",
    )
    distributions(3, measure, "intervalos · " + measure, "recurrence", measure)
    for dim in ("family", "condition"):
        add(
            3,
            "box_" + measure + "_" + dim,
            "Recurrencia · " + dim + " · " + measure,
            "recurrence",
            "box",
            measure,
            dim,
        )
add(
    3,
    "latest",
    "Última salida por bus y componente",
    "outputs",
    "table",
    "date",
    "padron_component",
    operation="latest",
)
add(
    3,
    "timeline",
    "Secuencia de salidas ERP",
    "outputs",
    "timeline",
    columns=["date", "padron", "component", "description", "work_order", "code"],
)
add(
    3,
    "intervals",
    "Detalle de recurrencia ERP",
    "recurrence",
    "table",
    columns=["padron", "component", "start", "date", "days", "distance", "condition"],
)

# 4. Valid published intervals only; never derive replacements from all ERP rows.
for operation in ("median", "min", "max", "q1", "q3", "spread"):
    add(
        4,
        operation,
        "Vida histórica · " + operation,
        "historical",
        measure="distance",
        operation=operation,
    )
for dim in ("component", "padron", "family", "condition"):
    add(
        4,
        "life_" + dim,
        "Vida histórica por " + dim,
        "historical",
        "bars",
        "distance",
        dim,
        operation="median",
    )
add(
    4,
    "reference",
    "Referencias vigentes publicadas",
    "parts",
    "table",
    "frequency",
    "component",
    operation="range",
)
add(
    4,
    "difference",
    "Vida histórica y referencia vigente",
    "life_reference",
    "grouped",
    "distance",
    "component",
    series="frequency",
)
add(4, "delta", "Diferencia de vida y referencia", "life_reference", "table", "difference")
add(
    4,
    "support",
    "Grupos con respaldo histórico",
    "historical",
    "table",
    measure="count",
    dimension="component",
    operation="support",
)
add(4, "origin", "Origen de referencia histórica seleccionada", "unpublished_history", "coverage")
add(4, "plan_master", "Plan, maestro y vida histórica", "unpublished_reference", "grouped")
distributions(4, "life", "vida histórica en km", "historical", "distance")
for dim in ("family", "condition"):
    add(4, "box_" + dim, "Vida histórica · " + dim, "historical", "box", "distance", dim)
add(
    4,
    "scatter",
    "Vida histórica frente a referencia",
    "life_reference",
    "scatter",
    "distance",
    "component",
    x="frequency",
)
add(
    4,
    "dates",
    "Recorrido de intervalos por fecha",
    "historical",
    "scatter",
    "distance",
    "date",
    x="date",
)
add(
    4,
    "summary",
    "Resumen de vida histórica",
    "historical",
    "table",
    "distance",
    "component",
    operation="statistics",
)
add(
    4,
    "intervals",
    "Intervalos de cambio publicados",
    "historical",
    "table",
    columns=["padron", "family", "component", "condition", "start", "date", "distance"],
)

# 5. Current component positions, using published states and evidence.
for state, name in (
    ("Vencido", "Vencidas"),
    ("Proximo", "Próximas"),
    ("Vigente", "Vigentes"),
    ("Sin registro", "Sin último cambio"),
    ("Sin referencia", "Sin referencia"),
):
    add(
        5,
        "state_" + state.replace(" ", "_"),
        "Posiciones · " + name,
        "parts",
        where={"state": state},
    )
add(
    5,
    "buses",
    "Buses con componentes vencidos",
    "parts",
    measure="distinct",
    dimension="padron",
    where={"state": "Vencido"},
)
add(5, "overdue_percent", "Posiciones vencidas evaluables", "parts", operation="overdue_coverage")
add(5, "coverage", "Cobertura de evaluación", "parts", "coverage", operation="evaluation_coverage")
for measure in ("remaining", "excess", "percent"):
    add(5, measure, "Estado de pieza · " + measure, "parts", "table", measure, "padron_component")
for dim in ("component", "padron", "system"):
    bars(5, "overdue_" + dim, "parts", "count", [dim], "Vencimientos", where={"state": "Vencido"})
    if dim != "system":
        add(
            5,
            "leader_" + dim,
            "Mayor concentración de vencimientos · " + dim,
            "parts",
            dimension=dim,
            operation="leader",
            where={"state": "Vencido"},
        )
add(
    5,
    "excess_rank",
    "Mayor exceso de kilometraje",
    "parts",
    "bars",
    "excess",
    "padron_component",
    operation="max",
)
for dim in ("family", "system", "component"):
    add(5, "stack_" + dim, "Estados por " + dim, "parts", "stacked", "count", dim, series="state")
add(
    5,
    "diverging_remaining",
    "Restante y exceso de recorrido",
    "parts",
    "diverging",
    "remaining",
    "padron_component",
    operation="min",
)
for measure in ("remaining", "percent"):
    add(5, "hist_" + measure, "Distribución de " + measure, "parts", "histogram", measure)
add(
    5,
    "matrix_component",
    "Padrón × componente",
    "parts",
    "matrix",
    "count",
    "padron",
    series="component",
    operation="states",
)
add(
    5,
    "matrix_system",
    "Vencidos · padrón × sistema",
    "parts",
    "matrix",
    "count",
    "padron",
    series="system",
    where={"state": "Vencido"},
)
add(
    5,
    "priorities",
    "Prioridades de componentes",
    "parts",
    "table",
    columns=[
        "padron",
        "component",
        "system",
        "state",
        "date",
        "work_order",
        "frequency",
        "remaining",
    ],
)
add(5, "coverage_states", "Estados y cobertura de piezas", "parts", "coverage", "count", "state")

# 6. Bus details require an explicit single-bus scope for individual values.
for measure, name in (
    ("odometer", "Kilometraje acumulado"),
    ("reading_date", "Última lectura"),
    ("daily_average", "Recorrido diario de la estimación"),
    ("last_mp", "Último MP"),
    ("maintenance", "Siguiente MP"),
    ("remaining", "Km al siguiente MP"),
    ("days", "Días hasta el siguiente MP"),
    ("date", "Fecha estimada del MP"),
):
    add(6, measure, name + " del padrón", "fleet", measure=measure, operation="single")
add(
    6,
    "attention",
    "Componentes vencidos y próximos del bus",
    "parts",
    "coverage",
    "count",
    "state",
    single=True,
)
bars(6, "fleet", "fleet", "count", ["family", "state", "brand", "fuel", "year"], "Buses")
add(
    6,
    "state_family",
    "Estado operativo por familia",
    "fleet",
    "stacked",
    "count",
    "family",
    series="state",
)
add(6, "years", "Buses por año de fabricación", "fleet", "histogram", "year")
add(
    6,
    "identity",
    "Identificación del bus",
    "fleet",
    "table",
    columns=["padron", "plate", "family", "brand", "year", "fuel", "state"],
)
add(
    6,
    "remaining_parts",
    "Componentes con menor restante",
    "parts",
    "bars",
    "remaining",
    "component",
    operation="min",
    single=True,
)
add(6, "states", "Estados de piezas del bus", "parts", "coverage", "count", "state", single=True)
add(6, "timeline", "Salidas y mantenimientos del bus", "bus_timeline", "timeline", single=True)
add(
    6,
    "parts",
    "Componentes por sistema",
    "parts",
    "table",
    columns=["padron", "system", "component", "state", "remaining", "frequency"],
)
add(6, "outputs", "Últimas salidas del bus", "outputs", "table", single=True)
add(6, "history", "Historial preventivo", "maintenance_history", "table", single=True)
add(6, "package", "Paquete del siguiente MP", "package", "table", single=True)
add(6, "overhaul", "Historial de overhaul", "overhaul", "table", single=True)
add(
    6,
    "evidence",
    "Evidencia del último cambio",
    "parts",
    "table",
    columns=["padron", "component", "date", "work_order", "code", "frequency_source"],
    single=True,
)

# 7. Published MP states, estimated dates and package; no status reconstruction.
for state, name in (
    ("al_dia", "Al día"),
    ("proximo", "Próximos"),
    ("vencido", "Vencidos"),
    ("revisar", "Por revisar"),
):
    add(7, state, "Buses con MP · " + name, "preventive", where={"state_group": state})
add(
    7,
    "coverage",
    "MP vencidos entre evaluables",
    "preventive",
    "coverage",
    operation="overdue_coverage",
)
for measure in ("excess", "delay_days"):
    for operation in ("max", "median"):
        add(
            7,
            measure + operation,
            "Atraso de MP · " + measure + " · " + operation,
            "preventive",
            measure=measure,
            operation=operation,
        )
add(7, "types", "Próximos MP por tipo", "preventive", "bars", "count", "maintenance")
add(7, "date", "Próximo mantenimiento estimado", "preventive", measure="date", operation="min")
add(7, "no_history", "Buses sin último MP o ancla", "preventive", where={"missing_anchor": True})
add(
    7,
    "no_plan",
    "Familias sin plan",
    "preventive",
    measure="distinct",
    dimension="family",
    where={"state_group": "sin_plan"},
)
bars(
    7, "overdue", "preventive", "count", ["family"], "MP vencidos", where={"state_group": "vencido"}
)
add(
    7, "delay", "Mayor atraso por padrón", "preventive", "bars", "excess", "padron", operation="max"
)
add(
    7,
    "states_family",
    "Estados preventivos por familia",
    "preventive",
    "stacked",
    "count",
    "family",
    series="state",
)
for grain in ("week", "month"):
    add(7, "dates_" + grain, "Siguientes MP por " + grain, "preventive", "columns", "count", grain)
add(7, "calendar", "Calendario del siguiente MP", "preventive", "calendar", "count", "date")
distributions(7, "delay", "atraso de MP", "preventive", "excess")
add(
    7,
    "matrix",
    "Familia × siguiente MP",
    "preventive",
    "matrix",
    "count",
    "family",
    series="maintenance",
)
add(
    7,
    "vehicles",
    "Programación por bus",
    "preventive",
    "table",
    columns=["padron", "family", "last_mp", "maintenance", "target", "remaining", "date", "state"],
)
add(7, "package", "Repuestos y trabajos del siguiente MP", "package", "table")

# 8. Frozen operational checklist only; Excel physical/OT verification is distinct.
for measure, title in (
    ("count", "Preventivos registrados"),
    ("evaluated", "Preventivos con checklist"),
    ("compliance", "Cumplimiento registrado"),
    ("unverifiable", "Mantenimientos sin checklist"),
    ("coverage", "Cobertura del checklist"),
):
    add(8, measure, title, "compliance", measure=measure)
add(
    8,
    "items",
    "Resultado de los ítems registrados",
    "compliance_items",
    "coverage",
    "count",
    "result",
)
for dim in ("family", "padron", "maintenance"):
    add(
        8,
        "rate_" + dim,
        "Cumplimiento por " + dim,
        "compliance",
        "bars",
        "compliance",
        dim,
        operation="mean",
    )
add(
    8,
    "omissions",
    "Componentes no realizados",
    "compliance_items",
    "bars",
    "count",
    "component",
    where={"completed": False},
)
add(
    8,
    "review",
    "Registros sin checklist por familia",
    "compliance",
    "bars",
    "count",
    "family",
    where={"evaluated": False},
)
add(
    8,
    "results",
    "Ítems por familia",
    "compliance_items",
    "stacked",
    "count",
    "family",
    series="result",
)
add(
    8,
    "origins",
    "Origen del checklist",
    "compliance",
    "stacked",
    "count",
    "family",
    series="origin",
)
for measure in ("compliance", "coverage"):
    add(
        8,
        "monthly_" + measure,
        "Evolución de " + measure,
        "compliance",
        "line",
        measure,
        "month",
        operation="mean",
    )
add(
    8,
    "matrix_items",
    "Omisiones · familia × componente",
    "compliance_items",
    "matrix",
    "count",
    "family",
    series="component",
    where={"completed": False},
)
add(
    8,
    "matrix_mp",
    "Checklist · padrón × MP",
    "compliance",
    "matrix",
    "compliance",
    "padron",
    series="maintenance",
    operation="mean",
)
add(8, "table", "Detalle del checklist registrado", "compliance_items", "table")
add(8, "package", "Paquete y último cambio", "package", "table")
for key, title in (
    ("ot", "Verificación por OT o fecha"),
    ("partial", "Ítems parciales y adicionales"),
    ("physical", "Código esperado frente a entregado"),
):
    add(8, key, title, "verification", "table" if key == "physical" else "indicator")

# 9 and 13 require products not generated by this recovered web installation.
for key, title, visual in [
    ("states", "Estado de engrase", "indicator"),
    ("remaining", "Restante y exceso de engrase", "table"),
    ("frequency", "Frecuencia de engrase", "indicator"),
    ("anchor", "Ancla de engrase", "table"),
    ("mp", "Engrase incluido en MP", "indicator"),
    ("erp", "Evidencia probable de engrase", "indicator"),
    ("review", "Salidas de grasa por revisar", "table"),
    ("no_plan", "Familias sin plan de engrase", "indicator"),
    ("delay", "Atraso de engrase por padrón", "bars"),
    ("family", "Engrase vencido por familia", "bars"),
    ("stack", "Estados de engrase por familia", "stacked"),
    ("origins", "Origen del ancla por familia", "stacked"),
    ("histogram", "Distribución del restante de engrase", "histogram"),
    ("table", "Detalle del ciclo de engrase", "table"),
    ("labels", "Origen y revisión de engrase", "coverage"),
]:
    add(9, key, title, "grease", visual)

# 10 and 11 count episodes, never their individual evidence rows as extra cases.
for section, domain in ((10, "cases"), (11, "liquids")):
    add(section, "buses", "Padrones afectados", domain, measure="distinct", dimension="padron")
    add(
        section,
        "components",
        "Componentes afectados",
        domain,
        measure="distinct",
        dimension="component",
    )
    bars(
        section,
        "cases",
        domain,
        "count",
        ["padron", "component", "family", "severity", "case_type"],
        "Casos",
    )
    for dim in ("padron", "component"):
        add(
            section,
            "leader_" + dim,
            "Más episodios · " + dim,
            domain,
            dimension=dim,
            operation="leader",
        )
    for grain in ("week", "month"):
        add(section, "dates_" + grain, "Casos por " + grain, domain, "columns", "count", grain)
    add(section, "timeline", "Eventos de los episodios", domain, "timeline", operation="events")
    add(section, "table", "Detalle de casos detectados", domain, "table")
    add(
        section,
        "events",
        "Movimientos de un caso",
        domain,
        "table",
        operation="events",
        single_case=True,
    )
    add(
        section,
        "limits",
        "Valor observado y límite",
        domain,
        "grouped",
        "observed",
        "case",
        series="limit",
    )
    add(section, "cost", "Costo conocido del caso", domain, measure="cost", single_case=True)
    add(
        section,
        "missing_cost",
        "Casos con costo incompleto",
        domain,
        where={"cost_complete": False},
    )
add(10, "count", "Episodios detectados", "cases")
for case_type, title in (
    ("REPEATED", "Salidas repetidas"),
    ("CLOSE_OUTPUT", "Salidas cercanas"),
    ("QUOTA_EXCEEDED", "Cupo excedido"),
    ("HIGH_QUANTITY", "Cantidad atípica"),
):
    add(
        10,
        case_type,
        title,
        "unpublished_detector" if case_type == "HIGH_QUANTITY" else "cases",
        where={"case_type": case_type},
    )
add(10, "multiplicity", "Dobles, triples y múltiples", "cases", "bars", "count", "multiplicity")
for measure in ("days", "distance"):
    add(10, measure, "Entre eventos · " + measure, "cases", measure=measure, operation="median")
    add(
        10,
        "hist_" + measure,
        "Distribución entre eventos · " + measure,
        "cases",
        "histogram",
        measure,
    )
add(10, "life", "Vida consumida en los casos", "cases", measure="percent", operation="median")
add(10, "scatter", "Días frente a vida consumida", "cases", "scatter", "percent", "case", x="days")
add(11, "count", "Casos de consumo elevado", "liquids")
for measure, title in (
    ("observed", "Consumo de la ventana"),
    ("reference", "Mediana de referencia"),
    ("ratio", "Relación con la referencia"),
    ("support", "Buses de respaldo"),
    ("origin", "Nivel de referencia"),
):
    add(11, measure, title, "liquids", measure=measure, operation="single", single_case=True)
add(11, "insufficient", "Casos con referencia insuficiente", "liquids", where={"incomplete": True})
add(11, "excess", "Mayor exceso relativo", "liquids", "bars", "ratio", "padron", operation="max")
add(
    11,
    "dates",
    "Observado y referencia por fecha",
    "liquids",
    "line",
    "observed",
    "case",
    series="reference",
    single=True,
    operation="case_dates",
)
add(11, "hist_ratio", "Distribución del exceso relativo", "liquids", "histogram", "ratio")
add(11, "ot_cost", "Costo de la OT alertada", "liquids", measure="ot_cost", single_case=True)

# 12. Preventive needs; every quantity grouping keeps its product and unit.
for dim in ("component", "family", "system"):
    add(
        12,
        "quantity_" + dim,
        "Cantidad preventiva por " + dim,
        "demand",
        "bars",
        "quantity",
        dim,
        separate_units=True,
    )
    add(12, "cost_" + dim, "Costo previsto por " + dim, "demand", "bars", "cost", dim)
add(
    12,
    "quantities",
    "Cantidades a preparar por producto",
    "demand",
    "table",
    "quantity",
    "code_unit",
)
add(12, "buses", "Padrones involucrados", "demand", measure="distinct", dimension="padron")
add(12, "mps", "MPs previstos por tipo", "demand", "bars", "distinct_bus", "maintenance")
add(12, "first", "Primera fecha de necesidad", "demand", measure="date", operation="min")
add(
    12, "coverage", "Cobertura de precios de demanda", "demand", "coverage", "count", "price_status"
)
add(12, "resolved", "Selección de productos", "demand", "coverage", "count", "resolution")
add(12, "immediate", "Necesidades inmediatas", "demand", where={"immediate": True})
for grain in ("week", "month"):
    add(12, "events_" + grain, "Necesidades por " + grain, "demand", "columns", "count", grain)
add(
    12,
    "cumulative",
    "Costo conocido acumulado",
    "demand",
    "line",
    "cost",
    "date",
    operation="cumulative",
)
add(12, "calendar", "Calendario de necesidades", "demand", "calendar", "count", "date")
add(
    12,
    "matrix_week",
    "Componente × semana",
    "demand",
    "matrix",
    "count",
    "component",
    series="week",
)
add(
    12,
    "matrix_family",
    "Familia × componente",
    "demand",
    "matrix",
    "cost",
    "family",
    series="component",
)
add(12, "needs", "Necesidades y origen de selección", "demand", "table")
add(
    12,
    "trace",
    "Código del plan y código seleccionado",
    "demand",
    "table",
    columns=[
        "date",
        "padron",
        "component",
        "original_code",
        "code",
        "description",
        "quantity",
        "unit",
        "origin",
        "resolution",
    ],
)
add(
    12,
    "unresolved",
    "Necesidades por resolver o sin precio",
    "demand",
    "table",
    where={"problem": True},
)
for key, title, visual in (
    ("historical", "Demanda histórica adicional", "indicator"),
    ("total", "Demanda preventiva e histórica total", "table"),
    ("events", "Eventos preventivos e históricos", "grouped"),
    ("cost", "Costo preventivo e histórico", "stacked"),
    ("waterfall", "Composición del costo previsto", "waterfall"),
    ("horizons", "Demanda histórica a 30/60/90 días", "grouped"),
):
    add(
        12,
        key,
        title,
        "historical_demand",
        visual,
        measure="cost" if key in ("cost", "waterfall") else "count",
    )
for key, title, visual in [
    ("events", "Eventos históricos válidos", "indicator"),
    ("buses", "Buses y familias observados", "indicator"),
    ("km", "Kilometraje histórico de respaldo", "indicator"),
    ("window", "Ventana histórica utilizada", "indicator"),
    ("rate", "Tasa por 100.000 km", "indicator"),
    ("quantity", "Mediana de cantidad por evento", "indicator"),
    ("confidence", "Origen y confianza", "coverage"),
    ("latest", "Última salida de respaldo", "indicator"),
    ("product", "Producto nuevo y precio", "table"),
    ("rates", "Tasas por familia y componente", "bars"),
    ("events_rank", "Eventos de respaldo", "bars"),
    ("km_rank", "Kilómetros de respaldo", "bars"),
    ("scatter", "Kilometraje frente a eventos", "scatter"),
    ("confidence_groups", "Componentes por confianza", "coverage"),
    ("origin_groups", "Componentes por origen", "coverage"),
    ("table", "Detalle del respaldo histórico", "table"),
    ("associations", "Asociaciones con preventivos", "table"),
    ("quality", "Exclusiones y calidad del respaldo", "table"),
]:
    add(13, key, title, "historical_demand", visual)

# 14. Component interventions captured by the calculation; no invented return dates.
add(14, "count", "Intervenciones registradas", "interventions")
add(14, "buses", "Padrones intervenidos", "interventions", measure="distinct", dimension="padron")
bars(
    14,
    "interventions",
    "interventions",
    "count",
    ["condition", "state", "padron", "family"],
    "Intervenciones",
)
add(14, "monthly", "Intervenciones por mes", "interventions", "columns", "count", "month")
add(14, "timeline", "Historial de intervenciones", "interventions", "timeline")
add(14, "table", "Detalle de intervenciones", "interventions", "table")
for key, title, visual in (
    ("returns", "Ingresos y retornos de overhaul", "columns"),
    ("open", "Intervenciones sin retorno", "indicator"),
    ("days", "Días desde ingreso", "indicator"),
    ("duration", "Duración calendario de overhaul", "box"),
    ("min_max", "Duración mínima, mediana y máxima", "indicator"),
    ("place", "Intervenciones por lugar", "bars"),
    ("timeline", "Ingreso y retorno de overhaul", "timeline"),
    ("table", "Historial de overhaul", "table"),
):
    add(14, "overhaul_" + key, title, "overhaul", visual)

# 15. Coverage from immutable published evidence, not the current editable catalog.
for state, title in (
    ("Sin registro", "Sin último cambio"),
    ("Sin referencia", "Sin referencia utilizable"),
):
    add(15, state.replace(" ", "_"), title, "parts", where={"state": state})
add(
    15,
    "parts_coverage",
    "Cobertura de evaluación de piezas",
    "parts",
    "coverage",
    operation="evaluation_coverage",
)
add(15, "mileage_age", "Antigüedad de lecturas", "fleet", "histogram", "reading_age")
add(
    15,
    "no_plan",
    "Familias sin plan preventivo",
    "preventive",
    measure="distinct",
    dimension="family",
    where={"state_group": "sin_plan"},
)
add(15, "no_package", "MPs sin paquete publicado", "preventive", where={"missing_package": True})
add(15, "unverifiable", "Registros MP sin checklist", "compliance", measure="unverifiable")
add(
    15,
    "unresolved",
    "Productos nuevos sin resolver",
    "demand",
    where={"resolution": "Por resolver"},
)
add(15, "unpriced", "Necesidades sin precio", "demand", where={"price_status": "Sin precio"})
add(15, "prices", "Cobertura de valorización", "demand", "coverage", "count", "price_status")
add(15, "issues", "Incidencias preventivas publicadas", "issues", "bars", "count", "issue")
add(
    15,
    "issue_matrix",
    "Familia × incidencia",
    "issues",
    "matrix",
    "count",
    "family",
    series="issue",
)
add(15, "issue_table", "Detalle de incidencias", "issues", "table")
add(15, "dates", "Corte y actualización de fuentes", "publication", "table")
for key, title, visual in (
    ("codes", "Códigos pendientes de clasificación", "indicator"),
    ("movements", "Movimientos sin clasificación", "indicator"),
    ("ranking", "Pendientes con más movimientos", "bars"),
    ("ambiguous", "Asociaciones ambiguas del catálogo", "table"),
    ("validation", "Validación de los libros Excel", "table"),
):
    add(15, key, title, "unpublished_catalog", visual)

# 16. Join published identities once, without treating coincidence as causality.
add(16, "overdue", "Buses con MP y componentes vencidos", "cross", where={"both_overdue": True})
add(
    16,
    "family",
    "Vencimientos y demanda por familia",
    "cross",
    "grouped",
    "overdue_parts",
    "family",
    series="needs",
)
add(
    16,
    "component",
    "Demanda y vencimientos por componente",
    "cross_parts",
    "grouped",
    "overdue_parts",
    "component",
    series="needs",
)
add(
    16,
    "condition",
    "Casos por condición y familia",
    "cases",
    "stacked",
    "count",
    "family",
    series="condition",
)
add(16, "observations", "Observaciones que respaldan los cruces", "cross", measure="count")
for dim in ("padron", "component"):
    add(
        16,
        "cost_" + dim,
        "Salidas frente a costo · " + dim,
        "outputs",
        "scatter",
        "cost",
        dim,
        x="count",
    )
add(
    16,
    "life",
    "Vida histórica frente a referencia",
    "life_reference",
    "scatter",
    "distance",
    "component",
    x="frequency",
)
add(
    16,
    "scatter_mp",
    "Componentes vencidos y atraso del MP",
    "cross",
    "scatter",
    "excess",
    "padron",
    x="overdue_parts",
)
add(
    16,
    "matrix",
    "Demanda y vencimientos por familia",
    "cross_parts",
    "matrix",
    "needs",
    "family",
    series="component",
)
add(16, "cost_needs", "Necesidades por costo y cobertura", "demand", "table", "cost")
add(16, "buses", "Investigación por padrón", "cross", "table")
add(16, "components", "Investigación por componente", "cross_parts", "table")


if __name__ == "__main__":
    target = ROOT / "packages/allin_contracts/src/allin_contracts/dashboard_catalog.json"
    assert len({c["id"] for c in CARDS}) == len(CARDS)
    from collections import Counter

    counts = Counter(c["title"] for c in CARDS)
    for card in CARDS:
        if counts[card["title"]] > 1 or card["title"] == "Salidas repetidas":
            card["title"] += " · " + card["group"]
    target.write_text(json.dumps(CARDS, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(CARDS)} declarative cards generated.")
