import gzip
import json
import os
import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID

import pytest
from allin_core.historical_life import HistoricalLifeEvent
from allin_core.maintenance_package import PlanSourceRow
from allin_persistence import CalculationRun, ImportBatch
from allin_persistence.performance_models import CalculationProductReference, PhaseArtifact
from allin_worker import phase_cache
from allin_worker.phase_cache import CachedPhases, canonical, decode
from test_compatibility_api import db as db


def _new_cache(session, batch_id, *, force=False):
    now = datetime.now(UTC)
    run = CalculationRun(
        batch_id=batch_id,
        calculation_type="preventive_status",
        status="published",
        rules_version="QA",
        operations_cutoff_at=now,
        published_at=now,
    )
    session.add(run)
    session.flush()
    return CachedPhases(session, run, force=force)


def _broken_deflate(payload):
    # The gzip header stays valid. The first DEFLATE block has a reserved type.
    return payload[:10] + b"\xff" + payload[11:]


def _damaged_artifact(payload, damage):
    if damage == "header":
        return b"not a gzip stream"
    if damage == "decimal":
        return gzip.compress(b'{"@":"Decimal","value":"dato-corrupto"}', mtime=0)
    return _broken_deflate(payload)


def test_cache_report_includes_native_process_memory():
    assert phase_cache.peak_memory_bytes() > 0


def test_unix_worker_peak_is_reported_in_bytes(monkeypatch):
    fake_resource = SimpleNamespace(
        RUSAGE_SELF=0, getrusage=lambda _: SimpleNamespace(ru_maxrss=42)
    )
    monkeypatch.setitem(sys.modules, "resource", fake_resource)
    with monkeypatch.context() as context:
        context.setattr(os, "name", "posix")
        peak = phase_cache.peak_memory_bytes()
    assert peak == 42 * 1024


def test_phase_timings_record_completed_and_failed_calls(monkeypatch):
    ticks = iter((1.0, 1.25, 2.0, 2.125))
    monkeypatch.setattr(phase_cache, "perf_counter", lambda: next(ticks))
    observer = SimpleNamespace(metrics={})
    token = phase_cache.current_phases.set(observer)

    @phase_cache.timed_phase("synthetic")
    def compute(fail):
        if fail:
            raise RuntimeError("QA")
        return 17

    try:
        assert compute(False) == 17
        with pytest.raises(RuntimeError, match="QA"):
            compute(True)
    finally:
        phase_cache.current_phases.reset(token)
    assert observer.metrics == {"synthetic": {"ms": 375.0, "calls": 2}}


@pytest.mark.parametrize("invalid", ["phase", "status", "undated"])
def test_artifacts_require_the_exact_phase_and_a_confirmed_publication(db, invalid):
    factory, _, batch_id = db
    with factory.begin() as session:
        earlier = _new_cache(session, batch_id)
        try:
            earlier.call("analysis", (), lambda: "earlier", precomputed_signature="earlier")
        finally:
            earlier.close()

        candidate = _new_cache(session, batch_id)
        try:
            candidate.call("analysis", (), lambda: "invalid", precomputed_signature="expected")
            if invalid == "phase":
                session.get(PhaseArtifact, "expected").phase = "state"
            elif invalid == "status":
                candidate.run.status = "calculating"
            else:
                candidate.run.published_at = None
        finally:
            candidate.close()

        current = _new_cache(session, batch_id)
        try:
            assert current.previous_payload("analysis", with_source=True) == (
                earlier.run.id,
                "earlier",
            )
            assert (
                current.call("analysis", (), lambda: "current", precomputed_signature="expected")
                == "current"
            )
            assert current.metrics["analysis"]["reason"] == "new signature"
            assert session.get(PhaseArtifact, "expected").source_run_id == current.run.id
        finally:
            current.close()


def test_phase_signatures_are_scoped_to_a_batch_unless_explicitly_shared(db):
    factory, _, first_id = db
    with factory.begin() as session:
        other = ImportBatch(
            batch_key="QA2",
            source_path="synthetic",
            status="staged",
            source_created_at=datetime.now(UTC),
            manifest={},
        )
        session.add(other)
        session.flush()
        first = _new_cache(session, first_id)
        second = _new_cache(session, other.id)
        try:

            def key(cache, *, across=False):
                return cache.signature("analysis", ("QA",), rules="rules", across_batches=across)

            assert key(first) != key(second)
            assert key(first, across=True) == key(second, across=True)
            assert key(first, across=True) != key(first)
            assert first.signature("analysis", ("QA",), rules="rules") == key(first)

            def value(text):
                return text

            assert first.call("analysis", (), value, "first") == "first"
            assert second.call("analysis", (), value, "second") == "second"
        finally:
            second.close()
            first.close()


