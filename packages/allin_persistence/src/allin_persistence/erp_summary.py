"""Worker-prepared ERP evidence with a safe read-only legacy fallback."""

from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256

from allin_core.component_management import normalized_code, summarize_erp_descriptions
from allin_core.identifiers import normalize_identifier, parse_excel_date
from allin_core.maintenance_package import PlanSourceRow
from allin_core.source_fingerprints import VERSION as SOURCE_VERSION
from allin_core.source_fingerprints import digest_row, digest_sale, erp_summary_values
from sqlalchemy import Integer, any_, bindparam, delete, func, insert, literal, select
from sqlalchemy.dialects.postgresql import ARRAY

from allin_persistence.models import ImportBatch, ImportedSourceRow
from allin_persistence.performance_models import (
    ErpCodeSummary,
    ErpDescriptionSummary,
    QueryPreparation,
)

VERSION = "erp-summary-v3"


def ready(session, batch_id):
    marker = session.get(QueryPreparation, (batch_id, "erp"))
    return marker is not None and marker.version == VERSION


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
    if selected is None or postgres:
        if selected is not None:
            row_numbers = bindparam("source_rows", selected, type_=ARRAY(Integer))
            statement = statement.where(row.source_row_number == any_(row_numbers))
        if fields:
            for row_number, *payload in session.execute(statement):
                yield row_number, dict(zip(fields, payload, strict=True))
        else:
            yield from session.execute(statement)
    else:
        for start in range(0, len(selected), 1000):
            yield from session.execute(
                statement.where(row.source_row_number.in_(selected[start : start + 1000]))
            )


def _copy_codes(session, model, base_id, batch_id, unchanged):
    table = model.__table__
    columns = [col for col in table.c if col.name != "batch_id"]
    codes = sorted(unchanged)
    for start in range(0, len(codes), 1000):
        session.execute(
            insert(table).from_select(
                [table.c.batch_id, *columns],
                select(literal(batch_id), *columns).where(
                    table.c.batch_id == base_id,
                    table.c.code.in_(codes[start : start + 1000]),
                ),
            )
        )


def _matching_codes(signatures, prior):
    return {
        code for code, digest in signatures.items() if prior.get("codes", {}).get(code) == digest
    }


def prepare_erp(session, batch_id, *, base_id=None, record_sources=False, source=None):
    """Call only from worker/maintenance; marker and summaries commit atomically."""
    if ready(session, batch_id):
        return False
    by_code = defaultdict(list)
    counts = Counter()
    raw_labels = defaultdict(set)
    first_description_rows = {}
    fingerprints = defaultdict(sha256)
    dates = Counter()
    content = sha256()
    operational = sha256()

    prior = {}
    if record_sources and base_id and ready(session, base_id):
        saved = session.get(ImportBatch, base_id).manifest.get("erp_sources", {})
        if saved.get("version") == VERSION and saved.get("source_version") == SOURCE_VERSION:
            prior = saved
    unchanged = _matching_codes(source["codes"], prior) if source else set()
    selected = None
    if source and unchanged:
        code_rows = source["code_rows"]
        selected = sorted(
            row for code, rows in code_rows.items() if code not in unchanged for row in rows
        )
        if len(selected) > sum(map(len, code_rows.values())) // 2:
            selected = None
    track_sources = record_sources and not source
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
        if payload.get("Descripcion"):
            raw_labels[code].add(str(payload["Descripcion"]))
            description_key = " ".join(normalize_identifier(payload["Descripcion"]).split()).upper()
            first_description_rows.setdefault((code, description_key), row_number)
        values = erp_summary_values(payload)
        by_code[code].append(PlanSourceRow(row_number, values))
        if track_sources:
            digest_row(fingerprints[code], (row_number, values))

    if track_sources:
        source = {
            "codes": {code: digest.hexdigest() for code, digest in fingerprints.items()},
            "dates": dict(dates),
            "digest": content.hexdigest(),
            "operational_digest": operational.hexdigest(),
        }
        unchanged = _matching_codes(source["codes"], prior)
    if source:
        batch = session.get(ImportBatch, batch_id)
        batch.manifest = {
            **batch.manifest,
            "erp_sources": {
                **{key: source[key] for key in ("codes", "dates", "digest", "operational_digest")},
                "version": VERSION,
                "source_version": SOURCE_VERSION,
            },
        }
    for model in (ErpDescriptionSummary, ErpCodeSummary):
        session.execute(delete(model).where(model.batch_id == batch_id))
        _copy_codes(session, model, base_id, batch_id, unchanged)
    records = []
    for code, sources in by_code.items():
        if code in unchanged:
            continue
        for evidence in summarize_erp_descriptions(sources, code):
            records.append(
                {
                    "batch_id": batch_id,
                    "code": code,
                    "description_key": sha256(evidence.description.upper().encode()).hexdigest(),
                    **asdict(evidence),
                    "first_source_row": first_description_rows[
                        (code, evidence.description.upper())
                    ],
                }
            )
    code_records = [
        {
            "batch_id": batch_id,
            "code": code,
            "movement_count": count,
            "descriptions": sorted(raw_labels[code]),
        }
        for code, count in counts.items()
        if code not in unchanged
    ]
    for model, values in ((ErpCodeSummary, code_records), (ErpDescriptionSummary, records)):
        for start in range(0, len(values), 500):
            session.execute(insert(model), values[start : start + 500])
    session.merge(
        QueryPreparation(
            batch_id=batch_id,
            kind="erp",
            version=VERSION,
            row_count=len(source["codes"]) if source else len(counts),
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
