"""Compact typed JSON for vehicle evidence, with readers for previous blocks."""

import json
from datetime import date

from allin_worker.phase_cache import decode, encode

FORMAT = "event-evidence-v2"
TAG = "$"


def _pack(value):
    kind = type(value)
    if value is None or kind in (str, int, float, bool):
        return value
    if kind is list:
        return [_pack(item) for item in value]
    if kind is date:
        return {TAG: "date", "v": value.isoformat()}
    if kind is tuple:
        return {TAG: "tuple", "v": [_pack(item) for item in value]}
    if kind is dict:
        if TAG not in value and all(type(key) is str for key in value):
            return {key: _pack(item) for key, item in value.items()}
        return {
            TAG: "map",
            "v": [[_pack(key), _pack(value[key])] for key in sorted(value, key=repr)],
        }
    return {TAG: "typed", "v": encode(value)}


def _unpack(value):
    if isinstance(value, list):
        return [_unpack(item) for item in value]
    if not isinstance(value, dict):
        return value
    if TAG not in value:
        return {key: _unpack(item) for key, item in value.items()}
    kind, data = value[TAG], value["v"]
    if kind == "date":
        return date.fromisoformat(data)
    if kind == "tuple":
        return tuple(_unpack(item) for item in data)
    if kind == "map":
        return {_unpack(key): _unpack(item) for key, item in data}
    if kind == "typed":
        return decode(data)
    raise ValueError("Tipo inválido en el bloque de evidencia de Eventos.")


def encode_event_block(block):
    return json.dumps(
        {FORMAT: _pack(block)},
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        allow_nan=False,
    ).encode()


def decode_event_block(value):
    if isinstance(value, dict) and FORMAT in value:
        return _unpack(value[FORMAT])
    return decode(value)
