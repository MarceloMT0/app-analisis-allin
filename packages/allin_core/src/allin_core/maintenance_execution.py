"""Execution-list rules for a registered MP and its imported family plan."""

from collections.abc import Iterable
from dataclasses import dataclass

from allin_core.identifiers import normalize_identifier
from allin_core.maintenance_package import PlannedItem


class InvalidMaintenanceChecklist(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class MaintenanceActivityGroup:
    activity: str
    items: tuple[PlannedItem, ...]


def group_maintenance_execution(
    items: Iterable[PlannedItem],
) -> tuple[tuple[MaintenanceActivityGroup, ...], tuple[PlannedItem, ...]]:
    """Separate independent work from parts, grouping only identical part activities."""

    part_groups: dict[tuple[str, tuple[str, ...]], list[PlannedItem]] = {}
    independent_tasks: list[PlannedItem] = []
    activity_labels: dict[tuple[str, tuple[str, ...]], str] = {}
    for item in items:
        if item.kind == "task":
            independent_tasks.append(item)
            continue
        activity = normalize_identifier(item.activity) or "Actividad no indicada"
        key = (activity.upper(), item.activity_types)
        part_groups.setdefault(key, []).append(item)
        activity_labels.setdefault(key, activity)
    return (
        tuple(
            MaintenanceActivityGroup(activity_labels[key], tuple(group_items))
            for key, group_items in part_groups.items()
        ),
        tuple(independent_tasks),
    )


def validate_maintenance_checklist(
    expected_source_rows: Iterable[int],
    submitted: Iterable[tuple[int, bool, str | None]],
) -> None:
    expected = list(expected_source_rows)
    entries = list(submitted)
    submitted_rows = [row for row, _, _ in entries]
    if len(submitted_rows) != len(set(submitted_rows)):
        raise InvalidMaintenanceChecklist("La lista contiene trabajos repetidos.")
    if set(submitted_rows) != set(expected) or len(submitted_rows) != len(expected):
        raise InvalidMaintenanceChecklist(
            "La lista de trabajos cambió. Vuelve a cargar el plan antes de guardar."
        )
    for _, completed, observation in entries:
        if not completed and not (observation or "").strip():
            raise InvalidMaintenanceChecklist(
                "Cada trabajo no realizado necesita una observación."
            )
