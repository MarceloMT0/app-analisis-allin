"""Serialize background publications with one session-level PostgreSQL lock."""

from contextlib import contextmanager

from sqlalchemy import text

WORKER_LOCK = 856710321


@contextmanager
def worker_lock(engine):
    if engine.dialect.name != "postgresql":
        yield True
        return
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as guard:
        acquired = guard.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": WORKER_LOCK})
        try:
            yield acquired
        finally:
            if acquired and not guard.invalidated:
                try:
                    guard.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": WORKER_LOCK})
                except BaseException:
                    # A pooled connection must never be returned holding the lock.
                    guard.invalidate()
                    raise
