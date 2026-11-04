"""Request-local SQL metrics. Never record statements, bind parameters or user data."""

from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter

from sqlalchemy import Engine, event

request_metrics: ContextVar[dict | None] = ContextVar("allin_metrics", default=None)


@contextmanager
def phase(name):
    started = perf_counter()
    try:
        yield
    finally:
        metrics = request_metrics.get()
        if metrics is not None:
            metrics[name] = metrics.get(name, 0) + (perf_counter() - started) * 1000


def annotate(**values):
    metrics = request_metrics.get()
    if metrics is not None:
        metrics.update(values)


def publication(kind, run_id):
    metrics = request_metrics.get()
    if metrics is not None:
        metrics.setdefault("publications", {})[kind] = str(run_id) if run_id else None


@event.listens_for(Engine, "before_cursor_execute")
def before_sql(conn, cursor, statement, parameters, context, executemany):
    context._allin_started = perf_counter()


@event.listens_for(Engine, "after_cursor_execute")
def after_sql(conn, cursor, statement, parameters, context, executemany):
    metrics = request_metrics.get()
    if metrics is not None:
        metrics["sql"] = metrics.get("sql", 0) + (perf_counter() - context._allin_started) * 1000
        metrics["sql_count"] = metrics.get("sql_count", 0) + 1
        row_count = getattr(cursor, "rowcount", -1)
        if isinstance(row_count, int) and row_count >= 0:
            metrics["sql_rows_known"] = metrics.get("sql_rows_known", 0) + row_count
        else:
            metrics["sql_rowcount_unknown"] = metrics.get("sql_rowcount_unknown", 0) + 1
