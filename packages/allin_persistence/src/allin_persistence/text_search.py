"""SQL adapter of allin_core.text_search; filter before count/offset/limit."""

import json
from decimal import Decimal
from sqlite3 import Connection as SqliteConnection

from allin_core.text_search import text_search
from sqlalchemy import Boolean, String, case, cast, event, func, literal, or_, select, true
from sqlalchemy.dialects.postgresql import JSONB, JSONPATH
from sqlalchemy.engine import Engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.functions import FunctionElement


class _SearchUpper(FunctionElement):
    type = String()
    inherit_cache = True


@compiles(_SearchUpper)
def _default_upper(element, compiler, **kwargs):
    return compiler.process(func.upper(*element.clauses), **kwargs)


@compiles(_SearchUpper, "sqlite")
def _sqlite_upper(element, compiler, **kwargs):
    return compiler.process(func.allin_search_upper(*element.clauses), **kwargs)


def search_condition(column, query: str, *, exact: bool = False):
    pattern = text_search(query, exact=exact)
    if pattern.unrestricted:
        return true()
    if exact and not pattern.wildcard:
        return _SearchUpper(column) == pattern.parts[0]
    return _SearchUpper(column).like(pattern.sql_like(), escape="/")


def search_fields_condition(columns, query: str, *, joined: bool = False):
    columns = tuple(columns)
    if joined and not text_search(query).wildcard:
        expression = func.coalesce(columns[0], "")
        for column in columns[1:]:
            expression = expression + " " + func.coalesce(column, "")
        return search_condition(expression, query)
    return or_(*(search_condition(column, query) for column in columns))


def search_array_condition(column, query: str, session):
    """Correlated JSON array lookup in the same paginated query, never per-row HTTP."""
    if session.get_bind().dialect.name == "sqlite":
        safe = case((func.json_type(column) == "array", column), else_=literal("[]"))
        elements = func.json_each(safe).table_valued("key", "value")
    else:
        safe = case((func.jsonb_typeof(column) == "array", column), else_=literal([], type_=JSONB))
        elements = func.jsonb_array_elements_text(safe).table_valued("value")
    return select(1).select_from(elements).where(search_condition(elements.c.value, query)).exists()


def _sqlite_scalar_values(document):
    pending = [json.loads(document, parse_float=Decimal, parse_int=Decimal)]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
        elif isinstance(value, Decimal):
            # JSONB renders numeric values in decimal notation and drops the sign of zero.
            yield format(value.copy_abs() if value.is_zero() else value, "f")
        else:
            yield str(value) if value is not None else None


def _sqlite_json_matches(document, query):
    pattern = text_search(query)
    return document is not None and any(map(pattern.matches, _sqlite_scalar_values(document)))


def _uppercase_value(value):
    return str(value).upper() if value is not None else None


@event.listens_for(Engine, "connect")
def _register_sqlite_search(connection, _):
    if isinstance(connection, SqliteConnection):
        connection.create_function("allin_search_upper", 1, _uppercase_value, deterministic=True)
        connection.create_function(
            "allin_json_matches", 2, _sqlite_json_matches, deterministic=True
        )


def search_json_values_condition(column, query: str, session):
    """Match an individual scalar value in published JSON, including nested event arrays."""
    if session.get_bind().dialect.name == "sqlite":
        return func.allin_json_matches(column, query, type_=Boolean())
    leaves = cast('strict $.** ? (@.type() != "array" && @.type() != "object")', JSONPATH)
    elements = func.jsonb_array_elements_text(
        func.jsonb_path_query_array(column, leaves)
    ).table_valued("value")
    value = elements.c.value
    return select(value).where(search_condition(value, query)).exists()
