"""Detection rules for repeated ERP outputs and rolling kilometre quotas."""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from math import isfinite
from statistics import median

from allin_core.analysis import AnalysisMovement
from allin_core.erp_events import resolve_historical_event_condition
from allin_core.identifiers import normalize_identifier
from allin_core.liquid_consumption import gallon_factor
from allin_core.preventive_status import normalize_family

REPEATED_OUTPUTS_RULES_VERSION = "repeated-outputs-v5"
REPEATED_OUTPUT_SEVERITY_ORDER = ("critical", "high", "medium", "review")
NORMAL_WINDOW_DAYS = 20
MIN_MEDIAN_EVENTS = 10
LIQUID_WINDOW_KM = 15_000
LIQUID_TOLERANCE_PERCENT = 20.0


@dataclass(frozen=True)
class OutputQuotaPolicy:
    component: str
    family: str
    policy_type: str
    unit: str
    quota_quantity: float | None
    window_km: float
    tolerance_percent: float = 0.0
    minimum_samples: int = MIN_MEDIAN_EVENTS
    version: int | None = None
    convert_volume_units: bool = False

    @property
    def effective_limit(self) -> float | None:
        if self.quota_quantity is None:
            return None
        if self.policy_type == "installed_units":
            return self.quota_quantity
        return self.quota_quantity * (1 + self.tolerance_percent / 100)


@dataclass(frozen=True)
class RepeatedOutputEvent:
    movement_date: date
    work_order: str
    padron: str
    family: str
    component: str
    system: str
    codes: tuple[str, ...]
    descriptions: tuple[str, ...]
    quantity: float | None
    unit: str
    odometer_km: float | None
    frequency_km: float | None
    condition: str
    code_frequencies: tuple[tuple[str, float | None], ...] = ()

    @property
    def key(self) -> str:
        return "|".join(
            (
                self.movement_date.isoformat(),
                self.work_order,
                self.padron,
                self.component,
                self.system,
            )
        )


@dataclass
class RepeatedOutputCase:
    case_key: str
    case_type: str
    reason_code: str
    severity: str
    padron: str
    family: str
    component: str
    system: str
    start_date: date
    end_date: date
    start_km: float | None
    end_km: float | None
    quantity_total: float | None
    unit: str
    event_count: int
    codes: tuple[str, ...]
    median_quantity: float | None = None
    median_scope: str = ""
    median_sample_count: int = 0
    days_between: int | None = None
    km_between: float | None = None
    frequency_km: float | None = None
    life_percent: float | None = None
    quota_quantity: float | None = None
    tolerance_percent: float | None = None
    effective_limit: float | None = None
    window_km: float | None = None
    excess_quantity: float | None = None
    usage_percent: float | None = None
    incomplete: bool = False
    issues: list[str] = field(default_factory=list)
    events: list[RepeatedOutputEvent] = field(default_factory=list)


def _normalized(value: str) -> str:
    return normalize_identifier(value).upper()


