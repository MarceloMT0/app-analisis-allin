import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest
from allin_persistence import ImportBatch
from allin_worker import capacity
from sqlalchemy import event
from sqlalchemy.sql.elements import TextClause
from test_phase_cache import db as db

GIB = 1024**3


def _published_batch(session, key, identity, published_at, *, status="published"):
    sample = ImportBatch(
        id=UUID(int=identity),
        batch_key=key,
        source_path="synthetic",
        status=status,
        source_created_at=published_at or datetime(2026, 9, 1, tzinfo=UTC),
        published_at=published_at,
        manifest={},
    )
    session.add(sample)
    session.flush()
    return sample.id


def _free_space(monkeypatch, bytes_available):
    monkeypatch.setattr(
        capacity.shutil, "disk_usage", lambda _directory: SimpleNamespace(free=bytes_available)
    )


def _report(shared):
    return json.loads((shared / "capacity.json").read_text("utf-8"))


class _MeasuredPostgresSize:
    bind = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))

    def __init__(self, session, size):
        self.session = session
        self.size = size
        self.queries = []

    def scalar(self, statement):
        self.queries.append(str(statement))
        if isinstance(statement, TextClause):
            assert statement.text == "SELECT pg_database_size(current_database())"
            return self.size
        return self.session.scalar(statement)


@pytest.mark.parametrize(
    "previous",
    [None, [], {"samples": {"bytes": 1}}, {"samples": [None, {"batch": "old", "bytes": "bad"}]}],
)
def test_malformed_capacity_history_cannot_prevent_ingestion_when_reserve_is_available(
    db, tmp_path, monkeypatch, previous
):
    factory, batch_id = db
    (tmp_path / "capacity.json").write_text(json.dumps(previous), "utf-8")
    _free_space(monkeypatch, 16 * GIB)
    with factory() as session:
        assert capacity.check_capacity(session, tmp_path)

    report = _report(tmp_path)
    assert report["ingestion_allowed"] is True
    assert [sample["batch"] for sample in report["samples"]] == [str(batch_id)]
    assert report["database_forecast_90_days_bytes"] is None
    assert not (tmp_path / "capacity.pending").exists()


def test_capacity_samples_the_same_confirmed_batch_as_other_publication_consumers(
    db, tmp_path, monkeypatch
):
    factory, default_batch = db
    _free_space(monkeypatch, 16 * GIB)
    with factory.begin() as session:
        session.get(ImportBatch, default_batch).status = "staged"
        same = datetime(2026, 9, 3, tzinfo=UTC)
        _published_batch(session, "larger-id-inserted-first", 8, same)
        expected = _published_batch(session, "smaller-id-inserted-last", 2, same)
        _published_batch(session, "missing-date", 1, None)
        _published_batch(session, "staged-newer", 3, same + timedelta(days=1), status="staged")
        queries = []

        def record(_conn, _cursor, statement, _params, _ctx, _executemany):
            if statement.split(None, 1)[0].upper() == "SELECT":
                queries.append(statement)

        connection = session.connection()
        event.listen(connection, "before_cursor_execute", record)
        try:
            assert capacity.check_capacity(session, tmp_path)
        finally:
            event.remove(connection, "before_cursor_execute", record)

    assert [sample["batch"] for sample in _report(tmp_path)["samples"]] == [str(expected)]
    assert len(queries) == 1
    projection = queries[0].split("FROM", 1)[0]
    assert projection.strip() == "SELECT import_batches.id"


