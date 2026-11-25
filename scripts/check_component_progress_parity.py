"""Read-only ERP-rule parity and progress-at-cutoff checks; no workbook/database writes."""

import hashlib
import json
from collections import Counter
from dataclasses import asdict
from datetime import date

from allin_api.config import get_settings
from allin_core import erp_events as erp
from allin_core.component_progress import (
    build_component_context,
    cumulative_readings,
    enrich_package,
)
from allin_core.maintenance_package import build_package_catalog, next_maintenance_package
from allin_core.preventive_status import preventive_cutoff_date
from allin_persistence import (
    DerivedPreventiveStatus,
    ImportedVehicle,
    build_engine,
    build_session_factory,
)
from allin_persistence.odometer import read_odometer_batch
from allin_persistence.publications import latest_batch, latest_run
from allin_worker.calculate_preventivos import _package_rows, _source_rows
from check_next_mp_parity import LEGACY_PATH, load_reference
from sqlalchemy import select


def _publication(session):
    batch = latest_batch(session)
    if batch is None:
        raise SystemExit("No hay un lote de fuentes publicado.")
    run = latest_run(session, "preventive_status", batch.id)
    if run is None:
        raise SystemExit("No hay un cálculo preventivo publicado.")
    return batch, run


def _cutoff(session, batch_id, statuses):
    for status in statuses:
        stored = (status.next_maintenance_package or {}).get("cutoff_date")
        if stored:
            return date.fromisoformat(stored)
    return preventive_cutoff_date(_source_rows(session, batch_id, "Parametros"), today=date.today())


def _event_condition(raw_codes):
    codes = [code.strip().upper() for code in raw_codes.split(" | ") if code.strip()]
    conditions = {"Reparado" if code.endswith((".R", ".U")) else "Nuevo" for code in codes}
    expected = "Reparado" if "Reparado" in conditions else "Nuevo"
    if len(codes) == 1:
        return expected, expected, "Codigo unico"
    resolution = (
        "Multicodigo; prevalece reparado" if len(conditions) > 1 else "Multicodigo uniforme"
    )
    return "Doble salida, revisar", expected, resolution


def _compare_events(events, frozen_events):
    # DEC-058 permits only condition fields to differ from the frozen generator.
    assert len(events) == len(frozen_events), "Component event count differs"
    differences = 0
    for actual, frozen in zip(events, frozen_events, strict=True):
        assert [value for i, value in enumerate(actual) if i not in {10, 13, 14}] == [
            value for i, value in enumerate(frozen) if i not in {10, 13, 14}
        ], "Component event differs outside approved condition fields"
        assert (actual[10], actual[13], actual[14]) == _event_condition(actual[3])
        differences += actual != frozen
    return differences


def _verify_erp(sources, sales, fleet, km, cutoff, reference):
    selected = [
        row.values
        for row in sales
        if (movement_date := erp.as_date(row.values.get("Fecha Movimiento"))) is not None
        and movement_date <= cutoff
    ]
    net, audit = erp.salidas_netas_por_anulacion(selected, fleet)
    assert (net, audit) == reference.salidas_netas_por_anulacion(selected, fleet), (
        "Net movements differ from Excel generator"
    )
    events = erp.build_salidas_eventos(sources, fleet, km, net, audit, False)[2]
    frozen = reference.build_salidas_eventos(sources, fleet, km, net, audit, False)[2]
    differences = _compare_events(events, frozen)
    frequencies = (sources["PlanComponentes"], sources["Maestro"])
    expected_frequency = reference.build_family_component_frequency_lookup(*frequencies)
    assert erp.build_family_component_frequency_lookup(*frequencies) == expected_frequency
    assert erp.build_last_change_index(events) == reference.build_last_change_index(events)
    return {
        "net_movements": len(net),
        "component_events": len(events),
        "rule_differences": 0,
        "approved_condition_differences": differences,
        "condition_rules_version": erp.ERP_CONDITION_VERSION,
    }, expected_frequency


def _compare_persisted_package(original, enriched):
    if not original or not original.get("progress_version"):
        return False
    for key in (
        "changes",
        "pending",
        "inspection_groups",
        "cutoff_date",
        "cutoff_odometer_km",
        "last_reading_date",
        "progress_version",
    ):
        assert original[key] == json.loads(json.dumps(enriched[key])), key
    return True


def _check_progress(item, frequency, cutoff_km, counts):
    progress = item["progress"]
    counts["parts"] += 1
    counts["over_plan"] += progress["over_plan"]
    assert progress["frequency_km"] == (frequency or None)
    if progress["percent"] is None:
        counts["not_calculable"] += 1
        return
    counts["calculable"] += 1
    distance = round(cutoff_km - progress["evidence"]["odometer_km"], 3)
    assert abs(progress["distance_km"] - distance) <= 0.001
    assert progress["percent"] == round(progress["distance_km"] / frequency * 100, 1)


def _verify_packages(statuses, catalog, context, reference, expected_frequency, km, cutoff):
    counts = Counter()
    reference_km = reference.build_km_lookup(km)
    for status in statuses:
        original = status.next_maintenance_package
        package = next_maintenance_package(
            status.family,
            status.next_maintenance_type,
            original is not None and original["status"] != "no_family_plan",
            catalog,
        )
        enriched = enrich_package(asdict(package), status.padron, context)
        if _compare_persisted_package(original, enriched):
            counts["persisted_packages_checked"] += 1
        cutoff_km = reference.km_at_date_fast(reference_km, status.padron, cutoff)
        for item in enriched["changes"] + enriched["pending"]:
            frequency, _ = reference.resolve_component_frequency(
                status.family, item["code"], item["component"], 0, *expected_frequency
            )
            _check_progress(item, frequency, cutoff_km, counts)
    return counts


def _report(session):
    batch, run = _publication(session)
    vehicles = session.scalars(
        select(ImportedVehicle).where(ImportedVehicle.batch_id == batch.id)
    ).all()
    statuses = session.scalars(
        select(DerivedPreventiveStatus)
        .where(DerivedPreventiveStatus.calculation_run_id == run.id)
        .order_by(DerivedPreventiveStatus.padron)
    ).all()
    fleet = {v.padron: [v.padron, v.plate, v.operational_status, v.family] for v in vehicles}
    readings, _ = read_odometer_batch(session, batch.id, fleet)
    km = {padron: cumulative_readings(rows) for padron, rows in readings.items()}
    cutoff = _cutoff(session, batch.id, statuses)
    plans = _package_rows(session, batch.id, "PlanComponentes")
    masters = _package_rows(session, batch.id, "Maestro")
    sales = _package_rows(session, batch.id, "Salidas")
    sources = {
        "PlanComponentes": [row.values for row in plans],
        "Maestro": [row.values for row in masters],
    }
    reference = load_reference()
    erp_counts, expected_frequency = _verify_erp(sources, sales, fleet, km, cutoff, reference)
    context = build_component_context(plans, masters, sales, fleet, readings, cutoff)
    catalog = build_package_catalog(plans, masters)
    counts = _verify_packages(statuses, catalog, context, reference, expected_frequency, km, cutoff)
    return {
        "batch_key": batch.batch_key,
        "calculation_id": str(run.id),
        "cutoff": cutoff.isoformat(),
        "vehicles": len(vehicles),
        **erp_counts,
        **counts,
        "legacy_sha256": hashlib.sha256(LEGACY_PATH.read_bytes()).hexdigest(),
    }


def main():
    engine = build_engine(get_settings().database_url)
    try:
        with build_session_factory(engine)() as session:
            print(json.dumps(_report(session), indent=2))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
