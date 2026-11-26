import gzip
import json
from dataclasses import astuple, replace
from datetime import UTC, date, datetime
from itertools import count

import pytest
from allin_core.historical_life import (
    HistoricalLifeEvent,
    HistoricalLifeInputs,
    calculate_historical_life,
)
from allin_persistence import ImportBatch
from allin_persistence.performance_models import PhaseArtifact
from allin_persistence.products import product_run_id
from allin_worker import historical_publication
from allin_worker.historical_chains import decode_intervals, encode_intervals
from allin_worker.historical_publication import calculate_incremental_history
from allin_worker.historical_rows import HistoricalPublicationBlocks
from allin_worker.phase_cache import canonical, decode
from test_phase_cache import _new_cache
from test_phase_cache import db as db


def _chain(padron, *, complete=True, component="FILTRO"):
    days = (1, 2) if complete else (1,)
    return [
        HistoricalLifeEvent(
            date(2026, 9, day),
            f"OT-{padron}-{day}",
            padron,
            f"{component}.N",
            f"{component} de verificación",
            component,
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


def _index(session, phases):
    artifact = session.get(PhaseArtifact, phases.metrics["historical"]["signature"])
    return artifact, decode(json.loads(gzip.decompress(artifact.payload)))


def test_chain_encoding_preserves_the_compressed_utf8_wire_format():
    intervals, _ = calculate_historical_life(_history_inputs())
    raw = json.dumps(
        [astuple(interval) for interval in intervals],
        ensure_ascii=False,
        separators=(",", ":"),
        default=date.isoformat,
    ).encode()
    payload = encode_intervals(intervals)
    assert payload == gzip.compress(raw, compresslevel=1, mtime=0)
    assert decode_intervals(payload) == intervals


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
            _, marker = _index(session, first)
        finally:
            first.close()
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


def test_exact_history_reuses_the_original_product_across_batches(db):
    factory, first_batch = db
    inputs = _history_inputs()
    with factory.begin() as session:
        now = datetime(2026, 9, 4, tzinfo=UTC)
        other_batch = ImportBatch(
            source_path="synthetic",
            batch_key="SECOND",
            status="published",
            manifest={},
            source_created_at=now,
            published_at=now,
        )
        session.add(other_batch)
        session.flush()
        first = _new_cache(session, first_batch)
        try:
            assert calculate_incremental_history(first, inputs) == calculate_historical_life(inputs)
            artifact, marker = _index(session, first)
            assert artifact.payload == gzip.compress(canonical(marker), compresslevel=1, mtime=0)
        finally:
            first.close()

        second = _new_cache(session, other_batch.id)
        try:
            assert calculate_incremental_history(second, inputs) == ([], [])
            assert (
                second.metrics["historical"]["signature"]
                == first.metrics["historical"]["signature"]
            )
            assert second.metrics["historical"]["status"] == "reused"
            assert product_run_id(session, second.run.id, "historical") == first.run.id
        finally:
            second.close()


def test_partial_history_keeps_unrelated_summaries_and_measures_each_operation(db, monkeypatch):
    factory, batch_id = db
    kept = _chain("500") + _chain("501", component="BOMBA")
    original = replace(
        _history_inputs(), events=kept + _chain("502", complete=False) + _chain("503")
    )
    changed = replace(original, events=kept + _chain("502"))
    ticks = count(1000)
    monkeypatch.setattr(historical_publication, "perf_counter", lambda: next(ticks) / 100)
    with factory.begin() as session:
        first = _new_cache(session, batch_id)
        try:
            calculate_incremental_history(first, original)
        finally:
            first.close()

        blocks = HistoricalPublicationBlocks()
        partial = _new_cache(session, batch_id)
        try:
            result = calculate_incremental_history(
                partial, changed, previous_run_id=first.run.id, publication_blocks=blocks
            )
            assert result == calculate_historical_life(changed)
            assert blocks.previous == first.run.id
            assert blocks.kept == {("500", "FILTRO", "MOTOR"), ("501", "BOMBA", "MOTOR")}
            metrics = partial.metrics["historical"]
            assert metrics["reason"] == "matching chains"
            assert (metrics["conserved"], metrics["rebuilt"], metrics["removed"]) == (2, 1, 1)
            expected = {row["component"]: len(row["summaries"]) for row in result[1]}
            assert metrics["summaries_conserved"] == expected["BOMBA"]
            assert metrics["summaries_rebuilt"] == expected["FILTRO"]
            assert (metrics["chains_fetched"], metrics["chains_written"]) == (2, 1)
            for name in ("chain_match_ms", "chain_fetch_ms", "chain_encode_ms", "chain_persist_ms"):
                assert metrics[name] == pytest.approx(10)
            assert metrics["chain_decode_ms"] == pytest.approx(20)
            assert metrics["summary_match_ms"] == pytest.approx(10 * sum(expected.values()))
            assert metrics["rebuilt_ms"] == pytest.approx(10 * (1 + expected["FILTRO"]))
            assert 100 < metrics["calculation_ms"] < 1_000
        finally:
            partial.close()


@pytest.mark.parametrize("outdated", ["legacy", "chain_format", "summary_format"])
def test_history_reuses_only_compatible_chain_and_summary_indexes(db, outdated):
    factory, batch_id = db
    initial = _history_inputs()
    current = replace(initial, cutoff=date(2026, 9, 4))
    with factory.begin() as session:
        first = _new_cache(session, batch_id)
        try:
            calculate_incremental_history(first, initial)
            artifact, marker = _index(session, first)
            if outdated == "legacy":
                marker = None
            else:
                marker[outdated] = "unsupported-version"
            artifact.payload = gzip.compress(canonical(marker), mtime=0)
        finally:
            first.close()

        blocks = HistoricalPublicationBlocks()
        reader = _new_cache(session, batch_id)
        try:
            result = calculate_incremental_history(
                reader, current, previous_run_id=first.run.id, publication_blocks=blocks
            )
            assert result == calculate_historical_life(current)
            metrics = reader.metrics["historical"]
            assert blocks.previous == (None if outdated == "legacy" else first.run.id)
            assert metrics["conserved"] == (3 if outdated == "summary_format" else 0)
            total_summaries = sum(len(row["summaries"]) for row in result[1])
            assert metrics["summaries_conserved"] == (
                total_summaries if outdated == "chain_format" else 0
            )
        finally:
            reader.close()
