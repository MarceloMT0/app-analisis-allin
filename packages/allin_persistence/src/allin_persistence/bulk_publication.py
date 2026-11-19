"""Transactional PostgreSQL COPY helpers for worker publications."""

from psycopg.types.json import Jsonb
from sqlalchemy import JSON, text


def _row_writer(bind, table, target, columns, *, staging):
    quote = bind.dialect.identifier_preparer.quote
    field_list = ", ".join(quote(name) for name in columns)
    json_fields = tuple(
        (i, staging or table.c[name].type.dialect_impl(bind.dialect).none_as_null)
        for i, name in enumerate(columns)
        if isinstance(table.c[name].type, JSON)
    )

    def write(rows):
        count = 0
        with bind.connection.driver_connection.cursor() as cursor:
            with cursor.copy(f"COPY {target} ({field_list}) FROM STDIN") as statement:
                for row in rows:
                    values = [row[name] for name in columns]
                    for i, none_as_null in json_fields:
                        if values[i] is not None or not none_as_null:
                            values[i] = Jsonb(values[i])
                    statement.write_row(values)
                    count += 1
        return count

    return write


def stage_row_writer(session, table, stage, columns):
    """Create a typed staging table and return a writer for one or more batches."""
    bind = session.connection()
    quote = bind.dialect.identifier_preparer.quote
    target = quote(table.name)
    staging = quote(stage)
    field_list = ", ".join(quote(name) for name in columns)
    bind.execute(
        text(
            f"CREATE TEMP TABLE {staging} ON COMMIT DROP AS "
            f"SELECT {field_list} FROM {target} WITH NO DATA"
        )
    )
    return _row_writer(bind, table, f"pg_temp.{staging}", columns, staging=True)


def copy_stage_rows(session, table, stage, columns, rows):
    return stage_row_writer(session, table, stage, columns)(rows)


def copy_table_rows(session, table, columns, rows):
    """Copy complete publication rows on the caller's PostgreSQL transaction."""
    if session.autoflush:
        session.flush()
    bind = session.connection()
    target = bind.dialect.identifier_preparer.format_table(table)
    return _row_writer(bind, table, target, columns, staging=False)(rows)


def insert_staged_rows(session, table, stage, columns, *, order_by=()):
    bind = session.connection()
    quote = bind.dialect.identifier_preparer.quote
    fields = ", ".join(quote(name) for name in columns)
    order = " ORDER BY " + ", ".join(quote(name) for name in order_by) if order_by else ""
    bind.execute(
        text(
            f"INSERT INTO {quote(table.name)} ({fields}) "
            f"SELECT {fields} FROM pg_temp.{quote(stage)}{order}"
        )
    )
