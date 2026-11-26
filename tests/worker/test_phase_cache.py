import gzip
import json
import os
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from types import SimpleNamespace
from uuid import UUID

import pytest
from allin_core.historical_life import HistoricalLifeEvent
from allin_core.maintenance_package import PlanSourceRow
from allin_core.preventive_status import SequenceRule, SpecialRule
from allin_persistence import Base, CalculationRun, ImportBatch, build_session_factory
from allin_persistence.performance_models import CalculationProductReference, PhaseArtifact
from allin_worker import phase_cache
from allin_worker.phase_cache import CachedPhases, canonical, decode
from sqlalchemy import create_engine, event


@pytest.fixture
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(
        engine,
        tables=[
            model.__table__
            for model in (ImportBatch, CalculationRun, PhaseArtifact, CalculationProductReference)
        ],
    )
    factory = build_session_factory(engine)
    with factory.begin() as session:
        now = datetime.now(UTC)
        batch = ImportBatch(
            batch_key="QA",
            source_path="synthetic",
            status="published",
            source_created_at=now,
            published_at=now,
            manifest={},
        )
        session.add(batch)
        session.flush()
    try:
        yield factory, batch.id
    finally:
        engine.dispose()


def _new_cache(session, batch_id, **options):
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
    return CachedPhases(session, run, **options)


def _broken_deflate(payload):
    # The gzip header stays valid. The first DEFLATE block has a reserved type.
    return payload[:10] + b"\xff" + payload[11:]


def _damaged_artifact(payload, damage):
    if damage == "header":
        return b"not a gzip stream"
    if damage == "decimal":
        return gzip.compress(b'{"@":"Decimal","value":"dato-corrupto"}', mtime=0)
    if damage == "class-fields":
        return gzip.compress(
            b'{"@":"class","name":"allin_core.maintenance_package.PlanSourceRow","fields":[]}',
            mtime=0,
        )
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


def test_run_report_keeps_phase_metrics_when_native_memory_is_unavailable(db, monkeypatch, caplog):
    factory, batch_id = db
    with factory.begin() as session:
        phases = _new_cache(session, batch_id)
        try:
            phases.call("analysis", (), lambda: 1, precomputed_signature="report")

            def unavailable():
                raise OSError("process information unavailable")

            monkeypatch.setattr(phase_cache, "peak_memory_bytes", unavailable)
            with caplog.at_level("INFO", logger="allin.worker.performance"):
                phases.report()
            assert str(phases.run.id) in caplog.text
            assert "'analysis':" in caplog.text
            assert "peak_memory_bytes=None" in caplog.text
        finally:
            phases.close()


@pytest.mark.parametrize("invalid", ["phase", "status", "undated"])
def test_artifacts_require_the_exact_phase_and_a_confirmed_publication(db, invalid):
    factory, batch_id = db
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
    factory, first_id = db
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
    factory, batch_id = db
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


def test_forced_calculation_can_save_the_first_artifact(db):
    factory, batch_id = db
    with factory.begin() as session:
        forced = _new_cache(session, batch_id, force=True)
        try:
            assert (
                forced.call("analysis", (), lambda: "first", precomputed_signature="new") == "first"
            )
            assert forced.metrics["analysis"]["reason"] == "forced"
            artifact = session.get(PhaseArtifact, "new")
            assert artifact.source_run_id == forced.run.id
            assert decode(json.loads(gzip.decompress(artifact.payload))) == "first"
        finally:
            forced.close()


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


def test_artifact_format_orders_non_ascii_tuple_keys_and_preserves_scalar_types():
    values = {("á",): datetime(2026, 11, 17, 12, 59, tzinfo=UTC), ("z",): 1}
    serialized = json.loads(canonical(values))
    assert [key["items"] for key, _ in serialized["items"]] == [["z"], ["á"]]
    decoded = decode(serialized)
    assert decoded == values
    assert type(decoded[("á",)]) is datetime
    with pytest.raises(ValueError, match="Out of range float"):
        canonical(float("nan"))
    with pytest.raises(TypeError, match="Unsupported artifact value: type"):
        canonical(PlanSourceRow)
    with pytest.raises(KeyError, match="module.OutsideRegistry"):
        decode({"@": "class", "name": "module.OutsideRegistry", "fields": {}})


