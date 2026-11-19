"""Immutable stock coverage. ERP observations are never deduplicated or allocated."""

import re
from collections import Counter, defaultdict
from decimal import ROUND_CEILING, Decimal, InvalidOperation

from allin_core.compatibility import evaluate, normalized
from allin_core.identifiers import normalize_identifier
from allin_core.projection import _convert_quantity
from allin_core.sites import SITE_WAREHOUSES, warehouse_in_site

VERSION = "stock-coverage-v3-sites"
REASONS = {
    "duplicate": "Varias filas identifican la misma posición de stock.",
    "negative": "Cantidad negativa en el reporte de stock.",
    "unit": "Unidad sin conversión verificable.",
    "quantity": "Cantidad no válida.",
    "unresolved": "Necesidad sin código o cantidad resueltos.",
    "partial": "Demanda histórica adicional incompleta.",
}


def stock_product_code(value):
    """ERP export spelling only; preserve suffix and never infer a new product.

    The daily export writes 26040034N for catalog code 2604.0034.N.
    Numeric-only and other identifiers are retained without padding or guessing.
    """
    code = normalize_identifier(value).upper()
    if re.fullmatch(r"[0-9]{8}[A-Z]", code):
        return f"{code[:4]}.{code[4:8]}.{code[8]}"
    return code


def amount(value):
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def unit(value):
    _, canonical, _, error = _convert_quantity(1, value, value)
    return canonical if not error else ""


def convert(value, source, target):
    value = amount(value)
    if value is None:
        return None
    factor, _, _, error = _convert_quantity(1, source, target)
    return None if error else value * factor


def normalize_positions(rows, catalog):
    positions = []
    for row in rows:
        raw = row["payload"]
        code = stock_product_code(raw.get("Producto"))
        item = catalog.get(code, {})
        position = {
            "code": code,
            "source_code": normalize_identifier(raw.get("Producto")),
            "description": str(raw.get("Descripción") or ""),
            "component": item.get("effective_component", ""),
            "system": item.get("effective_system", ""),
            "active": item.get("is_active", False),
            "condition": "Nuevo"
            if code.endswith(".N")
            else "Reparado"
            if code.endswith(".R")
            else "Usado"
            if code.endswith(".U")
            else "Otra",
            "unit": unit(raw.get("Unidad")),
            "source_unit": str(raw.get("Unidad") or ""),
            "warehouse": str(raw.get("Depósito") or ""),
            "sector": str(raw.get("Sector") or ""),
            "series": str(raw.get("Serie") or ""),
            "attribute": str(raw.get("Atributo") or ""),
            "quantity": str(row["quantity"]),
            "row_number": row["row_number"],
            "raw": raw,
            "issues": [],
        }
        q = amount(position["quantity"])
        if q is None:
            position["issues"].append("quantity")
        elif q < 0:
            position["issues"].append("negative")
        if not position["unit"]:
            position["issues"].append("unit")
        positions.append(position)
    keys = [
        tuple(p[k] for k in ("code", "unit", "warehouse", "sector", "series", "attribute"))
        for p in positions
    ]
    counts = Counter(keys)
    for p, key in zip(positions, keys, strict=True):
        if counts[key] > 1:
            p["issues"].append("duplicate")
    return positions


def scope_complete(scope, warehouse, sector):
    if warehouse.startswith("@site:") and scope.get("kind") == "warehouse":
        return SITE_WAREHOUSES.get(warehouse[6:]) == [scope.get("warehouse")]
    if scope.get("kind") == "all":
        return True
    return (
        scope.get("kind") == "warehouse" and bool(warehouse) and warehouse == scope.get("warehouse")
    )


def stock_balance(positions, code, target_unit, complete):
    selected = [p for p in positions if p["code"] == code]
    if not selected:
        return (Decimal(0), []) if complete else (None, [])
    issues = sorted({issue for p in selected for issue in p["issues"]})
    total = Decimal(0)
    for p in selected:
        value = convert(p["quantity"], p["unit"], target_unit)
        if value is None:
            issues = sorted(set(issues) | {"unit"})
        else:
            total += value
    # Partial reports cannot establish complete inventory even for observed products.
    return (None if issues or not complete else total), issues


def prepare_scope_demand(needs):
    groups = defaultdict(list)
    unresolved = []
    for need in needs:
        q = amount(need.get("total_quantity"))
        if not need.get("code") or q is None or q < 0 or not unit(need.get("unit")):
            unresolved.append(
                {
                    **need,
                    "reason_code": "unresolved",
                    "reason": need.get("reason") or REASONS["unresolved"],
                }
            )
            continue
        groups[(need["code"], unit(need["unit"]))].append(need)
    return groups, unresolved