def _consolidate(movements: list[AnalysisMovement]) -> list[RepeatedOutputEvent]:
    grouped: dict[tuple[date, str, str, str, str], list[AnalysisMovement]] = defaultdict(list)
    for movement in movements:
        if not movement.component:
            continue
        grouped[
            (
                movement.movement_date,
                movement.work_order,
                movement.padron,
                _normalized(movement.component),
                _normalized(movement.system),
            )
        ].append(movement)
    events: list[RepeatedOutputEvent] = []
    for rows in grouped.values():
        first = rows[0]
        units = {_normalized(row.unit) for row in rows if _normalized(row.unit)}
        frequencies = {
            row.frequency_km for row in rows if row.frequency_km and row.frequency_km > 0
        }
        condition, _ = resolve_historical_event_condition([{"code": row.code} for row in rows])
        quantity = sum(row.quantity for row in rows) if len(units) == 1 else None
        code_frequencies = {}
        for row in rows:
            code = _normalized(row.code)
            if code:
                code_frequencies.setdefault(code, set()).add(
                    row.frequency_km if row.frequency_km and row.frequency_km > 0 else None
                )
        events.append(
            RepeatedOutputEvent(
                movement_date=first.movement_date,
                work_order=first.work_order,
                padron=first.padron,
                family=normalize_family(first.family),
                component=_normalized(first.component),
                system=_normalized(first.system),
                codes=tuple(
                    sorted({_normalized(row.code) for row in rows if _normalized(row.code)})
                ),
                descriptions=tuple(
                    sorted(
                        {
                            normalize_identifier(row.description)
                            for row in rows
                            if normalize_identifier(row.description)
                        }
                    )
                ),
                quantity=quantity,
                unit=next(iter(units)) if len(units) == 1 else "",
                odometer_km=first.odometer_km,
                frequency_km=next(iter(frequencies)) if len(frequencies) == 1 else None,
                condition=condition.upper(),
                code_frequencies=tuple(
                    (code, next(iter(values)) if len(values) == 1 else None)
                    for code, values in sorted(code_frequencies.items())
                ),
            )
        )
    return sorted(
        events,
        key=lambda item: (
            item.padron,
            item.component,
            item.system,
            item.movement_date,
            item.work_order,
        ),
    )


def _quality_case(
    event: RepeatedOutputEvent, case_type: str, reason: str, issue: str
) -> RepeatedOutputCase:
    return RepeatedOutputCase(
        case_key=f"{case_type}|{event.key}",
        case_type=case_type,
        reason_code=reason,
        severity="review",
        padron=event.padron,
        family=event.family,
        component=event.component,
        system=event.system,
        start_date=event.movement_date,
        end_date=event.movement_date,
        start_km=event.odometer_km,
        end_km=event.odometer_km,
        quantity_total=event.quantity,
        unit=event.unit,
        event_count=1,
        codes=event.codes,
        incomplete=True,
        issues=[issue],
        events=[event],
    )


def _severity(life_percent: float | None) -> str:
    if life_percent is None or life_percent >= 75:
        return "review"
    if life_percent < 20:
        return "critical"
    if life_percent < 40:
        return "high"
    return "medium"


