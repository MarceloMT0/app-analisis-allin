from datetime import UTC, datetime

import pytest
from allin_core.source_fingerprints import SourceScopes
from allin_persistence import Base, ImportBatch, ImportedSourceRow, build_session_factory
from allin_persistence.erp_summary import prepare_erp
from allin_persistence.performance_models import (
    ErpCodeSummary,
    ErpDescriptionSummary,
    QueryPreparation,
)
from sqlalchemy import create_engine, event, insert, select


@pytest.mark.parametrize("has_review_index", [False, True])
def test_erp_summary_copies_large_unchanged_set_with_equal_evidence(has_review_index):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    with factory() as session:

        def import_rows(key, description):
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
            for order, code in enumerate([*range(1002), 500], start=2):
                payload = {
                    "Codigo Producto": f"QA-{code:04}",
                    "Descripcion": description if code == 0 else f" Filtro  {code} ",
                    "Fecha Movimiento": "2026-09-03",
                }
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
