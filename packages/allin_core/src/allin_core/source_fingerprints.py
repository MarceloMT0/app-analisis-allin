"""Fingerprints of imported row content, preserving multiplicity and provenance."""

import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal

from allin_core.identifiers import normalize_identifier, parse_excel_date

VERSION = "calculation-source-content-v4"
_ROW_ENCODER = json.JSONEncoder(
    sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
)


def packed_row(value):
    return (_ROW_ENCODER.encode(value) + "\n").encode()


def digest_row(digest, value):
    digest.update(packed_row(value))


def erp_summary_values(payload):
    return {key: payload.get(key) for key in ("Codigo Producto", "Descripcion", "Fecha Movimiento")}


def odometer_digest(rows):
    digest = hashlib.sha256()
    for day, distance, source_row in rows:
        distance = float(distance)
        if type(day) is date and type(source_row) is int and math.isfinite(distance):
            # Match the existing canonical JSON bytes for a valid odometer reading.
            digest.update(f'["{day.isoformat()}",{distance!r},{source_row}]\n'.encode())
        else:
            digest_row(digest, (day.isoformat(), distance, source_row))
    return digest.hexdigest()


def _digest_operational_sale(operational, row_number, payload):
    digest_row(
        operational, (row_number, {key: value for key, value in payload.items() if key != "Sede"})
    )


def digest_sale(full, operational, row_number, payload):
    digest_row(full, (row_number, payload))
    _digest_operational_sale(operational, row_number, payload)


def source_value(value):
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def order_scope(payload):
    return tuple(
        normalize_identifier(payload.get(key)) for key in ("Orden Mantenimiento", "Padron")
    )


class SourceScopes:
    """Collect ordered fingerprints without retaining workbook rows."""

    def __init__(self, alias):
        self.alias = alias
        self.scopes = {}
        self.blocks = {}
        self.count = 0
        self.contents = hashlib.sha256()
        self.operational = hashlib.sha256()
        self.code_hashes = defaultdict(hashlib.sha256)
        self.code_rows = defaultdict(list)
        self.dates = Counter()

    def add(self, row_number, values):
        payload = {key: source_value(value) for key, value in values.items()}
        sale = self.alias == "Salidas"
        if sale:
            key = order_scope(payload)
            raw_day = payload.get("Fecha Movimiento")
        else:
            key = (normalize_identifier(payload.get("PADRON")),)
            raw_day = payload.get("FECHA")
        day = parse_excel_date(raw_day)
        if key not in self.scopes:
            self.scopes[key] = [hashlib.sha256(), 0, None, None]
        scope = self.scopes[key]
        item = packed_row((row_number, payload))
        scope[0].update(item)
        scope[1] += 1
        if day is not None:
            scope[2] = min(day, scope[2]) if scope[2] else day
            scope[3] = max(day, scope[3]) if scope[3] else day
        number = self.count // 4096
        if number not in self.blocks:
            self.blocks[number] = hashlib.sha256()
        self.blocks[number].update(item)
        if sale:
            self._remember_sale(row_number, payload, item, day)
        self.count += 1

    def _remember_sale(self, row_number, payload, packed, day):
        self.contents.update(packed)
        _digest_operational_sale(self.operational, row_number, payload)
        if day is not None:
            self.dates[day.isoformat()] += 1
        code = normalize_identifier(payload.get("Codigo Producto")).upper()
        if code:
            digest_row(self.code_hashes[code], (row_number, erp_summary_values(payload)))
            self.code_rows[code].append(row_number)

    def manifest(self):
        result = {
            "blocks": [digest.hexdigest() for digest in self.blocks.values()],
            "scopes": [
                [scope, [digest.hexdigest(), count, str(first or ""), str(last or "")]]
                for scope, (digest, count, first, last) in sorted(self.scopes.items())
            ],
        }
        if self.alias == "Salidas":
            result["erp"] = {
                "code_rows": self.code_rows,
                "codes": {code: digest.hexdigest() for code, digest in self.code_hashes.items()},
                "dates": self.dates,
                "digest": self.contents.hexdigest(),
                "operational_digest": self.operational.hexdigest(),
            }
        return result
