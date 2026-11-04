"""Change thresholds: exact code > variant > component > imported value."""

from dataclasses import dataclass
from math import isfinite

from allin_core.component_management import normalized_code
from allin_core.erp_events import num
from allin_core.maintenance_package import PlanSourceRow


@dataclass(frozen=True, slots=True)
class MinimumChangeOverride:
    code: str
    quantity: float


def resolve_minimum_quantity(general=None, variant=None, code=None, imported=()):
    for value, origin in ((code, "override"), (variant, "variant"), (general, "component")):
        if value is not None:
            if not isfinite(float(value)) or float(value) <= 0:
                raise ValueError("La cantidad mínima debe ser mayor que cero.")
            return float(value), origin
    values = set(imported)
    if not values:
        return 1.0, "default"
    if len(values) != 1 or any(not isfinite(v) or v <= 0 for v in values):
        return None, "conflict"
    return float(next(iter(values))), "excel"


def uniform_minimum_quantity(values):
    values = list(values)
    if not values or any(v is None or not isfinite(v) or v <= 0 for v in values):
        return None
    distinct = set(values)
    return next(iter(distinct)) if len(distinct) == 1 else None


def resolve_minimum_level(general, variant, imported_by_code):
    if general is not None or variant is not None:
        return resolve_minimum_quantity(general, variant)
    value = uniform_minimum_quantity(
        resolve_minimum_quantity(imported=values)[0] for values in imported_by_code
    )
    return value, "excel" if value is not None else "conflict"


def apply_minimum_change_overrides(rows, overrides):
    quantities = {}
    for rule in overrides:
        if not isfinite(rule.quantity) or rule.quantity <= 0:
            raise ValueError("La cantidad mínima debe ser mayor que cero.")
        code = normalized_code(rule.code)
        if code in quantities and quantities[code] != rule.quantity:
            raise ValueError("Hay cantidades mínimas contradictorias para el código.")
        quantities[code] = rule.quantity
    return [
        PlanSourceRow(
            row.row_number,
            {
                **row.values,
                "Cantidad Minima Cambio": quantities[code],
            }
            if (code := normalized_code(row.values.get("Codigo Producto"))) in quantities
            else dict(row.values),
        )
        for row in rows
    ]


def imported_minimum_quantities(rows, codes):
    """Expose the same legacy fallback (blank/zero -> 1), without hiding conflicts."""
    values = {code: set() for code in codes}
    for row in rows:
        code = normalized_code(row.values.get("Codigo Producto"))
        if code in values:
            values[code].add(num(row.values.get("Cantidad Minima Cambio"), 1.0) or 1.0)
    return {code: sorted(found) for code, found in values.items()}
