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
STOCK_CONDITIONS = {".N": "Nuevo", ".R": "Reparado", ".U": "Usado"}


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


def _stock_position(row, catalog):
    raw = row["payload"]
    code = stock_product_code(raw.get("Producto"))
    item = catalog.get(code, {})
    return {
        "code": code,
        "source_code": normalize_identifier(raw.get("Producto")),
        "description": str(raw.get("Descripción") or ""),
        "component": item.get("effective_component", ""),
        "system": item.get("effective_system", ""),
        "active": item.get("is_active", False),
        "condition": STOCK_CONDITIONS.get(code[-2:], "Otra"),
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


def _quantity_issues(position):
    issues = position["issues"]
    quantity = amount(position["quantity"])
    if quantity is None:
        issues.append("quantity")
    elif quantity < 0:
        issues.append("negative")
    if not position["unit"]:
        issues.append("unit")


def _position_key(position):
    fields = ("code", "unit", "warehouse", "sector", "series", "attribute")
    return tuple(position[k] for k in fields)


def normalize_positions(rows, catalog):
    positions = [_stock_position(row, catalog) for row in rows]
    keys = [_position_key(position) for position in positions]
    occurrences = Counter(keys)
    for position, key in zip(positions, keys, strict=True):
        _quantity_issues(position)
        if occurrences[key] > 1:
            position["issues"].append("duplicate")
    return positions


def scope_complete(scope, warehouse, sector):
    if warehouse.startswith("@site:") and scope.get("kind") == "warehouse":
        return SITE_WAREHOUSES.get(warehouse[6:]) == [scope.get("warehouse")]
    if scope.get("kind") == "all":
        return True
    return (
        scope.get("kind") == "warehouse" and bool(warehouse) and warehouse == scope.get("warehouse")
    )


def _selected_balance(selected, target_unit, complete):
    if not selected:
        return (Decimal(0), []) if complete else (None, [])
    issues = {issue for row in selected for issue in row["issues"]}
    total = Decimal(0)
    for row in selected:
        value = convert(row["quantity"], row["unit"], target_unit)
        if value is None:
            issues.add("unit")
        else:
            total += value
    # Partial reports cannot establish complete inventory even for observed products.
    return (None if issues or not complete else total), sorted(issues)


def stock_balance(positions, code, target_unit, complete):
    return _selected_balance(
        [row for row in positions if row["code"] == code], target_unit, complete
    )


class _ScopeBalances:
    def __init__(self, positions, complete):
        self.positions = defaultdict(list)
        for row in positions:
            self.positions[row["code"]].append(row)
        self.complete = complete
        self.values = {}

    def get(self, code, unit_name):
        key = code, unit_name
        if key not in self.values:
            self.values[key] = _selected_balance(self.positions[code], unit_name, self.complete)
        value, issues = self.values[key]
        return value, issues.copy()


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


def _demand_state(stock, missing, issues, partial):
    if issues or partial:
        return "review"
    if stock is None:
        return "unknown"
    return "shortage" if missing > 0 else "covered"


def _agreement_price(rows):
    prices = {str(row["unit_price"]) for row in rows if row.get("unit_price") is not None}
    if len(prices) == 1 and all(row.get("unit_price") is not None for row in rows):
        return amount(next(iter(prices)))
    return None


def _amount_text(value):
    return str(value) if value is not None else None


def _coverage_row(code, unit_name, rows, balances):
    total = sum((amount(row["total_quantity"]) for row in rows), Decimal(0))
    partial = any(row.get("additional_quantity") is None for row in rows)
    if total == 0 and not partial:
        return None
    prepare = total.to_integral_value(rounding=ROUND_CEILING) if unit_name == "UN" else total
    stock, issues = balances.get(code, unit_name)
    missing = max(prepare - stock, Decimal(0)) if stock is not None else None
    remaining = max(stock - prepare, Decimal(0)) if stock is not None else None
    price = _agreement_price(rows)
    return {
        "code": code,
        "unit": unit_name,
        "description": rows[0].get("description", ""),
        "component": rows[0].get("component", ""),
        "system": rows[0].get("system", ""),
        "prepare": str(prepare),
        "stock": _amount_text(stock),
        "shortage": _amount_text(missing),
        "remaining": _amount_text(remaining),
        "partial": partial,
        "issues": issues,
        "state": _demand_state(stock, missing, issues, partial),
        "buses": len({row.get("padron") for row in rows}),
        "needs": len(rows),
        "shortage_cost": str(missing * price)
        if missing is not None and price is not None
        else None,
    }


def _stock_review_row(position, issue):
    fields = (
        "code",
        "unit",
        "description",
        "component",
        "system",
        "row_number",
        "warehouse",
        "sector",
    )
    return {
        **{key: position[key] for key in fields},
        "reason_code": issue,
        "reason": REASONS[issue],
    }


def _inventory_row(code, unit_name, positions, demand, balances, recent):
    fields = ("code", "unit", "description", "component", "system", "condition", "active")
    stock, issues = balances.get(code, unit_name)
    return {
        **{key: positions[0][key] for key in fields},
        "stock": _amount_text(stock),
        "issues": issues,
        "has_demand": (code, unit_name) in demand,
        "warehouses": sorted({row["warehouse"] for row in positions}),
        "recent_movement": None if recent is None else code in recent,
    }


def _inventory_and_review(positions, demand, balances, recent):
    stock_groups = defaultdict(list)
    review = []
    for position in positions:
        stock_groups[(position["code"], position["unit"])].append(position)
        review.extend(_stock_review_row(position, issue) for issue in position["issues"])
    inventory = [
        _inventory_row(code, unit_name, rows, demand, balances, recent)
        for (code, unit_name), rows in stock_groups.items()
    ]
    return inventory, review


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
    selected = [row for row in positions if location_matches(row, warehouse, sector)]
    balances = _ScopeBalances(selected, scope_complete(scope, warehouse, sector))
    groups, global_review = (
        prepared_demand if prepared_demand is not None else prepare_scope_demand(needs)
    )
    unresolved = list(global_review) if include_global_review else []
    coverage = []
    for (code, unit_name), rows in groups.items():
        row = _coverage_row(code, unit_name, rows, balances)
        if row is not None:
            coverage.append(row)
    inventory, stock_review = _inventory_and_review(selected, groups, balances, recent_codes)
    unresolved.extend(stock_review)
    unresolved.extend(
        {**row, "reason_code": "partial", "reason": REASONS["partial"]}
        for row in coverage
        if row["partial"]
    )
    return {"coverage": coverage, "inventory": inventory, "review": unresolved}


def scope_need_buses(needs):
    need_buses = defaultdict(set)
    for n in needs:
        need_buses[(n.get("code"), unit(n.get("unit")))].add(n.get("padron"))
    return need_buses


def _stock_alternative_codes(positions_by_code, catalog):
    by_scope = defaultdict(set)
    for code in positions_by_code:
        item = catalog.get(code, {})
        if (
            code.endswith((".N", ".R"))
            and item.get("is_active")
            and item.get("status") in {"correct", "corrected"}
        ):
            scope = item.get("effective_component"), item.get("effective_system", "")
            by_scope[scope].add(code)
    return by_scope


def _alternative_matches_scope(policy, product):
    if not policy:
        return False
    return (normalized(policy.get("component")), normalized(policy.get("system"))) == (
        normalized(product["component"]),
        normalized(product["system"]),
    )


def _alternative_buses(code, padrones, profiles, policy, cache):
    compatible = []
    for padron in sorted(padrones):
        key = code, padron
        if key not in cache:
            profile = profiles.get(padron, {})
            cache[key] = (
                bool(profile)
                and evaluate(profile.get("fields", {}), policy, policy.get("exclusions", []))[
                    "state"
                ]
                == "compatible"
            )
        if cache[key]:
            compatible.append(padron)
    return compatible


def _compatible_stock_row(product, code, policy, balances, profiles, need_buses, cache):
    if code == product["code"] or not _alternative_matches_scope(policy, product):
        return None
    stock, issues = balances.get(code, product["unit"])
    if issues or stock is None or stock <= 0:
        return None
    buses = _alternative_buses(
        code, need_buses[(product["code"], product["unit"])], profiles, policy, cache
    )
    if not buses:
        return None
    position = balances.positions[code][0]
    return {
        "target_code": product["code"],
        "target_unit": product["unit"],
        "code": code,
        "unit": product["unit"],
        "description": position["description"],
        "condition": position["condition"],
        "stock": str(stock),
        "compatible_buses": buses,
    }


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
    policies = {normalized(policy.get("code")): policy for policy in policies}
    balances = _ScopeBalances(positions, complete)
    by_scope = _stock_alternative_codes(balances.positions, catalog)
    if not coverage:
        return []
    if need_buses is None:
        need_buses = scope_need_buses(needs)
    cache = {} if cache is None else cache
    result = []
    for product in coverage:
        for code in sorted(by_scope[(product["component"], product["system"])]):
            alternate = _compatible_stock_row(
                product, code, policies.get(code), balances, profiles, need_buses, cache
            )
            if alternate is not None:
                result.append(alternate)
    return result


def location_matches(position, warehouse, sector):
    return (
        warehouse_in_site(position["warehouse"], warehouse[6:])
        if warehouse.startswith("@site:")
        else not warehouse or position["warehouse"] == warehouse
    ) and (not sector or position["sector"] == sector)
