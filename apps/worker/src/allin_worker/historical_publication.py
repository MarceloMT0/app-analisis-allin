"""Reuse historical chains and versioned aggregate metrics at the same cutoff."""

import hashlib
from time import perf_counter

from allin_core.historical_life import (
    calculate_historical_life,
    historical_chain_intervals,
    observation_metrics,
    prepare_historical_life_inputs,
)

from allin_worker.historical_chains import (
    CHAIN_FORMAT,
    chain_payloads,
    decode_intervals,
    encode_intervals,
    save_chain_payloads,
)
from allin_worker.phase_cache import canonical

SUMMARY_FORMAT = "historical-observation-inputs-v2"


class _HistoricalReuse:
    def __init__(self, phases, publication_blocks):
        self.phases = phases
        self.publication_blocks = publication_blocks
        self.chains, self.summaries, self.timings = {}, {}, {}
        self.empty_chains = set()
        self.observation_keys = {}
        self.conserved = self.summaries_conserved = 0
        self.chain_match_ms = self.summary_match_ms = self.rebuilt_ms = 0.0

    def calculate(self, inputs, previous_run_id):
        origin, previous = self.phases.previous_payload(
            "historical", source_run_id=previous_run_id, timings=self.timings, with_source=True
        ) or (None, {})
        if not isinstance(previous, dict):
            # Older publications stored a null marker without a chain index.
            origin, previous = None, {}
        compatible = previous.get("chain_format") == CHAIN_FORMAT
        self.old_chains = previous.get("chains", {}) if compatible else {}
        self.old_empty = previous.get("empty_chains", set()) if compatible else set()
        self.old_summaries = (
            previous.get("summaries", {})
            if previous.get("summary_format") == SUMMARY_FORMAT
            else {}
        )
        self.rules = hashlib.sha256(
            canonical(self.phases.rules("historical", historical_chain_intervals))
        ).hexdigest()
        started = perf_counter()
        result = calculate_historical_life(
            inputs, resolve_chains=self.resolve_chains, resolve_metrics=self.resolve_metrics
        )
        self.timings.update(
            conserved=self.conserved,
            rebuilt=len(self.chains) - self.conserved,
            removed=len(self.old_chains.keys() - self.chains.keys()),
            summaries_conserved=self.summaries_conserved,
            summaries_rebuilt=len(self.summaries) - self.summaries_conserved,
            chain_match_ms=self.chain_match_ms,
            summary_match_ms=self.summary_match_ms,
            rebuilt_ms=self.rebuilt_ms,
            calculation_ms=(perf_counter() - started) * 1000,
        )
        if self.publication_blocks is not None:
            self.publication_blocks.previous = origin
        return result

    def _match_chains(self, inputs_by_chain):
        prepared, needed = [], set()
        for chain in inputs_by_chain:
            key = chain[0]
            signature = hashlib.sha256(canonical((CHAIN_FORMAT, self.rules, chain))).hexdigest()
            self.chains[key] = signature
            matched = signature == self.old_chains.get(key)
            matched_empty = matched and key in self.old_empty
            if matched and not matched_empty:
                needed.add(signature)
            prepared.append((chain, signature, matched_empty))
        return prepared, needed

    def _read_intervals(self, signature, contents, matched_empty, repair, times):
        if signature not in contents:
            return [] if matched_empty else None
        started = perf_counter()
        try:
            return decode_intervals(contents[signature])
        except (ValueError, OSError, EOFError, IndexError, TypeError):
            repair.add(signature)
            return [] if matched_empty else None
        finally:
            times["chain_decode_ms"] += (perf_counter() - started) * 1000

    def _rebuild_intervals(self, chain, signature, uploads, times):
        started = perf_counter()
        intervals = historical_chain_intervals(*chain)
        self.rebuilt_ms += (perf_counter() - started) * 1000
        if intervals:
            started = perf_counter()
            uploads[signature] = encode_intervals(intervals)
            times["chain_encode_ms"] += (perf_counter() - started) * 1000
        return intervals

    def resolve_chains(self, inputs_by_chain):
        started = perf_counter()
        prepared, needed = self._match_chains(inputs_by_chain)
        fetched = perf_counter()
        self.chain_match_ms += (fetched - started) * 1000
        contents = chain_payloads(self.phases.session, needed)
        self.timings["chain_fetch_ms"] = (perf_counter() - fetched) * 1000

        observations, uploads, repair = [], {}, set()
        times = {"chain_decode_ms": 0.0, "chain_encode_ms": 0.0}
        for chain, signature, matched_empty in prepared:
            key = chain[0]
            intervals = self._read_intervals(signature, contents, matched_empty, repair, times)
            if intervals is None:
                intervals = self._rebuild_intervals(chain, signature, uploads, times)
            else:
                self.conserved += 1
                if intervals and self.publication_blocks is not None:
                    self.publication_blocks.kept.add(key)
            if not intervals:
                self.empty_chains.add(key)
            # Chain inputs, rules and ordinal determine the observation exactly.
            for ordinal, interval in enumerate(intervals):
                self.observation_keys[id(interval)] = f"{signature}:{ordinal}"
            observations.extend(intervals)
        started = perf_counter()
        save_chain_payloads(self.phases.session, self.phases.run.id, uploads, repair)
        self.timings.update(
            times,
            chain_persist_ms=(perf_counter() - started) * 1000,
            chains_fetched=len(contents),
            chains_written=len(uploads),
        )
        return observations

    def resolve_metrics(self, scope, observations, minimum):
        started = perf_counter()
        keys = [self.observation_keys[id(observation)] for observation in observations]
        signature = hashlib.sha256(canonical((self.rules, minimum, keys))).hexdigest()
        saved = self.old_summaries.get(scope)
        matched = perf_counter()
        self.summary_match_ms += (matched - started) * 1000
        if saved and saved[0] == signature:
            metrics = saved[1]
            self.summaries_conserved += 1
        else:
            metrics = observation_metrics(observations, minimum)
            self.rebuilt_ms += (perf_counter() - matched) * 1000
        self.summaries[scope] = signature, metrics
        return metrics

    def artifact(self, _):
        return {
            "chains": self.chains,
            "empty_chains": self.empty_chains,
            "chain_format": CHAIN_FORMAT,
            "summaries": self.summaries,
            "summary_format": SUMMARY_FORMAT,
        }


def calculate_incremental_history(phases, inputs, *, previous_run_id=None, publication_blocks=None):
    history = _HistoricalReuse(phases, publication_blocks)
    result = phases.call(
        "historical",
        inputs,
        history.calculate,
        inputs,
        previous_run_id,
        product="historical",
        reuse_value=([], []),
        across_batches=True,
        artifact_value=history.artifact,
        artifact_compression=1,
        artifact_metrics=history.timings,
        rule_functions=(
            _HistoricalReuse,
            prepare_historical_life_inputs,
            historical_chain_intervals,
        ),
    )
    phases.metrics["historical"].update(history.timings)
    if history.timings.get("conserved"):
        phases.metrics["historical"].update(status="partial", reason="matching chains")
    return result
