"""Fleet-wide component sheet built from published vehicle component sheets.

This read model deliberately aggregates already-published ``vehicle-sheet-v1``
results.  It does not recalculate component life or introduce legacy historical
fallbacks that have not yet been extracted and verified.
"""

from __future__ import annotations

from collections import Counter
from enum import StrEnum
from typing import Any

from allin_core.identifiers import normalize_identifier
from allin_core.vehicle_sheet import STATE_PRIORITY

COMPONENT_FLEET_SHEET_VERSION = "component-fleet-sheet-v1"
CRITICAL_COMPONENT_COMPARISON_VERSION = "critical-component-comparison-v1"
ATTENTION_STATES = {"Vencido", "Proximo", "Revisar"}


class CriticalComponentState(StrEnum):
    OVERDUE = "vencido"
    UPCOMING = "proximo"
    REVIEW = "revisar"


class CriticalComponentSort(StrEnum):
    PRIORITY = "priority"
    PERCENT_DESC = "percent_desc"
    OVERDUE_KM_DESC = "overdue_km_desc"
    PADRON_ASC = "padron_asc"


CRITICAL_STATE_LABELS = {
    CriticalComponentState.OVERDUE: "Vencido",
    CriticalComponentState.UPCOMING: "Proximo",
    CriticalComponentState.REVIEW: "Revisar",
}

CRITICAL_SORT_LABELS = {
    CriticalComponentSort.PRIORITY: "Más componentes vencidos",
    CriticalComponentSort.PERCENT_DESC: "Mayor desfase porcentual",
    CriticalComponentSort.OVERDUE_KM_DESC: "Mayor exceso en kilómetros",
    CriticalComponentSort.PADRON_ASC: "Padrón: A a Z",
}


def _identity(value: Any) -> str:
    return normalize_identifier(value).upper()


def _padron_sort_key(value: str) -> tuple[int, int | str, str]:
    normalized = normalize_identifier(value)
    if normalized.isdigit():
        return (0, int(normalized), normalized)
    return (1, normalized.upper(), normalized)


def _component_key(component: Any, system: Any) -> tuple[str, str]:
    return (_identity(component), _identity(system))


