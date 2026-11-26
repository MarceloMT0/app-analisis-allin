"""Calendar-period liquid output rates; independent from replacement intervals.

Inputs are immutable daily facts from a published calculation. Missing days add
zero distance to consumption comparisons. Raw facts retain ERP units; the
comparison adapter combines recognized gallons and liters as US liquid gallons.
"""

from __future__ import annotations

import calendar
import math
import unicodedata
from array import array
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from statistics import fmean, median

from allin_contracts.liquid_consumption import WINDOW_VERSION as WINDOW_VERSION

from allin_core import erp_events as erp
from allin_core.component_tracking import historical_master_rows
from allin_core.sites import site_key

VERSION = "liquid-consumption-v5-zero-without-outputs"
RATE_DISTANCE_KM = 15000
FAMILY_MINIMUM_COMPARABLE = 4
VOLUME_VERSION = "liquid-volume-us-gallon-v1"
LITERS_PER_GALLON = Decimal("3.785411784")


def gallon_factor(unit: str) -> Decimal | None:
    """Explicit aliases only. No packaging/quantity is inferred from description."""
    key = "".join(
        c
        for c in unicodedata.normalize("NFKD", unit.upper())
        if not unicodedata.combining(c) and c not in " .\t\r\n"
    ).upper()
    if key in {"GLN", "GLNS", "GAL", "GALS", "GALON", "GALONES", "GALLON", "GALLONS"}:
        return Decimal(1)
    if key in {
        "L",
        "LT",
        "LTS",
        "LTR",
        "LTRS",
        "LIT",
        "LITS",
        "LITRO",
        "LITROS",
        "LITER",
        "LITERS",
        "LITRE",
        "LITRES",
    }:
        return Decimal(1) / LITERS_PER_GALLON
    return None


def gallons(quantity, unit: str) -> float | None:
    factor = gallon_factor(unit)
    if factor is None:
        return None
    return float(Decimal(str(quantity)) * factor)


def gallon_totals(vehicles, totals, quantities, known_evidence):
    """Convert unit-grouped prepared facts before computing rates or peer medians.

    Distance is already grouped once per bus, never once for each volume unit.
    The adapter passes a confirmed evidence subtotal for uncertain daily buckets.
    """
    for vehicle in vehicles:
        totals.setdefault(vehicle["padron"], {})
        totals[vehicle["padron"]].update(quantity=0.0, quantity_incomplete=0)
        if not any(gallon_factor(u) is not None for u in vehicle["units"]):
            totals[vehicle["padron"]]["quantity_incomplete"] = 1
    for padron, unit, amount, incomplete in quantities:
        target = totals.setdefault(padron, {"quantity": 0.0, "quantity_incomplete": 0})
        converted = gallons(amount, unit)
        if incomplete or converted is None:
            target["quantity_incomplete"] = 1
        if converted is not None:
            target["quantity"] += converted
    for padron, rows in known_evidence.items():
        totals[padron]["quantity"] = math.fsum(
            converted
            for unit, quantity in rows
            if (converted := gallons(quantity, unit)) is not None
        )
    return totals


@dataclass(frozen=True)
class LiquidVehicle:
    padron: str
    family: str
    minimum_peers: int = 10


@dataclass(frozen=True)
class DailyDistance:
    padron: str
    day: date
    distance_km: float


@dataclass(frozen=True)
class DailyQuantity:
    padron: str
    day: date
    unit: str
    quantity: float
    issue: str = ""


def normalized_unit(value: str) -> str:
    return " ".join(value.upper().split())


def _unique_mode(counts: Counter[str]) -> str:
    leading = counts.most_common(2)
    if not leading or (len(leading) == 2 and leading[0][1] == leading[1][1]):
        return ""
    return leading[0][0]


def bounded_period_start(end: date, days: int) -> date:
    """Calculate the inclusive start of a window without leaving the calendar."""
    return date.fromordinal(max(date.min.toordinal(), end.toordinal() - (days - 1)))


def period_start(end: date, days: int) -> date:
    if not 1 <= days <= 365:
        raise ValueError("El periodo debe tener entre 1 y 365 días.")
    return bounded_period_start(end, days)


