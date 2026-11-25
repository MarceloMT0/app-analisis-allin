import json
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

import pytest
from allin_core.historical_life import HistoricalLifeEvent
from allin_core.maintenance_package import PlanSourceRow
from allin_persistence import CalculationRun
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


@pytest.mark.parametrize("damage", ["header", "deflate"])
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
        artifact.payload = (
            _broken_deflate(artifact.payload) if damage == "deflate" else b"not a gzip stream"
        )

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
            assert full.call(phase, dependencies, lambda: initial) == initial
        finally:
            full.close()
        assert full.metrics[phase]["reason"] == "forced"
        assert session.get(PhaseArtifact, signature).payload == repaired_bytes
        assert session.get(PhaseArtifact, signature).source_run_id == replacement.run.id


def test_previous_payload_ignores_broken_deflate(db):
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
            artifact.payload = _broken_deflate(artifact.payload)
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


def test_load_repairs_broken_deflate_without_moving_artifact_origin(db):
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
        artifact.payload = _broken_deflate(artifact.payload)

        reader = _new_cache(session, batch_id)
        try:
            assert reader.call(phase, dependencies, lambda: initial, reuse_value=None) is None
            assert reader.load(phase, rebuild=lambda: repaired) == repaired
            assert reader.metrics[phase]["artifact_recovered"]
            assert (
                reader.load(phase, rebuild=lambda: pytest.fail("should reuse repair")) == repaired
            )
            assert artifact.source_run_id == first.run.id
        finally:
            reader.close()