def test_artifact_timings_measure_encoding_compression_and_persistence(db, monkeypatch):
    factory, _, batch_id = db
    with factory.begin() as session:
        cache = _new_cache(session, batch_id)
        timings = {}
        clock = iter((1.0, 2.0, 2.125, 2.375, 2.5, 2.75))
        monkeypatch.setattr(phase_cache, "perf_counter", lambda: next(clock))
        try:
            cache.call(
                "analysis",
                (),
                lambda: [1, 2],
                precomputed_signature="timed",
                artifact_metrics=timings,
            )
            artifact = session.get(PhaseArtifact, "timed")
            assert artifact.payload == gzip.compress(canonical([1, 2]), compresslevel=5, mtime=0)
            assert timings == {
                "artifact_encode_ms": 125.0,
                "artifact_compress_ms": 250.0,
                "artifact_persist_ms": 125.0,
                "artifact_bytes": len(artifact.payload),
            }
            assert cache.metrics["analysis"]["ms"] == 1750.0
        finally:
            cache.close()


def test_historical_event_fast_path_keeps_the_canonical_tuple_bytes():
    events = [
        HistoricalLifeEvent(
            date(2026, 11, 17),
            "OT-001",
            "01",
            "C1 | C2",
            "Revisión",
            "FILTRO",
            "MOTOR",
            Decimal("125.500"),
            None,
            {"revisada": True},
        ),
        HistoricalLifeEvent(
            "17/11/2026",
            "OT-002",
            1,
            "C2",
            "",
            "FILTRO",
            "MOTOR",
            -0.0,
            "NUEVO",
            False,
        ),
    ]
    assert canonical(("historical", events)) == canonical(("historical", list(map(tuple, events))))


def test_canonical_map_preserves_typed_bytes_without_serializing_each_text_key(monkeypatch):
    value = {
        "a ": Decimal("12.00"),
        "a": [date(2026, 11, 25), False],
        'a"': "quoted",
        "á\\": frozenset(("ñ", "á")),
        ("ref", UUID("00000000-0000-0000-0000-000000000001")): PlanSourceRow(
            18, {"Salida": "¡sí!", "Código": 3}
        ),
    }
    expected = (
        '{"@":"map","items":[["a ",{"@":"Decimal","value":"12.00"}],'
        '["a",[{"@":"date","value":"2026-11-25"},false]],["a\\"","quoted"],'
        '["á\\\\",{"@":"set","items":["á","ñ"]}],'
        '[{"@":"tuple","items":["ref",{"@":"UUID","value":"00000000-0000-0000-0000-000000000001"}]},'
        '{"@":"class","name":"allin_core.maintenance_package.PlanSourceRow","fields":'
        '{"row_number":18,"values":{"@":"map","items":[["Código",3],["Salida","¡sí!"]]}}}]]}'
    ).encode()
    dumps = json.dumps
    text_keys = []

    def capture_text_keys(value, **options):
        if isinstance(value, str) and options.get("sort_keys"):
            text_keys.append(value)
        return dumps(value, **options)

    monkeypatch.setattr(json, "dumps", capture_text_keys)
    assert canonical(value) == canonical(dict(reversed(tuple(value.items())))) == expected
    assert decode(json.loads(expected)) == value
    assert not text_keys


