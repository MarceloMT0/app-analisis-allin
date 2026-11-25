"""Severe operational incidents, temporal compatibility and stable identities. No I/O."""

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from zoneinfo import ZoneInfo

from allin_core.compatibility import ATTRIBUTES, evaluate

VERSION = "operational-alerts-v1"
KINDS = ("incompatibility", "overdue", "liquid", "repeated")
LABELS = {
    "incompatibility": "Incompatibilidad",
    "liquid": "Consumo elevado",
    "repeated": "Posible salida duplicada o demasiado próxima",
    "overdue": "Vencimiento severo",
}


def identity(*parts):
    return sha256(
        json.dumps(parts, sort_keys=True, default=str, ensure_ascii=False).encode()
    ).hexdigest()


def settings_for(config, subject):
    return config["components"].get(str(subject), config["global"])


def observation(
    kind,
    padron,
    subject,
    component,
    system,
    family,
    when,
    metrics,
    *,
    detected,
    anchor="",
    event_key="",
    evidence=(),
    title=None,
):
    return {
        "logical_key": identity(kind, padron, str(subject), event_key),
        "kind": kind,
        "padron": padron,
        "subject_id": str(subject) if subject else None,
        "component": component,
        "system": system,
        "family": family,
        "event_date": str(when),
        "condition_state": detected,
        "title": title or LABELS[kind],
        "metrics": metrics,
        "anchor": anchor,
        "magnitude": metrics.get("ratio", 0),
        "evidence": list(evidence),
        "codes": sorted({c for e in evidence for c in e.get("codes", [e.get("code", "")]) if c}),
    }


def _positive_measure(value):
    return value is not None and value > 0


def _nonnegative_measure(value):
    return value is not None and value >= 0


def _condition_state(valid, severe, rule, kind):
    if not valid:
        return "indeterminate"
    return "detected" if severe and rule["enabled"][kind] else "not_detected"


def _ratio_condition(ratio, rule, kind, threshold):
    valid = ratio is not None
    return _condition_state(valid, valid and ratio >= threshold, rule, kind)


def component_overdue(vehicle, item, subject, config, cutoff):
    progress = item.get("progress") or {}
    frequency, distance = progress.get("frequency_km"), progress.get("distance_km")
    rule = settings_for(config, subject)
    valid = _positive_measure(frequency) and _nonnegative_measure(distance)
    valid &= item.get("state") not in {
        "Revisar",
        "Sin registro",
        "Sin cambio registrado",
        "Sin referencia",
    }
    ratio = distance / frequency if valid else None
    threshold = rule["overdue_percent"] / 100
    evidence = progress.get("evidence") or {}
    # Row numbers change between imports. The event's semantic identity does not.
    anchor = identity(
        evidence.get("kind"),
        evidence.get("date"),
        evidence.get("work_order"),
        evidence.get("intervention_id"),
        evidence.get("odometer_km"),
        evidence.get("codes"),
    )
    return observation(
        "overdue",
        vehicle["padron"],
        subject,
        item["component"],
        item["system"],
        vehicle["family"],
        cutoff,
        {
            "target": "component",
            "distance_km": distance,
            "frequency_km": frequency,
            "percent": ratio * 100 if valid else None,
            "excess_km": max(distance - frequency, 0) if valid else None,
            "threshold": threshold,
            "ratio": ratio or 0,
        },
        anchor=anchor,
        detected=_ratio_condition(ratio, rule, "overdue", threshold),
        evidence=[evidence] if evidence else [],
    )


def mp_overdue(vehicle, config, cutoff, special_interval=None):
    interval = vehicle.get("interval_km") or special_interval
    target, current = vehicle.get("target_odometer_km"), vehicle.get("current_odometer_km")
    valid = _positive_measure(interval) and target is not None and current is not None
    valid &= not vehicle.get("issues")
    ratio = 1 + (current - target) / interval if valid else None
    rule = config["global"]
    threshold = rule["overdue_percent"] / 100
    return observation(
        "overdue",
        vehicle["padron"],
        None,
        vehicle["next_maintenance_type"],
        "MP",
        vehicle["family"],
        cutoff,
        {
            "target": "mp",
            "frequency_km": interval,
            "distance_km": current - target + interval if valid else None,
            "percent": ratio * 100 if valid else None,
            "excess_km": max(current - target, 0) if valid else None,
            "target_odometer_km": target,
            "threshold": threshold,
            "ratio": ratio or 0,
        },
        anchor=identity(
            vehicle.get("last_maintenance_type"),
            vehicle.get("last_maintenance_date"),
            vehicle.get("last_work_order"),
        ),
        event_key="mp",
        detected=_ratio_condition(ratio, rule, "overdue", threshold),
    )