def _fixed_quota_cases(
    events: list[RepeatedOutputEvent], policy: OutputQuotaPolicy
) -> list[RepeatedOutputCase]:
    if policy.quota_quantity is None:
        raise ValueError("Los cupos de unidades instaladas requieren una cantidad positiva.")
    cases: list[RepeatedOutputCase] = []
    by_vehicle: dict[tuple[str, str], list[RepeatedOutputEvent]] = defaultdict(list)
    for event in events:
        by_vehicle[(event.padron, event.component)].append(event)
    for vehicle_events in by_vehicle.values():
        vehicle_events.sort(key=lambda item: (item.movement_date, item.work_order))
        active: RepeatedOutputCase | None = None
        previous_valid: RepeatedOutputEvent | None = None
        for current in vehicle_events:
            window_km = current.frequency_km or policy.window_km
            if current.odometer_km is None or current.odometer_km <= 0 or window_km <= 0:
                cases.append(
                    _quality_case(
                        current,
                        "REVIEW",
                        "MISSING_ODOMETER",
                        "Falta kilometraje o frecuencia para evaluar el cupo.",
                    )
                )
                active = None
                previous_valid = None
                continue
            window = [
                item
                for item in vehicle_events
                if item.odometer_km is not None
                and 0 <= current.odometer_km - item.odometer_km < window_km
                and (item.movement_date, item.work_order)
                <= (current.movement_date, current.work_order)
            ]
            valid = [
                item
                for item in window
                if item.unit == _normalized(policy.unit) and item.quantity is not None
            ]
            invalid = [item for item in window if item not in valid]
            total = sum(item.quantity or 0 for item in valid)
            exceeded = total > policy.quota_quantity
            if exceeded:
                all_events = {item.key: item for item in (active.events if active else [])}
                all_events.update({item.key: item for item in window})
                if active is None:
                    active = RepeatedOutputCase(
                        case_key=f"QUOTA|{policy.policy_type}|{current.key}",
                        case_type="QUOTA_EXCEEDED",
                        reason_code="INSTALLED_UNIT_QUOTA_EXCEEDED",
                        severity="high",
                        padron=current.padron,
                        family=current.family,
                        component=current.component,
                        system=current.system,
                        start_date=current.movement_date,
                        end_date=current.movement_date,
                        start_km=current.odometer_km,
                        end_km=current.odometer_km,
                        quantity_total=total,
                        unit=_normalized(policy.unit),
                        event_count=len(all_events),
                        codes=tuple(
                            sorted({code for item in all_events.values() for code in item.codes})
                        ),
                        quota_quantity=policy.quota_quantity,
                        tolerance_percent=0,
                        effective_limit=policy.quota_quantity,
                        window_km=window_km,
                        excess_quantity=total - policy.quota_quantity,
                        usage_percent=(total / policy.quota_quantity * 100),
                        incomplete=bool(invalid),
                        issues=(
                            [
                                "Hay salidas sin kilometraje, cantidad o con otra "
                                "unidad dentro de la ventana."
                            ]
                            if invalid
                            else []
                        ),
                        events=list(all_events.values()),
                    )
                    cases.append(active)
                else:
                    active.end_date = current.movement_date
                    active.end_km = current.odometer_km
                    active.quantity_total = total
                    active.event_count = len(all_events)
                    active.codes = tuple(
                        sorted({code for item in all_events.values() for code in item.codes})
                    )
                    active.excess_quantity = total - policy.quota_quantity
                    active.usage_percent = total / policy.quota_quantity * 100
                    active.incomplete = active.incomplete or bool(invalid)
                    active.events = list(all_events.values())
            else:
                active = None
                if invalid:
                    review = _quality_case(
                        current,
                        "REVIEW",
                        "QUOTA_NOT_EVALUABLE",
                        "El cupo no puede declararse normal porque hay cantidades "
                        "o unidades no comparables.",
                    )
                    review.events = window
                    review.event_count = len(window)
                    review.quantity_total = total
                    review.quota_quantity = policy.quota_quantity
                    review.tolerance_percent = 0
                    review.effective_limit = policy.quota_quantity
                    review.window_km = window_km
                    cases.append(review)
                elif (
                    previous_valid is not None
                    and (current.movement_date - previous_valid.movement_date).days <= 20
                    and current.odometer_km >= previous_valid.odometer_km
                    and current.unit == _normalized(policy.unit)
                    and current.quantity is not None
                ):
                    previous = previous_valid
                    cases.append(
                        RepeatedOutputCase(
                            case_key=f"CLOSE|{previous.key}|{current.key}",
                            case_type="CLOSE_OUTPUT",
                            reason_code="INSTALLED_UNITS_WITHIN_20_DAYS",
                            severity="review",
                            padron=current.padron,
                            family=current.family,
                            component=current.component,
                            system=current.system,
                            start_date=previous.movement_date,
                            end_date=current.movement_date,
                            start_km=previous.odometer_km,
                            end_km=current.odometer_km,
                            quantity_total=previous.quantity + current.quantity,
                            unit=current.unit,
                            event_count=2,
                            codes=tuple(sorted(set(previous.codes + current.codes))),
                            days_between=(current.movement_date - previous.movement_date).days,
                            km_between=current.odometer_km - previous.odometer_km,
                            quota_quantity=policy.quota_quantity,
                            tolerance_percent=0,
                            effective_limit=policy.quota_quantity,
                            window_km=window_km,
                            events=[previous, current],
                        )
                    )
            previous_valid = (
                current
                if current.unit == _normalized(policy.unit) and current.quantity is not None
                else None
            )
    return cases


