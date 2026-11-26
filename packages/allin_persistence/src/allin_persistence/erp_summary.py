"""Worker-prepared ERP evidence with a safe read-only legacy fallback."""

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import batched

from allin_core.component_management import normalized_code, summarize_erp_descriptions
from allin_core.identifiers import normalize_identifier, parse_excel_date
from allin_core.maintenance_package import PlanSourceRow
from allin_core.source_fingerprints import VERSION as SOURCE_VERSION
from allin_core.source_fingerprints import digest_row, digest_sale, erp_summary_values
from sqlalchemy import any_, bindparam, delete, func, insert, literal, select
from sqlalchemy.dialects.postgresql import ARRAY

from allin_persistence.models import ImportBatch, ImportedSourceRow
from allin_persistence.performance_models import (
    ErpCodeSummary,
    ErpDescriptionSummary,
    QueryPreparation,
)

VERSION = "erp-summary-v3"


@dataclass(frozen=True, slots=True)
class _ErpEvidence:
    by_code: dict[str, list[PlanSourceRow]]
    counts: Counter[str]
    raw_labels: dict[str, set[str]]
    first_description_rows: dict[tuple[str, str], int]


def ready(session, batch_id):
    marker = session.get(QueryPreparation, (batch_id, "erp"))
    return marker is not None and marker.version == VERSION


def _membership_filters(column, members, *, postgres):
    if not members:
        return
    if postgres:
        parameters = bindparam("members", members, type_=ARRAY(column.type))
        yield column == any_(parameters)
    else:
        for chunk in batched(members, 1000):
            yield column.in_(chunk)


def _sales_rows(session, batch_id, selected=None, *, summary_only=False):
    row = ImportedSourceRow
    postgres = session.get_bind().dialect.name == "postgresql"
    fields = tuple(erp_summary_values({})) if postgres and summary_only else ()
    values = [row.payload[field] for field in fields] if fields else [row.payload]
    statement = (
        select(row.source_row_number, *values)
        .where(row.batch_id == batch_id, row.source_alias == "Salidas")
        .order_by(row.source_row_number)
        .execution_options(yield_per=2000)
    )
    statements = (
        (statement,)
        if selected is None
        else (
            statement.where(predicate)
            for predicate in _membership_filters(row.source_row_number, selected, postgres=postgres)
        )
    )
    for query in statements:
        if fields:
            for row_number, *payload in session.execute(query):
                yield row_number, dict(zip(fields, payload, strict=True))
        else:
            yield from session.execute(query)


def _copy_codes(session, model, base_id, batch_id, unchanged):
    table = model.__table__
    columns = [col for col in table.c if col.name != "batch_id"]
    postgres = session.get_bind().dialect.name == "postgresql"
    rows = select(literal(batch_id), *columns).where(table.c.batch_id == base_id)
    for predicate in _membership_filters(table.c.code, sorted(unchanged), postgres=postgres):
        session.execute(
            insert(table).from_select([table.c.batch_id, *columns], rows.where(predicate))
        )


def _matching_codes(signatures, prior):
    codes = prior.get("codes", {})
    return {code for code, digest in signatures.items() if codes.get(code) == digest}


def _previous_source(session, base_id, record_sources):
    if not record_sources or not base_id or not ready(session, base_id):
        return {}
    saved = session.get(ImportBatch, base_id).manifest.get("erp_sources", {})
    if saved.get("version") == VERSION and saved.get("source_version") == SOURCE_VERSION:
        return saved
    return {}


def _affected_source_rows(source, unchanged):
    if not source:
        return None
    if not unchanged:
        # A trusted review index can confirm there is no code evidence to read.
        return None if source["codes"] else []
    code_rows = source["code_rows"]
    selected = sorted(
        row for code, rows in code_rows.items() if code not in unchanged for row in rows
    )
    return selected if len(selected) <= sum(map(len, code_rows.values())) // 2 else None


def _source_fingerprints(fingerprints, dates, content, operational):
    return {
        "codes": {code: digest.hexdigest() for code, digest in fingerprints.items()},
        "dates": dict(dates),
        "digest": content.hexdigest(),
        "operational_digest": operational.hexdigest(),
    }


def _read_erp_evidence(session, batch_id, selected, unchanged, *, track_sources):
    by_code = defaultdict(list)
    counts = Counter()
    raw_labels = defaultdict(set)
    first_description_rows = {}
    fingerprints = defaultdict(sha256)
    dates = Counter()
    content = sha256()
    operational = sha256()

    for row_number, payload in _sales_rows(
        session, batch_id, selected, summary_only=not track_sources
    ):
        if track_sources:
            digest_sale(content, operational, row_number, payload)
            day = parse_excel_date(payload.get("Fecha Movimiento"))
            if day is not None:
                dates[day.isoformat()] += 1
        code = normalized_code(payload.get("Codigo Producto"))
        if not code or code in unchanged:
            continue
        counts[code] += 1
        description = payload.get("Descripcion")
        if description:
            raw_labels[code].add(str(description))
            description_key = " ".join(normalize_identifier(description).split()).upper()
            first_description_rows.setdefault((code, description_key), row_number)
        values = erp_summary_values(payload)
        by_code[code].append(PlanSourceRow(row_number, values))
        if track_sources:
            digest_row(fingerprints[code], (row_number, values))

    source = (
        _source_fingerprints(fingerprints, dates, content, operational) if track_sources else None
    )
    return _ErpEvidence(by_code, counts, raw_labels, first_description_rows), source


