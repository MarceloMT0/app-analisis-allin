import pytest
from allin_persistence.compatibility import declarations
from sqlalchemy import event
from test_compatibility_api import db as db


@pytest.mark.parametrize(
    ("scope", "expected_reads"),
    [
        ({"subject_ids": (), "codes": ()}, 0),
        ({"codes": ("QA-UNKNOWN",)}, 1),
        ({}, 2),
    ],
)
def test_empty_declarations_stop_before_loading_unused_catalog_tables(db, scope, expected_reads):
    factory, _, batch_id = db
    engine = factory.kw["bind"]
    queries = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("SELECT"):
            queries.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        with factory() as session:
            assert declarations(session, batch_id, **scope) == []
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert len(queries) == expected_reads
