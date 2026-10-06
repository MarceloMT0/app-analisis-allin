from allin_contracts import MaintenanceStatus


class InvalidMaintenanceTransition(ValueError):
    pass


_ALLOWED_TRANSITIONS = {
    MaintenanceStatus.DRAFT: {MaintenanceStatus.CONFIRMED, MaintenanceStatus.VOIDED},
    MaintenanceStatus.CONFIRMED: {MaintenanceStatus.VOIDED},
    MaintenanceStatus.VOIDED: set(),
}


def allowed_maintenance_transitions(current: MaintenanceStatus) -> list[MaintenanceStatus]:
    """Expose the same domain policy to clients without duplicating it in the UI."""
    return sorted(_ALLOWED_TRANSITIONS[current], key=lambda value: value.value)


def validate_maintenance_transition(
    current: MaintenanceStatus,
    requested: MaintenanceStatus,
) -> None:
    if current == requested:
        return
    if requested not in _ALLOWED_TRANSITIONS[current]:
        raise InvalidMaintenanceTransition(
            f"No se puede cambiar un MP de {current.value} a {requested.value}."
        )


def validate_initial_maintenance_status(status: MaintenanceStatus) -> None:
    if status is MaintenanceStatus.VOIDED:
        raise InvalidMaintenanceTransition("Un MP nuevo no puede crearse anulado.")
