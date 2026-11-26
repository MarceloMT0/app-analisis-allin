from dataclasses import replace
from datetime import date
from unittest.mock import Mock

import pytest
from allin_core.analysis import build_analysis_movements
from allin_core.erp_events import salidas_netas_por_anulacion
from allin_core.maintenance_package import PlanSourceRow
from allin_worker.analysis_artifacts import AnalysisArtifacts
from allin_worker.analysis_incremental import movement_order, reconcile_analysis
from allin_worker.vehicle_sales import prepare_vehicle_sales
from test_analysis_artifacts import _net_sales
from test_phase_cache import _new_cache
from test_phase_cache import db as db

DAY = date(2026, 9, 1)
CUTOFF = date(2026, 9, 3)


def _publish(phases, signature, sales, fleet, odometer, *, legacy=False):
    archive = AnalysisArtifacts(phases)
    counts = {}
    index = prepare_vehicle_sales(sales, fleet, CUTOFF)
    rows_for = Mock(wraps=index.rows_for)
    index.rows_for = rows_for
    result = phases.call(
        "analysis_net",
        (),
        reconcile_analysis,
        phases,
        [],
        [],
        sales,
        fleet,
        odometer,
        CUTOFF,
        salidas_netas_por_anulacion,
        counts,
        archive=archive,
        sales_index=lambda: index,
        artifact_restore=archive.restore,
        artifact_value=None if legacy else archive.store,
        precomputed_signature=signature,
    )
    expected = build_analysis_movements([], [], sales, fleet, odometer, CUTOFF)
    assert sorted(result[0], key=movement_order) == sorted(expected, key=movement_order)
    return counts, rows_for.call_args_list, archive.timings


def test_analysis_keeps_later_km_and_selects_only_changed_pads_for_reconciliation(db):
    factory, batch_id = db
    sales = _net_sales()
    fleet = {padron: [padron, "", "", "QA"] for padron in ("100", "200", "300")}
    odometer = {padron: [(DAY, 100.0, 100.0)] for padron in fleet}
    with factory.begin() as session:
        first = _new_cache(session, batch_id)
        try:
            counts, scans, _ = _publish(first, "baseline", sales, fleet, odometer)
            assert counts == {"conserved": 0, "rebuilt": 3, "removed": 0}
            assert scans == []
        finally:
            first.close()

        fleet.pop("300")
        fleet["400"] = ["400", "", "", "QA"]
        odometer["200"].append((date(2026, 9, 2), 50.0, 150.0))
        odometer["400"] = [(DAY, 200.0, 200.0)]
        sales[0] = replace(sales[0], values={**sales[0].values, "Sede": "CALLAO"})
        sales.append(PlanSourceRow(5, {**sales[0].values, "Padron": "400"}))
        current = _new_cache(session, batch_id)
        try:
            counts, scans, metrics = _publish(current, "partial", sales, fleet, odometer)
            assert counts == {"conserved": 1, "rebuilt": 2, "removed": 1}
            assert len(scans) == 1 and set(scans[0].args[0]) == {"100", "400"}
            assert metrics["blocks_kept"] == 1
        finally:
            current.close()


def test_analysis_reuses_flat_legacy_movements_with_matching_evidence(db):
    factory, batch_id = db
    sales = _net_sales()
    fleet = {padron: [padron, "", "", "QA"] for padron in ("100", "200", "300")}
    with factory.begin() as session:
        first = _new_cache(session, batch_id)
        try:
            _publish(first, "legacy", sales, fleet, {}, legacy=True)
        finally:
            first.close()

        current = _new_cache(session, batch_id)
        try:
            counts, scans, _ = _publish(current, "current", sales, fleet, {})
            assert counts == {"conserved": 3, "rebuilt": 0, "removed": 0}
            assert len(scans) == 1 and set(scans[0].args[0]) == set()
        finally:
            current.close()


def test_sales_index_hashes_only_eligible_rows_and_refuses_misaligned_source_rows():
    original = [
        PlanSourceRow(
            position,
            {"Padron": padron, "Fecha Movimiento": movement_date, "Cantidad": 1, "Sede": "LIMA"},
        )
        for position, (padron, movement_date) in enumerate(
            [
                ("900", "2026-09-03"),
                ("100", "invalid"),
                ("100", "2026-09-04"),
                ("100", "2026-09-03"),
            ],
            1,
        )
    ]
    prepared = prepare_vehicle_sales(original, {"100"}, CUTOFF)
    expected = prepare_vehicle_sales(original[-1:], {"100"}, CUTOFF)
    assert prepared.full == expected.full
    assert prepared.operational == expected.operational
    assert prepared.last_days == {"100": CUTOFF}
    assert prepared.rows_for({"100"}) == original[1:]
    original.append(PlanSourceRow(5, dict(original[-1].values)))
    with pytest.raises(ValueError, match="zip"):
        prepared.rows_for({"100"})
