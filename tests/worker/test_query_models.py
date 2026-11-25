from contextlib import nullcontext
from datetime import UTC, datetime

import pytest
from allin_persistence import Base, CalculationRun, ImportBatch
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.published_queries import VERSION
from allin_worker import query_models
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session


@pytest.fixture
def preparation_database(tmp_path):
    url = f"sqlite+pysqlite:///{(tmp_path / 'prepared.sqlite').as_posix()}"
    engine = create_engine(url)
    try:
        Base.metadata.create_all(engine)
        yield url, engine
    finally:
        engine.dispose()


def test_prepare_queries_returns_without_a_published_batch(preparation_database):
    url, _ = preparation_database
    assert query_models.prepare_queries(url) == {
        "prepared": False,
        "reason": "no_published_batch",
    }


def test_prepare_queries_skips_undated_results_and_repeats_without_writes(preparation_database):
    _verify_prepared_publication(*preparation_database)


def _verify_prepared_publication(url, engine):
    now = datetime.now(UTC)

    def add_run(session, batch_id, published_at):
        run = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            status="published",
            rules_version="QA",
            operations_cutoff_at=now,
            published_at=published_at,
        )
        session.add(run)
        session.flush()
        return run.id

    with Session(engine) as session:
        batch = ImportBatch(
            batch_key="QA",
            source_path="synthetic",
            status="published",
            source_created_at=now,
            published_at=now,
            manifest={},
        )
        session.add(batch)
        session.flush()
        batch_id = batch.id
        undated = add_run(session, batch_id, None)
        session.commit()

    def expected(*, erp, publication):
        return {"prepared": erp, "publication_prepared": publication, "batch_id": str(batch_id)}

    assert query_models.prepare_queries(url) == expected(erp=True, publication=False)
    with Session(engine) as session:
        dated = add_run(session, batch_id, now)
        session.commit()

    assert query_models.prepare_queries(url) == expected(erp=False, publication=True)
    writes = []

    def record(conn, cursor, statement, parameters, context, many):
        if conn.engine.url == engine.url and statement.startswith(("INSERT", "UPDATE", "DELETE")):
            writes.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        assert query_models.prepare_queries(url) == expected(erp=False, publication=False)
    finally:
        event.remove(Engine, "before_cursor_execute", record)
    assert not writes
    with Session(engine) as session:
        assert session.get(PublishedQueryData, (undated, "ready", "")) is None
        marker = session.get(PublishedQueryData, (dated, "ready", ""))
        assert marker.payload == {"version": VERSION}


def test_prepare_queries_closes_its_engine_when_worker_is_busy(preparation_database, monkeypatch):
    url, engine = preparation_database
    disposed = []
    event.listen(engine, "engine_disposed", disposed.append)
    monkeypatch.setattr(query_models, "build_engine", lambda _: engine)
    monkeypatch.setattr(query_models, "worker_lock", lambda _: nullcontext(False))
    with pytest.raises(RuntimeError, match="worker está ocupado"):
        query_models.prepare_queries(url)
    assert disposed == [engine]
