"""Filter vocabulary over published states; never changes preventive calculations."""

import re
import unicodedata
from collections.abc import Iterable
from enum import StrEnum


class PreventiveFilterState(StrEnum):
    OVERDUE = "vencido"
    UPCOMING = "proximo"
    CURRENT = "al_dia"
    NO_PLAN = "sin_plan"
    REVIEW = "revisar"
    NO_RECORD = "sin_registro"


class PreventiveSort(StrEnum):
    PADRON_ASC = "padron_asc"
    PADRON_DESC = "padron_desc"
    PRIORITY = "priority"
    REMAINING_ASC = "remaining_asc"
    REMAINING_DESC = "remaining_desc"
    PROJECTED_DATE_ASC = "projected_date_asc"


STATE_FILTER_LABELS = {
    PreventiveFilterState.OVERDUE: "Vencido",
    PreventiveFilterState.UPCOMING: "Próximo",
    PreventiveFilterState.CURRENT: "Al día",
    PreventiveFilterState.NO_PLAN: "Sin plan",
    PreventiveFilterState.REVIEW: "Revisar",
    PreventiveFilterState.NO_RECORD: "Sin registro",
}


SORT_LABELS = {
    PreventiveSort.PADRON_ASC: "Padrón: A a Z",
    PreventiveSort.PADRON_DESC: "Padrón: Z a A",
    PreventiveSort.PRIORITY: "Prioridad de atención",
    PreventiveSort.REMAINING_ASC: "Km restantes: menor a mayor",
    PreventiveSort.REMAINING_DESC: "Km restantes: mayor a menor",
    PreventiveSort.PROJECTED_DATE_ASC: "Fecha estimada: más próxima",
}


# Adapts Excel's operational order to the web's six confirmed filter groups.
SORT_PRIORITY = {
    PreventiveFilterState.OVERDUE: 1,
    PreventiveFilterState.UPCOMING: 2,
    PreventiveFilterState.REVIEW: 3,
    PreventiveFilterState.NO_RECORD: 4,
    PreventiveFilterState.NO_PLAN: 5,
    PreventiveFilterState.CURRENT: 6,
}


def filter_state(display_state: str | None) -> PreventiveFilterState | None:
    text = " ".join((display_state or "").split()).casefold()
    text = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    direct = {
        "al dia": PreventiveFilterState.CURRENT,
        "sin plan de mantenimiento": PreventiveFilterState.NO_PLAN,
        "sin plan": PreventiveFilterState.NO_PLAN,
        "revisar": PreventiveFilterState.REVIEW,
        "sin registro": PreventiveFilterState.NO_RECORD,
    }
    if text in direct:
        return direct[text]
    # User decision: exactly due (Corresponde MP, zero remaining km) is Vencido in this filter.
    if re.fullmatch(r"(?:vencido|corresponde)(?: mp\d+)?", text):
        return PreventiveFilterState.OVERDUE
    if re.fullmatch(r"proximo(?: mp\d+)?", text):
        return PreventiveFilterState.UPCOMING
    # Inoperativo, unknown and absent results are not silently reclassified.
    # They remain accessible when no state filter is selected.
    return None


def matching_display_states(
    available: Iterable[str], selected: Iterable[PreventiveFilterState]
) -> list[str]:
    requested = set(selected)
    return [state for state in available if filter_state(state) in requested]


def available_next_mps(values: Iterable[str]) -> list[str]:
    return sorted(
        {value for value in values if re.fullmatch(r"MP\d+", value)},
        key=lambda value: (int(value[2:]), value),
    )
