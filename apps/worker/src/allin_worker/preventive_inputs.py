"""Resolve the effective source fingerprints and cutoff of a preventive run."""

import hashlib
from collections import defaultdict
from datetime import date

from allin_core import latest_reliable_source_date, parse_excel_date
from allin_core.source_fingerprints import VERSION, digest_sale, odometer_digest


def _parse_date_counts(counts):
    return {date.fromisoformat(day): count for day, count in counts.items()}


def _odometer_fingerprints(prepared, read_odometer):
    if prepared is not None:
        return prepared["km_padrones"], _parse_date_counts(prepared["km_dates"])
    readings, date_counts = read_odometer()
    return {
        padron: odometer_digest((r.reading_date, r.distance_km, r.source_order) for r in rows)
        for padron, rows in readings.items()
    }, date_counts


def _sales_fingerprints(prepared, erp, read_sales):
    if prepared is not None:
        return (
            prepared["erp_digest"],
            prepared["erp_operational_digest"],
            _parse_date_counts(prepared["salidas_dates"]),
        )
    if erp is not None:
        return erp["digest"], erp["operational_digest"], _parse_date_counts(erp["dates"])
    date_counts = defaultdict(int)
    digest = hashlib.sha256()
    operational = hashlib.sha256()
    for row in read_sales():
        digest_sale(digest, operational, row.row_number, row.values)
        movement_date = parse_excel_date(row.values.get("Fecha Movimiento"))
        if movement_date is not None:
            date_counts[movement_date] += 1
    return digest.hexdigest(), operational.hexdigest(), date_counts


def _matches_import(saved, sales, km):
    return sales == saved["erp_digest"] and km == saved["km_padrones"]


def source_fingerprints(phases, batch, read_sales, read_odometer):
    saved = batch.manifest.get("calculation_sources", {})
    erp = batch.manifest.get("erp_sources", {})
    saved_is_current = saved.get("version") == VERSION
    prepared = saved if saved_is_current else None
    prepared_erp = erp if erp.get("source_version") == VERSION else None
    if phases.force:
        prepared = prepared_erp = None
    km, km_dates = _odometer_fingerprints(prepared, read_odometer)
    sales, operative_sales, sales_dates = _sales_fingerprints(prepared, prepared_erp, read_sales)

    if phases.force:
        if saved_is_current:
            phases.metrics["verify_source_content"] = {
                "matches_import": _matches_import(saved, sales, km),
            }
    elif prepared is None and (
        prepared_erp is not None or phases.session.get_bind().dialect.name == "postgresql"
    ):
        # Imported source content becomes reusable only with a valid publication.
        batch.manifest = {
            **batch.manifest,
            "calculation_sources": {
                "version": VERSION,
                "erp_digest": sales,
                "erp_operational_digest": operative_sales,
                "km_padrones": km,
                "salidas_dates": {day.isoformat(): count for day, count in sales_dates.items()},
                "km_dates": {day.isoformat(): count for day, count in km_dates.items()},
            },
        }
    return km, sales, operative_sales, sales_dates, km_dates


def selected_cutoff(requested, sales_dates, km_dates):
    reliable = latest_reliable_source_date(sales_dates, km_dates)
    if reliable is None:
        raise ValueError(
            "No hay una fecha común con al menos 20 registros de Salidas y "
            "Kilometraje; no se puede fijar el corte preventivo."
        )
    cutoff = min(requested, reliable)
    return cutoff, {
        "requested_date": requested.isoformat(),
        "latest_reliable_source_date": reliable.isoformat(),
        "effective_date": cutoff.isoformat(),
        "minimum_records_per_source": 20,
        "outputs_on_source_date": sales_dates[reliable],
        "odometer_readings_on_source_date": km_dates[reliable],
    }
