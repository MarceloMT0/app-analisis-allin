import gzip
import json
from dataclasses import astuple, replace
from datetime import date
from decimal import Decimal
from hashlib import sha256
from types import SimpleNamespace

import pytest
from allin_core.analysis import AnalysisMovement, build_analysis_movements
from allin_core.erp_events import salidas_netas_por_anulacion
from allin_core.maintenance_package import PlanSourceRow
from allin_persistence.performance_models import PhaseArtifact
from allin_worker import analysis_artifacts
from allin_worker.analysis_artifacts import FORMAT, PHASE, AnalysisArtifacts
from allin_worker.analysis_incremental import movement_order, reconcile_analysis
from allin_worker.phase_cache import canonical, decode
from allin_worker.vehicle_sales import prepare_vehicle_sales
from test_phase_cache import _new_cache
from test_phase_cache import db as db


def _movement():
    return AnalysisMovement(
        movement_date=date(2026, 11, 18),
        movement_month="2026-11",
        work_order="OT-1",
        padron="A",
        family="FAMILIA",
        code="QA.N",
        description="Filtro de verificación",
        quantity=2.5,
        unit="UN",
        condition="NUEVO",
        movement_count=2,
        component="FILTRO",
        system="MOTOR",
        frequency_km=10000.0,
        reference_price=3.0,
        currency="PEN",
        estimated_cost=7.5,
        odometer_km=4500.125,
        site_slices=(
            {
                "site": "LIMA",
                "quantity": "2.5",
                "movement_count": 2,
                "estimated_cost": "7.50",
                "source_rows": [{"row": 99, "site_raw": "Lima"}],
            },
        ),
    )


def test_analysis_blocks_preserve_exact_order_and_rebuild_a_missing_vehicle(monkeypatch):
    sample = _movement()
    second = replace(sample, padron="B", work_order="OT-2")
    third = replace(sample, work_order="OT-3")
    value = [second, sample, third], {"A": "a", "B": "b", "VACIO": "c"}
    blobs = {}
    saved = []

    def write(_session, _run, _phase, _stage, payloads, repair):
        blobs.update(payloads)
        saved.append((set(payloads), repair.copy()))

    monkeypatch.setattr(
        "allin_worker.analysis_artifacts.read_phase_blocks",
        lambda _session, _phase, keys: {key: blobs[key] for key in keys if key in blobs},
    )
    monkeypatch.setattr("allin_worker.analysis_artifacts.write_phase_blocks", write)
    archive = AnalysisArtifacts(SimpleNamespace(session=None, run=SimpleNamespace(id=None)))
    manifest = archive.store(value)
    assert manifest["order"] == [["B", 1], ["A", 2]]
    assert archive.restore(value) == value
    assert archive.restore(manifest) == value

    lost = manifest["blocks"]["B"]
    blobs.pop(lost)
    with pytest.raises(ValueError, match="recuperar"):
        archive.restore(manifest)
    kept, failed = archive.retain(manifest, {"A", "B", "VACIO"})
    assert kept == [sample, third]
    assert failed == {"B"}

    rebuilt = archive.store(value)
    assert rebuilt == manifest
    assert saved[-1] == ({lost}, {lost})
    assert archive.restore(rebuilt) == value


def _net_sales():
    return [
        PlanSourceRow(
            index,
            {
                "Fecha Movimiento": "2026-09-01",
                "Orden Mantenimiento": f"OT-{index}",
                "Padron": padron,
                "Codigo Producto": "FILTRO.N",
                "Descripcion": "Filtro de verificación",
                "Cantidad": 2,
                "Unidad": "UN",
                "Sede": "LIMA",
            },
        )
        for index, padron in enumerate(("100", "100", "200", "300"), 1)
    ]


def _publish_net(phases, sales, signature):
    fleet = {padron: [padron, "", "", "QA"] for padron in ("100", "200", "300")}
    cutoff = date(2026, 9, 3)
    archive = AnalysisArtifacts(phases)
    counts = {}
    movements, _ = phases.call(
        "analysis_net",
        (),
        reconcile_analysis,
        phases,
        [],
        [],
        sales,
        fleet,
        {},
        cutoff,
        salidas_netas_por_anulacion,
        counts,
        sales_index=lambda: prepare_vehicle_sales(sales, fleet, cutoff),
        archive=archive,
        artifact_value=archive.store,
        artifact_restore=archive.restore,
        precomputed_signature=signature,
    )
    expected = sorted(
        build_analysis_movements([], [], sales, fleet, {}, cutoff), key=movement_order
    )
    assert len(expected) == 4
    assert movements == expected
    return counts, archive.timings


