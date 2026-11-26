from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

from allin_persistence import CalculationRun
from allin_worker import phase_blocks
from allin_worker.phase_blocks import read_phase_blocks, write_phase_blocks
from test_compatibility_api import db as db


def test_phase_recovery_repairs_only_selected_blocks_and_keeps_phase_scope(db):
    factory, _, batch_id = db
    with factory.begin() as session:
        run = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            status="calculating",
            rules_version="QA",
            operations_cutoff_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        write_phase_blocks(session, run.id, "state", "stage", {"other-phase": b"other"}, set())
        write_phase_blocks(
            session, run.id, "analysis", "stage", {"damaged": b"broken", "kept": b"old"}, set()
        )
        write_phase_blocks(
            session,
            run.id,
            "analysis",
            "stage",
            {"damaged": b"recovered", "kept": b"replacement", "new": b"new"},
            {"damaged", "not-requested"},
            binary=True,
        )

        assert read_phase_blocks(
            session, "analysis", ["new", "kept", "damaged", "other-phase", "not-requested"]
        ) == {"damaged": b"recovered", "kept": b"old", "new": b"new"}
        assert read_phase_blocks(session, "state", ["other-phase"]) == {"other-phase": b"other"}


def test_postgres_block_writer_keeps_staging_default_and_batches_binary_repair(monkeypatch):
    session = MagicMock()
    session.get_bind.return_value.dialect.name = "postgresql"
    cursor = session.connection.return_value.connection.driver_connection.cursor
    execute_binary = cursor.return_value.__enter__.return_value.execute
    staging = []

    def stage(origin, table, name, columns, rows):
        assert origin is session
        assert name == "stage"
        assert columns == ("signature", "phase", "source_run_id", "payload")
        staging.extend(rows)

    monkeypatch.setattr(phase_blocks, "copy_stage_rows", stage)
    run_id = uuid4()
    write_phase_blocks(session, run_id, "analysis", "stage", {"a": b"A"}, {"a", "missing"})
    assert staging == [dict(signature="a", phase="analysis", source_run_id=run_id, payload=b"A")]
    update, drop = session.execute.call_args_list
    assert update.args[1] == {"repair": ["a"]}
    assert str(drop.args[0]) == "DROP TABLE pg_temp.stage"
    execute_binary.assert_not_called()

    blobs = {f"qa-{i:03}": bytes([i]) for i in range(129)}
    write_phase_blocks(
        session, run_id, "analysis", "stage", blobs, {"qa-128", "missing"}, binary=True
    )
    batches = [call.args[1] for call in execute_binary.call_args_list]
    assert batches == [
        ("analysis", run_id, list(blobs)[:128], list(blobs.values())[:128], ["qa-128"]),
        ("analysis", run_id, ["qa-128"], [bytes([128])], ["qa-128"]),
    ]
    assert session.execute.call_count == 2
