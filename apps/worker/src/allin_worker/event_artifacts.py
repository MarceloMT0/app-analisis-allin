"""Content-addressed vehicle evidence and odometer series for the Events phase."""

import gzip
import hashlib
import json
import zlib
from collections import defaultdict
from dataclasses import fields, replace
from datetime import date
from itertools import islice
from time import perf_counter

from allin_persistence.performance_models import PhaseArtifact

from allin_worker.event_block_codec import decode_event_block, encode_event_block
from allin_worker.phase_blocks import read_phase_blocks, write_phase_blocks
from allin_worker.phase_cache import decode

FORMAT = "event-vehicles-v1"
MINIMUMS_FORMAT = "event-minimums-v1"
PHASE = "event_block"
SCOPED_MAPS = (
    "latest",
    "evidence_rows",
    "recorded_exact",
    "recorded_component",
    "output_interval_quantities",
)
ORDERED_ROWS = {
    "historical_events": lambda row: row[2],
    "output_interval_events": lambda row: row[2],
    "insufficient_outputs": lambda row: row["padron"],
    "liquid_net_rows": lambda row: row["_padron"],
}
READ_ERRORS = (ValueError, OSError, EOFError, KeyError, TypeError, IndexError, AttributeError)


def _compress(raw):
    return gzip.compress(raw, compresslevel=1, mtime=0)


def _sequence_delta(before, after):
    """Keep the published order, including moves and duplicate rows."""
    positions = {id(row): index for index, row in enumerate(before)}
    ranges, additions = [], []
    for row in after:
        index = positions.get(id(row))
        if index is None:
            index = len(before) + len(additions)
            additions.append(row)
        if ranges and sum(ranges[-1]) == index:
            ranges[-1][1] += 1
        else:
            ranges.append([index, 1])
    return ranges, additions


def _field_delta(before, after):
    if isinstance(before, dict) and isinstance(after, dict):
        updated = {
            key: value for key, value in after.items() if key not in before or before[key] != value
        }
        return "mapping", updated, before.keys() - after.keys()
    if isinstance(before, list) and isinstance(after, list):
        return "sequence", *_sequence_delta(before, after)
    return "value", after


def _context_delta(baseline, current):
    changes = {}
    for field in fields(baseline):
        before = getattr(baseline, field.name)
        after = getattr(current, field.name)
        if before is not after and before != after:
            changes[field.name] = _field_delta(before, after)
    return changes


def _restore_sequence_delta(values, ranges):
    output = []
    for start, length in ranges:
        if start < 0 or length <= 0 or start + length > len(values):
            raise ValueError("Rango inválido en el ajuste de mínimos.")
        output.extend(values[start : start + length])
    return output


def _apply_context_delta(baseline, changes):
    updated = {}
    for name, (operation, *parts) in changes.items():
        before = getattr(baseline, name)
        if operation == "mapping":
            values, removed = parts
            updated[name] = {key: value for key, value in before.items() if key not in removed}
            updated[name].update(values)
        elif operation == "sequence":
            ranges, additions = parts
            updated[name] = _restore_sequence_delta(before + additions, ranges)
        elif operation == "value":
            (updated[name],) = parts
        else:
            raise ValueError("Operación inválida en el ajuste de mínimos.")
    return replace(baseline, **updated)


def _vehicle_event_blocks(context, retained):
    blocks = defaultdict(dict)
    for name in SCOPED_MAPS:
        for key, row in getattr(context, name).items():
            if key[0] not in retained:
                blocks[key[0]].setdefault(name, {})[key] = row
    order = {}
    for name, padron_for in ORDERED_ROWS.items():
        rows = getattr(context, name)
        if rows is not None:
            order[name] = _collect_event_order(rows, name, padron_for, retained, blocks)
    return blocks, order


def _collect_event_order(rows, name, padron_for, retained, blocks):
    runs = []
    for row in rows:
        padron = padron_for(row)
        if runs and runs[-1][0] == padron:
            runs[-1][1] += 1
        else:
            runs.append([padron, 1])
        if padron not in retained:
            blocks[padron].setdefault(name, []).append(row)
    return runs


