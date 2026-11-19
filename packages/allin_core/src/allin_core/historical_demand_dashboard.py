"""Bounded visual views of the worker's frozen historical-demand product."""

from collections import defaultdict
from decimal import Decimal

from allin_core.dashboard import MissingDashboardFacts, bounded
from allin_core.historical_demand import aggregate_historical_products
from allin_core.text_search import text_search


def number(value):
    return float(value) if value is not None else None


def describe_historical_demand(spec, records, filters):
    key = (
        spec["id"].removeprefix("doc_12_")
        if spec["section"] == 12
        else spec["id"].removeprefix("doc_13_")
    )
    horizon = filters.get("horizon", 90)
    backing_unit = spec["section"] == 13 and key not in ("product", "associations", "quality")
    query, code, order = (text_search(filters.get(k, "")) for k in ("query", "code", "work_order"))
    if filters.get("evidence"):
        events = [
            r
            for r in records
            if query.matches(
                " ".join(
                    str(r.get(k, ""))
                    for k in ("padron", "family", "component", "system", "description")
                )
            )
            and code.matches(" ".join(r.get("codes", [])) + " " + r.get("description", ""))
            and order.matches(r.get("work_order", ""))
            and (not filters.get("unit") or r["unit"] == filters["unit"])
        ]
        events.sort(key=lambda r: (r["date"], r["padron"], r["work_order"]), reverse=True)
        return bounded(
            dict(
                value=None,
                unit="",
                sample=len(events),
                total=0,
                priced=0,
                unpriced=0,
                warnings=["Eventos ERP netos de la ventana efectiva; no confirman instalación."],
                rows=[
                    dict(
                        date=r["date"],
                        padron=r["padron"],
                        family=r["family"],
                        component=r["component"],
                        system=r["system"],
                        work_order=r["work_order"],
                        code=" · ".join(r["codes"]),
                        description=" · ".join(dict.fromkeys(x["description"] for x in r["rows"])),
                        quantity=float(r["quantity"]),
                        unit=r["unit"],
                        source_count=len(r["rows"]),
                    )
                    for r in events
                ],
                columns=[
                    "date",
                    "padron",
                    "family",
                    "component",
                    "system",
                    "work_order",
                    "description",
                    "code",
                    "quantity",
                    "unit",
                    "source_count",
                ],
            ),
            filters,
            "table",
        )

    def matches(row):
        evidence = row.get("selection_evidence", {})
        return (
            (backing_unit or not filters.get("unit") or row.get("unit") == filters["unit"])
            and (not filters.get("origin") or row.get("origin") == filters["origin"])
            and query.matches(
                " ".join(
                    str(row.get(k, ""))
                    for k in (
                        "padron",
                        "family",
                        "component",
                        "system",
                        "description",
                        "state",
                        "reason",
                    )
                )
            )
            and code.matches(str(row.get("code", "")) + " " + str(row.get("description", "")))
            and order.matches(evidence.get("work_order", row.get("work_order", "")))
        )

    all_needs = [r for r in records if r["kind"] == "need" and matches(r)]
    needs = [r for r in all_needs if r["horizon"] == horizon]
    ids = {r["support_id"] for r in needs}
    narrowed = any(filters.get(k) for k in ("origin", "code", "work_order", "query")) or (
        bool(filters.get("unit")) and not backing_unit
    )
    support = [
        r
        for r in records
        if r["kind"] == "support"
        and (
            r["support_id"] in ids
            if narrowed
            else (
                query.matches(
                    " ".join(str(r.get(k, "")) for k in ("family", "component", "system", "state"))
                )
                and (not filters.get("unit") or r["unit"] == filters["unit"])
            )
        )
    ]
    if backing_unit and filters.get("unit"):
        support = [r for r in support if r["unit"] == filters["unit"]]
    products = aggregate_historical_products(needs)
    result = dict(
        value=None,
        unit="",
        rows=[],
        sample=len(needs),
        total=0,
        priced=sum(r.get("unit_price") is not None for r in needs),
        unpriced=sum(r.get("unit_price") is None for r in needs),
        warnings=[],
    )
    unresolved = sum(r["state"] != "Resuelta" for r in needs)
    if unresolved:
        result["warnings"].append(
            f"{unresolved} necesidades con respaldo, recorrido o selección por resolver; "
            "el MP conocido se conserva."
        )
    if not records:
        return result
    if spec["section"] == 12:
        if key == "historical":
            known = [r for r in needs if r["additional_quantity"] is not None]
            result.update(
                value=sum(Decimal(r["additional_quantity"]) > 0 for r in known)
                if known or not needs
                else None,
                unit="necesidades adicionales",
            )
            result["warnings"].append(
                "Unidades nuevas; sin descontar existencias. No se suman piezas y líquidos."
            )
        elif key == "total":
            result["rows"] = [
                dict(
                    description=r["description"],
                    code=r["code"],
                    unit=r["unit"],
                    preventive=r["preventive"],
                    additional=r["additional"],
                    quantity=r["total"],
                    prepare=r["prepare"],
                    buses=r["buses"],
                    cost=r["total_cost"],
                    price_status="Parcial" if r["unpriced"] or r["partial"] else "Conocido",
                )
                for r in products
            ]
            result["columns"] = [
                "description",
                "code",
                "unit",
                "preventive",
                "additional",
                "quantity",
                "prepare",
                "buses",
                "cost",
                "price_status",
            ]
            result["warnings"].append(
                "Preparar redondea piezas hacia arriba tras agrupar por código/unidad; "
                "líquidos conservan decimales."
            )
        elif key in ("cost", "waterfall"):
            result["unit"] = "PEN"
            if key == "cost":
                result["rows"] = [
                    dict(
                        label=r["description"] + " · " + r["code"],
                        value=r["total_cost"],
                        series=[
                            dict(label="Preventivo", value=r["preventive_cost"]),
                            dict(label="Histórico adicional", value=r["additional_cost"]),
                        ],
                    )
                    for r in products
                ]
            else:
                known = [r for r in products if r["total_cost"] is not None]
                result["rows"] = [
                    dict(
                        label=label,
                        value=sum(r[field] for r in known if r[field] is not None)
                        if any(r[field] is not None for r in known)
                        else None,
                    )
                    for label, field in (
                        ("Preventivo conocido", "preventive_cost"),
                        ("Histórico adicional conocido", "additional_cost"),
                    )
                ]
                result["value"] = sum(r["total_cost"] for r in known) if known else None
            if result["unpriced"] or unresolved:
                result["warnings"].insert(
                    0, "Costo conocido parcial; ausencia de precio no equivale a cero."
                )
        elif key == "events":
            groups = defaultdict(list)
            for row in needs:
                groups[(row["component"], row["system"])].append(row)
            by_id = {r["support_id"]: r for r in support}
            for (component, system), items in groups.items():
                predicted = []
                for row in items:
                    basis = by_id.get(row["support_id"])
                    if (
                        basis
                        and basis["state"] == "Respaldo suficiente"
                        and row["future_km"] is not None
                    ):
                        predicted.append(
                            basis["events"] / float(basis["distance"]) * float(row["future_km"])
                        )
                result["rows"].append(
                    dict(
                        label=component + " · " + (system or "Sin sistema"),
                        value=len(items),
                        series=[
                            dict(
                                label="MP con necesidad",
                                value=sum(bool(r["preventive_needs"]) for r in items),
                            ),
                            dict(
                                label="Eventos históricos estimados",
                                value=sum(predicted) if predicted else None,
                            ),
                        ],
                    )
                )
            result["unit"] = "eventos"
            result["warnings"].insert(
                0,
                "Comparación, no suma: los eventos históricos estiman el consumo total; "
                "el MP lo cubre parcialmente.",
            )
        elif key == "horizons":
            if len({r["unit"] for r in all_needs if r["additional_quantity"] is not None}) > 1:
                raise MissingDashboardFacts(
                    "Selecciona una unidad para comparar horizontes sin mezclar piezas y líquidos."
                )
            result["unit"] = next((r["unit"] for r in all_needs), "")
            result["rows"] = [
                dict(
                    label=f"{period} días",
                    value=sum(
                        float(r["additional_quantity"])
                        for r in all_needs
                        if r["horizon"] == period and r["additional_quantity"] is not None
                    )
                    if any(
                        r["horizon"] == period and r["additional_quantity"] is not None
                        for r in all_needs
                    )
                    else None,
                )
                for period in (30, 60, 90)
            ]
    else:
        result["sample"] = len(support)
        exposures = [
            r
            for r in records
            if r["kind"] == "exposure" and r["support_id"] in {s["support_id"] for s in support}
        ]
        if key == "events":
            result.update(value=sum(r["events"] for r in support), unit="eventos válidos")
        elif key == "buses":
            result.update(
                value=len({p for r in support for p in r["observed_buses"]}),
                unit="buses observados",
                leader=f"{len({r['family'] for r in support})} familias",
            )
        elif key == "km":
            # A bus can back several components. Do not add the same daily km
            # twice; mixed windows have no single exposure and must be scoped.
            if len({r["months"] for r in support}) > 1:
                raise MissingDashboardFacts(
                    "Hay ventanas de 12 y 24 meses. Selecciona un componente para consultar "
                    "su kilometraje de respaldo."
                )
            per_bus = {
                r["padron"]: float(r["distance"]) for r in exposures if r["distance"] is not None
            }
            result.update(value=sum(per_bus.values()) if per_bus else None, unit="km válidos")
        elif key == "window":
            months = sorted({r["months"] for r in support})
            result.update(
                value=" / ".join(str(m) for m in months) if months else None,
                unit="meses",
                leader=" · ".join(sorted({r["start"] + " a " + r["date"] for r in support})),
            )
        elif key in ("rate", "quantity"):
            if len(support) != 1:
                raise MissingDashboardFacts(
                    "Selecciona una familia, un componente/sistema y una unidad para consultar "
                    "esta medida sin mezclar poblaciones."
                )
            field = "rate" if key == "rate" else "median_quantity"
            result.update(
                value=number(support[0][field]),
                unit=support[0]["unit"] + (" / 100.000 km" if key == "rate" else " / evento"),
            )
            if support[0]["state"] != "Respaldo suficiente":
                result["warnings"].insert(
                    0, "Respaldo insuficiente: no se publica una tasa utilizable."
                )
        elif key == "latest":
            result.update(value=max((r["latest"] for r in support if r["latest"]), default=None))
        elif key in ("confidence", "confidence_groups", "origin_groups"):
            field = "origin" if key == "origin_groups" else "state"
            groups = defaultdict(int)
            for row in support:
                groups[row[field]] += 1
            result["rows"] = [dict(label=k, value=v) for k, v in sorted(groups.items())]
            result["unit"] = "respaldos"
            result["warnings"].insert(
                0,
                "Suficiencia operativa: al menos 5 eventos y 3 buses. No es confianza estadística.",
            )
        elif key in ("rates", "events_rank", "km_rank"):
            field = {"rates": "rate", "events_rank": "events", "km_rank": "distance"}[key]
            result["rows"] = sorted(
                [
                    dict(
                        label=" · ".join(
                            (r["family"], r["component"], r["system"] or "Sin sistema", r["unit"])
                        ),
                        value=number(r[field]),
                    )
                    for r in support
                ],
                key=lambda r: -(r["value"] or 0),
            )
            result["unit"] = (
                "según unidad · / 100.000 km"
                if key == "rates"
                else "km"
                if key == "km_rank"
                else "eventos"
            )
            if key == "rates" and len({r["unit"] for r in support}) > 1:
                raise MissingDashboardFacts(
                    "Selecciona una unidad para comparar tasas en una misma escala."
                )
        elif key == "scatter":
            result.update(
                rows=[
                    dict(
                        label=" · ".join((r["padron"], r["component"], r["unit"])),
                        x=float(r["distance"]),
                        value=r["events"],
                    )
                    for r in exposures
                    if r["distance"] is not None
                ],
                unit="eventos",
                x_unit="km válidos",
            )
        elif key == "table":
            result["rows"] = [
                {
                    k: number(v) if k in ("distance", "quantity", "rate", "median_quantity") else v
                    for k, v in r.items()
                    if k not in ("kind", "support_id", "observed_buses")
                }
                for r in support
            ]
            result["columns"] = [
                "family",
                "component",
                "system",
                "unit",
                "start",
                "date",
                "events",
                "event_buses",
                "buses",
                "distance",
                "quantity",
                "rate",
                "median_quantity",
                "state",
            ]
        elif key in ("product", "associations"):
            result["rows"] = [
                dict(
                    padron=r["padron"],
                    family=r["family"],
                    component=r["component"],
                    system=r["system"],
                    code=r["code"],
                    description=r["description"],
                    unit=r["unit"],
                    price=number(r["unit_price"]),
                    origin={
                        "padron": "Historial del padrón",
                        "flota": "Historial de la flota",
                        "unresolved": "Sin selección",
                    }[r["origin"]],
                    expected=number(r["expected_quantity"]),
                    preventive=number(r["preventive_quantity"]),
                    additional=number(r["additional_quantity"]),
                    quantity=number(r["total_quantity"]),
                    future_km=number(r["future_km"]),
                    maintenance=r["maintenance"],
                    reason=r["reason"],
                    **{k: r["selection_evidence"].get(k) for k in ("date", "work_order")},
                    source_padron=r["selection_evidence"].get("padron"),
                    source_unit=r["selection_evidence"].get("unit"),
                    conversion=r["conversion"],
                )
                for r in needs
            ]
            result["columns"] = (
                [
                    "padron",
                    "component",
                    "system",
                    "description",
                    "code",
                    "unit",
                    "price",
                    "origin",
                    "date",
                    "work_order",
                    "source_padron",
                    "source_unit",
                    "conversion",
                ]
                if key == "product"
                else [
                    "padron",
                    "component",
                    "system",
                    "unit",
                    "future_km",
                    "expected",
                    "preventive",
                    "additional",
                    "quantity",
                    "maintenance",
                    "reason",
                ]
            )
        elif key == "quality":
            result["rows"] = [
                {**r, "distance": number(r.get("distance"))}
                for r in records
                if r["kind"] == "quality" and matches(r)
            ]
            result["columns"] = [
                "padron",
                "family",
                "component",
                "system",
                "date",
                "start",
                "days",
                "code",
                "work_order",
                "unit",
                "reason",
            ]
            result["sample"] = len(result["rows"])
    if support and any(r["state"] != "Respaldo suficiente" for r in support):
        result["warnings"].append(
            "Hay cohortes con respaldo insuficiente; se muestran para revisión, sin tasa inventada."
        )
    return bounded(result, filters, spec["visual"])
