import json
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from allin_core.historical_life import HistoricalLifeEvent
from allin_core.maintenance_package import PlanSourceRow
from allin_persistence import CalculationRun
from allin_persistence.performance_models import CalculationProductReference, PhaseArtifact
from allin_worker.phase_cache import CachedPhases, canonical, decode
from test_compatibility_api import db as db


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


def test_damaged_phase_is_rebuilt_and_full_comparison_preserves_the_repaired_origin(db):
    factory, _, batch_id = db
    phase, dependencies = "synthetic", ("frozen",)
    initial = [date(2026, 9, 3)]
    repaired = [date(2026, 9, 4)]
    with factory.begin() as session:

        def new_cache(*, force=False):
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

        first = new_cache()
        try:
            assert first.call(phase, dependencies, lambda: initial) == initial
        finally:
            first.close()
        signature = first.metrics[phase]["signature"]
        session.get(PhaseArtifact, signature).payload = b"not a gzip stream"

        replacement = new_cache()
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

        reader = new_cache()
        try:
            assert reader.call(
                phase, dependencies, lambda: initial, product="analysis", artifact_restore=tuple
            ) == tuple(repaired)
        finally:
            reader.close()
        reference = session.get(CalculationProductReference, (reader.run.id, "analysis"))
        assert reference.source_run_id == replacement.run.id

        full = new_cache(force=True)
        try:
            assert full.call(phase, dependencies, lambda: initial) == initial
        finally:
            full.close()
        assert full.metrics[phase]["reason"] == "forced"
        assert session.get(PhaseArtifact, signature).payload == repaired_bytes
        assert session.get(PhaseArtifact, signature).source_run_id == replacement.run.id
