"""One change threshold per exact component and system."""

from collections import defaultdict
from math import isfinite

from allin_core.compatibility import normalized
from allin_core.component_tracking import component_scope
from allin_core.erp_events import num
from allin_core.maintenance_package import PlanSourceRow

MINIMUM_FIELD = "Cantidad Minima Cambio"


def _minimum_scope(values):
    component, system = component_scope(values)
    return normalized(component), normalized(system)


def imported_component_minimums(rows):
    """Use positive quantities from the effective Maestro after classification."""
    values = defaultdict(set)
    for row in rows:
        scope = _minimum_scope(row.values)
        quantity = num(row.values.get(MINIMUM_FIELD))
        if scope[0] and isfinite(quantity) and quantity > 0:
            values[scope].add(quantity)
    return {scope: tuple(sorted(quantities)) for scope, quantities in values.items()}


def resolve_component_minimum(configured, imported):
    if configured is not None:
        value = float(configured)
        if not isfinite(value) or value <= 0:
            raise ValueError("La cantidad mínima debe ser mayor que cero.")
        return value, "component"
    if imported:
        return max(imported), "excel"
    return 1.0, "default"


def apply_component_minimums(rows, configured):
    imported = imported_component_minimums(rows)
    effective = {
        scope: resolve_component_minimum(configured.get(scope), imported.get(scope, ()))[0]
        for scope in imported.keys() | configured.keys()
    }
    return [
        PlanSourceRow(
            row.row_number,
            {**row.values, MINIMUM_FIELD: effective.get(scope, 1.0)},
        )
        if (scope := _minimum_scope(row.values))[0]
        else row
        for row in rows
    ]
