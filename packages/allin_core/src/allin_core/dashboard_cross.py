"""Combine published dashboard facts using their fleet and component identities."""

from collections import defaultdict
from operator import itemgetter


def compare_life_with_reference(history, parts):
    identity = itemgetter("padron", "component", "system")
    frequencies = defaultdict(set)
    for part in parts:
        frequencies[identity(part)].add(part["frequency"])
    reference = {key: next(iter(values)) for key, values in frequencies.items() if len(values) == 1}

    rows = []
    for row in history:
        frequency = reference.get(identity(row))
        distance = row["distance"]
        difference = (
            distance - frequency if distance is not None and frequency is not None else None
        )
        rows.append({**row, "frequency": frequency, "difference": difference})
    return rows


def component_needs_by_family(parts, needs):
    identity = itemgetter("family", "component", "system")
    counts = defaultdict(lambda: {"overdue_parts": 0, "needs": 0})
    for part in parts:
        counts[identity(part)]["overdue_parts"] += part["overdue"]
    for need in needs:
        counts[identity(need)]["needs"] += 1
    return [
        {"family": family, "component": component, "system": system, **totals}
        for (family, component, system), totals in counts.items()
    ]


def fleet_maintenance_counts(preventive, parts, needs, cases):
    by_bus = {row["padron"]: {"overdue_parts": 0, "needs": 0, "cases": 0} for row in preventive}
    for sources, field in ((parts, "overdue_parts"), (needs, "needs"), (cases, "cases")):
        for row in sources:
            counts = by_bus.get(row["padron"])
            if counts is not None:
                counts[field] += row.get("overdue", False) if field == "overdue_parts" else 1
    return [
        {
            **row,
            **by_bus[row["padron"]],
            "both_overdue": row["overdue"] and by_bus[row["padron"]]["overdue_parts"] > 0,
        }
        for row in preventive
    ]