def liquid_observation(row, liquid, subject, config, cutoff):
    rule = settings_for(config, subject)
    reference = row.get("family_rate") or {}
    scope = "family"
    if reference.get("value") is None:
        reference, scope = row.get("fleet_rate") or {}, "fleet"
    value, usual = row.get("rate_per_15000_km"), reference.get("value")
    valid = value is not None and _positive_measure(usual) and not row.get("issues")
    ratio = value / usual if valid else None
    return observation(
        "liquid",
        row["padron"],
        subject,
        liquid["component"],
        liquid["system"],
        row["family"],
        cutoff,
        {
            "quantity_gallons": row.get("quantity"),
            "distance_km": row.get("distance_km"),
            "reference_gallons": usual,
            "reference_scope": scope,
            "reference_count": reference.get("sample_count", reference.get("count")),
            "difference_percent": (ratio - 1) * 100 if valid else None,
            "threshold": rule["liquid_multiple"],
            "window_start": str(row.get("window_start", "")),
            "window_end": str(cutoff),
            "liquid_id": liquid["id"],
            "ratio": ratio or 0,
        },
        detected=_ratio_condition(ratio, rule, "liquid", rule["liquid_multiple"]),
    )


def _repeated_measure(case, rule, life, quota):
    if case["case_type"] == "REPEATED":
        threshold = rule["repeated_life_percent"]
        valid = _nonnegative_measure(life) and case.get("km_between") is not None
        ratio = 100 / max(life, 0.01) if valid else 0
        return valid, valid and life < threshold, ratio, threshold
    if case["case_type"] == "QUOTA_EXCEEDED":
        threshold = rule["installed_multiple"]
        valid = _positive_measure(quota) and case.get("quantity_total") is not None
        ratio = case["quantity_total"] / quota if valid else 0
        return valid, valid and ratio >= threshold, ratio, threshold
    return None


def repeated_observation(case, subject, config):
    rule = settings_for(config, subject)
    life, quota = case.get("life_percent"), case.get("quota_quantity")
    comparison = _repeated_measure(case, rule, life, quota)
    if comparison is None:
        return None
    valid, severe, ratio, threshold = comparison
    valid &= not case.get("incomplete")
    events = case.get("events") or []
    event_key = identity(
        [(e.get("movement_date"), e.get("work_order")) for e in (events[:1] + events[-1:])]
    )
    return observation(
        "repeated",
        case["padron"],
        subject,
        case["component"],
        case["system"],
        case["family"],
        case["end_date"],
        {
            "ratio": ratio,
            "threshold": threshold,
            "life_percent": life,
            "km_between": case.get("km_between"),
            "frequency_km": case.get("frequency_km"),
            "quantity": case.get("quantity_total"),
            "unit": case.get("unit"),
            "quota": quota,
            "case_type": case["case_type"],
            "source_case_key": case["case_key"],
        },
        event_key=event_key,
        evidence=events,
        detected=_condition_state(valid, severe, rule, "repeated"),
    )


def _correction_effective_date(correction, activation_from, next_day):
    if not correction.get("active") or not correction.get("known_since"):
        return next_day
    known = datetime.fromisoformat(correction["known_since"])
    if known.tzinfo is None:
        known = known.replace(tzinfo=UTC)
    # A movement cannot be ordered relative to a correction on the same Lima day.
    return max(
        activation_from, known.astimezone(ZoneInfo("America/Lima")).date() + timedelta(days=1)
    )


def _record_field_observation(entries, field, first, activation_from, observed_through, next_day):
    value = {key: field.get(key) for key in ("state", "value_id", "value")}
    if entries and entries[-1]["value"] == value:
        entries[-1]["observed_through"] = str(observed_through)
        return
    correction = field.get("correction") or {}
    effective = _correction_effective_date(correction, activation_from, next_day)
    if entries:
        last = entries[-1]
        last["through"] = (
            str(effective - timedelta(days=1))
            if correction.get("active")
            else last["observed_through"]
        )
    elif first:
        effective = activation_from
    entries.append(
        {
            "from": str(effective),
            "through": None,
            "observed_through": str(observed_through),
            "value": value,
        }
    )


def _significant_policy(policy):
    if not policy:
        return None
    return {key: policy.get(key) for key in ("subject_id", "alternatives", "exclusions", "active")}