def _encode_km_rows(rows):
    return json.dumps(
        [(day.isoformat(), distance, total) for day, distance, total in rows],
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


class EventArtifacts:
    def __init__(self, phases):
        self.phases = phases
        self.session = phases.session
        self.repair = set()
        self.timings = {}
        self.reset()

    def reset(self):
        self.kept_vehicles = {}
        self.kept_km = {}
        self.minimums = None

    @staticmethod
    def split(payload):
        return isinstance(payload, dict) and payload.get("format") == FORMAT

    def _payloads(self, signatures):
        return read_phase_blocks(self.session, PHASE, signatures)

    def read(self, manifest, vehicles, km):
        event_refs = {
            padron: signature
            for padron, signature in manifest["vehicles"].items()
            if padron in vehicles
        }
        km_refs = {
            padron: signature for padron, signature in manifest["km"].items() if padron in km
        }
        started = perf_counter()
        payloads = self._payloads(set(event_refs.values()) | set(km_refs.values()))
        fetched = perf_counter()
        try:
            blocks = {
                padron: self._read_block(payloads, signature, decode_event_block)
                for padron, signature in event_refs.items()
            }
            series = {
                padron: self._read_block(payloads, signature, self._decode_km)
                for padron, signature in km_refs.items()
            }
            fields = {"km": series}
            for name in SCOPED_MAPS:
                fields[name] = {
                    key: value
                    for block in blocks.values()
                    for key, value in block.get(name, {}).items()
                }
            for name, order in manifest["order"].items():
                parts = {p: iter(block.get(name, ())) for p, block in blocks.items()}
                values = []
                for padron, length in order:
                    if padron in parts:
                        values.extend(islice(parts[padron], length))
                fields[name] = values
            return replace(manifest["global"], **fields)
        finally:
            self.timings.update(
                block_fetch_ms=(fetched - started) * 1000,
                block_read_ms=(perf_counter() - fetched) * 1000,
                vehicle_blocks_read=len(event_refs),
                km_blocks_read=len(km_refs),
            )

    def _read_block(self, payloads, signature, deserialize):
        try:
            return deserialize(json.loads(gzip.decompress(payloads[signature])))
        except (*READ_ERRORS, zlib.error) as exc:
            self.repair.add(signature)
            raise ValueError("No se pudo leer el bloque de eventos.") from exc

    @staticmethod
    def _decode_km(rows):
        return [(date.fromisoformat(day), distance, total) for day, distance, total in rows]

    def restore(self, payload):
        self.reset()
        if isinstance(payload, dict) and payload.get("format") == MINIMUMS_FORMAT:
            return self.restore_minimums(payload), {}, {}
        if not self.split(payload):
            return payload
        context = self.read(payload, payload["vehicles"], payload["km"])
        return context, payload["keys"], payload["km_keys"]

    def restore_minimums(self, payload):
        try:
            artifact = self.session.get(PhaseArtifact, payload["base"])
            if artifact is None or artifact.phase != "events_base":
                raise ValueError("No se encontró el contexto base de Eventos.")
            base = decode(json.loads(gzip.decompress(artifact.payload)))
            if self.split(base):
                baseline = self.read(base, base["vehicles"], base["km"])
            else:
                baseline, _, _ = base
            return _apply_context_delta(baseline, payload["changes"])
        except (*READ_ERRORS, zlib.error) as exc:
            raise ValueError("No se pudo recuperar el ajuste de mínimos.") from exc

    def remember(self, manifest, kept, km_only):
        vehicles = {p: s for p, s in manifest["vehicles"].items() if p in kept}
        km = {p: s for p, s in manifest["km"].items() if p in kept and p not in km_only}
        self.kept_vehicles, self.kept_km = vehicles, km

    def preserve_minimums(self, base_signature, baseline, current):
        self.reset()
        started = perf_counter()
        changes = _context_delta(baseline, current)
        self.minimums = {
            "format": MINIMUMS_FORMAT,
            "base": base_signature,
            "changes": changes,
        }
        self.timings = {
            "minimum_delta_ms": (perf_counter() - started) * 1000,
            "minimum_fields": sorted(changes),
        }

    def store(self, value):
        if self.minimums is not None:
            return self.minimums
        context, keys, km_keys = value
        if not keys:
            self.reset()
        started = perf_counter()
        blobs = {}
        vehicles = self.kept_vehicles.copy()
        km = self.kept_km.copy()
        blocks, order = _vehicle_event_blocks(context, vehicles)
        empty = {"km": {}, **{name: {} for name in SCOPED_MAPS}, **{name: [] for name in order}}
        for padron, block in blocks.items():
            vehicles[padron] = self._stage(blobs, "vehicle", encode_event_block(block))
        for padron, rows in context.km.items():
            if padron not in km:
                km[padron] = self._stage(blobs, "km", _encode_km_rows(rows))

        encoded = perf_counter()
        self._save(blobs)
        self.timings.update(
            block_encode_ms=(encoded - started) * 1000,
            block_persist_ms=(perf_counter() - encoded) * 1000,
            vehicle_blocks_kept=len(self.kept_vehicles),
            km_blocks_kept=len(self.kept_km),
            blocks_staged=len(blobs),
            block_bytes_staged=sum(map(len, blobs.values())),
        )
        return {
            "format": FORMAT,
            "global": replace(context, **empty),
            "order": order,
            "keys": keys,
            "km_keys": km_keys,
            "vehicles": vehicles,
            "km": km,
        }

    @staticmethod
    def _stage(blobs, kind, raw):
        signature = hashlib.sha256(f"{FORMAT}:{kind}:".encode() + raw).hexdigest()
        if signature not in blobs:
            blobs[signature] = _compress(raw)
        return signature

    def _save(self, blobs):
        write_phase_blocks(
            self.session,
            self.phases.run.id,
            PHASE,
            "allin_event_block_upload",
            blobs,
            self.repair,
            binary=True,
        )