@pytest.mark.parametrize("corruption", ["empty", "same-padron-shortened"])
def test_partial_analysis_repairs_changed_content_under_a_previous_block_signature(db, corruption):
    factory, batch_id = db
    with factory.begin() as session:
        sales = _net_sales()
        first = _new_cache(session, batch_id)
        try:
            assert _publish_net(first, sales, "initial")[0]["rebuilt"] == 3
        finally:
            first.close()
        manifest = decode(
            json.loads(gzip.decompress(session.get(PhaseArtifact, "initial").payload))
        )
        damaged = session.get(PhaseArtifact, manifest["blocks"]["100"])
        original = damaged.payload
        original_raw = gzip.decompress(original)
        assert original_raw.startswith(b"J")
        rows = json.loads(original_raw[1:])
        assert len(rows) == 2
        shortened = [] if corruption == "empty" else rows[:1]
        damaged.payload = gzip.compress(b"J" + json.dumps(shortened).encode(), mtime=0)
        session.flush()

        sales[-1] = replace(sales[-1], values={**sales[-1].values, "Cantidad": 3})
        current = _new_cache(session, batch_id)
        try:
            counts, timings = _publish_net(current, sales, "partial")
            assert counts == {"conserved": 1, "rebuilt": 2, "removed": 0}
            assert timings["blocks_unavailable"] == 1
            assert timings["blocks_kept"] == 1
        finally:
            current.close()
        session.refresh(damaged)
        assert damaged.payload == original
        assert damaged.source_run_id == first.run.id


@pytest.mark.parametrize("typed", [False, True])
def test_analysis_block_keeps_compatible_raw_bytes_in_both_encodings(db, typed):
    factory, batch_id = db
    movement = _movement()
    if typed:
        movement = replace(movement, quantity=Decimal("2.50"))
        raw = b"T" + canonical([movement])
    else:
        raw = (
            b"J"
            + json.dumps(
                [astuple(movement)],
                ensure_ascii=False,
                separators=(",", ":"),
                default=date.isoformat,
            ).encode()
        )
    expected_signature = sha256(FORMAT.encode() + raw).hexdigest()

    with factory.begin() as session:
        phases = _new_cache(session, batch_id)
        try:
            archive = AnalysisArtifacts(phases)
            value = [movement], {"A": "key"}
            manifest = archive.store(value)
            assert manifest["blocks"] == {"A": expected_signature}
            artifact = session.get(PhaseArtifact, expected_signature)
            assert artifact.payload == gzip.compress(raw, compresslevel=1, mtime=0)
            restored = archive.restore(manifest)
            assert restored == value
            if typed:
                assert type(restored[0][0].quantity) is Decimal
            else:
                invalid = replace(movement, quantity=float("nan"))
                with pytest.raises(ValueError, match="Out of range float"):
                    archive.store(([invalid], {}))
        finally:
            phases.close()


@pytest.mark.parametrize("order", [[("A", 0), ("A", 1)], [("A", 2)], []])
def test_analysis_does_not_restore_a_malformed_record_order(db, order):
    factory, batch_id = db
    with factory.begin() as session:
        phases = _new_cache(session, batch_id)
        try:
            archive = AnalysisArtifacts(phases)
            manifest = archive.store(([_movement()], {}))
            with pytest.raises(ValueError, match="Orden inválido|Faltan movimientos"):
                archive.restore({**manifest, "order": order})
        finally:
            phases.close()


def test_analysis_detects_valid_bytes_with_an_unknown_format_or_wrong_padron(db):
    factory, batch_id = db
    raw = b"U{}"
    unsupported = sha256(FORMAT.encode() + raw).hexdigest()
    with factory.begin() as session:
        phases = _new_cache(session, batch_id)
        try:
            archive = AnalysisArtifacts(phases)
            manifest = archive.store(([_movement()], {}))
            stored = manifest["blocks"]["A"]
            session.add(
                PhaseArtifact(
                    signature=unsupported,
                    phase=PHASE,
                    source_run_id=phases.run.id,
                    payload=gzip.compress(raw, mtime=0),
                )
            )
            assert archive.retain({"blocks": {"B": stored, "C": unsupported}}, {"B", "C"}) == (
                [],
                {"B", "C"},
            )
            assert archive.restore(manifest) == ([_movement()], {})
        finally:
            phases.close()


def test_analysis_reports_separate_encode_decode_fetch_and_write_times(db, monkeypatch):
    factory, batch_id = db
    with factory.begin() as session:
        phases = _new_cache(session, batch_id)
        try:
            archive = AnalysisArtifacts(phases)
            ticks = iter((10.0, 10.125, 10.375, 11.0, 11.25, 11.75))
            monkeypatch.setattr(analysis_artifacts, "perf_counter", lambda: next(ticks))
            value = [_movement()], {}
            manifest = archive.store(value)
            assert archive.timings["block_encode_ms"] == 125
            assert archive.timings["block_persist_ms"] == 250
            assert archive.timings["blocks_staged"] == 1
            artifact = session.get(PhaseArtifact, manifest["blocks"]["A"])
            assert archive.timings["block_bytes_staged"] == len(artifact.payload)
            assert archive.restore(manifest) == value
            assert archive.timings == {
                "block_fetch_ms": 250,
                "block_decode_ms": 500,
                "blocks_read": 1,
                "blocks_unavailable": 0,
            }
        finally:
            phases.close()
