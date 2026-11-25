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


def branches_result(branches: list[list[dict]], profile: dict) -> tuple[str, list]:
    """OR alternatives, AND predicates, OR values. False dominates unknown in AND."""
    evaluated = []
    results = []
    for branch in branches:
        conditions = []
        for condition in branch:
            field = profile.get(condition["attribute"], {})
            if field.get("state") == "conflict":
                result = "conflict"
            elif field.get("state") == "not_applicable":
                result = "false"
            elif field.get("state") != "known":
                result = "unknown"
            else:
                result = "true" if field.get("value_id") in condition["values"] else "false"
            conditions.append({**condition, "actual": field.get("value"), "result": result})
        states = [item["result"] for item in conditions]
        result = (
            "false"
            if "false" in states
            else "conflict"
            if "conflict" in states
            else "unknown"
            if "unknown" in states
            else "true"
        )
        evaluated.append({"conditions": conditions, "result": result})
        results.append(result)
    aggregate = (
        "true"
        if "true" in results
        else "conflict"
        if "conflict" in results
        else "unknown"
        if "unknown" in results
        else "false"
    )
    return aggregate, evaluated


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


def evaluate(profile: dict, policy: dict | None, exclusions: list, conflict: str = "") -> dict:
    excluded, exclusion_evidence = branches_result(exclusions, profile)
    alternatives = policy.get("alternatives", []) if policy and policy.get("active") else []
    matched, evidence = branches_result(alternatives, profile)
    if excluded == "true":
        state, reason = "not_applicable", "Cumple una exclusión de aplicabilidad declarada."
    elif conflict or excluded == "conflict":
        state, reason = "conflict", conflict or "Datos técnicos contradictorios."
    elif not alternatives:
        state, reason = "undefined", "Este código no tiene compatibilidades declaradas."
    elif matched == "conflict":
        state, reason = "conflict", "Datos técnicos contradictorios."
    elif excluded == "unknown":
        state, reason = (
            "missing_data",
            "Faltan datos para descartar una exclusión de aplicabilidad.",
        )
    elif matched == "true":
        state, reason = "compatible", "Cumple al menos una alternativa declarada."
    elif matched == "unknown":
        state, reason = "missing_data", "Faltan datos que podrían cambiar la compatibilidad."
    else:
        state, reason = "incompatible", "No cumple ninguna de las compatibilidades declaradas."
    used = {p["attribute"] for group in (*exclusions, *alternatives) for p in group}
    return {
        "state": state,
        "label": STATES[state],
        "reason": reason,
        "alternatives": evidence,
        "exclusions": exclusion_evidence,
        "attributes": {key: profile[key] for key in used if key in profile},
        "policy_version": policy.get("version") if policy else None,
        "variant_id": policy.get("variant_id") if policy else None,
        "variant_version": policy.get("variant_version") if policy else None,
        "variant_name": policy.get("variant_name") if policy else None,
        "inherit_variant": policy.get("inherit_variant", False) if policy else False,
        "rules_version": VERSION,
    }


def oil_grade(descriptions: list[str]) -> str | None:
    """Only the two authorized grades; mixed or other grades stay unresolved."""
    grades = {
        re.sub(r"[\s\-–]", "", match.group()).upper()
        for description in descriptions
        for match in re.finditer(r"(?<!\d)\d{1,2}\s*W\s*[-–]?\s*\d{2}(?!\d)", description, re.I)
    }
    grades.update(
        "SAE" + match.group(1)
        for description in descriptions
        for match in re.finditer(r"\bSAE\s*(\d{2})(?![\dW])", description, re.I)
    )
    return next(iter(grades)) if len(grades) == 1 and grades <= {"10W40", "15W40"} else None