def month_periods(end: date, months: int = 6) -> list[tuple[date, date]]:
    if months not in (3, 6, 12):
        raise ValueError("El histórico admite 3, 6 o 12 meses.")
    result = []
    ordinal = end.year * 12 + end.month - 1
    first = max(date.min.year * 12, ordinal - months + 1)
    for period in range(first, ordinal + 1):
        year, month0 = divmod(period, 12)
        month = month0 + 1
        result.append(
            (date(year, month, 1), min(end, date(year, month, calendar.monthrange(year, month)[1])))
        )
    return result


def _reference(values: list[float], minimum: int, statistic="median") -> dict:
    return {
        "value": float((fmean if statistic == "mean" else median)(values))
        if len(values) >= minimum
        else None,
        "sample_count": len(values),
        "minimum_samples": minimum,
    }


def _difference(value: float | None, reference: dict) -> float | None:
    usual = reference["value"]
    return (value / usual - 1) * 100 if value is not None and usual and usual > 0 else None


def _daily_liquid_volumes(quantities):
    amounts = defaultdict(list)
    uncertain = set()
    for bus, day, unit, quantity, issue in quantities:
        amount = gallons(quantity, unit)
        if issue or amount is None:
            uncertain.add((bus, day))
        else:
            amounts[bus, day].append(amount)
    daily = defaultdict(dict)
    for (bus, day), parts in amounts.items():
        daily[bus][day] = math.fsum(parts)
    for bus, day in uncertain:
        daily[bus][day] = None
    return daily


def _recent_volumes(vehicles, quantities):
    unavailable = {v["padron"] for v in vehicles if not any(gallon_factor(u) for u in v["units"])}
    daily = _daily_liquid_volumes(quantities)
    totals = {}
    for vehicle in vehicles:
        bus = vehicle["padron"]
        values = daily[bus].values()
        totals[bus] = None if bus in unavailable or None in values else math.fsum(values)
    return daily, totals, unavailable


def rank_recent_outputs(vehicles, quantities):
    _, totals, _ = _recent_volumes(vehicles, quantities)
    ordered = sorted(
        vehicles,
        key=lambda v: (totals[v["padron"]] is None, -(totals[v["padron"]] or 0), v["padron"]),
    )
    return [
        {
            "padron": v["padron"],
            "family": v["family"],
            "quantity": totals[v["padron"]],
            "rank": position if totals[v["padron"]] is not None else None,
        }
        for position, v in enumerate(ordered, start=1)
    ]


def evaluate_recent_outputs(vehicles, padron, quantities, distances, start, end):
    """Compare calendar volumes from daily facts, including days with zero outputs."""
    vehicle = next(v for v in vehicles if v["padron"] == padron)
    peers = [v["padron"] for v in vehicles if v["padron"] != padron]
    family = {v["padron"] for v in vehicles if v["family"] == vehicle["family"]}
    amounts, totals, unavailable = _recent_volumes(vehicles, quantities)

    def compare(values, distance):
        value = values[padron]
        eligible = [p for p in peers if values[p] is not None]
        return {
            "quantity": value,
            "family_quantity": _reference(
                [values[p] for p in eligible if p in family],
                FAMILY_MINIMUM_COMPARABLE - int(value is not None),
                "mean",
            ),
            "fleet_quantity": _reference(
                [values[p] for p in eligible], max(1, vehicle["minimum_peers"]), "mean"
            ),
            "distance_km": distance,
        }

    daily = []
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        values = {p: None if p in unavailable else amounts[p].get(day, 0.0) for p in totals}
        daily.append({"day": day, **compare(values, distances.get(day, 0.0))})
    daily_km = [item["distance_km"] for item in daily]
    return {
        "padron": padron,
        "family": vehicle["family"],
        "date_from": start,
        "date_to": end,
        "total": compare(totals, None if None in daily_km else math.fsum(daily_km)),
        "items": daily,
    }


def _distance_for_period(readings, issues):
    valid_km = [row.distance_km for row in readings if math.isfinite(row.distance_km)]
    if len(valid_km) != len(readings) or any(value < 0 for value in valid_km):
        issues.add("Kilometraje inválido")
    distance = math.fsum(valid_km)
    if distance <= 0:
        issues.add("Sin recorrido positivo")
    return distance


