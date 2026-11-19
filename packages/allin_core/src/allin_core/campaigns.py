"""Campaign coverage over recorded buses, never an inferred fleet assignment."""

from collections.abc import Iterable, Mapping
from typing import Any


def campaign_bus_coverage(items: list[dict], records: Iterable[Mapping[str, Any]]) -> dict:
    """Compare the current definition with active records, ignoring retired records.

    Presence is reported per exact component/system/condition. Quantities are kept
    on each record; presence does not assert completion of the requested quantity.
    """
    latest = {}
    history = list(records)
    for row in history:
        if not row["is_active"]:
            continue
        key = (row["component"], row["system"], row["condition"])
        order = (str(row["performed_on"]), str(row.get("updated_at", "")), str(row["id"]))
        previous = latest.get(key)
        if previous is None or order > previous[0]:
            latest[key] = (order, dict(row))
    coverage = []
    for item in items:
        key = (item["component"], item["system"], item["condition"])
        coverage.append({"item": item, "record": latest[key][1] if key in latest else None})
    registered = sum(row["record"] is not None for row in coverage)
    return {
        "component_total": len(items),
        "components_with_record": registered,
        "components_without_record": len(items) - registered,
        "active_records": sum(bool(row["is_active"]) for row in history),
        "last_performed_on": max((row["performed_on"] for row in history), default=None),
        "coverage": coverage,
    }
