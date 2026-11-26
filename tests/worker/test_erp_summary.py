from datetime import UTC, date, datetime

import pytest
from allin_core.source_fingerprints import SourceScopes
from allin_persistence import Base, ImportBatch, ImportedSourceRow, build_session_factory
from allin_persistence.erp_summary import (
    evidence_for_codes,
    preferred_descriptions,
    prepare_erp,
    raw_descriptions,
)
from allin_persistence.performance_models import (
    ErpCodeSummary,
    ErpDescriptionSummary,
    QueryPreparation,
)
from sqlalchemy import create_engine, event, insert, select


def _import_sales(session, key, payloads):
    batch = ImportBatch(
        batch_key=key,
        status="staged",
        source_created_at=datetime.now(UTC),
        source_path="synthetic",
        manifest={},
    )
    session.add(batch)
    session.flush()
    index = SourceScopes("Salidas")
    rows = []
    for order, payload in enumerate(payloads, start=2):
        index.add(order, payload)
        rows.append(
            dict(
                batch_id=batch.id,
                source_alias="Salidas",
                source_row_number=order,
                payload=payload,
            )
        )
    session.execute(insert(ImportedSourceRow), rows)
    return batch, index.manifest()["erp"]


@pytest.mark.parametrize("has_review_index", [False, True])
def test_erp_summary_copies_large_unchanged_set_with_equal_evidence(has_review_index):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    with factory() as session:

        def import_rows(key, description):
            return _import_sales(
                session,
                key,
                (
                    {
                        "Codigo Producto": f"QA-{code:04}",
                        "Descripcion": description if code == 0 else f" Filtro  {code} ",
                        "Fecha Movimiento": "2026-09-03",
                        "Cantidad": 2,
                        "Sede": "BERLIN",
                    }
                    for code in [*range(1002), 500]
                ),
            )

        base, _ = import_rows("base", "original")
        partial, index = import_rows("partial", "corregido")
        full, _ = import_rows("full", "corregido")
        assert prepare_erp(session, base.id, record_sources=True)
        copies = []

        def capture_query(conn, cursor, statement, params, context, many):
            statement = statement.lower()
            if statement.startswith("insert into query_erp_") and "select" in statement:
                copies.append(statement)

        event.listen(engine, "before_cursor_execute", capture_query)
        try:
            assert prepare_erp(
                session,
                partial.id,
                base_id=base.id,
                record_sources=True,
                source=index if has_review_index else None,
            )
        finally:
            event.remove(engine, "before_cursor_execute", capture_query)
        assert prepare_erp(session, full.id, record_sources=True)

        def facts(model, batch):
            columns = [col for col in model.__table__.c if col.name != "batch_id"]
            return session.execute(
                select(*columns).where(model.batch_id == batch.id).order_by(model.code)
            ).all()

        for model in (ErpCodeSummary, ErpDescriptionSummary):
            partial_rows = facts(model, partial)
            assert len(partial_rows) == 1002
            assert partial_rows == facts(model, full)
        assert partial.manifest["erp_sources"] == full.manifest["erp_sources"]
        assert session.get(QueryPreparation, (partial.id, "erp")).row_count == 1002
        assert len(copies) == (2 if engine.dialect.name == "postgresql" else 4)