def build_scope(
    positions,
    needs,
    scope,
    warehouse="",
    sector="",
    recent_codes=None,
    *,
    prepared_demand=None,
    include_global_review=True,
):
    """Prepare one location/horizon. No family filter reduces the global demand."""
    selected = [p for p in positions if location_matches(p, warehouse, sector)]
    complete = scope_complete(scope, warehouse, sector)
    positions_by_code = defaultdict(list)
    for p in selected:
        positions_by_code[p["code"]].append(p)
    groups, global_review = (
        prepared_demand if prepared_demand is not None else prepare_scope_demand(needs)
    )
    unresolved = list(global_review) if include_global_review else []
    coverage = []
    for (code, u), rows in groups.items():
        total = sum((amount(n["total_quantity"]) for n in rows), Decimal(0))
        partial = any(n.get("additional_quantity") is None for n in rows)
        if total == 0 and not partial:
            continue
        prepare = total.to_integral_value(rounding=ROUND_CEILING) if u == "UN" else total
        stock, issues = stock_balance(positions_by_code[code], code, u, complete)
        missing = max(prepare - stock, Decimal(0)) if stock is not None else None
        remaining = max(stock - prepare, Decimal(0)) if stock is not None else None
        state = (
            "review"
            if issues or partial
            else "unknown"
            if stock is None
            else "shortage"
            if missing > 0
            else "covered"
        )
        prices = {str(n["unit_price"]) for n in rows if n.get("unit_price") is not None}
        price = (
            amount(next(iter(prices)))
            if len(prices) == 1 and all(n.get("unit_price") is not None for n in rows)
            else None
        )
        coverage.append(
            {
                "code": code,
                "unit": u,
                "description": rows[0].get("description", ""),
                "component": rows[0].get("component", ""),
                "system": rows[0].get("system", ""),
                "prepare": str(prepare),
                "stock": str(stock) if stock is not None else None,
                "shortage": str(missing) if missing is not None else None,
                "remaining": str(remaining) if remaining is not None else None,
                "partial": partial,
                "issues": issues,
                "state": state,
                "buses": len({n.get("padron") for n in rows}),
                "needs": len(rows),
                "shortage_cost": str(missing * price)
                if missing is not None and price is not None
                else None,
            }
        )
    inventories = []
    stock_groups = defaultdict(list)
    for p in selected:
        stock_groups[(p["code"], p["unit"])].append(p)
        for issue in p["issues"]:
            unresolved.append(
                {
                    **{
                        k: p[k]
                        for k in (
                            "code",
                            "unit",
                            "description",
                            "component",
                            "system",
                            "row_number",
                            "warehouse",
                            "sector",
                        )
                    },
                    "reason_code": issue,
                    "reason": REASONS[issue],
                }
            )
    for (code, u), rows in stock_groups.items():
        value, issues = stock_balance(positions_by_code[code], code, u, complete)
        inventories.append(
            {
                **{
                    k: rows[0][k]
                    for k in (
                        "code",
                        "unit",
                        "description",
                        "component",
                        "system",
                        "condition",
                        "active",
                    )
                },
                "stock": str(value) if value is not None else None,
                "issues": issues,
                "has_demand": (code, u) in groups,
                "warehouses": sorted({p["warehouse"] for p in rows}),
                "recent_movement": None if recent_codes is None else code in recent_codes,
            }
        )
    for row in coverage:
        if row["partial"]:
            unresolved.append({**row, "reason_code": "partial", "reason": REASONS["partial"]})
    return {"coverage": coverage, "inventory": inventories, "review": unresolved}


def scope_need_buses(needs):
    need_buses = defaultdict(set)
    for n in needs:
        need_buses[(n.get("code"), unit(n.get("unit")))].add(n.get("padron"))
    return need_buses


def compatible_alternatives(
    coverage,
    positions,
    needs,
    catalog,
    policies,
    profiles,
    complete,
    cache=None,
    *,
    need_buses=None,
):
    """Worker-only evaluation. Availability is shared and is never allocated."""
    policies = {normalized(p.get("code")): p for p in policies}
    by_scope = defaultdict(set)
    positions_by_code = defaultdict(list)
    for p in positions:
        positions_by_code[p["code"]].append(p)
        item = catalog.get(p["code"], {})
        if (
            p["code"].endswith((".N", ".R"))
            and item.get("is_active")
            and item.get("status") in {"correct", "corrected"}
        ):
            by_scope[(item.get("effective_component"), item.get("effective_system", ""))].add(
                p["code"]
            )
    if not coverage:
        return []
    if need_buses is None:
        need_buses = scope_need_buses(needs)
    cache = {} if cache is None else cache
    result = []
    for product in coverage:
        for code in sorted(by_scope[(product["component"], product["system"])]):
            if code == product["code"]:
                continue
            policy = policies.get(code)
            if not policy or (
                normalized(policy.get("component")),
                normalized(policy.get("system")),
            ) != (normalized(product["component"]), normalized(product["system"])):
                continue
            stock, issues = stock_balance(positions_by_code[code], code, product["unit"], complete)
            if issues or stock is None or stock <= 0:
                continue
            buses = []
            for padron in sorted(need_buses[(product["code"], product["unit"])]):
                key = (code, padron)
                if key not in cache:
                    profile = profiles.get(padron, {})
                    cache[key] = (
                        bool(profile)
                        and evaluate(
                            profile.get("fields", {}), policy, policy.get("exclusions", [])
                        )["state"]
                        == "compatible"
                    )
                if cache[key]:
                    buses.append(padron)
            if buses:
                p = positions_by_code[code][0]
                result.append(
                    {
                        "target_code": product["code"],
                        "target_unit": product["unit"],
                        "code": code,
                        "unit": product["unit"],
                        "description": p["description"],
                        "condition": p["condition"],
                        "stock": str(stock),
                        "compatible_buses": buses,
                    }
                )
    return result


def location_matches(position, warehouse, sector):
    return (
        warehouse_in_site(position["warehouse"], warehouse[6:])
        if warehouse.startswith("@site:")
        else not warehouse or position["warehouse"] == warehouse
    ) and (not sector or position["sector"] == sector)
