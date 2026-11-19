"""Component tracking is independent from the lifecycle of individual ERP codes."""

from collections.abc import Iterable
from typing import Any

from allin_core.component_management import classified_component
from allin_core.identifiers import normalize_identifier
from allin_core.preventive_status import is_active

VERSION = "component-tracking-v2-explicit"


def component_scope(row: dict[str, Any]) -> tuple[str, str]:
    return (
        classified_component(row.get("Componente Controlado")),
        normalize_identifier(row.get("Sistema")).upper(),
    )


def tracked_scopes(
    rows: Iterable[dict[str, Any]],
    overrides: dict[tuple[str, str], bool] | None = None,
) -> set[tuple[str, str]]:
    """Legacy rows declare tracking for their exact component/system, not their code.

    Several code rows may repeat the declaration. A positive declaration keeps
    the component tracked; a component with only negative declarations is not.
    """
    scopes = {
        scope
        for row in rows
        if (scope := component_scope(row))[0] and is_active(row.get("Activo en Ficha"))
    }
    for scope, enabled in (overrides or {}).items():
        normalized_scope = component_scope({"Componente Controlado": scope[0], "Sistema": scope[1]})
        if normalized_scope[0]:
            if enabled:
                scopes.add(normalized_scope)
            else:
                scopes.discard(normalized_scope)
    return scopes


def historical_master_rows(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """All classified references can explain historical changes.

    This adapter targets the extracted ERP engine, whose legacy entry point
    selects rows using Activo en Ficha. It copies rows and never edits sources or
    changes code lifecycle state. Tracking is applied separately to the sheet.
    """
    return [{**row, "Activo en Ficha": "SI"} for row in rows if component_scope(row)[0]]
