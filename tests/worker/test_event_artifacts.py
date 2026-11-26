import gzip
import json
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from types import SimpleNamespace

import pytest
from allin_core.component_progress import ComponentContext
from allin_core.source_fingerprints import odometer_digest
from allin_worker import event_artifacts
from allin_worker.event_artifacts import EventArtifacts
from allin_worker.event_block_codec import decode_event_block, encode_event_block
from allin_worker.phase_cache import canonical, decode
from allin_worker.vehicle_sales import prepare_vehicle_sales


def test_odometer_fingerprints_preserve_canonical_row_bytes():
    day = date(2026, 11, 18)
    rows = [
        (day, Decimal("7.1250"), 3),
        (day, Decimal("7.1250"), 4),
        (day, -0.0, 8),
        (day, 1e-16, 10),
        (datetime(2026, 11, 18, 3), 2e20, 12),
        (day, 1, None),
    ]
    expected = sha256()
    for when, distance, row in rows:
        encoded = json.dumps(
            [when.isoformat(), float(distance), row],
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
            allow_nan=False,
        )
        expected.update((encoded + "\n").encode())
    assert odometer_digest(rows) == expected.hexdigest()
    with pytest.raises(ValueError):
        odometer_digest([(day, float("nan"), 3)])


def test_event_block_codec_preserves_typed_keys_payloads_and_old_blocks():
    day = date(2026, 11, 18)
    block = {
        "evidence_rows": {
            ("A", "FILTRO"): [{"date": day, "$": "literal", "quantity": Decimal("7.1250")}],
        },
        "historical_events": [[day, "OT-1", "A", (1, 2)], [day, "OT-1", "A", (3,)]],
        "liquid_net_rows": [{"site": "LIMA", "void": None}],
    }
    encoded = encode_event_block(block)
    assert encode_event_block(dict(reversed(list(block.items())))) == encoded
    assert decode_event_block(json.loads(encoded)) == block
    assert decode_event_block(json.loads(canonical(block))) == block


def test_event_evidence_block_preserves_compact_utf8_and_rejects_nonfinite_values():
    block = {"z": "Verificación", "a": [False, 0, None]}
    expected = '{"event-evidence-v2":{"a":[false,0,null],"z":"Verificación"}}'.encode()
    assert encode_event_block(block) == expected
    assert decode_event_block(json.loads(expected)) == block
    with pytest.raises(ValueError, match="Out of range float"):
        encode_event_block({"quantity": float("nan")})
    with pytest.raises(ValueError, match="Tipo inválido"):
        decode_event_block({"event-evidence-v2": {"$": "unknown", "v": {}}})


@pytest.fixture
def event_context():
    cutoff = date(2026, 11, 18)
    return ComponentContext(
        cutoff=cutoff,
        km={"A": [(cutoff, 10.0, 10.0)], "B": [(cutoff, 20.0, 20.0)]},
        latest={("A", "FILTRO", "MOTOR"): [cutoff, "OT-1", "A"]},
        exact_frequency={},
        component_frequency={},
        frequency_rows={},
        component_frequency_rows={},
        evidence_rows={},
        ambiguous_codes=set(),
        recorded_exact={},
        recorded_component={},
        independent_policies={},
        historical_events=[[cutoff, "OT-1", "A"], [cutoff, "OT-2", "B"], [cutoff, "OT-3", "A"]],
        output_interval_events=None,
        insufficient_outputs=[{"padron": p, "order": n} for n, p in enumerate(("A", "B", "A"))],
    )


