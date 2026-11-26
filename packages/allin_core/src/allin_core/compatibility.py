"""Current technical configuration and explicit compatibility, without I/O."""

import re
from typing import Any

VERSION = "component-compatibility-v3"
ATTRIBUTES = {
    "engine_make": ("Motor", "MOTOR"),
    "engine_model": ("Modelo de motor", "MODELO_MOTOR"),
    "chassis": ("Chasis", "CHASIS"),
    "gearbox_make": ("Marca/tipo de caja", "TIPO DE CAJA"),
    "gearbox_model": ("Modelo de caja", "MODELO DE CAJA"),
    "steering_make": ("Marca de dirección", "MARCA_CAJA_DIRECCION"),
    "steering_model": ("Modelo de dirección", "MODELO_CAJA_DIRECCION"),
    "differential_make": ("Diferencial", "DIFERENCIAL"),
    "differential_model": ("Modelo de diferencial", "MODELO DE DIFERENCIAL"),
    "crown_make": ("Marca de corona", "MARCA CORONA"),
    "crown_model": ("Modelo de corona", "MODELO CORONA"),
    "fuel": ("Combustible", "COMBUSTIBLE"),
    "brand": ("Marca de vehículo", "MARCA_UNIDAD"),
    "family": ("Familia", "FAMILIA_BUS"),
}
STATES = {
    "not_applicable": "No aplica",
    "conflict": "Conflicto",
    "undefined": "Sin regla definida",
    "compatible": "Compatible",
    "missing_data": "Pendiente de datos",
    "incompatible": "Incompatible",
}


def normalized(value: Any) -> str:
    return " ".join(str(value).split()).upper() if value is not None else ""


def _source_profile_attribute(attribute, label, raw, catalog, correction):
    normalized_raw = normalized(raw)
    imported = catalog.get((attribute, normalized_raw))
    imported_value_id = str(imported["id"]) if imported else None
    value = imported["label"] if imported else (normalized_raw or None)
    profile = {
        "attribute": attribute,
        "label": label,
        "imported": raw,
        "imported_value_id": imported_value_id,
        "value_id": imported_value_id,
        "value": value,
        "state": "known" if value else "unknown",
        "corrected": False,
        "differs_from_excel": False,
        "correction": correction,
    }
    if correction and correction["active"]:
        imported_state = "known" if normalized_raw else "unknown"
        profile.update(
            value_id=correction["value_id"],
            value=correction["label"],
            state=correction["state"],
            corrected=True,
            differs_from_excel=(
                correction["state"] != imported_state or correction["value_id"] != imported_value_id
            ),
        )
    return profile


def source_profile(row: dict, catalog: dict, corrections: dict) -> dict:
    """An override owns only its attribute; raw source values stay untouched."""
    fields = {
        attribute: _source_profile_attribute(
            attribute, label, row.get(column), catalog, corrections.get(attribute)
        )
        for attribute, (label, column) in ATTRIBUTES.items()
    }
    padron = normalized(row.get("PADRON"))
    fields["padron"] = {
        "attribute": "padron",
        "label": "Padrón",
        "value_id": padron,
        "value": padron,
        "state": "known",
    }
    return fields


def _composed_state(states, *, decisive, default):
    if decisive in states:
        return decisive
    if "conflict" in states:
        return "conflict"
    return "unknown" if "unknown" in states else default


def _branch_evidence(branch, profile):
    conditions = []
    states = []
    for condition in branch:
        field = profile.get(condition["attribute"], {})
        state = field.get("state")
        if state == "known":
            result = "true" if field.get("value_id") in condition["values"] else "false"
        elif state == "conflict":
            result = "conflict"
        elif state == "not_applicable":
            result = "false"
        else:
            result = "unknown"
        conditions.append({**condition, "actual": field.get("value"), "result": result})
        states.append(result)
    state = _composed_state(states, decisive="false", default="true")
    return {"conditions": conditions, "result": state}


def branches_result(branches: list[list[dict]], profile: dict) -> tuple[str, list]:
    """Evaluate OR alternatives and AND predicates with their full evidence."""
    evidence = [_branch_evidence(branch, profile) for branch in branches]
    if not evidence:
        return "false", evidence
    states = [branch["result"] for branch in evidence]
    state = _composed_state(states, decisive="true", default="false")
    return state, evidence


def resolve_variant(policy: dict, variant: dict | None) -> dict:
    """Freeze inherited use; own exceptions retain their independently declared rule."""
    result = {**policy, "own_alternatives": policy["alternatives"]}
    result.update(
        {
            "variant_name": variant["name"] if variant else None,
            "variant_version": variant["version"] if variant else None,
        }
    )
    if policy.get("inherit_variant"):
        result["alternatives"] = variant["alternatives"] if variant else []
        result["active"] = bool(variant and variant["active"] and policy["active"])
    return result


def _declared_compatibility_state(matched, excluded):
    if matched == "conflict":
        return "conflict", "Datos técnicos contradictorios."
    if excluded == "unknown":
        return "missing_data", "Faltan datos para descartar una exclusión de aplicabilidad."
    if matched == "true":
        return "compatible", "Cumple al menos una alternativa declarada."
    if matched == "unknown":
        return "missing_data", "Faltan datos que podrían cambiar la compatibilidad."
    return "incompatible", "No cumple ninguna de las compatibilidades declaradas."


def _compatibility_state(excluded, matched, alternatives, conflict):
    if excluded == "true":
        return "not_applicable", "Cumple una exclusión de aplicabilidad declarada."
    if conflict or excluded == "conflict":
        return "conflict", conflict or "Datos técnicos contradictorios."
    if not alternatives:
        return "undefined", "Este código no tiene compatibilidades declaradas."
    return _declared_compatibility_state(matched, excluded)


def evaluate(profile: dict, policy: dict | None, exclusions: list, conflict: str = "") -> dict:
    declaration = policy or {}
    excluded, exclusion_evidence = branches_result(exclusions, profile)
    alternatives = declaration.get("alternatives", []) if declaration.get("active") else []
    matched, evidence = branches_result(alternatives, profile)
    state, reason = _compatibility_state(excluded, matched, alternatives, conflict)
    used = {
        condition["attribute"] for branch in (*exclusions, *alternatives) for condition in branch
    }
    return {
        "state": state,
        "label": STATES[state],
        "reason": reason,
        "alternatives": evidence,
        "exclusions": exclusion_evidence,
        "attributes": {key: profile[key] for key in used if key in profile},
        "policy_version": declaration.get("version"),
        "variant_id": declaration.get("variant_id"),
        "variant_version": declaration.get("variant_version"),
        "variant_name": declaration.get("variant_name"),
        "inherit_variant": declaration.get("inherit_variant", False),
        "rules_version": VERSION,
    }


def oil_grade(descriptions: list[str]) -> str | None:
    """Only the two authorized grades; mixed or other grades stay unresolved."""
    multigrade = r"\d{1,2}\s*W\s*[-–]?\s*\d{2}(?!\d)"
    grades = {
        re.sub(r"[\s\-–]", "", match.group()).upper()
        for description in descriptions
        for match in re.finditer(rf"(?<!\d){multigrade}", description, re.I)
    }
    grades.update(
        "SAE" + match.group(1)
        for description in descriptions
        for match in re.finditer(rf"\bSAE\s*(?!{multigrade})(\d{{2}})(?![\dW])", description, re.I)
    )
    return next(iter(grades)) if len(grades) == 1 and grades <= {"10W40", "15W40"} else None