def _quantity_for_period(outputs, issues):
    known = []
    for output, known_unit in outputs:
        if output.issue or not known_unit:
            issues.add(output.issue or "Unidad no informada")
        if not math.isfinite(output.quantity) or output.quantity < 0:
            issues.add("Cantidad inválida")
        elif known_unit and not output.issue:
            known.append(output.quantity)
    return math.fsum(known)


def _period_liquid_row(vehicle, selected_unit, readings, outputs, covered):
    issues = set()
    if not covered:
        issues.add("Fuera de cobertura de las fuentes")
    distance = _distance_for_period(readings, issues)
    quantity = _quantity_for_period(outputs, issues)
    return {
        "padron": vehicle.padron,
        "family": vehicle.family,
        "quantity": quantity,
        "distance_km": distance,
        "unit": selected_unit,
        "rate_per_15000_km": quantity / distance * RATE_DISTANCE_KM if not issues else None,
        "minimum_peers": max(1, vehicle.minimum_peers),
        "issues": sorted(issues),
        "status": "review" if issues else "comparable",
    }


def _period_liquid_outputs(quantities, start, end, selected_unit):
    by_bus = defaultdict(list)
    for row in quantities:
        if start <= row.day <= end:
            unit = normalized_unit(row.unit)
            if unit in (selected_unit, ""):
                by_bus[row.padron].append((row, bool(unit)))
    return by_bus


def evaluate_period(
    vehicles: list[LiquidVehicle],
    distances: list[DailyDistance],
    quantities: list[DailyQuantity],
    *,
    start: date,
    end: date,
    coverage_start: date,
    coverage_end: date,
    unit: str,
) -> list[dict]:
    """Evaluate all eligible buses before any display filtering or pagination.

    Multiple legitimate distance rows in a day are additive, like the existing
    odometer calculation. A missing day contributes zero to the period distance.
    Unknown units contaminate every unit comparison for that bus/period; a
    different *known* unit simply belongs to a different comparison.
    """
    days = (end - start).days + 1
    if not 1 <= days <= 365:
        raise ValueError("El periodo debe tener entre 1 y 365 días.")
    selected_unit = normalized_unit(unit)
    if not selected_unit:
        raise ValueError("Selecciona una unidad.")
    by_bus_km = defaultdict(list)
    for row in distances:
        if start <= row.day <= end:
            by_bus_km[row.padron].append(row)
    by_bus_qty = _period_liquid_outputs(quantities, start, end, selected_unit)
    covered = coverage_start <= start and end <= coverage_end
    result = [
        _period_liquid_row(
            vehicle, selected_unit, by_bus_km[vehicle.padron], by_bus_qty[vehicle.padron], covered
        )
        for vehicle in vehicles
    ]
    return compare_rows(result)


def _write_peer_reference(row, peers, scope, minimum, statistic):
    for metric, field in (("rate", "rate_per_15000_km"), ("quantity", "quantity")):
        row[f"{scope}_{metric}"] = _reference([p[field] for p in peers], minimum, statistic)
    row[f"{scope}_difference_percent"] = _difference(row["rate_per_15000_km"], row[f"{scope}_rate"])


def _compare_liquid_peers(row, comparable, minimum_family_size, statistic):
    peers = [p for p in comparable if p["padron"] != row["padron"]]
    family = [p for p in peers if p["family"] == row["family"]]
    minimum = row["minimum_peers"]
    family_minimum = (
        minimum_family_size - int(row["status"] == "comparable")
        if minimum_family_size is not None
        else minimum
    )
    _write_peer_reference(row, family, "family", family_minimum, statistic)
    _write_peer_reference(row, peers, "fleet", minimum, statistic)


def compare_rows(result, statistic="median", *, minimum_family_size=None):
    comparable = [r for r in result if r["status"] == "comparable"]
    for row in result:
        _compare_liquid_peers(row, comparable, minimum_family_size, statistic)
    result.sort(
        key=lambda r: (
            r["status"] != "comparable",
            -(r["rate_per_15000_km"] or 0),
            -r["quantity"],
            r["padron"],
        )
    )
    for rank, row in enumerate(result, 1):
        row["rank"] = rank if row["status"] == "comparable" else None
    return result