def test_erp_reader_distinguishes_pending_evidence_and_prefers_dates_to_missing_cells():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with build_session_factory(engine)() as session:
            batch, _ = _import_sales(
                session,
                "descriptions",
                [
                    {"Codigo Producto": "A.N", "Descripcion": "A SIN FECHA"},
                    {
                        "Codigo Producto": "A.N",
                        "Descripcion": "Z PRIMER DÍA",
                        "Fecha Movimiento": "0001-01-01",
                    },
                    {"Codigo Producto": "A.N", "Descripcion": "MÁS FRECUENTE"},
                    {"Codigo Producto": "A.N", "Descripcion": "MÁS FRECUENTE"},
                    {"Codigo Producto": "", "Descripcion": "SIN CÓDIGO"},
                    {"Codigo Producto": "B.N"},
                ],
            )
            assert evidence_for_codes(session, batch.id, ["A.N"]) is None
            assert raw_descriptions(session, batch.id, ["A.N"]) is None
            session.add(
                QueryPreparation(batch_id=batch.id, kind="erp", version="previous", row_count=0)
            )
            session.flush()
            assert evidence_for_codes(session, batch.id, ["A.N"]) is None
            assert raw_descriptions(session, batch.id, ["A.N"]) is None

            assert prepare_erp(session, batch.id, record_sources=True)
            assert evidence_for_codes(session, batch.id, ["A.N"]) == {
                "A.N": [
                    {
                        "description": "MÁS FRECUENTE",
                        "movement_count": 2,
                        "last_movement_date": None,
                    },
                    {
                        "description": "Z PRIMER DÍA",
                        "movement_count": 1,
                        "last_movement_date": date.min,
                    },
                    {"description": "A SIN FECHA", "movement_count": 1, "last_movement_date": None},
                ]
            }
            assert raw_descriptions(session, batch.id, ["A.N", "B.N"]) == {
                "A.N": ["A SIN FECHA", "MÁS FRECUENTE", "Z PRIMER DÍA"],
                "B.N": [],
            }
            assert session.get(ErpCodeSummary, (batch.id, "A.N")).movement_count == 4
            assert session.get(ErpCodeSummary, (batch.id, "B.N")).movement_count == 1
            assert evidence_for_codes(session, batch.id, []) == {}
            assert batch.manifest["erp_sources"]["dates"] == {"0001-01-01": 1}
            assert session.get(QueryPreparation, (batch.id, "erp")).row_count == 2
            assert not prepare_erp(session, batch.id)

            summary_only, _ = _import_sales(
                session, "summary-only", [{"Codigo Producto": "A.N", "Descripcion": "REAL"}]
            )
            session.add(
                ImportedSourceRow(
                    batch_id=summary_only.id,
                    source_alias="Maestro",
                    source_row_number=2,
                    payload={"Codigo Producto": "A.N", "Descripcion": "OTRA FUENTE"},
                )
            )
            assert prepare_erp(session, summary_only.id)
            assert raw_descriptions(session, summary_only.id, ["A.N"]) == {"A.N": ["REAL"]}
            assert "erp_sources" not in summary_only.manifest
    finally:
        engine.dispose()


@pytest.mark.parametrize("invalidated", [None, "version", "source_version", "marker", "recording"])
def test_erp_summary_reads_only_changed_rows_at_the_half_batch_boundary(invalidated):
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with build_session_factory(engine)() as session:
            original = [
                {
                    "Codigo Producto": code,
                    "Descripcion": code,
                    "Fecha Movimiento": "2026-09-03",
                }
                for code in ("A", "B", "C", "D")
            ]
            corrected = [
                dict(
                    row,
                    Descripcion="Corregida"
                    if row["Codigo Producto"] in {"B", "D"}
                    else row["Descripcion"],
                )
                for row in original
            ]
            base, _ = _import_sales(session, "base-boundary", original)
            partial, index = _import_sales(session, "partial-boundary", corrected)
            complete, _ = _import_sales(session, "complete-boundary", corrected)
            assert prepare_erp(session, base.id, record_sources=True)
            if invalidated == "marker":
                session.get(QueryPreparation, (base.id, "erp")).version = "old"
            elif invalidated in {"version", "source_version"}:
                base.manifest = {
                    **base.manifest,
                    "erp_sources": {**base.manifest["erp_sources"], invalidated: "old"},
                }

            reads = []

            def capture(conn, cursor, sql, parameters, context, many):
                if sql.startswith(f"SELECT {ImportedSourceRow.__tablename__}.source_row_number"):
                    reads.append(sql)

            event.listen(engine, "before_cursor_execute", capture)
            try:
                assert prepare_erp(
                    session,
                    partial.id,
                    base_id=base.id,
                    record_sources=invalidated != "recording",
                    source=index,
                )
            finally:
                event.remove(engine, "before_cursor_execute", capture)
            (read,) = reads
            limited = "source_row_number IN" in read or "source_row_number = ANY" in read
            assert limited is (invalidated is None)

            assert prepare_erp(session, complete.id, record_sources=True)
            codes = ["A", "B", "C", "D"]
            assert evidence_for_codes(session, partial.id, codes) == evidence_for_codes(
                session, complete.id, codes
            )
            assert raw_descriptions(session, partial.id, codes) == raw_descriptions(
                session, complete.id, codes
            )
            assert partial.manifest["erp_sources"] == complete.manifest["erp_sources"]
    finally:
        engine.dispose()


