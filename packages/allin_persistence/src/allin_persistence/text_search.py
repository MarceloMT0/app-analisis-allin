"""SQL adapter of allin_core.text_search; filter before count/offset/limit."""

from allin_core.text_search import text_search
from sqlalchemy import case, cast, func, literal, or_, select, true
from sqlalchemy.dialects.postgresql import JSONB, JSONPATH


def search_condition(column, query: str, *, exact: bool = False):
    pattern = text_search(query, exact=exact)
    if pattern.unrestricted:
        return true()
    if exact and not pattern.wildcard:
        return func.upper(column) == pattern.parts[0]
    return func.upper(column).like(pattern.sql_like(), escape="/")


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


def search_json_values_condition(column, query: str, session):
    """Match an individual scalar value in published JSON, including nested event arrays."""
    if session.get_bind().dialect.name == "sqlite":
        elements = func.json_tree(column).table_valued("atom", "type")
        value = case(
            (elements.c.type.in_(("true", "false")), elements.c.type), else_=elements.c.atom
        )
    else:
        leaves = cast('strict $.** ? (@.type() != "array" && @.type() != "object")', JSONPATH)
        elements = func.jsonb_array_elements_text(
            func.jsonb_path_query_array(column, leaves)
        ).table_valued("value")
        value = elements.c.value
    return select(value).where(search_condition(value, query)).exists()
