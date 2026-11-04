"""Idempotent preparation, separate from migrations and HTTP."""

from allin_persistence import CalculationRun, ImportBatch, build_engine, build_session_factory
from allin_persistence.erp_summary import prepare_erp
from sqlalchemy import select, text


def prepare_queries(database_url):
    engine = build_engine(database_url)
    try:
        with engine.connect() as guard:
            postgres = guard.dialect.name == "postgresql"
            if postgres and not guard.scalar(text("SELECT pg_try_advisory_lock(856710321)")):
                raise RuntimeError(
                    "El worker está ocupado; espera a que termine para preparar consultas."
                )
            try:
                with build_session_factory(engine)() as session:
                    batch = session.scalar(
                        select(ImportBatch)
                        .where(ImportBatch.status == "published")
                        .order_by(ImportBatch.published_at.desc())
                        .limit(1)
                    )
                    if batch is None:
                        return {"prepared": False, "reason": "no_published_batch"}
                    changed = prepare_erp(session, batch.id)
                    from allin_persistence.published_queries import prepare_publication

                    run = session.scalar(
                        select(CalculationRun)
                        .where(
                            CalculationRun.batch_id == batch.id,
                            CalculationRun.status == "published",
                            CalculationRun.calculation_type == "preventive_status",
                        )
                        .order_by(CalculationRun.published_at.desc())
                        .limit(1)
                    )
                    publication_changed = prepare_publication(session, run) if run else False
                    session.commit()
                    return {
                        "prepared": changed,
                        "publication_prepared": publication_changed,
                        "batch_id": str(batch.id),
                    }
            finally:
                if postgres:
                    guard.execute(text("SELECT pg_advisory_unlock(856710321)"))
    finally:
        engine.dispose()