def test_artifact_format_orders_frozen_dataclass_keys_by_their_canonical_fields():
    sequence = SequenceRule("QA", "MP1", "MP2", 10000)
    special = SpecialRule("QA", "MP1", "MP especial", 60000, 20000, 500)
    values = {sequence: "sequence", special: "special"}
    serialized = json.loads(canonical(values))
    assert [value for _, value in serialized["items"]] == ["special", "sequence"]
    assert decode(serialized) == values


def test_typed_artifact_only_constructs_allowed_dataclasses():
    tagged = {"@": "class", "name": "datetime.date", "fields": {"year": 2026, "month": 9, "day": 4}}
    with pytest.raises(KeyError, match=r"datetime\.date"):
        decode(tagged)
    assert decode({"@": "date", "value": "2026-09-04"}) == date(2026, 9, 4)


def test_unregistered_phase_fingerprints_the_allin_core_and_worker_sources(tmp_path, monkeypatch):
    import allin_core

    core = tmp_path / "core"
    worker = tmp_path / "worker"
    core.mkdir()
    worker.mkdir()
    (core / "b.py").write_bytes(b"seconds = 2\n")
    (core / "a.py").write_bytes(b"first = 1\n")
    (worker / "w.py").write_bytes(b"worker = 3\n")
    (core / "notes.txt").write_text("ignored", encoding="utf8")
    monkeypatch.setattr(allin_core, "__file__", str(core / "__init__.py"))
    monkeypatch.setattr(phase_cache, "__file__", str(worker / "phase_cache.py"))
    phase_cache.rules_fingerprint.cache_clear()
    try:
        assert (
            phase_cache.phase_rules("synthetic", ())
            == sha256(b"a.pyfirst = 1\nb.pyseconds = 2\nw.pyworker = 3\n").hexdigest()
        )
    finally:
        phase_cache.rules_fingerprint.cache_clear()


@pytest.mark.parametrize("damage", ["header", "deflate", "decimal", "class-fields"])
def test_damaged_phase_is_rebuilt_and_full_comparison_preserves_the_repaired_origin(db, damage):
    factory, batch_id = db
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


@pytest.mark.parametrize("damage", ["deflate", "decimal", "class-fields"])
def test_previous_payload_ignores_damaged_artifacts(db, damage):
    factory, batch_id = db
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
    factory, batch_id = db
    with factory.begin() as session:
        original = _new_cache(session, batch_id)
        try:
            original.call("synthetic", ("original",), lambda: [date(2026, 9, 3)])
        finally:
            original.close()

        newer = _new_cache(session, batch_id)
        try:
            newer.run.published_at = original.run.published_at + timedelta(seconds=1)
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


@pytest.mark.parametrize("damage", ["deflate", "decimal", "class-fields"])
def test_load_repairs_damaged_artifacts_without_moving_artifact_origin(db, damage):
    factory, batch_id = db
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


def test_reference_reuse_avoids_fetching_payload_and_resolves_published_product_origin(db):
    factory, batch_id = db
    signature = "reference-only"
    with factory.begin() as session:
        origin = _new_cache(session, batch_id)
        origin.close()
        stored = _new_cache(session, batch_id)
        try:
            assert stored.call("analysis", (), lambda: [1, 2], precomputed_signature=signature) == [
                1,
                2,
            ]
            session.add(
                CalculationProductReference(
                    calculation_run_id=stored.run.id,
                    product="analysis",
                    source_run_id=origin.run.id,
                    signature=signature,
                )
            )
            origin_id = origin.run.id
        finally:
            stored.close()

    with factory.begin() as session:
        phases = _new_cache(session, batch_id)
        queries = []

        def capture(_conn, _cursor, statement, _parameters, _context, _executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                queries.append(statement)

        connection = session.connection()
        event.listen(connection, "before_cursor_execute", capture)
        try:
            assert (
                phases.call(
                    "analysis",
                    (),
                    lambda: pytest.fail("stored artifact should be reused by reference"),
                    product="analysis",
                    reuse_value=None,
                    precomputed_signature=signature,
                )
                is None
            )
            assert phases.reused("analysis")
            assert phases.metrics["analysis"]["status"] == "reused"
            assert phases.metrics["analysis"]["reason"] == "matching signature"
            assert len(queries) == 3
            artifact_query = next(
                query for query in queries if "calculation_phase_artifacts" in query
            )
            assert "payload" not in artifact_query
            reference = session.get(CalculationProductReference, (phases.run.id, "analysis"))
            assert reference.source_run_id == origin_id
        finally:
            event.remove(connection, "before_cursor_execute", capture)
            phases.close()
