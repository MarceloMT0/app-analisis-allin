import gzip
import json
from dataclasses import replace
from datetime import date

import pytest
from allin_core.historical_life import (
    HistoricalLifeEvent,
    HistoricalLifeInputs,
    calculate_historical_life,
)
from allin_persistence.performance_models import PhaseArtifact
from allin_worker.historical_chains import decode_intervals
from allin_worker.historical_publication import calculate_incremental_history
from allin_worker.historical_rows import HistoricalPublicationBlocks
from allin_worker.phase_cache import decode
from test_phase_cache import _new_cache
from test_phase_cache import db as db


def _chain(padron, *, complete=True):
    days = (1, 2) if complete else (1,)
    return [
        HistoricalLifeEvent(
            date(2026, 9, day),
            f"OT-{padron}-{day}",
            padron,
            "FILTRO.N",
            "Filtro de prueba",
            "FILTRO",
            "MOTOR",
            100_000 + 20_000 * day,
            "NUEVO",
            None,
        )
        for day in days
    ]


def _history_inputs():
    return HistoricalLifeInputs(
        cutoff=date(2026, 9, 3),
        events=_chain("500") + _chain("501") + _chain("502", complete=False),
        families={str(padron): "FAMILIA QA" for padron in range(500, 504)},
        policy_types={},
        exact_frequency={},
        component_frequency={},
        independent_policies={},
        output_quantities={},
        minimum_intervals=1,
    )


@pytest.mark.parametrize("damage", ["deflate", "empty-object", "empty-list", "invalid-row"])
def test_partial_history_repairs_a_bad_chain_and_reuses_other_origins(db, damage):
    factory, batch_id = db
    original = _history_inputs()
    incremental = replace(original, events=original.events + _chain("503"))

    with factory.begin() as session:
        first = _new_cache(session, batch_id)
        try:
            initial = calculate_incremental_history(first, original)
            assert initial == calculate_historical_life(original)
            index = session.get(PhaseArtifact, first.metrics["historical"]["signature"])
        finally:
            first.close()
        marker = decode(json.loads(gzip.decompress(index.payload)))
        damaged_key = ("500", "FILTRO", "MOTOR")
        damaged_signature = marker["chains"][damaged_key]
        artifact = session.get(PhaseArtifact, damaged_signature)
        assert artifact.source_run_id == first.run.id
        original_bytes = artifact.payload
        if damage == "deflate":
            artifact.payload = original_bytes[:10] + b"\xff" + original_bytes[11:]
        else:
            malformed = {"empty-object": b"{}", "empty-list": b"[]", "invalid-row": b"[{}]"}
            artifact.payload = gzip.compress(malformed[damage], mtime=0)

        blocks = HistoricalPublicationBlocks()
        current = _new_cache(session, batch_id)
        try:
            result = calculate_incremental_history(
                current, incremental, previous_run_id=first.run.id, publication_blocks=blocks
            )
        finally:
            current.close()

        assert result == calculate_historical_life(incremental)
        assert blocks.previous == first.run.id
        assert blocks.kept == {("501", "FILTRO", "MOTOR")}
        metrics = current.metrics["historical"]
        assert metrics["status"] == "partial"
        assert (metrics["conserved"], metrics["rebuilt"], metrics["chains_written"]) == (2, 2, 2)
        session.refresh(artifact)
        assert artifact.payload == original_bytes
        assert artifact.source_run_id == first.run.id
        assert [item.padron for item in decode_intervals(artifact.payload)] == ["500"]
