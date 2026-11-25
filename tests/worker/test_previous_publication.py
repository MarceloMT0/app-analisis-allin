from datetime import UTC, datetime, timedelta

from allin_persistence import CalculationRun
from allin_persistence.performance_models import CalculationProductReference, PublishedQueryData
from allin_worker.repeated_publication import MARKER, previous_repeated_blocks
from sqlalchemy import event
from test_compatibility_api import db as db


def test_previous_marker_follows_published_product_origin_in_one_query(db):
    factory, _, batch_id = db
    now = datetime.now(UTC)
    payload = {"signature": "settings", "blocks": {"1": "movement"}}

    def publication(status, published_at):
        return CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            status=status,
            rules_version="QA",
            operations_cutoff_at=now,
            published_at=published_at,
        )

    with factory.begin() as session:
        original = publication("published", now - timedelta(days=1))
        latest = publication("published", now)
        failed = publication("failed", now + timedelta(days=1))
        session.add_all([original, latest, failed, publication("published", None)])
        session.flush()
        session.add_all(
            [
                PublishedQueryData(
                    calculation_run_id=original.id, kind=MARKER, identity="", payload=payload
                ),
                CalculationProductReference(
                    calculation_run_id=latest.id,
                    product="repeated",
                    source_run_id=original.id,
                    signature="settings",
                ),
            ]
        )

    queries = []

    def log_query(conn, cursor, statement, parameters, context, executemany):
        queries.append(statement)

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", log_query)
    try:
        with factory() as session:
            assert previous_repeated_blocks(session) == (original.id, payload)
        assert len(queries) == 1
    finally:
        event.remove(engine, "before_cursor_execute", log_query)

    with factory.begin() as session:
        session.add(publication("published", now + timedelta(days=2)))
    with factory() as session:
        assert previous_repeated_blocks(session) == (None, {})