def test_event_blocks_preserve_interleaved_evidence_and_reuse_it_after_new_km(
    monkeypatch, event_context
):
    original = event_context
    cutoff = original.cutoff
    archive = EventArtifacts(SimpleNamespace(session=None))
    blobs = {}
    monkeypatch.setattr(archive, "_save", blobs.update)
    monkeypatch.setattr(archive, "_payloads", lambda signatures: {s: blobs[s] for s in signatures})
    signatures = {"A": "a", "B": "b"}
    legacy = original, signatures, signatures
    assert archive.restore(legacy) == legacy

    manifest = archive.store(legacy)
    assert archive.restore(manifest) == legacy
    kept = archive.read(manifest, {"A"}, set())
    assert kept.km == {}
    assert kept.historical_events == [original.historical_events[i] for i in (0, 2)]
    assert kept.insufficient_outputs == [original.insufficient_outputs[i] for i in (0, 2)]

    archive.remember(manifest, {"A", "B"}, {"A"})
    changed = replace(original, km={**original.km, "A": [(cutoff, 15.0, 15.0)]})
    current = archive.store((changed, signatures, {**signatures, "A": "more-km"}))
    assert archive.timings["vehicle_blocks_kept"] == 2
    assert archive.timings["km_blocks_kept"] == 1
    assert archive.timings["blocks_staged"] == 1
    assert current["vehicles"] == manifest["vehicles"]
    assert current["km"]["A"] != manifest["km"]["A"]
    assert current["km"]["B"] == manifest["km"]["B"]
    assert archive.restore(current)[0] == changed

    base_signature = "a" * 64
    source = SimpleNamespace(phase="events_base", payload=gzip.compress(canonical(current)))
    archive.session = SimpleNamespace(
        get=lambda _model, signature: source if signature == base_signature else None
    )
    added = [cutoff, "OT-4", "B"]
    unchanged = changed.historical_events[1]
    with_minimum = replace(
        changed,
        latest={("B", "FILTRO", "MOTOR"): added},
        historical_events=[unchanged, added, unchanged],
        insufficient_outputs=[],
    )
    archive.preserve_minimums(base_signature, changed, with_minimum)
    adjusted = archive.store((with_minimum, {}, {}))
    assert adjusted["base"] == base_signature
    assert set(adjusted["changes"]) == {"latest", "historical_events", "insufficient_outputs"}
    assert adjusted["changes"]["historical_events"][2] == [added]
    assert archive.restore(decode(json.loads(canonical(adjusted)))) == (with_minimum, {}, {})
    with pytest.raises(ValueError, match="recuperar el ajuste"):
        archive.restore({**adjusted, "base": "missing"})
    source.phase = "unrelated"
    with pytest.raises(ValueError, match="recuperar el ajuste"):
        archive.restore(adjusted)


def test_event_blocks_keep_storage_contract_and_repair_only_the_bad_block(
    monkeypatch, event_context
):
    token = object()
    run_id = "test-publication"
    archive = EventArtifacts(SimpleNamespace(session=token, run=SimpleNamespace(id=run_id)))
    source = replace(
        event_context,
        historical_events=[*event_context.historical_events, event_context.historical_events[-1]],
    )
    blobs = {}
    writes, reads = [], []

    def write(session, run, phase, upload_table, staged, repair, *, binary):
        assert (session, run, phase, upload_table, binary) == (
            token,
            run_id,
            "event_block",
            "allin_event_block_upload",
            True,
        )
        writes.append((len(staged), set(repair)))
        blobs.update(staged)

    def read(session, phase, signatures):
        assert (session, phase) == (token, "event_block")
        reads.append(set(signatures))
        return {key: blobs[key] for key in signatures if key in blobs}

    monkeypatch.setattr(event_artifacts, "write_phase_blocks", write)
    monkeypatch.setattr(event_artifacts, "read_phase_blocks", read)
    ticks = iter(range(10, 40))
    monkeypatch.setattr(event_artifacts, "perf_counter", lambda: next(ticks))
    keys = {"A": "a", "B": "b"}
    manifest = archive.store((source, keys, keys))
    assert manifest["order"]["historical_events"] == [["A", 1], ["B", 1], ["A", 2]]
    assert writes == [(4, set())]
    assert archive.timings == {
        "block_encode_ms": 1000,
        "block_persist_ms": 1000,
        "vehicle_blocks_kept": 0,
        "km_blocks_kept": 0,
        "blocks_staged": 4,
        "block_bytes_staged": sum(map(len, blobs.values())),
    }
    assert all(
        blob == gzip.compress(gzip.decompress(blob), compresslevel=1, mtime=0)
        for blob in blobs.values()
    )
    kept = archive.read(manifest, {"A"}, {"B"})
    vehicle, km = manifest["vehicles"]["A"], manifest["km"]["B"]
    assert reads == [{vehicle, km}]
    assert kept.km == {"B": source.km["B"]}
    assert kept.historical_events == [source.historical_events[i] for i in (0, 2, 3)]
    assert archive.timings["block_fetch_ms"] == archive.timings["block_read_ms"] == 1000

    del blobs[vehicle]
    with pytest.raises(ValueError, match="No se pudo leer el bloque"):
        archive.read(manifest, {"A"}, {"B"})
    assert archive.repair == {vehicle}
    assert archive.restore(archive.store((source, keys, keys)))[0] == source
    assert writes[-1] == (4, {vehicle})


