from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date
from itertools import islice
from typing import Any

from allin_core.identifiers import (
    normalize_identifier,
    normalize_maintenance_type,
    parse_decimal,
    parse_excel_date,
)

STATUS_OPERATIVE = "OPERATIVO"
TEXT_NO_PLAN = "Sin plan de mantenimiento"
TEXT_NO_RECORD = "Sin registro"
MIN_CUTOFF_SOURCE_RECORDS_PER_DAY = 20
_DUE_TOLERANCE_KM = 0.001


def normalize_family(value: Any) -> str:
    return " ".join(normalize_identifier(value).upper().split())


def is_active(value: Any) -> bool:
    return normalize_identifier(value).upper() not in {"NO", "FALSE", "0", "INACTIVO"}


def maintenance_order(value: Any) -> int | None:
    match = re.search(r"\d+", normalize_maintenance_type(value))
    return int(match.group()) if match else None


def preventive_cutoff_date(parameter_rows: list[dict[str, Any]], today: date) -> date:
    parameters = {
        normalize_identifier(row.get("Parametro")).upper(): row.get("Valor")
        for row in parameter_rows
    }
    raw_cutoff = parameters.get("FECHA_CORTE", "HOY")
    if normalize_identifier(raw_cutoff).upper() == "HOY":
        return today
    return parse_excel_date(raw_cutoff) or today


def latest_reliable_source_date(
    output_counts: Mapping[date, int],
    odometer_counts: Mapping[date, int],
    minimum_records: int = MIN_CUTOFF_SOURCE_RECORDS_PER_DAY,
) -> date | None:
    """Latest shared day with enough output and odometer source rows."""
    dates = (
        day
        for day, count in output_counts.items()
        if count >= minimum_records and odometer_counts.get(day, 0) >= minimum_records
    )
    return max(dates, default=None)


@dataclass(frozen=True, slots=True)
class SequenceRule:
    family: str
    current_maintenance: str
    next_maintenance: str
    interval_km: float


@dataclass(frozen=True, slots=True)
class PlanSequenceOverride:
    """Operational interval that replaces one imported family-plan transition."""

    family: str
    current_maintenance: str
    next_maintenance: str
    interval_km: float
    version: int | None = None


@dataclass(frozen=True, slots=True)
class SpecialRule:
    family: str
    base_maintenance: str
    special_maintenance: str
    milestone_km: float
    repetition_km: float
    tolerance_km: float


@dataclass(frozen=True, slots=True)
class PreventivePlan:
    sequence: dict[tuple[str, str], SequenceRule]
    specials: dict[tuple[str, str], tuple[SpecialRule, ...]]


@dataclass(frozen=True, slots=True)
class DueSpecialMaintenance:
    """Latest extraordinary maintenance milestone not covered by a later special MP."""

    maintenance_type: str
    target_odometer_km: float
    tolerance_km: float


@dataclass(frozen=True, slots=True)
class OdometerReading:
    reading_date: date
    distance_km: float
    source_order: int = 0


@dataclass(frozen=True, slots=True)
class MaintenanceEvent:
    performed_on: date
    maintenance_type: str
    work_order: str | None
    source: str
    source_order: int = 0
    odometer_km: float | None = None


@dataclass(frozen=True, slots=True)
class PreventiveIssue:
    code: str
    message: str
    severity: str = "review"


@dataclass(frozen=True, slots=True)
class PreventiveStatus:
    padron: str
    family: str
    operational_status: str
    current_odometer_km: float
    last_odometer_date: date | None
    last_maintenance_type: str
    last_maintenance_date: date | None
    last_work_order: str | None
    last_maintenance_source: str | None
    last_maintenance_odometer_km: float | None
    odometer_anchor_date: date | None
    odometer_anchor_source: str | None
    next_maintenance_type: str
    interval_km: float | None
    target_odometer_km: float | None
    remaining_km: float | None
    base_state: str
    display_state: str
    crossing_date: date | None
    issues: tuple[PreventiveIssue, ...]