@pytest.mark.parametrize("previous_publication", [False, True])
def test_erp_summary_preserves_fingerprints_for_precomputed_rows_without_codes(
    previous_publication,
):
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with build_session_factory(engine)() as session:
            present, _ = _import_sales(
                session, "previous-codes", [{"Codigo Producto": "A", "Descripcion": "Filtro"}]
            )
            assert prepare_erp(session, present.id, record_sources=True)
            blank = [
                {"Codigo Producto": " ", "Fecha Movimiento": "2026-09-03", "Sede": site}
                for site in ("BERLIN", "COGORNO")
            ]
            indexed, index = _import_sales(session, "indexed-blanks", blank)
            scanned, _ = _import_sales(session, "scanned-blanks", blank)
            reads = []

            def capture(conn, cursor, sql, parameters, context, many):
                if sql.startswith(f"SELECT {ImportedSourceRow.__tablename__}.source_row_number"):
                    reads.append(sql)

            event.listen(engine, "before_cursor_execute", capture)
            try:
                assert prepare_erp(
                    session,
                    indexed.id,
                    base_id=present.id if previous_publication else None,
                    record_sources=True,
                    source=index,
                )
                assert reads == []
                assert prepare_erp(session, scanned.id, record_sources=True)
                assert len(reads) == 1
            finally:
                event.remove(engine, "before_cursor_execute", capture)

            assert indexed.manifest["erp_sources"] == scanned.manifest["erp_sources"]
            assert indexed.manifest["erp_sources"]["dates"] == {"2026-09-03": 2}
            for batch in (indexed, scanned):
                assert evidence_for_codes(session, batch.id, ["A"]) == {}
                assert raw_descriptions(session, batch.id, ["A"]) == {}
                assert session.get(QueryPreparation, (batch.id, "erp")).row_count == 0
    finally:
        engine.dispose()


def test_erp_preferred_descriptions_use_ranked_evidence_then_the_pinned_master():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with build_session_factory(engine)() as session:
            batch, _ = _import_sales(
                session,
                "labels",
                [
                    {"Codigo Producto": "A", "Descripcion": "Prioritaria"},
                    {"Codigo Producto": "A", "Descripcion": "Prioritaria"},
                    {"Codigo Producto": "A", "Descripcion": "Secundaria"},
                ],
            )
            old, _ = _import_sales(session, "older", [{"Codigo Producto": "B"}])
            session.add_all(
                ImportedSourceRow(
                    batch_id=run.id,
                    source_alias=alias,
                    source_row_number=source_row,
                    payload={"Codigo Producto": code, "Descripcion ERP": label},
                )
                for run, alias, source_row, code, label in [
                    (batch, "Maestro", 2, "A", "Maestro A"),
                    (batch, "Maestro", 3, " b ", "   "),
                    (batch, "Maestro", 4, " b ", " Maestro B "),
                    (batch, "Maestro", 5, "B", "Segunda fila B"),
                    (batch, "PlanComponentes", 2, "B", "Otra fuente"),
                    (old, "Maestro", 2, "B", "Otro lote"),
                ]
            )
            assert preferred_descriptions(session, batch.id, ["A", "B", "C"]) == {
                "A": "Maestro A",
                "B": "Maestro B",
            }
            assert prepare_erp(session, batch.id)
            assert preferred_descriptions(session, batch.id, ["A", "B", "C"]) == {
                "A": "Prioritaria",
                "B": "Maestro B",
            }
    finally:
        engine.dispose()
