"""Build a compact Stock data copy while keeping the source database read-only."""

from collections import defaultdict
from dataclasses import asdict, dataclass
from uuid import UUID

import psycopg
from allin_persistence.stock import stock_scope_key
from psycopg.types.json import Jsonb
from sqlalchemy import text

HORIZONS = (30, 60, 90)
ORDINAL_DIGITS = 9
CANONICAL = stock_scope_key("", "")
HORIZON_PREFIX_LENGTH = len("030|")
SCOPED_PREFIX_LENGTH = HORIZON_PREFIX_LENGTH + len(CANONICAL) + 1

_ORIGINS = text("""
    SELECT r.id, coalesce(ref.source_run_id, r.id) AS origin, s.payload,
           EXISTS (
               SELECT FROM published_query_data p
               WHERE p.calculation_run_id = r.id AND p.kind = 'stock-review-global'
           ) AS has_shared
    FROM calculation_runs r
    JOIN calculation_input_snapshots s ON s.calculation_run_id = r.id
    LEFT JOIN calculation_product_references ref
           ON ref.calculation_run_id = r.id AND ref.product = 'stock_coverage'
    WHERE r.calculation_type = 'stock_coverage' AND r.status = 'published'
      AND r.published_at IS NOT NULL
    ORDER BY r.published_at, r.id
""")

_PREFIX_ROWS = """
    SELECT right(identity, 9) AS ordinal, payload, pg_column_size(p) AS row_bytes
    FROM published_query_data p
    WHERE calculation_run_id = :run AND kind = 'stock-review'
      AND identity BETWEEN :{scope}_low AND :{scope}_high
      AND starts_with(identity, :{scope}_prefix)
      AND payload->>'reason_code' = 'unresolved'
"""
_CANONICAL_COUNT = text(
    """
    WITH rows AS ("""
    + _PREFIX_ROWS.format(scope="base")
    + """)
    SELECT count(*) AS row_count, min(ordinal) AS first, max(ordinal) AS last
    FROM rows
    HAVING bool_and(ordinal ~ '^[0-9]{9}$')
"""
)
_EQUIVALENCE = text(
    """
    WITH original AS MATERIALIZED ("""
    + _PREFIX_ROWS.format(scope="base")
    + """),
         candidate AS MATERIALIZED ("""
    + _PREFIX_ROWS.format(scope="location")
    + """)
    SELECT count(*) FILTER (WHERE a.payload = b.payload) AS equal_rows,
           count(*) FILTER (WHERE a.payload IS DISTINCT FROM b.payload) AS differences,
           coalesce(sum(b.row_bytes) FILTER (WHERE a.payload = b.payload), 0) AS bytes
    FROM original a FULL JOIN candidate b USING (ordinal)
"""
)

_COPY_PREFIX = f"""
    COPY (
        SELECT p.calculation_run_id,
               CASE WHEN rule.prefix IS NOT NULL THEN 'stock-review-global' ELSE p.kind END,
               CASE WHEN rule.prefix IS NOT NULL
                    THEN left(p.identity, {HORIZON_PREFIX_LENGTH})
                         || right(p.identity, {ORDINAL_DIGITS})
                    ELSE p.identity END,
               p.payload
        FROM published_query_data p
        LEFT JOIN jsonb_to_recordset(%s) rule(
            run_id uuid, prefix text, last_identity text, keep boolean
        ) ON p.kind = 'stock-review' AND p.calculation_run_id = rule.run_id
          AND left(p.identity, {SCOPED_PREFIX_LENGTH}) = rule.prefix
          AND length(p.identity) = {SCOPED_PREFIX_LENGTH + ORDINAL_DIGITS}
          AND p.identity >= rule.prefix || '000000000' AND p.identity <= rule.last_identity
        WHERE rule.prefix IS NULL OR rule.keep
    ) TO STDOUT (FORMAT BINARY)
"""
_COPY_LOAD = """
    COPY published_query_data (calculation_run_id, kind, identity, payload)
    FROM STDIN (FORMAT BINARY)
"""