def build_preventive_plan(
    sequence_rows: list[dict[str, Any]],
    special_rows: list[dict[str, Any]],
    sequence_overrides: tuple[PlanSequenceOverride, ...] = (),
) -> PreventivePlan:
    sequence: dict[tuple[str, str], SequenceRule] = {}
    for row in sequence_rows:
        if not is_active(row.get("ACTIVO")):
            continue
        family = normalize_family(row.get("FAMILIA"))
        current = normalize_maintenance_type(row.get("MP_ACTUAL"))
        next_maintenance = normalize_maintenance_type(row.get("MP_SIGUIENTE_BASE"))
        interval = parse_decimal(row.get("INTERVALO_KM"))
        if (
            family
            and current
            and current != "MP0"
            and next_maintenance
            and next_maintenance != "MP0"
            and interval is not None
            and interval > 0
        ):
            sequence[(family, current)] = SequenceRule(
                family=family,
                current_maintenance=current,
                next_maintenance=next_maintenance,
                interval_km=float(interval),
            )

    for override in sequence_overrides:
        family = normalize_family(override.family)
        current = normalize_maintenance_type(override.current_maintenance)
        key = (family, current)
        if override.interval_km <= 0:
            raise ValueError("El kilometraje entre mantenimientos debe ser mayor que cero.")
        if key not in sequence:
            raise ValueError(
                f"No existe el tramo {current} para la familia {family} en el plan importado."
            )
        imported = sequence[key]
        expected_next = normalize_maintenance_type(override.next_maintenance)
        if imported.next_maintenance != expected_next:
            raise ValueError(
                f"El tramo {current} ya no conduce a {expected_next} para la familia {family}."
            )
        sequence[key] = SequenceRule(
            family=imported.family,
            current_maintenance=imported.current_maintenance,
            next_maintenance=imported.next_maintenance,
            interval_km=float(override.interval_km),
        )

    special_groups: dict[tuple[str, str], list[SpecialRule]] = {}
    for row in special_rows:
        if not is_active(row.get("ACTIVO")):
            continue
        family = normalize_family(row.get("FAMILIA"))
        base = normalize_maintenance_type(row.get("MP_BASE"))
        special = normalize_maintenance_type(row.get("MP_ESPECIAL"))
        if not family or not base or not special:
            continue
        rule = SpecialRule(
            family=family,
            base_maintenance=base,
            special_maintenance=special,
            milestone_km=float(parse_decimal(row.get("KM_HITO_ESPECIAL")) or 0),
            repetition_km=float(parse_decimal(row.get("MULTIPLO_REPETICION_KM")) or 0),
            tolerance_km=float(parse_decimal(row.get("TOLERANCIA_KM")) or 0),
        )
        special_groups.setdefault((family, base), []).append(rule)

    specials = {
        key: tuple(
            sorted(
                rules,
                key=lambda rule: maintenance_order(rule.special_maintenance) or 0,
                reverse=True,
            )
        )
        for key, rules in special_groups.items()
    }
    return PreventivePlan(sequence=sequence, specials=specials)


def resolve_special_maintenance(
    plan: PreventivePlan,
    family: str,
    base_maintenance: str,
    target_odometer_km: float,
) -> str:
    for rule in plan.specials.get((family, base_maintenance), ()):
        if rule.milestone_km <= 0:
            continue
        if rule.repetition_km > 0:
            occurrence = max(
                0,
                int(round((target_odometer_km - rule.milestone_km) / rule.repetition_km)),
            )
            nominal = rule.milestone_km + occurrence * rule.repetition_km
        else:
            nominal = rule.milestone_km
        if abs(target_odometer_km - nominal) <= rule.tolerance_km:
            return rule.special_maintenance
    return base_maintenance


