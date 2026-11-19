"""Private, typed spill files for a confirmed Excel review."""

import gzip
import hashlib
import json
from contextlib import ExitStack, contextmanager
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile

from allin_core.source_fingerprints import VERSION as INDEX_VERSION
from allin_core.source_fingerprints import SourceScopes

from allin_imports.excel_tables import ExcelTableRow, open_excel_table

VERSION = "excel-review-rows-v1"
TYPES = {
    "date": date.fromisoformat,
    "datetime": datetime.fromisoformat,
    "time": time.fromisoformat,
    "timedelta": lambda value: timedelta(microseconds=value),
    "Decimal": Decimal,
}


def encode_cell(value):
    if isinstance(value, (date, time)):
        return [type(value).__name__, value.isoformat()]
    if isinstance(value, timedelta):
        micros = value // timedelta(microseconds=1)
        return ["timedelta", micros]
    if isinstance(value, Decimal):
        return ["Decimal", str(value)]
    return value


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepared_path(folder, spec):
    return folder / f".prepared-{spec.alias}.jsonl.gz"


def metadata(spec, sha256):
    return [VERSION, spec.table_name, sha256]


def index_path(folder, spec):
    return folder / f".prepared-{spec.alias}.index.json.gz"


def read_source_index(folder, spec, sha256, expected):
    path = index_path(folder, spec)
    try:
        if not expected or path.is_symlink() or digest(path) != expected:
            return {}
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            info, value = json.load(stream)
        if info != [INDEX_VERSION, metadata(spec, sha256)]:
            return {}
        return {**value, "scopes": {tuple(key): data for key, data in value["scopes"]}}
    except (OSError, ValueError, EOFError, KeyError, TypeError):
        return {}


@contextmanager
def temporary_path(folder):
    with NamedTemporaryFile(dir=folder, delete=False) as temporary:
        path = Path(temporary.name)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


@contextmanager
def prepare_rows(folder, spec, sha256, hashes, headers, rows):
    target = prepared_path(folder, spec)
    scopes = SourceScopes(spec.alias) if spec.alias in {"Salidas", "Kilometraje"} else None
    with temporary_path(folder) as path:
        with gzip.open(path, "wt", encoding="utf-8", compresslevel=3) as stream:
            stream.write(json.dumps([metadata(spec, sha256), headers]) + "\n")

            def recorded():
                for row in rows:
                    if scopes is not None:
                        scopes.add(row.source_row_number, row.values)
                    stream.write(
                        json.dumps(
                            [row.source_row_number, [encode_cell(row.values[h]) for h in headers]],
                            ensure_ascii=False,
                            separators=(",", ":"),
                        )
                        + "\n"
                    )
                    yield row

            yield recorded()
        prepared = {"rows": digest(path)}
        path.replace(target)
    if scopes is not None:
        with temporary_path(folder) as path:
            with gzip.open(path, "wt", encoding="utf-8", compresslevel=3) as stream:
                json.dump(
                    [[INDEX_VERSION, metadata(spec, sha256)], scopes.manifest()],
                    stream,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            prepared["index"] = digest(path)
            path.replace(index_path(folder, spec))
    hashes[spec.alias] = prepared


@contextmanager
def reviewed_rows(folder, spec, sha256, expected_digest):
    if isinstance(expected_digest, dict):
        expected_digest = expected_digest.get("rows")
    path = prepared_path(folder, spec)
    if expected_digest and not path.is_symlink():
        with _verified_rows(path, spec, sha256, expected_digest) as prepared:
            if prepared is not None:
                yield prepared
                return
    with open_excel_table(folder / spec.file_name, spec.table_name) as source:
        yield source


@contextmanager
def _verified_rows(path, spec, sha256, expected_digest):
    with ExitStack() as stack:
        try:
            if digest(path) != expected_digest:
                yield None
                return
            stream = stack.enter_context(gzip.open(path, "rt", encoding="utf-8"))
            header, columns = json.loads(next(stream))
            if header != metadata(spec, sha256):
                stream = None
        except (OSError, ValueError, EOFError, StopIteration):
            stream = None

        def rows():
            for line in stream:
                row_number, cells = json.loads(line)
                values = [TYPES[v[0]](v[1]) if isinstance(v, list) else v for v in cells]
                yield ExcelTableRow(row_number, dict(zip(columns, values, strict=True)))

        yield (tuple(columns), rows()) if stream is not None else None
