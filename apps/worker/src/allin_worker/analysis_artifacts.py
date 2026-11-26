"""A compact order index and content-addressed net movements per vehicle."""

import gzip
import hashlib
import json
import zlib
from collections import defaultdict
from dataclasses import fields
from datetime import date
from time import perf_counter

from allin_core.analysis import AnalysisMovement

from allin_worker.phase_blocks import read_phase_blocks, write_phase_blocks
from allin_worker.phase_cache import canonical, decode

FORMAT = "analysis-vehicles-v1"
PHASE = "analysis_block"
FIELDS = tuple(field.name for field in fields(AnalysisMovement))
DATE_POSITION = FIELDS.index("movement_date")
SITE_POSITION = FIELDS.index("site_slices")


def _encode_movements(movements):
    rows = []
    for movement in movements:
        row = [getattr(movement, field) for field in FIELDS]
        row[DATE_POSITION] = row[DATE_POSITION].isoformat()
        rows.append(row)
    try:
        return (
            b"J"
            + json.dumps(rows, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
        )
    except TypeError:
        return b"T" + canonical(movements)


def _movement_signature(raw):
    digest = hashlib.sha256(FORMAT.encode())
    digest.update(raw)
    return digest.hexdigest()


def _decode_movements(payload, signature):
    raw = gzip.decompress(payload)
    if _movement_signature(raw) != signature:
        raise ValueError("El contenido del bloque de Análisis no coincide con su huella.")
    if raw.startswith(b"T"):
        return decode(json.loads(raw[1:]))
    if not raw.startswith(b"J"):
        raise ValueError("Formato inválido del bloque de Análisis.")
    movements = []
    for row in json.loads(raw[1:]):
        row[DATE_POSITION] = date.fromisoformat(row[DATE_POSITION])
        row[SITE_POSITION] = tuple(row[SITE_POSITION])
        movements.append(AnalysisMovement(*row))
    return movements


class AnalysisArtifacts:
    def __init__(self, phases):
        self.phases = phases
        self.repair = set()
        self.reset()

    def reset(self):
        self.kept = {}
        self.timings = {}

    @staticmethod
    def split(payload):
        return isinstance(payload, dict) and payload.get("format") == FORMAT

    def _read(self, references):
        started = perf_counter()
        payloads = read_phase_blocks(self.phases.session, PHASE, set(references.values()))
        fetched = perf_counter()
        blocks, failed = {}, set()
        for padron, signature in references.items():
            try:
                movements = _decode_movements(payloads[signature], signature)
                if any(movement.padron != padron for movement in movements):
                    raise ValueError("El bloque de Análisis corresponde a otro padrón.")
                blocks[padron] = movements
            except (
                ValueError,
                TypeError,
                IndexError,
                KeyError,
                AttributeError,
                OSError,
                EOFError,
                zlib.error,
            ):
                failed.add(padron)
                self.repair.add(signature)
        self.timings.update(
            block_fetch_ms=(fetched - started) * 1000,
            block_decode_ms=(perf_counter() - fetched) * 1000,
            blocks_read=len(blocks),
            blocks_unavailable=len(failed),
        )
        return blocks, failed

    def retain(self, manifest, padrones):
        selected = {p: signature for p, signature in manifest["blocks"].items() if p in padrones}
        blocks, failed = self._read(selected)
        self.kept = {p: selected[p] for p in blocks}
        return [movement for rows in blocks.values() for movement in rows], failed

    def restore(self, payload):
        self.reset()
        if not self.split(payload):
            return payload
        blocks, failed = self._read(payload["blocks"])
        if failed:
            raise ValueError("No se pudieron recuperar todos los bloques de Análisis.")
        positions = defaultdict(int)
        movements = []
        for padron, count in payload["order"]:
            start = positions[padron]
            end = start + count
            if count <= 0 or end > len(blocks[padron]):
                raise ValueError("Orden inválido del bloque de Análisis.")
            movements.extend(blocks[padron][start:end])
            positions[padron] = end
        if len(movements) != sum(map(len, blocks.values())):
            raise ValueError("Faltan movimientos en el orden de Análisis.")
        return movements, payload["keys"]

    def store(self, value):
        movements, keys = value
        started = perf_counter()
        order, pending = [], defaultdict(list)
        references = self.kept.copy()
        for movement in movements:
            padron = movement.padron
            if order and order[-1][0] == padron:
                order[-1][1] += 1
            else:
                order.append([padron, 1])
            if padron not in references:
                pending[padron].append(movement)
        blobs = {}
        for padron, rows in pending.items():
            raw = _encode_movements(rows)
            signature = _movement_signature(raw)
            references[padron] = signature
            blobs[signature] = gzip.compress(raw, compresslevel=1, mtime=0)
        encoded = perf_counter()
        write_phase_blocks(
            self.phases.session,
            self.phases.run.id,
            PHASE,
            "allin_analysis_block_upload",
            blobs,
            self.repair,
        )
        self.timings.update(
            block_encode_ms=(encoded - started) * 1000,
            block_persist_ms=(perf_counter() - encoded) * 1000,
            blocks_kept=len(self.kept),
            blocks_staged=len(blobs),
            block_bytes_staged=sum(map(len, blobs.values())),
        )
        return {"format": FORMAT, "keys": keys, "blocks": references, "order": order}
