import gzip
import json
from datetime import date, timedelta

import pytest
from allin_core.component_progress import RecordedComponentChange, build_component_context
from allin_core.erp_events import salidas_netas_por_anulacion
from allin_core.maintenance_package import PlanSourceRow
from allin_core.preventive_status import OdometerReading
from allin_core.source_fingerprints import odometer_digest
from allin_persistence.performance_models import PhaseArtifact
from allin_worker.event_artifacts import EventArtifacts
from allin_worker.event_block_codec import decode_event_block, encode_event_block
from allin_worker.event_context import build_scoped_context
from allin_worker.phase_cache import decode
from allin_worker.vehicle_sales import prepare_vehicle_sales
from test_phase_cache import _new_cache
from test_phase_cache import db as db

CUTOFF = date(2026, 9, 3)
DAY = date(2026, 9, 1)
MASTER = [
    PlanSourceRow(
        2,
        {
            "Codigo Producto": "QA.N",
            "Componente Controlado": "FILTRO",
            "Sistema": "MOTOR",
            "Activo en Ficha": "SI",
        },
    )
]


def _inputs():
    fleet = {padron: [padron, "", "", "FAMILIA QA"] for padron in ("100", "200", "300", "400")}
    sales = [
        PlanSourceRow(
            index,
            {
                "Padron": padron,
                "Fecha Movimiento": DAY.isoformat(),
                "Orden Mantenimiento": f"OT-{index}",
                "Codigo Producto": "QA.N",
                "Descripcion": "Cambio con verificación",
                "Cantidad": 5,
                "Unidad": "UN",
            },
        )
        for index, padron in enumerate(fleet, 1)
    ]
    readings = {padron: [OdometerReading(DAY, 100, 1)] for padron in fleet}
    return sales, fleet, readings


def _publish(phases, signature, sales, fleet, readings, recorded=(), *, legacy_length=None):
    km_signatures = {
        padron: odometer_digest(
            (row.reading_date, row.distance_km, row.source_order) for row in rows
        )
        for padron, rows in readings.items()
    }
    archive = EventArtifacts(phases)
    counts = {}
    value = phases.call(
        "events",
        (),
        build_scoped_context,
        phases,
        [],
        MASTER,
        sales,
        fleet,
        readings,
        km_signatures,
        CUTOFF,
        recorded,
        [],
        set(),
        salidas_netas_por_anulacion,
        counts,
        archive=archive,
        sales_index=lambda: prepare_vehicle_sales(sales, fleet, CUTOFF),
        artifact_restore=archive.restore,
        artifact_value=archive.store
        if legacy_length is None
        else lambda value: value[:legacy_length],
        precomputed_signature=signature,
    )
    assert value[0] == build_component_context(
        [], MASTER, sales, fleet, readings, CUTOFF, recorded, output_interval_families=set()
    )
    assert value[0].evidence_rows
    return value[0], counts, archive.timings


def _manifest(session, signature):
    return decode(json.loads(gzip.decompress(session.get(PhaseArtifact, signature).payload)))


def test_current_events_keep_only_unchanged_evidence_and_refresh_new_km_at_the_right_cutoff(db):
    factory, batch_id = db
    sales, fleet, readings = _inputs()
    with factory.begin() as session:
        first = _new_cache(session, batch_id)
        try:
            before, counts, _ = _publish(first, "baseline", sales, fleet, readings)
            assert counts == {"conserved": 0, "rebuilt": 4, "removed": 0}
        finally:
            first.close()
        prior = _manifest(session, "baseline")
        evidence = session.get(PhaseArtifact, prior["vehicles"]["100"])
        raw = gzip.decompress(evidence.payload)
        assert encode_event_block(decode_event_block(json.loads(raw))) == raw
        assert b"evidence_rows" in raw

        readings["100"].append(OdometerReading(date(2026, 9, 2), 30, 2))
        readings["300"].append(OdometerReading(CUTOFF, 50, 3))
        sales[1] = PlanSourceRow(2, {**sales[1].values, "Cantidad": 8})
        fleet.pop("400")
        readings.pop("400")
        recorded = (
            RecordedComponentChange(
                "confirmed", 2, "300", CUTOFF, "OT-MP", None, "QA.N", "FILTRO", "MOTOR", 1, "UN"
            ),
            RecordedComponentChange(
                "future",
                2,
                "100",
                CUTOFF + timedelta(days=1),
                "OT-FUTURE",
                None,
                "QA.N",
                "FILTRO",
                "MOTOR",
                1,
                "UN",
            ),
        )
        current = _new_cache(session, batch_id)
        try:
            current.run.published_at = first.run.published_at + timedelta(seconds=1)
            after, counts, timings = _publish(current, "partial", sales, fleet, readings, recorded)
            assert counts == {"conserved": 1, "rebuilt": 2, "removed": 1, "km_series_only": 1}
            assert _timeline(after, "100") == _timeline(before, "100")
            assert after.km["100"][-1][2] == 130
            assert after.recorded_exact["300", "FILTRO", "MOTOR", "QA.N"].odometer_km == 150
            assert all(key[0] != "100" for key in after.recorded_exact)
            assert timings["vehicle_blocks_kept"] == 1
            assert timings["km_blocks_kept"] == 0
        finally:
            current.close()
        updated = _manifest(session, "partial")
        assert updated["vehicles"]["100"] == prior["vehicles"]["100"]
        assert updated["km"]["100"] != prior["km"]["100"]
        assert "400" not in updated["vehicles"]


def _timeline(context, padron):
    return [row for row in context.historical_events if row[2] == padron]


@pytest.mark.parametrize("legacy_length", [2, 3])
def test_events_recognize_the_previous_complete_context_tuple(db, legacy_length):
    factory, batch_id = db
    sales, fleet, readings = _inputs()
    with factory.begin() as session:
        first = _new_cache(session, batch_id)
        try:
            _publish(first, "legacy", sales, fleet, readings, legacy_length=legacy_length)
        finally:
            first.close()
        current = _new_cache(session, batch_id)
        try:
            _, counts, _ = _publish(current, "current", sales, fleet, readings)
            assert counts["conserved"] == (4 if legacy_length == 3 else 0)
            assert counts["rebuilt"] == (0 if legacy_length == 3 else 4)
        finally:
            current.close()


def test_events_rebuild_when_a_selected_vehicle_artifact_is_unreadable(db):
    factory, batch_id = db
    sales, fleet, readings = _inputs()
    with factory.begin() as session:
        first = _new_cache(session, batch_id)
        try:
            _publish(first, "baseline", sales, fleet, readings)
        finally:
            first.close()
        previous = _manifest(session, "baseline")
        selected = session.get(PhaseArtifact, previous["vehicles"]["100"])
        payload = selected.payload
        selected.payload = b"bad gzip"
        current = _new_cache(session, batch_id)
        try:
            _, counts, _ = _publish(current, "partial", sales, fleet, readings)
            assert counts == {"conserved": 0, "rebuilt": 4, "removed": 0}
        finally:
            current.close()
        session.flush()
        session.refresh(selected)
        assert selected.payload == payload


def test_forced_events_use_current_sources_without_incremental_evidence(db):
    factory, batch_id = db
    sales, fleet, readings = _inputs()
    with factory.begin() as session:
        phases = _new_cache(session, batch_id, force=True)
        try:
            _, counts, timings = _publish(phases, "forced", sales, fleet, readings)
            assert counts == {}
            assert "previous_fetch_ms" not in timings
            assert phases.metrics["events"]["reason"] == "forced"
        finally:
            phases.close()