@pytest.mark.parametrize("damage", ["header", "deflate", "decimal"])
def test_damaged_phase_is_rebuilt_and_full_comparison_preserves_the_repaired_origin(db, damage):
    factory, _, batch_id = db
    phase, dependencies = "synthetic", ("frozen",)
    initial = [date(2026, 9, 3)]
    repaired = [date(2026, 9, 4)]
    with factory.begin() as session:
        first = _new_cache(session, batch_id)
        try:
            assert first.call(phase, dependencies, lambda: initial) == initial
        finally:
            first.close()
        signature = first.metrics[phase]["signature"]
        artifact = session.get(PhaseArtifact, signature)
        artifact.payload = _damaged_artifact(artifact.payload, damage)

        replacement = _new_cache(session, batch_id)
        metrics = {}
        try:
            assert (
                replacement.call(phase, dependencies, lambda: repaired, artifact_metrics=metrics)
                == repaired
            )
        finally:
            replacement.close()
        assert replacement.metrics[phase]["reason"] == "invalid artifact"
        artifact = session.get(PhaseArtifact, signature)
        assert metrics["artifact_bytes"] == len(artifact.payload)
        assert artifact.source_run_id == replacement.run.id
        repaired_bytes = artifact.payload

        reader = _new_cache(session, batch_id)
        try:
            assert reader.call(
                phase, dependencies, lambda: initial, product="analysis", artifact_restore=tuple
            ) == tuple(repaired)
        finally:
            reader.close()
        reference = session.get(CalculationProductReference, (reader.run.id, "analysis"))
        assert reference.source_run_id == replacement.run.id

        full = _new_cache(session, batch_id, force=True)
        try:
            assert full.previous_payload(phase) is None
            assert full.call(phase, dependencies, lambda: initial) == initial
        finally:
            full.close()
        assert full.metrics[phase]["reason"] == "forced"
        assert session.get(PhaseArtifact, signature).payload == repaired_bytes
        assert session.get(PhaseArtifact, signature).source_run_id == replacement.run.id


@pytest.mark.parametrize("damage", ["deflate", "decimal"])
def test_previous_payload_ignores_damaged_artifacts(db, damage):
    factory, _, batch_id = db
    phase, contents = "synthetic", [date(2026, 9, 3)]
    with factory.begin() as session:
        phases = _new_cache(session, batch_id)
        try:
            phases.call(phase, (), lambda: contents)
            assert phases.previous_payload(phase, entry=0, with_source=True) == (
                phases.run.id,
                contents[0],
            )
            artifact = session.get(PhaseArtifact, phases.metrics[phase]["signature"])
            artifact.payload = _damaged_artifact(artifact.payload, damage)
            assert phases.previous_payload(phase, entry=0, with_source=True) is None
        finally:
            phases.close()


def test_previous_payload_keeps_explicit_origin_with_a_newer_published_phase(db, monkeypatch):
    factory, _, batch_id = db
    with factory.begin() as session:
        original = _new_cache(session, batch_id)
        try:
            original.call("synthetic", ("original",), lambda: [date(2026, 9, 3)])
        finally:
            original.close()

        newer = _new_cache(session, batch_id)
        try:
            newer.call("synthetic", ("newer",), lambda: [date(2026, 9, 4)])
            assert newer.previous_payload("synthetic", with_source=True) == (
                newer.run.id,
                [date(2026, 9, 4)],
            )
            timings = {}
            timestamps = iter((100.0, 100.125, 100.375))
            with monkeypatch.context() as patch:
                patch.setattr(phase_cache, "perf_counter", lambda: next(timestamps))
                assert newer.previous_payload(
                    "synthetic", source_run_id=original.run.id, entry=0, timings=timings
                ) == date(2026, 9, 3)
            assert timings == {"previous_fetch_ms": 125.0, "previous_decode_ms": 250.0}
            assert newer.previous_payload("synthetic", source_run_id=UUID(int=0)) is None
        finally:
            newer.close()


@pytest.mark.parametrize("damage", ["deflate", "decimal"])
def test_load_repairs_damaged_artifacts_without_moving_artifact_origin(db, damage):
    factory, _, batch_id = db
    phase, dependencies = "synthetic", ("frozen",)
    initial = [date(2026, 9, 3)]
    repaired = [date(2026, 9, 4)]
    with factory.begin() as session:
        first = _new_cache(session, batch_id)
        try:
            first.call(phase, dependencies, lambda: initial)
        finally:
            first.close()
        artifact = session.get(PhaseArtifact, first.metrics[phase]["signature"])
        artifact.payload = _damaged_artifact(artifact.payload, damage)

        reader = _new_cache(session, batch_id)
        try:
            assert reader.call(phase, dependencies, lambda: initial, reuse_value=None) is None
            assert reader.load(phase, rebuild=lambda: repaired) == repaired
            assert reader.metrics[phase]["artifact_recovered"]
            assert artifact.payload == gzip.compress(canonical(repaired), compresslevel=5, mtime=0)
            assert (
                reader.load(phase, rebuild=lambda: pytest.fail("should reuse repair")) == repaired
            )
            assert artifact.source_run_id == first.run.id
        finally:
            reader.close()