def due_special_maintenance(
    plan: PreventivePlan,
    family: str,
    current_odometer_km: float,
    completed_through_odometer_km: float | None = None,
) -> DueSpecialMaintenance | None:
    """Return the latest due extraordinary milestone, independently of the MP cycle.

    An extraordinary execution is treated as a checkpoint: older milestones are not
    queued afterwards. When two rules share a target, the higher-numbered MP wins.
    """

    family_key = normalize_family(family)
    candidates: list[DueSpecialMaintenance] = []
    for (rule_family, _base), rules in plan.specials.items():
        if rule_family != family_key:
            continue
        for rule in rules:
            if rule.milestone_km <= 0:
                continue
            due_limit = current_odometer_km + max(0.0, rule.tolerance_km)
            if due_limit < rule.milestone_km:
                continue
            if rule.repetition_km > 0:
                occurrence = int((due_limit - rule.milestone_km) // rule.repetition_km)
                target = rule.milestone_km + occurrence * rule.repetition_km
            else:
                target = rule.milestone_km
            if (
                completed_through_odometer_km is not None
                and completed_through_odometer_km >= target - max(0.0, rule.tolerance_km)
            ):
                continue
            candidates.append(
                DueSpecialMaintenance(
                    maintenance_type=rule.special_maintenance,
                    target_odometer_km=target,
                    tolerance_km=max(0.0, rule.tolerance_km),
                )
            )
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda value: (
            value.target_odometer_km,
            maintenance_order(value.maintenance_type) or 0,
        ),
    )


def _odometer_at_event(
    event: MaintenanceEvent, daily_history: list[tuple[date, float]]
) -> float | None:
    if event.odometer_km is not None:
        return float(event.odometer_km)
    value = None
    for reading_date, total in daily_history:
        if reading_date > event.performed_on:
            break
        value = total
    return value


@dataclass(frozen=True, slots=True)
class _MaintenanceAnchor:
    index: int
    date: date
    odometer: float
    source: str


def _maintenance_anchor(
    event: MaintenanceEvent, daily_history: list[tuple[date, float]]
) -> _MaintenanceAnchor | None:
    index = bisect_right(daily_history, event.performed_on, key=lambda reading: reading[0]) - 1
    if event.source == "app" and event.odometer_km is not None:
        return _MaintenanceAnchor(
            index, event.performed_on, float(event.odometer_km), "Registrado en app"
        )
    if index < 0:
        return None
    reading_date, total = daily_history[index]
    gap_days = (event.performed_on - reading_date).days
    if event.source == "app":
        if gap_days:
            return None
        return _MaintenanceAnchor(index, reading_date, total, "Importado para la fecha del MP")
    return _MaintenanceAnchor(
        index, reading_date, total, "Exacta" if not gap_days else f"Anterior - {gap_days} dias"
    )


def _anchor_fields(anchor):
    return {
        "last_maintenance_odometer_km": anchor.odometer if anchor is not None else None,
        "odometer_anchor_date": anchor.date if anchor is not None else None,
        "odometer_anchor_source": anchor.source if anchor is not None else None,
    }


def overdue_special_progress(result):
    """Show travel since the last MP separately from a special's absolute due target."""
    if result.interval_km is not None or result.remaining_km is None or result.remaining_km >= 0:
        return None
    last = result.last_maintenance_odometer_km
    current = result.current_odometer_km
    return {
        "distance_since_last_mp_km": round(current - last) if last is not None else None,
    }


def _empty_status(
    *,
    padron: str,
    family: str,
    operational_status: str,
    current_odometer_km: float,
    last_odometer_date: date | None,
    last_maintenance_type: str = TEXT_NO_RECORD,
    last_maintenance_date: date | None = None,
    last_work_order: str | None = None,
    last_maintenance_source: str | None = None,
    next_maintenance_type: str = "",
    interval_km: float | None = None,
    base_state: str,
    issues: tuple[PreventiveIssue, ...],
) -> PreventiveStatus:
    return PreventiveStatus(
        padron=padron,
        family=family,
        operational_status=operational_status,
        current_odometer_km=current_odometer_km,
        last_odometer_date=last_odometer_date,
        last_maintenance_type=last_maintenance_type,
        last_maintenance_date=last_maintenance_date,
        last_work_order=last_work_order,
        last_maintenance_source=last_maintenance_source,
        last_maintenance_odometer_km=None,
        odometer_anchor_date=None,
        odometer_anchor_source=None,
        next_maintenance_type=next_maintenance_type,
        interval_km=interval_km,
        target_odometer_km=None,
        remaining_km=None,
        base_state=base_state,
        display_state=base_state,
        crossing_date=None,
        issues=issues,
    )


