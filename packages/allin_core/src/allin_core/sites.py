"""Historical movement sites. Never a vehicle's current or future assignment."""

from collections import defaultdict
from decimal import Decimal

from allin_contracts.sites import (
    ALIASES as ALIASES,
)
from allin_contracts.sites import (
    MISSING_SITE as MISSING_SITE,
)
from allin_contracts.sites import (
    SITE_WAREHOUSES as SITE_WAREHOUSES,
)
from allin_contracts.sites import (
    VERSION as VERSION,
)
from allin_contracts.sites import (
    import_site_summary as import_site_summary,
)
from allin_contracts.sites import (
    site_key as site_key,
)
from allin_contracts.sites import (
    site_label as site_label,
)
from allin_contracts.sites import (
    site_options as site_options,
)


def event_key(day, ot, padron, code, description):
    from allin_core import erp_events as erp

    return (
        erp.as_date(day),
        erp.key(ot),
        erp.key(padron),
        erp.upper_key(code),
        erp.key(description),
    )


def net_site_index(rows):
    """Call only after global cancellation reconciliation; preserve source rows."""
    result = defaultdict(lambda: defaultdict(list))
    for row in rows:
        key = event_key(
            row.get("Fecha Movimiento"),
            row.get("Orden Mantenimiento"),
            row.get("Padron"),
            row.get("Codigo Producto"),
            row.get("Descripcion"),
        )
        result[key][site_key(row.get("Sede"))].append(row)
    return result


def contributions(groups, total_cost):
    quantities = {
        site: sum((Decimal(str(r["Cantidad"])) for r in rows), Decimal(0))
        for site, rows in groups.items()
    }
    total = sum(quantities.values(), Decimal(0))
    cost = Decimal(str(total_cost)) if total_cost is not None else None
    result = []
    allocated = Decimal(0)
    for index, (site, quantity) in enumerate(sorted(quantities.items())):
        share = (
            None
            if cost is None
            else (
                cost - allocated
                if index == len(quantities) - 1
                else (cost * quantity / total).quantize(Decimal(".000001"))
            )
        )
        if share is not None:
            allocated += share
        rows = groups[site]
        result.append(
            dict(
                site=site,
                quantity=str(quantity),
                movement_count=len(rows),
                estimated_cost=str(share) if share is not None else None,
                source_rows=[
                    dict(row=r.get("_source_row"), site_raw=r.get("Sede", "")) for r in rows
                ],
            )
        )
    return tuple(result)


def warehouse_in_site(warehouse, site):
    mapped = {w for values in SITE_WAREHOUSES.values() for w in values}
    return (
        warehouse not in mapped
        if site == MISSING_SITE
        else warehouse in SITE_WAREHOUSES.get(site, [])
    )