def _record_policy_changes(history, policies, effective):
    current = {policy["code"]: policy for policy in policies}
    for code in set(current) | set(history):
        policy = current.get(code)
        entries = history.setdefault(code, [])
        if entries and _significant_policy(entries[-1]["value"]) == _significant_policy(policy):
            continue
        if entries:
            entries[-1]["through"] = str(effective - timedelta(days=1))
        entries.append({"from": str(effective), "through": None, "value": deepcopy(policy)})


def advance_timeline(previous, profiles, policies, activation_from, observed_through, now_date):
    """Append prospective values and preserve unobserved gaps in imported fields."""
    result = deepcopy(previous or {"fields": {}, "policies": {}})
    first = not previous
    next_day = now_date + timedelta(days=1)
    for padron, profile in profiles.items():
        for attribute, field in profile["fields"].items():
            entries = result["fields"].setdefault(f"{padron}:{attribute}", [])
            _record_field_observation(
                entries, field, first, activation_from, observed_through, next_day
            )
    _record_policy_changes(result["policies"], policies, activation_from if first else next_day)
    return result


def temporal_value(entries, day):
    return next(
        (
            e["value"]
            for e in reversed(entries)
            if e["from"] <= str(day) and (not e.get("through") or str(day) <= e["through"])
        ),
        None,
    )


def _compatibility_at_movement(padron, day, policy, timeline, subject):
    fields = {
        attr: temporal_value(timeline["fields"].get(f"{padron}:{attr}", []), day)
        or {"state": "unknown"}
        for attr in (*ATTRIBUTES, "padron")
    }
    conflict = policy and policy.get("subject_id") != str(subject)
    return evaluate(
        fields,
        policy,
        policy.get("exclusions", []) if policy and not conflict else [],
        "Asociación contradictoria" if conflict else "",
    )


def _configuration_labels(policy, branch_name):
    if not policy:
        return []
    labels = policy.get("value_labels", {})
    return [
        " · ".join(
            f"{ATTRIBUTES.get(condition['attribute'], ('Padrón',))[0]}: "
            + " o ".join(labels.get(value, value) for value in condition["values"])
            for condition in branch
        )
        for branch in policy.get(branch_name, [])
    ]


def incompatibility_observation(movement, timeline, subject, config):
    day, padron, code = movement["movement_date"], movement["padron"], movement["code"]
    policy = temporal_value(timeline["policies"].get(code, []), day)
    result = _compatibility_at_movement(padron, day, policy, timeline, subject)
    rule = settings_for(config, subject)
    state = result["state"]
    severe = state in {"incompatible", "not_applicable"} and movement["quantity"] > 0
    metrics = {
        "state": state,
        "reason": result["reason"],
        "policy_version": result["policy_version"],
        "variant_version": result["variant_version"],
        "attributes": {
            key: {**field, "label": ATTRIBUTES.get(key, ("Padrón",))[0]}
            for key, field in result["attributes"].items()
        },
        "allowed_configurations": _configuration_labels(policy, "alternatives"),
        "excluded_configurations": _configuration_labels(policy, "exclusions"),
        "conditions": result["alternatives"],
        "exclusions": result["exclusions"],
        "ratio": 1,
    }
    return observation(
        "incompatibility",
        padron,
        subject,
        movement["component"],
        movement["system"],
        movement["family"],
        day,
        metrics,
        event_key=identity(day, movement["work_order"], code, movement["unit"]),
        evidence=[movement],
        detected=_condition_state(
            state not in {"missing_data", "conflict", "undefined"}, severe, rule, "incompatibility"
        ),
    )


def group_observations(items):
    result = {}
    for item in items:
        if item is None:
            continue
        key = item["logical_key"]
        old = result.get(key)
        if old:
            codes = sorted(set(old["codes"]) | set(item["codes"]))
            evidence = list({identity(e): e for e in old["evidence"] + item["evidence"]}.values())
            if (item["condition_state"] == "detected", item["magnitude"]) > (
                old["condition_state"] == "detected",
                old["magnitude"],
            ):
                result[key] = item
            result[key].update(codes=codes, evidence=evidence)
        else:
            result[key] = item
    return result


def new_episode(kind, old, current, old_cutoff, cutoff):
    if kind in {"incompatibility", "repeated"}:
        return False
    return current["condition_state"] == "detected" and (
        old.get("anchor") != current.get("anchor")
        or (
            old.get("last_known_condition", old.get("condition_state")) == "not_detected"
            and str(cutoff) > str(old_cutoff)
        )
    )
