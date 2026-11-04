"""Worker-prepared ERP evidence with a safe read-only legacy fallback."""

from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256

from allin_core.component_management import normalized_code, summarize_erp_descriptions
from allin_core.identifiers import normalize_identifier
from allin_core.maintenance_package import PlanSourceRow
from sqlalchemy import delete, func, insert, select

from allin_persistence.models import ImportedSourceRow
from allin_persistence.performance_models import (
    ErpCodeSummary,
    ErpDescriptionSummary,
    QueryPreparation,
)

VERSION = "erp-summary-v3"


def ready(session, batch_id):
    marker = session.get(QueryPreparation, (batch_id, "erp"))
    return marker is not None and marker.version == VERSION


def prepare_erp(session, batch_id):
    """Call only from worker/maintenance; marker and summaries commit atomically."""
    if ready(session, batch_id):
        return False
    by_code = defaultdict(list)
    counts = Counter()
    raw_labels = defaultdict(set)
    first_description_rows = {}
    rows = session.execute(
        select(ImportedSourceRow.source_row_number, ImportedSourceRow.payload)
        .where(ImportedSourceRow.batch_id == batch_id, ImportedSourceRow.source_alias == "Salidas")
        .order_by(ImportedSourceRow.source_row_number)
        .execution_options(yield_per=2000)
    )
    for row_number, payload in rows:
        code = normalized_code(payload.get("Codigo Producto"))
        if code:
            counts[code] += 1
            if payload.get("Descripcion"):
                raw_labels[code].add(str(payload["Descripcion"]))
                description_key = " ".join(
                    normalize_identifier(payload["Descripcion"]).split()
                ).upper()
                first_description_rows.setdefault((code, description_key), row_number)
            # Discard unrelated payload columns immediately.
            by_code[code].append(
                PlanSourceRow(
                    row_number,
                    {
                        key: payload.get(key)
                        for key in ("Codigo Producto", "Descripcion", "Fecha Movimiento")
                    },
                )
            )
    for model in (ErpDescriptionSummary, ErpCodeSummary):
        session.execute(delete(model).where(model.batch_id == batch_id))
    records = []
    for code, sources in by_code.items():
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
    ]
    for model, values in ((ErpCodeSummary, code_records), (ErpDescriptionSummary, records)):
        for start in range(0, len(values), 500):
            session.execute(insert(model), values[start : start + 500])
    session.merge(
        QueryPreparation(
            batch_id=batch_id, kind="erp", version=VERSION, row_count=len(code_records)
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