def distance_windows(vehicles, distances, end, coverage_start):
    """Daily ERP events use the day's closing distance, as in repeated outputs.

    Walk backwards until 15,000 km are covered. Outputs on a day whose closing
    distance is strictly within the window count in full; do not prorate an OT.
    Missing days add zero km. Invalid readings prevent a comparable window.
    """
    grouped = defaultdict(list)
    for row in distances:
        if coverage_start <= row["day"] <= end:
            grouped[row["padron"]].append(row)
    result = {}
    for vehicle in vehicles:
        p = vehicle["padron"]
        result[p] = _distance_window(
            (
                (r["day"].toordinal(), float(r["distance_km"]), r["invalid_count"])
                for r in sorted(grouped[p], key=lambda r: r["day"], reverse=True)
            ),
            end,
        )
    return result


def _invalid_distance(distance):
    return not math.isfinite(distance) or distance < 0


def _distance_window_result(end, covered, oldest, last_distance, latest_distance_or_issue, invalid):
    issues = []
    if covered < RATE_DISTANCE_KM:
        issues.append("Historial inferior a 15.000 km")
    if invalid:
        issues.append("Kilometraje inválido")
    return {
        "window_start": date.fromordinal(oldest) if oldest else None,
        "window_end": end,
        "distance_km": min(covered, RATE_DISTANCE_KM),
        "observed_distance_km": covered,
        "last_distance_ordinal": last_distance,
        # With no movement or invalid reading in the month, the backwards
        # scan cannot reach the distance threshold before visiting every day.
        "no_distance_in_month": (
            latest_distance_or_issue is None
            or latest_distance_or_issue < end.toordinal() - end.day + 1
        ),
        "issues": issues,
    }


def _distance_window(records, end):
    """Shared evaluator preserves summation order and exact daily-border semantics."""
    covered, oldest = 0.0, None
    latest_distance_or_issue = None
    last_distance = 0
    invalid = False
    for ordinal, distance, invalid_count in records:
        if covered >= RATE_DISTANCE_KM:
            break
        oldest = ordinal
        if invalid_count or _invalid_distance(distance):
            latest_distance_or_issue = latest_distance_or_issue or ordinal
            invalid = True
            continue
        covered += distance
        if not last_distance and distance > 0:
            last_distance = ordinal
            latest_distance_or_issue = latest_distance_or_issue or ordinal
    return _distance_window_result(
        end, covered, oldest, last_distance, latest_distance_or_issue, invalid
    )


class DailyDistanceIndex:
    """Compact immutable-fact index; calendar cuts share rows without sorting again.

    Intervals added by the adapter must be disjoint and ordered ascending. Coverage
    bounds describe fetched ranges, including dates without a reading. Skipping
    missing days is equivalent to adding zero. Storage uses 16 bytes per source day.
    """

    def __init__(self):
        self.days = array("i")
        self.km = array("d")
        self.invalid = array("I")
        self.loaded_from = None
        self.loaded_to = None

    def extend(self, records):
        days, km, invalid = array("i"), array("d"), array("I")
        for day, distance, bad in records:
            ordinal = day.toordinal()
            if days and days[-1] >= ordinal:
                raise ValueError("Daily facts must be unique and ascending.")
            days.append(ordinal)
            km.append(float(distance))
            invalid.append(int(bad))
        if not days:
            return
        if not self.days or days[0] > self.days[-1]:
            self.days.extend(days)
            self.km.extend(km)
            self.invalid.extend(invalid)
        elif days[-1] < self.days[0]:
            days.extend(self.days)
            km.extend(self.km)
            invalid.extend(self.invalid)
            self.days, self.km, self.invalid = days, km, invalid
        else:
            raise ValueError("Fetched daily ranges overlap.")

    def window(self, end, coverage_start):
        first = bisect_left(self.days, coverage_start.toordinal())
        last = bisect_right(self.days, end.toordinal())
        return _distance_window(
            ((self.days[i], self.km[i], self.invalid[i]) for i in range(last - 1, first - 1, -1)),
            end,
        )

    @property
    def storage_bytes(self):
        return sum(values.itemsize * len(values) for values in (self.days, self.km, self.invalid))


