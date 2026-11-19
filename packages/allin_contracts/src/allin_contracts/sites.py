"""Shared site identities and explicit warehouse declarations; no vehicle assignment."""

import json
from hashlib import sha256
from importlib.resources import files

MISSING_SITE = "__none__"

_REGISTRY = json.loads(
    files("allin_contracts").joinpath("site_registry.json").read_text(encoding="utf-8")
)
VERSION = (
    "movement-sites-" + sha256(json.dumps(_REGISTRY, sort_keys=True).encode()).hexdigest()[:16]
)
SITE_SCOPES = _REGISTRY["scope_by_domain"]
SITE_WAREHOUSES = _REGISTRY["warehouses"]
ALIASES = _REGISTRY["aliases"]


def site_key(value):
    text = " ".join(str(value or "").split()).upper()
    return ALIASES.get(text, text) or MISSING_SITE


def site_label(value):
    return "Sin sede" if value == MISSING_SITE else value


def site_options(keys):
    return [dict(value=k, label=site_label(k)) for k in sorted(set(keys))]


def import_site_summary(rows):
    rows = list(rows)
    names = {site_key(r.get("Sede")) for r in rows}
    return dict(
        column_present=any("Sede" in r for r in rows),
        sites=site_options(names),
        missing_rows=sum(site_key(r.get("Sede")) == MISSING_SITE for r in rows),
        unmapped_sites=sorted(names - set(SITE_WAREHOUSES) - {MISSING_SITE}),
    )