def _daily_odometer_history(readings):
    ordered = sorted(readings, key=lambda item: (item.reading_date, item.source_order))
    cumulative = 0.0
    daily_history = []
    for reading in ordered:
        cumulative += float(reading.distance_km)
        if daily_history and daily_history[-1][0] == reading.reading_date:
            daily_history[-1] = (reading.reading_date, cumulative)
        else:
            daily_history.append((reading.reading_date, cumulative))
    return daily_history


def _principal_maintenance_events(events):
    principal = []
    for event in events:
        maintenance = normalize_maintenance_type(event.maintenance_type)
        if maintenance != "MP0":
            principal.append(replace(event, maintenance_type=maintenance))
    return sorted(
        principal,
        key=lambda item: (item.performed_on, item.source == "app", item.source_order),
    )


def _last_maintenance_fields(event):
    if event is None:
        return {
            "last_maintenance_type": TEXT_NO_RECORD,
            "last_maintenance_date": None,
            "last_work_order": None,
            "last_maintenance_source": None,
        }
    return {
        "last_maintenance_type": event.maintenance_type,
        "last_maintenance_date": event.performed_on,
        "last_work_order": event.work_order,
        "last_maintenance_source": event.source,
    }


def _first_crossing(daily_history, target, default=None):
    return next((reading_date for reading_date, total in daily_history if total >= target), default)


def _vehicle_states(operational_status, base_state, display_state):
    if normalize_identifier(operational_status).upper() != STATUS_OPERATIVE:
        return "Inoperativo", "Inoperativo"
    return base_state, display_state


def _special_target_state(remaining, due, daily_history, last_odometer_date, cutoff_date):
    if remaining < -_DUE_TOLERANCE_KM:
        crossing = _first_crossing(daily_history, due.target_odometer_km)
        if crossing is None or crossing > cutoff_date:
            issue = PreventiveIssue(
                "CRUCE_MP_EXTRAORDINARIO_NO_LOCALIZADO",
                "El hito del MP extraordinario fue superado, pero su fecha de cruce no es válida.",
            )
            return "Revisar", "Revisar", crossing, remaining, (issue,)
        state = f"Vencido {due.maintenance_type}"
        return state, state, crossing, remaining, ()
    if abs(remaining) <= _DUE_TOLERANCE_KM:
        crossing = _first_crossing(daily_history, due.target_odometer_km, last_odometer_date)
        state = f"Corresponde {due.maintenance_type}"
        return state, state, crossing, 0.0, ()
    return "Al dia", f"Proximo {due.maintenance_type}", None, remaining, ()


def _special_anchor(event, remaining, daily_history, current_odometer):
    if event is None or not remaining < 0:
        return None
    anchor = _maintenance_anchor(event, daily_history)
    if (
        anchor is not None
        and 0 < anchor.odometer <= current_odometer
        and (event.performed_on - anchor.date).days <= 7
    ):
        return anchor
    return None


def _extraordinary_status(common, daily_history, due, latest_event, cutoff_date):
    current = common["current_odometer_km"]
    remaining = due.target_odometer_km - current
    base_state, display_state, crossing, remaining, issues = _special_target_state(
        remaining, due, daily_history, common["last_odometer_date"], cutoff_date
    )
    base_state, display_state = _vehicle_states(
        common["operational_status"], base_state, display_state
    )
    anchor = _special_anchor(latest_event, remaining, daily_history, current)
    return PreventiveStatus(
        **common,
        **_last_maintenance_fields(latest_event),
        **_anchor_fields(anchor),
        next_maintenance_type=due.maintenance_type,
        interval_km=None,
        target_odometer_km=due.target_odometer_km,
        remaining_km=remaining,
        base_state=base_state,
        display_state=display_state,
        crossing_date=crossing,
        issues=issues,
    )