def test_capacity_retains_valid_history_and_measures_one_publication_per_batch(
    db, tmp_path, monkeypatch
):
    factory, batch = db
    start = datetime(2026, 6, 1, tzinfo=UTC)
    history = [
        {"at": (start + timedelta(days=day)).isoformat(), "batch": str(day), "bytes": 9 * GIB + day}
        for day in range(91)
    ]
    invalid = [
        None,
        {"at": 1, "batch": "bad-at", "bytes": 1},
        {"at": start.isoformat(), "batch": [], "bytes": 1},
        {"at": start.isoformat(), "batch": "bad-bool", "bytes": True},
        {"at": start.isoformat(), "batch": "bad-size", "bytes": "1"},
        {"at": start.isoformat(), "batch": "bad-negative", "bytes": -1},
    ]
    (tmp_path / "capacity.json").write_text(json.dumps({"samples": history + invalid}), "utf-8")
    size = 9 * GIB + 100
    reserve = 2 * size + 8 * GIB
    _free_space(monkeypatch, reserve)
    with factory() as session:
        adapter = _MeasuredPostgresSize(session, size)
        assert capacity.check_capacity(adapter, tmp_path)
        report = _report(tmp_path)
        assert len(adapter.queries) == 2
        assert capacity.check_capacity(adapter, tmp_path)
        assert len(adapter.queries) == 4
        subsequent = _report(tmp_path)

    assert subsequent["samples"] == report["samples"]
    assert report["samples"][:-1] == history[1:]
    assert report["samples"][-1]["batch"] == str(batch)
    assert report["samples"][-1]["bytes"] == report["database_bytes"] == size
    assert report["required_reserve_bytes"] == report["free_bytes"] == reserve
    assert report["last_measured_publication_growth_bytes"] == 10
    assert report["database_forecast_90_days_bytes"] == size + 900


def test_capacity_blocks_below_the_floor_and_prediction_ignores_size_reduction(
    db, tmp_path, monkeypatch
):
    factory, _ = db
    shared = tmp_path / "new" / "shared"
    shared.mkdir(parents=True)
    previous = {"at": "2026-06-01T00:00:00+00:00", "batch": "previous", "bytes": 4 * GIB}
    (shared / "capacity.json").write_text(json.dumps({"samples": [previous]}), "utf-8")
    _free_space(monkeypatch, 16 * GIB - 1)
    with factory() as session:
        assert not capacity.check_capacity(_MeasuredPostgresSize(session, 2 * GIB), shared)

    report = _report(shared)
    assert report["ingestion_allowed"] is False
    assert report["required_reserve_bytes"] == 16 * GIB
    assert report["last_measured_publication_growth_bytes"] == 0
    assert report["database_forecast_90_days_bytes"] == 2 * GIB


@pytest.mark.parametrize("operational", [True, False])
def test_office_work_and_maintenance_use_their_respective_disk_reserves(
    db, tmp_path, monkeypatch, operational
):
    factory, _ = db
    expected = (16 if operational else 74) * GIB
    with factory() as session:
        measured = _MeasuredPostgresSize(session, 33 * GIB)
        _free_space(monkeypatch, expected - 1)
        assert not capacity.check_capacity(measured, tmp_path, operational=operational)
        _free_space(monkeypatch, expected)
        assert capacity.check_capacity(measured, tmp_path, operational=operational)

    assert _report(tmp_path)["required_reserve_bytes"] == expected


def test_capacity_creates_the_shared_directory_and_keeps_checking_when_history_is_unreadable(
    db, tmp_path, monkeypatch
):
    factory, batch = db
    shared = tmp_path / "new" / "shared"
    _free_space(monkeypatch, 16 * GIB)
    with factory() as session:
        assert capacity.check_capacity(session, shared)
        (shared / "capacity.json").write_text("{invalid-json", "utf-8")
        assert capacity.check_capacity(session, shared)

    report = _report(shared)
    assert report["database_bytes"] == 0
    assert report["samples"][-1]["batch"] == str(batch)
    assert report["samples"][-1]["bytes"] == 0
    assert report["database_forecast_90_days_bytes"] is None


def test_capacity_preserves_a_previous_zero_size_measurement_for_the_same_batch(
    db, tmp_path, monkeypatch
):
    factory, batch = db
    sample = {"at": "2026-06-01T00:00:00+00:00", "batch": str(batch), "bytes": 0}
    (tmp_path / "capacity.json").write_text(json.dumps({"samples": [sample]}), "utf-8")
    _free_space(monkeypatch, 16 * GIB)
    with factory() as session:
        assert capacity.check_capacity(session, tmp_path)

    assert _report(tmp_path)["samples"] == [sample]