def build_component_fleet_index(vehicle_sheets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Summarize each controlled component across the current fleet snapshot."""

    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for source in vehicle_sheets:
        sheet = source.get("sheet") or {}
        for item in sheet.get("components") or []:
            component = normalize_identifier(item.get("component"))
            system = normalize_identifier(item.get("system"))
            if not component:
                continue
            key = _component_key(component, system)
            group = grouped.setdefault(
                key,
                {
                    "component": component,
                    "system": system,
                    "vehicles": [],
                },
            )
            group["vehicles"].append((source, item))

    summaries: list[dict[str, Any]] = []
    for group in grouped.values():
        rows = group.pop("vehicles")
        counts = Counter(item.get("state") or "Revisar" for _, item in rows)
        frequencies = sorted(
            {
                float(item["progress"]["frequency_km"])
                for _, item in rows
                if item.get("progress", {}).get("frequency_km") is not None
            }
        )
        summaries.append(
            {
                **group,
                "vehicle_count": len(rows),
                "attention_count": sum(counts.get(state, 0) for state in ATTENTION_STATES),
                "planned_vehicle_count": sum(bool(item.get("planned")) for _, item in rows),
                "state_counts": dict(
                    sorted(counts.items(), key=lambda pair: STATE_PRIORITY.get(pair[0], 99))
                ),
                "families": sorted(
                    {
                        normalize_identifier(source.get("family"))
                        for source, _ in rows
                        if normalize_identifier(source.get("family"))
                    }
                ),
                "frequency_min_km": frequencies[0] if frequencies else None,
                "frequency_max_km": frequencies[-1] if frequencies else None,
            }
        )
    summaries.sort(
        key=lambda item: (
            -item["attention_count"],
            item["system"].upper(),
            item["component"].upper(),
        )
    )
    return summaries


def build_component_fleet_detail(
    vehicle_sheets: list[dict[str, Any]], *, component: str, system: str
) -> dict[str, Any] | None:
    """Return the per-vehicle view for one component/system identity."""

    requested = _component_key(component, system)
    items: list[dict[str, Any]] = []
    display_component = normalize_identifier(component)
    display_system = normalize_identifier(system)
    for source in vehicle_sheets:
        sheet = source.get("sheet") or {}
        for item in sheet.get("components") or []:
            if _component_key(item.get("component"), item.get("system")) != requested:
                continue
            display_component = normalize_identifier(item.get("component")) or display_component
            display_system = normalize_identifier(item.get("system")) or display_system
            items.append(
                {
                    "padron": normalize_identifier(source.get("padron")),
                    "plate": normalize_identifier(source.get("plate")) or None,
                    "family": normalize_identifier(source.get("family")) or None,
                    "operational_status": normalize_identifier(source.get("operational_status"))
                    or None,
                    "current_odometer_km": sheet.get("current_odometer_km"),
                    "last_reading_date": sheet.get("last_reading_date"),
                    "cutoff_date": sheet.get("cutoff_date"),
                    "state": item.get("state") or "Revisar",
                    "planned": bool(item.get("planned")),
                    "catalog_codes": sorted(item.get("catalog_codes") or []),
                    "plan_codes": sorted(item.get("plan_codes") or []),
                    "last_codes": sorted(item.get("last_codes") or []),
                    "progress": item.get("progress") or {},
                }
            )
    if not items:
        return None
    items.sort(
        key=lambda item: (
            STATE_PRIORITY.get(item["state"], 99),
            item["progress"].get("remaining_km")
            if item["progress"].get("remaining_km") is not None
            else float("inf"),
            _padron_sort_key(item["padron"]),
        )
    )
    counts = Counter(item["state"] for item in items)
    return {
        "rules_version": COMPONENT_FLEET_SHEET_VERSION,
        "component": display_component,
        "system": display_system,
        "vehicle_count": len(items),
        "attention_count": sum(counts.get(state, 0) for state in ATTENTION_STATES),
        "state_counts": dict(
            sorted(counts.items(), key=lambda pair: STATE_PRIORITY.get(pair[0], 99))
        ),
        "families": sorted({item["family"] for item in items if item["family"]}),
        "items": items,
    }


def _largest_number(values: list[float | None]) -> float | None:
    usable = [float(value) for value in values if value is not None]
    return max(usable) if usable else None


def _descending_number(value: float | None) -> tuple[int, float]:
    return (value is None, -(value or 0))


def planned_component_selections(index):
    """All component/system identities planned for at least one published vehicle."""
    selected = {}
    for item in index:
        if item.get("planned_vehicle_count", 0) > 0 and normalize_identifier(item.get("component")):
            selected.setdefault(
                _component_key(item["component"], item["system"]),
                (item["component"], item["system"]),
            )
    return [selected[key] for key in sorted(selected)]


def build_critical_component_comparison(
    vehicle_sheets: list[dict[str, Any]],
    *,
    selections: list[tuple[str, str]],
    included_states: list[CriticalComponentState] | None = None,
    sort: CriticalComponentSort = CriticalComponentSort.PRIORITY,
) -> dict[str, Any]:
    """Rank vehicles across several selected controlled components.

    The comparison only consumes already-published vehicle sheets. A vehicle is
    included when at least one selected component has one of the requested
    states. Missing component/vehicle relationships are not invented.
    """

    selected: dict[tuple[str, str], tuple[str, str]] = {}
    for component, system in selections:
        normalized_component = normalize_identifier(component)
        normalized_system = normalize_identifier(system)
        if normalized_component:
            selected.setdefault(
                _component_key(normalized_component, normalized_system),
                (normalized_component, normalized_system),
            )
    state_filters = included_states or [CriticalComponentState.OVERDUE]
    state_labels = {CRITICAL_STATE_LABELS[value] for value in state_filters}
    rows: list[dict[str, Any]] = []
    for source in vehicle_sheets:
        sheet = source.get("sheet") or {}
        components = [
            item
            for item in sheet.get("components") or []
            if _component_key(item.get("component"), item.get("system")) in selected
        ]
        has_included_state = any(
            (item.get("state") or "Revisar") in state_labels for item in components
        )
        if not components or not has_included_state:
            continue
        ranked_components: list[dict[str, Any]] = []
        for item in components:
            progress = item.get("progress") or {}
            percent = progress.get("percent")
            remaining_km = progress.get("remaining_km")
            ranked_components.append(
                {
                    **item,
                    "excess_percent": (
                        round(max(float(percent) - 100, 0), 1) if percent is not None else None
                    ),
                    "overdue_km": (
                        round(max(-float(remaining_km), 0), 3) if remaining_km is not None else None
                    ),
                }
            )
        ranked_components.sort(
            key=lambda item: (
                STATE_PRIORITY.get(item.get("state") or "Revisar", 99),
                _descending_number(item.get("progress", {}).get("percent")),
                item.get("system", "").upper(),
                item.get("component", "").upper(),
            )
        )
        overdue = [item for item in ranked_components if item.get("state") == "Vencido"]
        row = {
            "padron": normalize_identifier(source.get("padron")),
            "plate": normalize_identifier(source.get("plate")) or None,
            "family": normalize_identifier(source.get("family")) or None,
            "operational_status": normalize_identifier(source.get("operational_status")) or None,
            "current_odometer_km": sheet.get("current_odometer_km"),
            "last_reading_date": sheet.get("last_reading_date"),
            "cutoff_date": sheet.get("cutoff_date"),
            "matched_count": len(ranked_components),
            "overdue_count": len(overdue),
            "upcoming_count": sum(item.get("state") == "Proximo" for item in ranked_components),
            "review_count": sum(item.get("state") == "Revisar" for item in ranked_components),
            "worst_percent": _largest_number(
                [item.get("progress", {}).get("percent") for item in ranked_components]
            ),
            "worst_excess_percent": _largest_number(
                [item.get("excess_percent") for item in overdue]
            ),
            "worst_overdue_km": _largest_number([item.get("overdue_km") for item in overdue]),
            "components": ranked_components,
        }
        rows.append(row)

    if sort == CriticalComponentSort.PERCENT_DESC:
        rows.sort(
            key=lambda item: (
                _descending_number(item["worst_percent"]),
                -item["overdue_count"],
                _padron_sort_key(item["padron"]),
            )
        )
    elif sort == CriticalComponentSort.OVERDUE_KM_DESC:
        rows.sort(
            key=lambda item: (
                _descending_number(item["worst_overdue_km"]),
                -item["overdue_count"],
                _padron_sort_key(item["padron"]),
            )
        )
    elif sort == CriticalComponentSort.PADRON_ASC:
        rows.sort(key=lambda item: _padron_sort_key(item["padron"]))
    else:
        rows.sort(
            key=lambda item: (
                -item["overdue_count"],
                _descending_number(item["worst_excess_percent"]),
                _descending_number(item["worst_overdue_km"]),
                _padron_sort_key(item["padron"]),
            )
        )
    return {
        "rules_version": CRITICAL_COMPONENT_COMPARISON_VERSION,
        "selection_count": len(selected),
        "included_states": list(state_filters),
        "sort": sort,
        "items": rows,
    }


def search_component_fleet_index(index, query="", systems=(), code_options=None):
    """Search published identities/codes before paging, without deriving component state."""
    from allin_core.text_search import text_search

    pattern = text_search(query)
    selected_systems = {_identity(value) for value in systems if _identity(value)}
    result = []
    for item in index:
        if selected_systems and _identity(item["system"]) not in selected_systems:
            continue
        codes = (code_options or {}).get((item["component"], item["system"]), ())
        matches = sorted(
            {code for code in codes if not pattern.unrestricted and pattern.matches(code)}
        )
        if pattern.matches_fields((item["component"], item["system"]), joined=True) or matches:
            result.append({**item, "matched_codes": matches})
    return result