def _set_erp_manifest(batch, source):
    batch.manifest = {
        **batch.manifest,
        "erp_sources": {
            **{key: source[key] for key in ("codes", "dates", "digest", "operational_digest")},
            "version": VERSION,
            "source_version": SOURCE_VERSION,
        },
    }


def _replace_erp_summaries(session, batch_id, base_id, unchanged, summary):
    for model in (ErpDescriptionSummary, ErpCodeSummary):
        session.execute(delete(model).where(model.batch_id == batch_id))
        _copy_codes(session, model, base_id, batch_id, unchanged)
    records = []
    for code, sources in summary.by_code.items():
        if code in unchanged:
            continue
        for evidence in summarize_erp_descriptions(sources, code):
            records.append(
                {
                    "batch_id": batch_id,
                    "code": code,
                    "description_key": sha256(evidence.description.upper().encode()).hexdigest(),
                    **asdict(evidence),
                    "first_source_row": summary.first_description_rows[
                        (code, evidence.description.upper())
                    ],
                }
            )
    code_records = [
        {
            "batch_id": batch_id,
            "code": code,
            "movement_count": count,
            "descriptions": sorted(summary.raw_labels[code]),
        }
        for code, count in summary.counts.items()
        if code not in unchanged
    ]
    for model, values in ((ErpCodeSummary, code_records), (ErpDescriptionSummary, records)):
        for start in range(0, len(values), 500):
            session.execute(insert(model), values[start : start + 500])


def prepare_erp(session, batch_id, *, base_id=None, record_sources=False, source=None):
    """Call only from worker/maintenance; marker and summaries commit atomically."""
    if ready(session, batch_id):
        return False
    prior = _previous_source(session, base_id, record_sources)
    unchanged = _matching_codes(source["codes"], prior) if source else set()
    summary, calculated_source = _read_erp_evidence(
        session,
        batch_id,
        _affected_source_rows(source, unchanged),
        unchanged,
        track_sources=record_sources and not source,
    )
    if calculated_source is not None:
        source = calculated_source
        unchanged = _matching_codes(source["codes"], prior)
    if source:
        _set_erp_manifest(session.get(ImportBatch, batch_id), source)
    _replace_erp_summaries(session, batch_id, base_id, unchanged, summary)
    session.merge(
        QueryPreparation(
            batch_id=batch_id,
            kind="erp",
            version=VERSION,
            row_count=len(source["codes"]) if source else len(summary.counts),
        )
    )
    session.flush()
    return True


def evidence_for_codes(session, batch_id, codes):
    """None means unprepared, an empty mapping means prepared with no evidence."""
    if not ready(session, batch_id):
        return None
    result = defaultdict(list)
    if codes:
        for row in session.scalars(
            select(ErpDescriptionSummary).where(
                ErpDescriptionSummary.batch_id == batch_id, ErpDescriptionSummary.code.in_(codes)
            )
        ):
            result[row.code].append(
                {
                    "description": row.description,
                    "movement_count": row.movement_count,
                    "last_movement_date": row.last_movement_date,
                }
            )
    for values in result.values():
        values.sort(
            key=lambda v: (
                -v["movement_count"],
                -(v["last_movement_date"].toordinal() if v["last_movement_date"] else 0),
                v["description"].upper(),
            )
        )
    return dict(result)


def raw_descriptions(session, batch_id, codes):
    if not ready(session, batch_id):
        return None
    return {
        row.code: row.descriptions
        for row in session.scalars(
            select(ErpCodeSummary).where(
                ErpCodeSummary.batch_id == batch_id, ErpCodeSummary.code.in_(codes)
            )
        )
    }


def preferred_descriptions(session, batch_id, codes):
    """Labels from this immutable batch: ranked ERP evidence, then its Maestro.

    Never scan individual ERP movements for a selector. Unprepared batches can
    still use Maestro labels without borrowing a description from another batch.
    """
    evidence = evidence_for_codes(session, batch_id, codes) or {}
    descriptions = {code: rows[0]["description"] for code, rows in evidence.items() if rows}
    missing = set(codes) - descriptions.keys()
    if missing:
        master_code = func.upper(
            func.trim(ImportedSourceRow.payload["Codigo Producto"].as_string())
        )
        rows = session.execute(
            select(master_code, ImportedSourceRow.payload["Descripcion ERP"].as_string())
            .where(
                ImportedSourceRow.batch_id == batch_id,
                ImportedSourceRow.source_alias == "Maestro",
                master_code.in_(missing),
            )
            .order_by(ImportedSourceRow.source_row_number)
        )
        for code, description in rows:
            if normalize_identifier(description):
                descriptions.setdefault(code, normalize_identifier(description))
    return descriptions
