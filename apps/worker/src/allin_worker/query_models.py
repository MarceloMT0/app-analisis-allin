"""Idempotent preparation, separate from migrations and HTTP."""

from allin_persistence import build_engine, build_session_factory
from allin_persistence.erp_summary import prepare_erp
from allin_persistence.publications import latest_batch, latest_run
from allin_persistence.published_queries import prepare_publication

from allin_worker.worker_lock import worker_lock


def prepare_queries(database_url):
    engine = build_engine(database_url)
    try:
        with worker_lock(engine) as acquired:
            if not acquired:
                raise RuntimeError(
                    "El worker está ocupado; espera a que termine para preparar consultas."
                )
            with build_session_factory(engine).begin() as session:
                batch = latest_batch(session)
                if batch is None:
                    return {"prepared": False, "reason": "no_published_batch"}
                changed = prepare_erp(session, batch.id)
                run = latest_run(session, "preventive_status", batch.id)
                publication_changed = prepare_publication(session, run) if run else False
                return {
                    "prepared": changed,
                    "publication_prepared": publication_changed,
                    "batch_id": str(batch.id),
                }
    finally:
        engine.dispose()