class _LiquidWindows:
    def __init__(self, events, quantities, window_km):
        self.events = events
        self.quantities = quantities
        self.window_km = window_km
        points = sorted(
            (event.odometer_km, ordinal)
            for ordinal, event in enumerate(events)
            if event.odometer_km is not None and isfinite(event.odometer_km)
        )
        self.km = [point[0] for point in points]
        self.ordinals = [point[1] for point in points]

    def at(self, current):
        """Retain chronological evidence and the strict lower kilometre boundary."""
        valid, invalid = [], []
        current_km = current.odometer_km
        if current_km is None or not isfinite(current_km) or not self.window_km > 0:
            return valid, invalid
        end = bisect_right(self.km, current_km)
        # Compare differences directly to preserve the floating-point boundary.
        start = bisect_right(self.km, -self.window_km, hi=end, key=lambda km: km - current_km)
        cutoff = current.movement_date, current.work_order
        for ordinal in sorted(self.ordinals[start:end]):
            item = self.events[ordinal]
            if (item.movement_date, item.work_order) <= cutoff:
                if id(item) in self.quantities:
                    valid.append(item)
                else:
                    invalid.append(item)
        return valid, invalid


class _LiquidFleet:
    def __init__(self, fleet_events, unit, window_km, convert_volume_units):
        self.timeline = sorted(
            fleet_events, key=lambda item: (item.movement_date, item.work_order, item.padron)
        )
        target_factor = gallon_factor(unit) if convert_volume_units else None
        factors = {unit: 1.0}
        if target_factor is not None:
            for source_unit in {event.unit for event in fleet_events} - {unit}:
                source_factor = gallon_factor(source_unit)
                if source_factor is not None:
                    factors[source_unit] = float(source_factor / target_factor)
        # Keep source events intact for evidence and convert each volume only once.
        self.quantities = {
            id(event): event.quantity * factors[event.unit]
            for event in fleet_events
            if event.quantity is not None and event.unit in factors
        }
        by_vehicle = defaultdict(list)
        for event in fleet_events:
            by_vehicle[event.padron].append(event)
        self.windows = {}
        self.totals = {}
        for padron, events in by_vehicle.items():
            events.sort(key=lambda item: (item.movement_date, item.work_order))
            windows = _LiquidWindows(events, self.quantities, window_km)
            self.windows[padron] = windows
            for event in events:
                if (
                    event.odometer_km is None
                    or event.odometer_km <= 0
                    or id(event) not in self.quantities
                ):
                    continue
                valid, _ = windows.at(event)
                self.totals[event.key] = sum(self.quantities[id(item)] for item in valid)