@dataclass(frozen=True)
class SharedReview:
    run_id: UUID
    horizon: int
    scopes: frozenset[str]
    rows_per_scope: int
    duplicate_bytes: int

    @property
    def removed_rows(self):
        return self.rows_per_scope * (len(self.scopes) - 1)


@dataclass(frozen=True)
class CopyRule:
    run_id: str
    prefix: str
    last_identity: str
    keep: bool


def _scope_keys(metadata):
    warehouses = metadata.get("warehouses", [])
    sectors = metadata.get("sectors", {})
    locations = {("", "")}
    locations.update((warehouse, "") for warehouse in warehouses)
    locations.update(
        (warehouse, sector) for warehouse in warehouses for sector in sectors.get(warehouse, [])
    )
    locations.update(
        ("@site:" + site["value"], "")
        for site in metadata.get("sites", [])
        if "@site:" + site["value"] not in warehouses
    )
    return frozenset(stock_scope_key(*location) for location in locations)


def _bounds(horizon, key, label):
    prefix = f"{horizon:03}|{key}|"
    return {
        f"{label}_prefix": prefix,
        f"{label}_low": prefix + "0" * ORDINAL_DIGITS,
        f"{label}_high": prefix + "9" * ORDINAL_DIGITS,
    }


def _compare_horizon(source, run_id, horizon, scopes):
    base = {"run": run_id, **_bounds(horizon, CANONICAL, "base")}
    canonical = source.execute(_CANONICAL_COUNT, base).one_or_none()
    if canonical is None or canonical.first != "000000000":
        return None
    if canonical.last != f"{canonical.row_count - 1:09}":
        return None
    duplicate_bytes = 0
    for scope in sorted(scopes - {CANONICAL}):
        params = {**base, **_bounds(horizon, scope, "location")}
        result = source.execute(_EQUIVALENCE, params).one()
        if result.equal_rows != canonical.row_count or result.differences:
            return None
        duplicate_bytes += result.bytes
    return SharedReview(run_id, horizon, scopes, canonical.row_count, duplicate_bytes)


def verify_shared_reviews(source, progress=None):
    """Prove exact JSON and order for every exposed scope before sharing a horizon."""
    scopes_by_origin = defaultdict(set)
    origins = set()
    for row in source.execute(_ORIGINS):
        scopes_by_origin[row.origin].add(_scope_keys(row.payload))
        if row.origin == row.id and not row.has_shared:
            origins.add(row.id)
    verified = []
    for index, run_id in enumerate(sorted(origins), start=1):
        alternatives = scopes_by_origin[run_id]
        if len(alternatives) != 1:
            continue
        (scopes,) = alternatives
        if len(scopes) < 2:
            continue
        for horizon in HORIZONS:
            proof = _compare_horizon(source, run_id, horizon, scopes)
            if proof is not None:
                verified.append(proof)
            if progress is not None:
                progress(index, horizon, proof)
    return verified


def _rules(verified):
    for proof in verified:
        for scope in sorted(proof.scopes):
            prefix = f"{proof.horizon:03}|{scope}|"
            yield CopyRule(
                str(proof.run_id),
                prefix,
                prefix + f"{proof.rows_per_scope - 1:09}",
                keep=scope == CANONICAL,
            )


def copy_published_queries(
    source: psycopg.Connection, destination: psycopg.Connection, verified, check_space
):
    """Copy into an empty staging table before restoring its indexes and constraints."""
    if not verified:
        raise ValueError("No hay publicaciones equivalentes para compactar.")
    if destination.execute("SELECT EXISTS (SELECT FROM published_query_data)").fetchone()[0]:
        raise ValueError("La tabla de destino debe estar vacía.")
    rules = Jsonb([asdict(rule) for rule in _rules(verified)])
    with source.cursor() as reader, destination.cursor() as writer:
        with reader.copy(_COPY_PREFIX, (rules,)) as outgoing, writer.copy(_COPY_LOAD) as incoming:
            transferred = 0
            for chunk in outgoing:
                incoming.write(chunk)
                transferred += len(chunk)
                if transferred >= 64 * 1024**2:
                    check_space()
                    transferred = 0
        return writer.rowcount
