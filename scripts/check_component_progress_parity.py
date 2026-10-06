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
    CalculationRun,
    DerivedPreventiveStatus,
    ImportBatch,
    ImportedVehicle,
    build_session_factory,
)
from allin_worker.calculate_preventivos import _package_rows, _readings_for_vehicle, _source_rows
from check_next_mp_parity import LEGACY_PATH, load_reference
from sqlalchemy import create_engine, select


def main():
    engine = create_engine(get_settings().database_url, connect_args={"connect_timeout": 5})
    try:
        with build_session_factory(engine)() as session:
            batch = session.scalar(
                select(ImportBatch)
                .where(ImportBatch.status == "published")
                .order_by(ImportBatch.published_at.desc())
                .limit(1)
            )
            run = session.scalar(
                select(CalculationRun)
                .where(CalculationRun.batch_id == batch.id, CalculationRun.status == "published")
                .order_by(CalculationRun.published_at.desc())
                .limit(1)
            )
            vehicles = session.scalars(
                select(ImportedVehicle).where(ImportedVehicle.batch_id == batch.id)
            ).all()
            fleet = {
                v.padron: [v.padron, v.plate, v.operational_status, v.family] for v in vehicles
            }
            readings = {
                v.padron: _readings_for_vehicle(session, batch.id, v.padron) for v in vehicles
            }
            km = {p: cumulative_readings(rows) for p, rows in readings.items()}
            cutoff = preventive_cutoff_date(
                _source_rows(session, batch.id, "Parametros"), today=date.today()
            )
            sample = session.scalar(
                select(DerivedPreventiveStatus)
                .where(DerivedPreventiveStatus.calculation_run_id == run.id)
                .limit(1)
            )
            if sample and sample.next_maintenance_package.get("cutoff_date"):
                cutoff = date.fromisoformat(sample.next_maintenance_package["cutoff_date"])
            plans = _package_rows(session, batch.id, "PlanComponentes")
            masters = _package_rows(session, batch.id, "Maestro")
            sales = _package_rows(session, batch.id, "Salidas")
            selected = [
                r.values
                for r in sales
                if erp.as_date(r.values.get("Fecha Movimiento"))
                and erp.as_date(r.values.get("Fecha Movimiento")) <= cutoff
            ]
            reference = load_reference()
            net, audit = erp.salidas_netas_por_anulacion(selected, fleet)
            ref_net, ref_audit = reference.salidas_netas_por_anulacion(selected, fleet)
            assert (net, audit) == (ref_net, ref_audit), "Net movements differ from Excel generator"
            sources = {
                "Maestro": [r.values for r in masters],
                "PlanComponentes": [r.values for r in plans],
            }
            events = erp.build_salidas_eventos(sources, fleet, km, net, audit, False)[2]
            ref_events = reference.build_salidas_eventos(sources, fleet, km, net, audit, False)[2]
            # DEC-058 permits only condition fields to differ from frozen Excel.
            # All movement, identity, quantity, date, km and frequency fields must match.
            assert len(events) == len(ref_events), "Component event count differs"
            approved_condition_differences = 0
            for actual, frozen in zip(events, ref_events, strict=True):
                assert [v for i, v in enumerate(actual) if i not in {10, 13, 14}] == [
                    v for i, v in enumerate(frozen) if i not in {10, 13, 14}
                ], "Component event differs outside approved condition fields"
                codes = [c.strip().upper() for c in actual[3].split(" | ") if c.strip()]
                conditions = {"Reparado" if c.endswith((".R", ".U")) else "Nuevo" for c in codes}
                expected = "Reparado" if "Reparado" in conditions else "Nuevo"
                assert actual[13] == expected
                assert actual[10] == (expected if len(codes) == 1 else "Doble salida, revisar")
                expected_resolution = (
                    "Codigo unico"
                    if len(codes) == 1
                    else "Multicodigo; prevalece reparado"
                    if len(conditions) > 1
                    else "Multicodigo uniforme"
                )
                assert actual[14] == expected_resolution
                approved_condition_differences += actual != frozen
            expected_frequency = reference.build_family_component_frequency_lookup(
                sources["PlanComponentes"], sources["Maestro"]
            )
            assert (
                erp.build_family_component_frequency_lookup(
                    sources["PlanComponentes"], sources["Maestro"]
                )
                == expected_frequency
            )
            assert erp.build_last_change_index(events) == reference.build_last_change_index(events)
            event_count, net_count = len(events), len(net)
            del ref_net, ref_audit, net, audit, selected, ref_events
            context = build_component_context(plans, masters, sales, fleet, readings, cutoff)
            catalog = build_package_catalog(plans, masters)
            statuses = session.scalars(
                select(DerivedPreventiveStatus).where(
                    DerivedPreventiveStatus.calculation_run_id == run.id
                )
            ).all()
            counts = Counter()
            reference_km = reference.build_km_lookup(km)
            for status in statuses:
                original = status.next_maintenance_package
                # Existing catalog status avoids inventing a sequence for families with no plan.
                package = next_maintenance_package(
                    status.family,
                    status.next_maintenance_type,
                    original is not None and original["status"] != "no_family_plan",
                    catalog,
                )
                enriched = enrich_package(asdict(package), status.padron, context)
                if original and original.get("progress_version"):
                    for key in (
                        "changes",
                        "pending",
                        "inspection_groups",
                        "cutoff_date",
                        "cutoff_odometer_km",
                        "last_reading_date",
                        "progress_version",
                    ):
                        # JSON changes tuples into lists; compare through a JSON roundtrip.
                        assert original[key] == json.loads(json.dumps(enriched[key])), key
                    counts["persisted_packages_checked"] += 1
                for item in enriched["changes"] + enriched["pending"]:
                    p = item["progress"]
                    counts["parts"] += 1
                    counts["calculable" if p["percent"] is not None else "not_calculable"] += 1
                    counts["over_plan"] += p["over_plan"]
                    frequency, _ = reference.resolve_component_frequency(
                        status.family, item["code"], item["component"], 0, *expected_frequency
                    )
                    assert p["frequency_km"] == (frequency or None)
                    if p["percent"] is not None:
                        e = p["evidence"]
                        cutoff_km = reference.km_at_date_fast(reference_km, status.padron, cutoff)
                        # Independent arithmetic; deliberately not Excel's projected MP target.
                        distance = round(cutoff_km - e["odometer_km"], 3)
                        assert abs(p["distance_km"] - distance) <= 0.001
                        assert p["percent"] == round(p["distance_km"] / frequency * 100, 1)
            print(
                json.dumps(
                    {
                        "batch_key": batch.batch_key,
                        "calculation_id": str(run.id),
                        "cutoff": cutoff.isoformat(),
                        "vehicles": len(vehicles),
                        "net_movements": net_count,
                        "component_events": event_count,
                        "rule_differences": 0,
                        "approved_condition_differences": approved_condition_differences,
                        "condition_rules_version": erp.ERP_CONDITION_VERSION,
                        **counts,
                        "legacy_sha256": hashlib.sha256(LEGACY_PATH.read_bytes()).hexdigest(),
                    },
                    indent=2,
                )
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