def _liquid_cases(
    events: list[RepeatedOutputEvent],
    policy: OutputQuotaPolicy,
    fleet: _LiquidFleet,
) -> list[RepeatedOutputCase]:
    """Compare each OT with one prior rolling total per other valid bus."""
    cases: list[RepeatedOutputCase] = []
    by_vehicle: dict[tuple[str, str], list[RepeatedOutputEvent]] = defaultdict(list)
    for event in events:
        by_vehicle[(event.padron, event.component)].append(event)
    for vehicle_events in by_vehicle.values():
        vehicle_events.sort(key=lambda item: (item.movement_date, item.work_order))

    references: dict[str, tuple[float | None, str, int]] = {}
    latest_by_bus: dict[str, tuple[str, float]] = {}
    selected_keys = {event.key for event in events}
    for current in fleet.timeline:
        if current.key not in fleet.totals:
            continue
        if current.key in selected_keys:
            peers = [
                (family, value)
                for padron, (family, value) in latest_by_bus.items()
                if padron != current.padron
            ]
            family_values = [value for family, value in peers if family == current.family]
            if len(family_values) >= policy.minimum_samples:
                references[current.key] = (
                    float(median(family_values)),
                    "family",
                    len(family_values),
                )
            elif len(peers) >= policy.minimum_samples:
                references[current.key] = (
                    float(median(value for _, value in peers)),
                    "fleet",
                    len(peers),
                )
            else:
                references[current.key] = (None, "", len(peers))
        latest_by_bus[current.padron] = (current.family, fleet.totals[current.key])

    unit = _normalized(policy.unit)
    for (padron, _), vehicle_events in by_vehicle.items():
        windows = fleet.windows[padron]
        if windows.events != vehicle_events:
            windows = _LiquidWindows(vehicle_events, fleet.quantities, policy.window_km)
        for current in vehicle_events:
            if current.odometer_km is None or current.odometer_km <= 0:
                cases.append(
                    _quality_case(
                        current,
                        "REVIEW",
                        "MISSING_ODOMETER",
                        "Falta kilometraje para evaluar el consumo de líquido.",
                    )
                )
                continue
            if id(current) not in fleet.quantities:
                cases.append(
                    _quality_case(
                        current,
                        "REVIEW",
                        "LIQUID_UNIT_NOT_COMPARABLE",
                        "Falta cantidad o la unidad no coincide con la configurada "
                        "para el líquido.",
                    )
                )
                continue
            valid, invalid = windows.at(current)
            total = fleet.totals[current.key]
            usual, scope, sample_count = references[current.key]
            effective_limit = (
                usual * (1 + policy.tolerance_percent / 100) if usual is not None else None
            )
            if usual is None or effective_limit is None:
                review = _quality_case(
                    current,
                    "REVIEW",
                    "LIQUID_HISTORY_INSUFFICIENT",
                    f"No hay {policy.minimum_samples} acumulados comparables para una "
                    "referencia familiar confiable.",
                )
                review.events = valid
                review.event_count = len(valid)
                review.quantity_total = total
                review.unit = unit
                review.window_km = policy.window_km
                review.tolerance_percent = policy.tolerance_percent
                review.median_scope = scope
                review.median_sample_count = sample_count
                cases.append(review)
                continue

            exceeded = total >= effective_limit
            if exceeded:
                all_events = {item.key: item for item in valid}
                cases.append(
                    RepeatedOutputCase(
                        case_key=f"LIQUID|{current.key}",
                        case_type="LIQUID_OVERUSE",
                        reason_code="LIQUID_ABOVE_FAMILY_MEDIAN",
                        severity="review",
                        padron=current.padron,
                        family=current.family,
                        component=current.component,
                        system=current.system,
                        start_date=current.movement_date,
                        end_date=current.movement_date,
                        start_km=current.odometer_km,
                        end_km=current.odometer_km,
                        quantity_total=total,
                        unit=unit,
                        event_count=len(all_events),
                        codes=tuple(
                            sorted({code for item in all_events.values() for code in item.codes})
                        ),
                        median_quantity=usual,
                        median_scope=scope,
                        median_sample_count=sample_count,
                        tolerance_percent=policy.tolerance_percent,
                        effective_limit=effective_limit,
                        window_km=policy.window_km,
                        excess_quantity=total - effective_limit,
                        usage_percent=total / effective_limit * 100 if effective_limit else None,
                        incomplete=bool(invalid),
                        issues=(
                            [
                                "Hay salidas con cantidad o unidad no comparable "
                                "dentro de la ventana."
                            ]
                            if invalid
                            else []
                        ),
                        events=list(all_events.values()),
                    )
                )
            else:
                if invalid:
                    review = _quality_case(
                        current,
                        "REVIEW",
                        "LIQUID_NOT_EVALUABLE",
                        "El consumo no puede declararse normal porque hay cantidades "
                        "o unidades no comparables.",
                    )
                    review.events = valid + invalid
                    review.event_count = len(review.events)
                    review.quantity_total = total
                    review.unit = unit
                    review.median_quantity = usual
                    review.median_scope = scope
                    review.median_sample_count = sample_count
                    review.tolerance_percent = policy.tolerance_percent
                    review.effective_limit = effective_limit
                    review.window_km = policy.window_km
                    cases.append(review)
    return cases


