"""Prepare vehicle scope once for the two consumers of imported ERP sales."""

import hashlib
from collections import defaultdict
from dataclasses import dataclass

from allin_core import normalize_identifier, parse_excel_date
from allin_core.source_fingerprints import packed_row


@dataclass
class VehicleSales:
    rows: list
    padrones: list
    last_days: dict
    full: dict
    operational: dict

    def rows_for(self, padrones):
        return [
            row for padron, row in zip(self.padrones, self.rows, strict=True) if padron in padrones
        ]


def prepare_vehicle_sales(rows, fleet, cutoff):
    padrones = []
    last_days = {}
    full = defaultdict(hashlib.sha256)
    operational = defaultdict(hashlib.sha256)
    for row in rows:
        padron = normalize_identifier(row.values.get("Padron"))
        padrones.append(padron)
        day = parse_excel_date(row.values.get("Fecha Movimiento"))
        if padron not in fleet or day is None or day > cutoff:
            continue
        last_days[padron] = max(day, last_days.get(padron, day))
        payload = packed_row((row.row_number, row.values))
        full[padron].update(payload)
        if "Sede" in row.values:
            payload = packed_row(
                (row.row_number, {key: value for key, value in row.values.items() if key != "Sede"})
            )
        operational[padron].update(payload)
    return VehicleSales(
        rows,
        padrones,
        last_days,
        {padron: digest.hexdigest() for padron, digest in full.items()},
        {padron: digest.hexdigest() for padron, digest in operational.items()},
    )