def evaluate_distance_windows(vehicles, windows, totals):
    result = []
    for vehicle in vehicles:
        p = vehicle["padron"]
        window = windows[p]
        values = totals[p]
        issues = list(window["issues"])
        if values.get("quantity_incomplete"):
            issues.append("Cantidad o unidad no confirmada")
        result.append(
            {
                "padron": p,
                "family": vehicle["family"],
                "unit": "GLN",
                "quantity": values["quantity"],
                "distance_km": window["distance_km"],
                "rate_per_15000_km": values["quantity"] if not issues else None,
                "window_start": window["window_start"],
                "window_end": window["window_end"],
                "last_distance_ordinal": window["last_distance_ordinal"],
                "no_distance_in_month": window["no_distance_in_month"],
                "minimum_peers": max(1, vehicle["minimum_peers"]),
                "issues": sorted(set(issues)),
                "status": "review" if issues else "comparable",
            }
        )
    return compare_rows(result, statistic="mean", minimum_family_size=FAMILY_MINIMUM_COMPARABLE)


def rank_recent_activity(rows, end):
    """Keep the published references and rank buses with recent valid travel."""
    month_start = end.replace(day=1)
    preceding_day = month_start - timedelta(days=1) if month_start > date.min else date.min
    start = preceding_day.replace(day=1)
    start_ordinal = start.toordinal()
    active = (row for row in rows if row["last_distance_ordinal"] >= start_ordinal)
    return start, [
        {**row, "rank": rank if row["status"] == "comparable" else None}
        for rank, row in enumerate(active, start=1)
    ]


def _master_liquid_targets(master_rows):
    targets = defaultdict(set)
    systems_by_component = defaultdict(set)
    for row in historical_master_rows(source.values for source in master_rows):
        component = erp.upper_key(row.get("Componente Controlado"))
        system = erp.upper_key(row.get("Sistema"))
        targets[erp.upper_key(row.get("Codigo Producto"))].add((component, system))
        systems_by_component[component].add(system)
    return targets, systems_by_component


def _configured_liquids(fleet, policies, systems_by_component):
    policy_by_family = {
        (erp.upper_key(p.component), erp.normalized_family_key(p.family)): p
        for p in policies
        if p.policy_type == "liquid"
    }
    vehicles_by_family = defaultdict(list)
    for padron, bus in fleet.items():
        vehicles_by_family[erp.normalized_family_key(bus[3])].append(padron)
    liquids = {}
    for (component, family), policy in policy_by_family.items():
        padrones = vehicles_by_family.get(family)
        if not padrones:
            continue
        for system in sorted(systems_by_component.get(component, ())):
            key = component + "\0" + system
            liquid = liquids.setdefault(
                key, {"component": component, "system": system, "vehicles": {}}
            )
            for padron in padrones:
                liquid["vehicles"][padron] = {
                    "padron": padron,
                    "family": fleet[padron][3],
                    "minimum_peers": policy.minimum_samples,
                    "units": [normalized_unit(policy.unit)] if policy.unit else [],
                }
    return liquids


def _liquid_volume_unit(unit, volume_units):
    if unit not in volume_units:
        factor = gallon_factor(unit)
        volume_units[unit] = "" if factor is None else "GLN" if factor == 1 else "LTR"
    return volume_units[unit]


def _attributed_liquid_outputs(rows, targets, liquids):
    for row in rows:
        padron = row["_padron"]
        pairs = targets.get(row["_code"], ())
        unit = normalized_unit(row.get("Unidad") or "") or normalized_unit(
            row.get("Unidad Medida") or ""
        )
        issue = (
            "Código con clasificación ambigua" if len(pairs) > 1 else row.get("_quantity_issue", "")
        )
        for component, system in pairs:
            liquid_key = component + "\0" + system
            liquid = liquids.get(liquid_key)
            if liquid and padron in liquid["vehicles"]:
                yield liquid_key, row, unit, issue


