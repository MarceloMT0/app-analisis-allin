"""Excel-style search is evidence for human classification, never technical compatibility."""

import fnmatch
import re


def normalize_patterns(patterns):
    result, seen = [], set()
    if len(patterns) > 20:
        raise ValueError("Usa hasta 20 palabras clave.")
    for raw in patterns:
        value = raw.strip()
        if not value or len(value) > 200:
            raise ValueError("Cada palabra clave debe tener entre 1 y 200 caracteres.")
        if value.casefold() not in seen:
            seen.add(value.casefold())
            result.append(value)
    return result


def compile_pattern(pattern):
    # Translate only Excel wildcards; brackets and regex operators remain literal.
    # fnmatch's atomic translation avoids exponential backtracking over repeated stars.
    chars, index = [], 0
    value = pattern.casefold()
    while index < len(value):
        char = value[index]
        literal = char == "~" and index + 1 < len(value) and value[index + 1] in "*?~"
        if literal:
            index += 1
            char = value[index]
        if not literal and char in "*?":
            chars.append(char)
        else:
            chars.append({"*": "[*]", "?": "[?]", "[": "[[]", "]": "[]]"}.get(char, char))
        index += 1
    return re.compile(fnmatch.translate("*" + "".join(chars) + "*"))


def _keyword_evidence(candidate, patterns):
    evidence = []
    for pattern, matcher in patterns:
        for source in candidate["descriptions"]:
            if matcher.fullmatch(source["description"].casefold()):
                evidence.append({"pattern": pattern, **source})
                break
    return evidence


def _suggestion_row(candidate, identity, evidence, alternatives):
    return {
        **{key: value for key, value in candidate.items() if key != "descriptions"},
        "description": evidence[0]["description"],
        "matches": evidence,
        "also_variants": [other for other in alternatives if other != identity],
    }


def keyword_suggestions(candidates, configurations):
    """OR across patterns/descriptions, one result per exact code and variant."""
    compiled = {
        identity: [(p, compile_pattern(p)) for p in normalize_patterns(patterns)]
        for identity, patterns in configurations.items()
    }
    results = {identity: [] for identity in compiled}
    for candidate in candidates:
        hits = {
            identity: evidence
            for identity, patterns in compiled.items()
            if (evidence := _keyword_evidence(candidate, patterns))
        }
        for identity, evidence in hits.items():
            results[identity].append(_suggestion_row(candidate, identity, evidence, hits))
    return results
