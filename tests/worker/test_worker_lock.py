from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from allin_worker.worker_lock import WORKER_LOCK, worker_lock


@pytest.fixture
def pooled_guard():
    engine = MagicMock()
    engine.dialect.name = "postgresql"
    guard = engine.connect.return_value.execution_options.return_value.__enter__.return_value
    guard.invalidated = False
    return SimpleNamespace(engine=engine, guard=guard)


def test_acquisition_failure_discards_the_connection(pooled_guard):
    engine, guard = pooled_guard.engine, pooled_guard.guard
    guard.scalar.side_effect = KeyboardInterrupt("acquisition interrupted")

    with pytest.raises(KeyboardInterrupt, match="acquisition interrupted"), worker_lock(engine):
        pytest.fail("should not start work without the lock")

    guard.invalidate.assert_called_once_with()
    guard.execute.assert_not_called()


def test_busy_worker_keeps_the_connection_reusable(pooled_guard):
    engine, guard = pooled_guard.engine, pooled_guard.guard
    guard.scalar.return_value = False

    with worker_lock(engine) as acquired:
        assert acquired is False

    guard.execute.assert_not_called()
    guard.invalidate.assert_not_called()


def test_work_failure_releases_the_lock_and_preserves_the_connection(pooled_guard):
    engine, guard = pooled_guard.engine, pooled_guard.guard
    guard.scalar.return_value = True

    with pytest.raises(ValueError, match="work failed"), worker_lock(engine) as acquired:
        assert acquired is True
        raise ValueError("work failed")

    guard.execute.assert_called_once()
    sql, bindings = guard.execute.call_args.args
    assert "pg_advisory_unlock" in str(sql)
    assert bindings == {"key": WORKER_LOCK}
    guard.invalidate.assert_not_called()


def test_unlock_failure_discards_the_connection(pooled_guard):
    engine, guard = pooled_guard.engine, pooled_guard.guard
    guard.scalar.return_value = True
    guard.execute.side_effect = RuntimeError("unlock interrupted")

    with pytest.raises(RuntimeError, match="unlock interrupted"), worker_lock(engine) as acquired:
        assert acquired is True

    guard.invalidate.assert_called_once_with()


def test_a_connection_lost_during_work_is_not_used_to_unlock(pooled_guard):
    engine, guard = pooled_guard.engine, pooled_guard.guard
    guard.scalar.return_value = True

    with worker_lock(engine) as acquired:
        assert acquired is True
        guard.invalidated = True

    guard.execute.assert_not_called()


def test_sqlite_worker_needs_no_connection_for_the_lock():
    engine = MagicMock()
    engine.dialect.name = "sqlite"

    with worker_lock(engine) as acquired:
        assert acquired is True

    engine.connect.assert_not_called()