def _liquid_default_units(output_rows):
    unit_counts = defaultdict(Counter)
    volume_units = {}
    for liquid_key, _, unit, issue in output_rows:
        if unit and not issue and (volume := _liquid_volume_unit(unit, volume_units)):
            unit_counts[liquid_key][volume] += 1
    return {key: _unique_mode(counts) for key, counts in unit_counts.items()}


def _liquid_site_evidence(row, original_unit, assumed_unit, issue, site_by_row):
    payload = {
        "site": site_key(site_by_row.get(row["_source_row"])),
        "site_raw": site_by_row.get(row["_source_row"], ""),
        "work_order": row["_ot"],
        "code": row["_code"],
        "description": erp.key(row.get("Descripcion")),
        "issue": issue,
    }
    if assumed_unit:
        payload.update(original_unit=original_unit, assumed_unit=assumed_unit)
    return payload


def _published_liquid_outputs(output_rows, liquids, site_by_row):
    default_units = _liquid_default_units(output_rows)
    evidence = []
    amounts = defaultdict(float)
    issues = defaultdict(set)
    for liquid_key, row, original_unit, issue in output_rows:
        padron = row["_padron"]
        assumed_unit = default_units.get(liquid_key, "") if not original_unit and not issue else ""
        unit = original_unit or assumed_unit
        quantity = float(row["Cantidad"])
        key = liquid_key, padron, row["_fecha"], unit
        amounts[key] += quantity
        if issue:
            issues[key].add(issue)
        units = liquids[liquid_key]["vehicles"][padron]["units"]
        if unit and unit not in units:
            units.append(unit)
        evidence.append(
            {
                "liquid_key": liquid_key,
                "padron": padron,
                "day": row["_fecha"],
                "unit": unit,
                "quantity": quantity,
                "source_row": row["_source_row"],
                "payload": _liquid_site_evidence(
                    row, original_unit, assumed_unit, issue, site_by_row
                ),
            }
        )
    quantities = [
        {
            "liquid_key": k[0],
            "padron": k[1],
            "day": k[2],
            "unit": k[3],
            "quantity": value,
            "issue": "; ".join(sorted(issues[k])),
        }
        for k, value in amounts.items()
    ]
    return quantities, evidence


def _published_daily_distances(readings_by_padron, fleet, cutoff):
    distance = defaultdict(float)
    invalid = defaultdict(int)
    for padron, readings in readings_by_padron.items():
        if padron not in fleet:
            continue
        for day, km, _ in readings:
            if day <= cutoff:
                key = padron, day
                distance[key] += km if math.isfinite(km) else 0
                invalid[key] += int(_invalid_distance(km))
    return [
        {"padron": p, "day": d, "distance_km": value, "invalid_count": invalid[p, d]}
        for (p, d), value in distance.items()
    ]


def _publication_coverage(sales_rows, distances, cutoff):
    sales_days = [erp.as_date(r.values.get("Fecha Movimiento")) for r in sales_rows]
    sales_days = [d for d in sales_days if d and d <= cutoff]
    km_days = [r["day"] for r in distances]
    coverage_start = max(min(sales_days), min(km_days)) if sales_days and km_days else None
    coverage_end = min(max(sales_days), max(km_days), cutoff) if sales_days and km_days else None
    return coverage_start, coverage_end


def prepare_facts(context, master_rows, fleet, policies, sales_rows):
    """Compare the configured fleet, including vehicles without net outputs."""
    targets, systems_by_component = _master_liquid_targets(master_rows)
    liquids = _configured_liquids(fleet, policies, systems_by_component)
    output_rows = list(_attributed_liquid_outputs(context.liquid_net_rows, targets, liquids))
    # Historical intervals can share an unchanged context across site-only revisions.
    site_by_row = {source.row_number: source.values.get("Sede", "") for source in sales_rows}
    quantities, evidence = _published_liquid_outputs(output_rows, liquids, site_by_row)
    distances = _published_daily_distances(context.km, fleet, context.cutoff)
    coverage_start, coverage_end = _publication_coverage(sales_rows, distances, context.cutoff)
    return {
        "liquids": liquids,
        "quantities": quantities,
        "distances": distances,
        "evidence": evidence,
        "coverage_start": coverage_start,
        "coverage_end": coverage_end,
    }