def _ordinary_sequence_issues(event, sequence_rule, cutoff_date):
    issues = []
    last_maintenance, next_maintenance = event.maintenance_type, sequence_rule.next_maintenance
    last_order = maintenance_order(last_maintenance)
    next_order = maintenance_order(next_maintenance)
    if last_order is not None and next_order is not None and next_order > last_order + 1:
        missing_orders = ", ".join(str(value) for value in range(last_order + 1, next_order))
        issues.append(
            PreventiveIssue(
                "SECUENCIA_INCOMPLETA",
                "Secuencia del plan incompleta: "
                f"despues de {last_maintenance} sigue {next_maintenance}; "
                f"falta orden {missing_orders}.",
            )
        )
    if (cutoff_date - event.performed_on).days > 365:
        issues.append(
            PreventiveIssue(
                "MP_REGISTRO_ANTIGUO",
                "El ultimo MP registrado tiene mas de 365 dias; revisar vigencia del dato.",
            )
        )
    return issues


def _ordinary_anchor_issue(event, anchor, current_odometer):
    if anchor is None:
        return PreventiveIssue(
            "KM_ANCLA_NO_DISPONIBLE",
            (
                "Todavia no existe kilometraje importado para la fecha del ultimo MP."
                if event.source == "app"
                else "No existe kilometraje anterior o igual a la fecha del ultimo MP."
            ),
        )
    gap = (event.performed_on - anchor.date).days
    if event.source != "app" and gap > 7:
        return PreventiveIssue(
            "KM_ANCLA_DESACTUALIZADO",
            f"La lectura anterior al ultimo MP tiene {gap} dias de diferencia.",
        )
    if anchor.odometer <= 0 or current_odometer <= 0:
        return PreventiveIssue(
            "KM_INVALIDO",
            "El kilometraje del ultimo MP o el kilometraje actual no es positivo.",
        )
    if current_odometer < anchor.odometer:
        return PreventiveIssue(
            "KM_REGRESIVO",
            "El kilometraje actual es menor que el kilometraje registrado en el ultimo MP.",
        )
    return None


def _ordinary_target_state(common, daily_history, target, remaining, cutoff_date, issues):
    next_maintenance = common["next_maintenance_type"]
    if remaining < -_DUE_TOLERANCE_KM:
        crossing = _first_crossing(daily_history, target)
        if crossing is None:
            issues.append(
                PreventiveIssue(
                    "CRUCE_KM_NO_LOCALIZADO",
                    "El kilometraje objetivo fue superado, pero no se pudo "
                    "localizar la fecha de cruce.",
                )
            )
            return "Revisar", "Revisar", crossing, remaining
        if crossing > cutoff_date:
            issues.append(
                PreventiveIssue(
                    "CRUCE_POSTERIOR_CORTE",
                    "La fecha de cruce del MP es posterior a FECHA_CORTE.",
                )
            )
            return "Revisar", "Revisar", crossing, remaining
        state = f"Vencido {next_maintenance}"
        return state, state, crossing, remaining
    if abs(remaining) <= _DUE_TOLERANCE_KM:
        crossing = _first_crossing(daily_history, target, common["last_odometer_date"])
        state = f"Corresponde {next_maintenance}"
        return state, state, crossing, 0.0
    display = (
        f"Proximo {next_maintenance}"
        if remaining <= max(1000.0, common["interval_km"] * 0.2)
        else "Al dia"
    )
    return "Al dia", display, None, remaining