def build_repeated_output_cases(
    movements: list[AnalysisMovement],
    quota_policies: list[OutputQuotaPolicy] | tuple[OutputQuotaPolicy, ...] = (),
    *,
    normal_window_days: int = NORMAL_WINDOW_DAYS,
) -> list[RepeatedOutputCase]:
    """Apply each component family's policy to net, consolidated ERP events."""
    events = _consolidate(movements)
    policies = {
        (normalize_family(policy.family), _normalized(policy.component)): policy
        for policy in quota_policies
    }
    cases: list[RepeatedOutputCase] = []
    ordinary: list[RepeatedOutputEvent] = []
    quota_events: dict[tuple[str, str], list[RepeatedOutputEvent]] = defaultdict(list)
    for event in events:
        policy_key = (event.family, event.component)
        if policy_key in policies:
            quota_events[policy_key].append(event)
        elif event.condition == "NO RESUELTA":
            cases.append(
                _quality_case(
                    event,
                    "CONDITION_UNRESOLVED",
                    "CONDITION_UNRESOLVED",
                    "El código no permite identificar la condición del repuesto.",
                )
            )
        else:
            ordinary.append(event)

    liquid_fleets = {}
    for key, selected in quota_events.items():
        policy = policies[key]
        if policy.policy_type == "liquid":
            unit = _normalized(policy.unit)
            fleet_key = key[1], unit, policy.window_km, policy.convert_volume_units
            if fleet_key not in liquid_fleets:
                fleet_events = [
                    event
                    for other_key, other_events in quota_events.items()
                    if policies[other_key].policy_type == "liquid"
                    and other_key[1] == key[1]
                    and _normalized(policies[other_key].unit) == unit
                    and policies[other_key].convert_volume_units == policy.convert_volume_units
                    for event in other_events
                ]
                liquid_fleets[fleet_key] = _LiquidFleet(
                    fleet_events, unit, policy.window_km, policy.convert_volume_units
                )
            cases.extend(_liquid_cases(selected, policy, liquid_fleets[fleet_key]))
        else:
            cases.extend(_fixed_quota_cases(selected, policy))

    by_component: dict[tuple[str, str, str], list[RepeatedOutputEvent]] = defaultdict(list)
    for event in ordinary:
        by_component[(event.padron, event.component, event.system)].append(event)
    for component_events in by_component.values():
        component_events.sort(key=lambda item: (item.movement_date, item.work_order))
        for previous, current in zip(component_events, component_events[1:], strict=False):
            days = (current.movement_date - previous.movement_date).days
            by_days = 0 <= days <= normal_window_days
            km_between = (
                current.odometer_km - previous.odometer_km
                if previous.odometer_km is not None
                and previous.odometer_km > 0
                and current.odometer_km is not None
                and current.odometer_km > 0
                and current.odometer_km >= previous.odometer_km
                else None
            )
            for code, frequency in previous.code_frequencies:
                life = (
                    km_between / frequency * 100
                    if km_between is not None and frequency is not None and frequency > 0
                    else None
                )
                by_life = life is not None and life < 75
                if not by_days and not by_life:
                    continue
                comparable = (
                    previous.unit != ""
                    and previous.unit == current.unit
                    and previous.quantity is not None
                    and current.quantity is not None
                )
                cases.append(
                    RepeatedOutputCase(
                        case_key=f"REPEATED|{code}|{previous.key}|{current.key}",
                        case_type="REPEATED",
                        reason_code=("BEFORE_75_PERCENT" if by_life else "WITHIN_20_DAYS"),
                        severity=_severity(life) if by_life else "review",
                        padron=current.padron,
                        family=current.family,
                        component=current.component,
                        system=current.system,
                        start_date=previous.movement_date,
                        end_date=current.movement_date,
                        start_km=previous.odometer_km,
                        end_km=current.odometer_km,
                        quantity_total=(
                            previous.quantity + current.quantity if comparable else None
                        ),
                        unit=current.unit if comparable else "",
                        event_count=2,
                        codes=(code,),
                        days_between=days,
                        km_between=km_between,
                        frequency_km=frequency,
                        life_percent=life,
                        incomplete=life is None,
                        issues=(
                            ["No se pudo calcular la vida por falta de kilometraje o frecuencia."]
                            if life is None
                            else []
                        ),
                        events=[previous, current],
                    )
                )
    return sorted(
        cases, key=lambda item: (item.end_date, item.padron, item.component), reverse=True
    )