def test_event_minimums_keep_only_changed_fields_and_validate_ranges(monkeypatch, event_context):
    archive = EventArtifacts(SimpleNamespace(session=None))
    baseline = event_context
    current = replace(
        baseline,
        cutoff=baseline.cutoff + timedelta(days=1),
        km=dict(baseline.km),
        historical_events=[*baseline.historical_events[:2]],
        output_interval_events=[baseline.historical_events[0]],
    )
    ticks = iter((2, 3))
    monkeypatch.setattr(event_artifacts, "perf_counter", lambda: next(ticks))
    archive.preserve_minimums("baseline", baseline, current)
    delta = archive.store((current, {}, {}))
    assert delta["changes"] == {
        "cutoff": ("value", current.cutoff),
        "historical_events": ("sequence", [[0, 2]], []),
        "output_interval_events": ("value", current.output_interval_events),
    }
    assert archive.timings["minimum_delta_ms"] == 1000
    assert event_artifacts._apply_context_delta(baseline, delta["changes"]) == current
    assert archive.split({"format": "event-vehicles-v1"})
    assert not archive.split({"format": "other"})

    history = baseline.historical_events
    for span in ([-1, 1], [0, 0], [2, 2]):
        with pytest.raises(ValueError, match="Rango inválido"):
            event_artifacts._restore_sequence_delta(history, [span])
    assert event_artifacts._restore_sequence_delta(history, [[0, 3]]) == history


def test_event_minimums_encode_added_rows_and_keep_only_changed_mapping_values(event_context):
    history = event_context.historical_events
    added = [[event_context.cutoff, number, "A"] for number in ("OT-4", "OT-5")]
    changed = [history[0], history[2], *added, history[1]]
    ranges, additions = event_artifacts._sequence_delta(history, changed)
    assert ranges == [[0, 1], [2, 3], [1, 1]]
    assert additions == added
    assert event_artifacts._restore_sequence_delta(history + additions, ranges) == changed
    assert event_artifacts._field_delta(
        {"unchanged": 2, "changed": 3}, {"unchanged": 2, "changed": 4}
    ) == (
        "mapping",
        {"changed": 4},
        set(),
    )
    assert event_artifacts._field_delta({2: "old"}, None) == ("value", None)


def test_event_odometer_snapshot_refuses_nonfinite_rows(event_context):
    with pytest.raises(ValueError, match="Out of range float"):
        event_artifacts._encode_km_rows([(event_context.cutoff, float("nan"), 1)])


def test_shared_sales_index_preserves_provenance_order_and_excludes_site_for_events():
    def row(number, padron, day, site):
        return SimpleNamespace(
            row_number=number, values={"Padron": padron, "Fecha Movimiento": day, "Sede": site}
        )

    rows = [
        row(9, "A", "2026-11-18", "LIMA"),
        row(2, "B", "2026-11-17", "LIMA"),
        row(1, "A", "2026-11-19", "LIMA"),
    ]
    cutoff = date(2026, 11, 18)
    indexed = prepare_vehicle_sales(rows, {"A", "B"}, cutoff)
    correction = row(9, "A", "2026-11-18", "CUSCO")
    changed = prepare_vehicle_sales([correction, *rows[1:]], {"A", "B"}, cutoff)
    assert indexed.operational == changed.operational
    assert indexed.full["A"] != changed.full["A"]
    assert indexed.last_days["A"] == cutoff
    assert indexed.rows_for({"A"}) == [rows[0], rows[2]]
    assert indexed.rows_for({"A", "B"}) == rows