def _ordinary_status(common, daily_history, event, sequence_rule, cutoff_date):
    issues = _ordinary_sequence_issues(event, sequence_rule, cutoff_date)
    common = (
        common
        | _last_maintenance_fields(event)
        | {
            "next_maintenance_type": sequence_rule.next_maintenance,
            "interval_km": sequence_rule.interval_km,
        }
    )
    current = common["current_odometer_km"]
    anchor = _maintenance_anchor(event, daily_history)
    issue = _ordinary_anchor_issue(event, anchor, current)
    if issue is not None:
        empty = _empty_status(**common, base_state="Revisar", issues=(*issues, issue))
        return replace(empty, **_anchor_fields(anchor))

    target = anchor.odometer + sequence_rule.interval_km
    remaining = target - current
    base_state, display_state, crossing, remaining = _ordinary_target_state(
        common,
        islice(daily_history, anchor.index + 1, None),
        target,
        remaining,
        cutoff_date,
        issues,
    )
    base_state, display_state = _vehicle_states(
        common["operational_status"], base_state, display_state
    )
    return PreventiveStatus(
        **common,
        **_anchor_fields(anchor),
        target_odometer_km=target,
        remaining_km=remaining,
        base_state=base_state,
        display_state=display_state,
        crossing_date=crossing,
        issues=tuple(issues),
    )


def _status_without_ordinary_mp(common, latest_event):
    if latest_event is None:
        return _empty_status(
            **common,
            next_maintenance_type=TEXT_NO_RECORD,
            base_state=TEXT_NO_RECORD,
            issues=(PreventiveIssue("BUS_SIN_ULTIMO_MP", "No existe un ultimo MP registrado."),),
        )
    return _empty_status(
        **common,
        **_last_maintenance_fields(latest_event),
        base_state="Revisar",
        issues=(
            PreventiveIssue(
                "BUS_SIN_ULTIMO_MP_ORDINARIO",
                "Hay mantenimientos registrados, pero falta un MP ordinario "
                "para continuar el ciclo.",
            ),
        ),
    )


def _due_extraordinary(plan, events, family_key, current, daily_history):
    special_names = {
        rule.special_maintenance
        for (rule_family, _), rules in plan.specials.items()
        if rule_family == family_key
        for rule in rules
    }
    last_special = next(
        (event for event in reversed(events) if event.maintenance_type in special_names), None
    )
    checkpoint = _odometer_at_event(last_special, daily_history) if last_special else None
    return due_special_maintenance(plan, family_key, current, checkpoint)


def calculate_preventive_status(
    *,
    padron: str,
    family: str,
    operational_status: str,
    readings: list[OdometerReading],
    maintenance_events: list[MaintenanceEvent],
    plan: PreventivePlan,
    cutoff_date: date,
) -> PreventiveStatus:
    family_key = normalize_family(family)
    daily_history = _daily_odometer_history(readings)
    last_odometer_date, current = daily_history[-1] if daily_history else (None, 0.0)
    common = {
        "padron": normalize_identifier(padron),
        "family": family,
        "operational_status": operational_status,
        "current_odometer_km": current,
        "last_odometer_date": last_odometer_date,
    }
    family_rules = {
        mp: rule for (rule_family, mp), rule in plan.sequence.items() if rule_family == family_key
    }
    if not family_rules:
        return _empty_status(
            **common,
            next_maintenance_type=TEXT_NO_PLAN,
            base_state=TEXT_NO_PLAN,
            issues=(
                PreventiveIssue(
                    "FAMILIA_SIN_PLAN_MP", "No existe un plan preventivo activo para la familia."
                ),
            ),
        )

    principal_events = _principal_maintenance_events(maintenance_events)
    latest = principal_events[-1] if principal_events else None
    due = _due_extraordinary(plan, principal_events, family_key, current, daily_history)
    if due is not None:
        return _extraordinary_status(common, daily_history, due, latest, cutoff_date)

    ordinary = next(
        (event for event in reversed(principal_events) if event.maintenance_type in family_rules),
        None,
    )
    if ordinary is None:
        return _status_without_ordinary_mp(common, latest)
    rule = family_rules[ordinary.maintenance_type]
    return _ordinary_status(common, daily_history, ordinary, rule, cutoff_date)
