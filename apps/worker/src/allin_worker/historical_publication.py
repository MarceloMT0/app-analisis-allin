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


def calculate_incremental_history(phases, inputs, *, previous_run_id=None, publication_blocks=None):
    chains, summaries, timings = {}, {}, {}
    empty_chains = set()

    def calculate():
        origin, previous = phases.previous_payload(
            "historical", source_run_id=previous_run_id, timings=timings, with_source=True
        ) or (None, {})
        if not isinstance(previous, dict):
            # Older publications stored a null marker without a chain index.
            origin, previous = None, {}
        compatible = previous.get("chain_format") == CHAIN_FORMAT
        old_chains = previous.get("chains", {}) if compatible else {}
        old_empty = previous.get("empty_chains", set()) if compatible else set()
        old_summaries = (
            previous.get("summaries", {})
            if previous.get("summary_format") == SUMMARY_FORMAT
            else {}
        )
        rules = hashlib.sha256(
            canonical(phases.rules("historical", historical_chain_intervals))
        ).hexdigest()
        conserved = summaries_conserved = 0
        chain_match_ms = summary_match_ms = rebuilt_ms = 0.0
        observation_keys = {}

        def resolve_chains(inputs_by_chain):
            nonlocal conserved, chain_match_ms, rebuilt_ms
            started = perf_counter()
            prepared = []
            needed = set()
            for chain in inputs_by_chain:
                key = chain[0]
                signature = hashlib.sha256(canonical((CHAIN_FORMAT, rules, chain))).hexdigest()
                chains[key] = signature
                matched = signature == old_chains.get(key)
                if matched and key not in old_empty:
                    needed.add(signature)
                prepared.append((chain, signature, matched))
            fetched = perf_counter()
            chain_match_ms += (fetched - started) * 1000
            contents = chain_payloads(phases.session, needed)
            timings["chain_fetch_ms"] = (perf_counter() - fetched) * 1000

            observations = []
            uploads = {}
            repair = set()
            decode_ms = encode_ms = 0.0
            for chain, signature, matched in prepared:
                key = chain[0]
                intervals = [] if matched and key in old_empty else None
                if signature in contents:
                    started = perf_counter()
                    try:
                        intervals = decode_intervals(contents[signature])
                    except (ValueError, OSError, EOFError, IndexError, TypeError):
                        repair.add(signature)
                    decode_ms += (perf_counter() - started) * 1000
                if intervals is None:
                    started = perf_counter()
                    intervals = historical_chain_intervals(*chain)
                    rebuilt_ms += (perf_counter() - started) * 1000
                    if intervals:
                        started = perf_counter()
                        uploads[signature] = encode_intervals(intervals)
                        encode_ms += (perf_counter() - started) * 1000
                else:
                    conserved += 1
                    if intervals and publication_blocks is not None:
                        publication_blocks.kept.add(key)
                if not intervals:
                    empty_chains.add(key)
                # Chain inputs, rules and ordinal determine the observation exactly.
                for ordinal, interval in enumerate(intervals):
                    observation_keys[id(interval)] = f"{signature}:{ordinal}"
                observations.extend(intervals)
            started = perf_counter()
            save_chain_payloads(phases.session, phases.run.id, uploads, repair)
            timings.update(
                chain_decode_ms=decode_ms,
                chain_encode_ms=encode_ms,
                chain_persist_ms=(perf_counter() - started) * 1000,
                chains_fetched=len(contents),
                chains_written=len(uploads),
            )
            return observations

        def resolve_metrics(scope, observations, minimum):
            nonlocal summaries_conserved, summary_match_ms, rebuilt_ms
            started = perf_counter()
            keys = [observation_keys[id(observation)] for observation in observations]
            signature = hashlib.sha256(canonical((rules, minimum, keys))).hexdigest()
            saved = old_summaries.get(scope)
            matched = perf_counter()
            summary_match_ms += (matched - started) * 1000
            if saved and saved[0] == signature:
                metrics = saved[1]
                summaries_conserved += 1
            else:
                metrics = observation_metrics(observations, minimum)
                rebuilt_ms += (perf_counter() - matched) * 1000
            summaries[scope] = signature, metrics
            return metrics

        calculate_started = perf_counter()
        result = calculate_historical_life(
            inputs, resolve_chains=resolve_chains, resolve_metrics=resolve_metrics
        )
        timings.update(
            conserved=conserved,
            rebuilt=len(chains) - conserved,
            removed=len(old_chains.keys() - chains.keys()),
            summaries_conserved=summaries_conserved,
            summaries_rebuilt=len(summaries) - summaries_conserved,
            chain_match_ms=chain_match_ms,
            summary_match_ms=summary_match_ms,
            rebuilt_ms=rebuilt_ms,
            calculation_ms=(perf_counter() - calculate_started) * 1000,
        )
        if publication_blocks is not None:
            publication_blocks.previous = origin
        return result

    result = phases.call(
        "historical",
        inputs,
        calculate,
        product="historical",
        reuse_value=([], []),
        across_batches=True,
        artifact_value=lambda _: {
            "chains": chains,
            "empty_chains": empty_chains,
            "chain_format": CHAIN_FORMAT,
            "summaries": summaries,
            "summary_format": SUMMARY_FORMAT,
        },
        artifact_compression=1,
        artifact_metrics=timings,
        rule_functions=(prepare_historical_life_inputs, historical_chain_intervals),
    )
    phases.metrics["historical"].update(timings)
    if timings.get("conserved"):
        phases.metrics["historical"].update(status="partial", reason="matching chains")
    return result
