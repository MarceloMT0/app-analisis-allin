from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from allin_contracts.alerts import AlertThresholds
from allin_persistence import Actor, ImportBatch, RecalculationJob, job_queue
from allin_persistence.alert_models import OperationalAlertSettings
from allin_persistence.job_queue import defer_job, enqueue_job, recover_interrupted_jobs
from allin_persistence.performance_models import RecalculationTrigger
from allin_worker import calculate_preventivos as worker
from allin_worker import operational_alerts, stock
from allin_worker.calculate_preventivos import run_next_job
from sqlalchemy import event, select
from sqlalchemy.dialects import postgresql
from test_compatibility_api import db as db


def test_unkeyed_job_waits_independently_of_other_pending_jobs(db, monkeypatch):
    factory, _, batch_id = db
    now = datetime(2026, 11, 20, 12, tzinfo=UTC)
    monkeypatch.setattr(job_queue, "datetime", SimpleNamespace(now=lambda _tz: now))
    with factory() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        running = RecalculationJob(
            batch_id=batch_id,
            job_type="operational_alerts",
            status="running",
            requested_by=actor.id,
            started_at=datetime.now(UTC),
        )
        unrelated = RecalculationJob(
            batch_id=batch_id,
            job_type=f"alert_sim:{uuid4()}",
            status="pending",
            requested_by=actor.id,
        )
        session.add_all([running, unrelated])
        session.commit()

        defer_job(session, running.id, "Fuentes pendientes")
        session.commit()

        assert running.status == "pending"
        assert running.started_at is None
        assert running.not_before.replace(tzinfo=UTC) == now + timedelta(seconds=5)
        assert running.completed_at is None
        assert unrelated.status == "pending" and unrelated.not_before is None
        assert session.scalars(select(RecalculationTrigger)).all() == []


def test_pending_queue_preserves_modes_and_caps_the_live_delay(db, monkeypatch):
    factory, _, batch_id = db
    start = datetime(2026, 11, 20, 12, tzinfo=UTC)
    now = start
    monkeypatch.setattr(job_queue, "datetime", SimpleNamespace(now=lambda _tz: now))
    with factory() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        running = enqueue_job(session, batch_id, actor.id, "stock_coverage", "test", "running")
        running.status = "running"
        pinned = enqueue_job(
            session, batch_id, actor.id, "stock_coverage", "test", "pinned", pinned=True
        )
        live = enqueue_job(session, batch_id, actor.id, "stock_coverage", "test", "first")
        assert len({running.id, pinned.id, live.id}) == 3
        assert pinned.target_mode == "pinned" and pinned.not_before == start
        assert live.target_mode == "live" and live.not_before == start + timedelta(seconds=2)
        for elapsed, next_time in [(1, 3), (9, 10)]:
            now = start + timedelta(seconds=elapsed)
            match = enqueue_job(session, batch_id, actor.id, "stock_coverage", "test", str(elapsed))
            assert match.id == live.id
            assert match.last_requested_at == now
            assert match.not_before == start + timedelta(seconds=next_time)
        triggers = session.scalars(
            select(RecalculationTrigger).where(RecalculationTrigger.job_id == live.id)
        ).all()
        assert {trigger.entity_id for trigger in triggers} == {"first", "1", "9"}
        assert running.status == "running"


@pytest.mark.parametrize("recover", [False, True])
def test_queue_transfer_keeps_the_batch_of_older_jobs_without_request_metadata(db, recover):
    factory, _, batch_id = db
    with factory() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        old = RecalculationJob(
            batch_id=batch_id,
            requested_by=actor.id,
            job_type="stock_coverage",
            status="running",
            coalesce_key="stock_coverage:live",
        )
        session.add(old)
        successor = enqueue_job(session, batch_id, actor.id, "stock_coverage", "test", "successor")
        assert old.requested_batch_id is None
        if recover:
            recover_interrupted_jobs(session)
        else:
            defer_job(session, old.id, "Fuente pendiente")
        assert old.status == "failed" and old.completed_at is not None
        transferred = session.scalars(
            select(RecalculationTrigger).where(
                RecalculationTrigger.entity_type == ("recovered_job" if recover else "deferred_job")
            )
        ).one()
        assert transferred.batch_id == batch_id
        assert transferred.job_id == successor.id
        assert transferred.entity_id == str(old.id)


def test_worker_records_failed_live_job_and_keeps_both_batch_ids(db):
    factory, url, original = db
    current = uuid4()
    with factory.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        job = enqueue_job(session, original, actor.id, "unknown", "test", "unknown job")
        job.not_before = datetime.now(UTC)
        session.add(
            ImportBatch(
                id=current,
                batch_key="current",
                source_path="synthetic",
                status="published",
                source_created_at=job.not_before,
                published_at=job.not_before,
                manifest={},
            )
        )

    with pytest.raises(ValueError, match="Tipo de trabajo desconocido"):
        run_next_job(url)

    with factory() as session:
        failed = session.get(RecalculationJob, job.id)
        assert failed.status == "failed" and failed.completed_at is not None
        assert failed.requested_batch_id == original and failed.effective_batch_id == current


def test_worker_claims_the_pinned_job_at_its_due_time(db, monkeypatch, caplog):
    factory, _, batch = db
    now = datetime.now(UTC)
    requested = now - timedelta(seconds=2)
    monkeypatch.setattr(worker, "datetime", SimpleNamespace(now=lambda _tz: now))
    with factory.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        due = RecalculationJob(
            batch_id=batch,
            requested_by=actor.id,
            job_type="preventive_status",
            status="pending",
            requested_at=requested,
            not_before=now,
            target_mode="pinned",
        )
        delayed = RecalculationJob(
            batch_id=batch,
            requested_by=actor.id,
            job_type="operational_alerts",
            status="pending",
            requested_at=requested - timedelta(seconds=1),
            not_before=now + timedelta(seconds=1),
        )
        session.add_all([due, delayed])
        session.add(
            ImportBatch(
                batch_key="published-later",
                source_path="synthetic",
                status="published",
                source_created_at=now,
                published_at=now,
                manifest={},
            )
        )

    with factory() as session:
        compiled_claims = []

        @event.listens_for(session, "do_orm_execute")
        def capture_claim(query):
            if query.is_select:
                compiled_claims.append(str(query.statement.compile(dialect=postgresql.dialect())))

        claimed = worker._claim_job(session)
        assert (claimed.id, claimed.status, claimed.started_at) == (due.id, "running", now)
        assert claimed.requested_batch_id == claimed.effective_batch_id == batch
        assert worker._claim_job(session) is None
        assert len(compiled_claims) == 2
        assert all("FOR UPDATE SKIP LOCKED" in sql for sql in compiled_claims)

    with caplog.at_level("INFO", logger="allin.worker.performance"):
        worker._log_queue_wait(claimed)
    assert f"job={due.id} type=preventive_status queue_ms=2000.00" in caplog.messages[-1]


@pytest.mark.parametrize(
    ("job_type", "trigger", "module", "handler", "options"),
    [
        ("component_compatibility", None, worker, "calculate_compatibility", {}),
        ("preventive_status", None, worker, "calculate_preventivos", {}),
        (
            "operational_alerts",
            "publication",
            operational_alerts,
            "calculate_alerts",
            {"reuse": True},
        ),
        ("operational_alerts", "manual", operational_alerts, "calculate_alerts", {"reuse": False}),
        ("stock_coverage", None, stock, "calculate_stock", {}),
    ],
)
def test_worker_dispatches_the_claimed_job(
    job_type, trigger, module, handler, options, monkeypatch
):
    job = RecalculationJob(
        id=uuid4(), job_type=job_type, trigger_entity_type=trigger, effective_batch_id=uuid4()
    )

    def dispatch(*args, **kwargs):
        return args, kwargs

    monkeypatch.setattr(module, handler, dispatch)
    if job_type == "stock_coverage":
        expected = ("synthetic", job.id), {}
    else:
        expected = ("synthetic", job.effective_batch_id), {"job_id": job.id, **options}
    assert worker._calculate_claimed_job("synthetic", job) == expected


def test_worker_defers_alerts_behind_the_actual_source_jobs(db):
    factory, url, batch_id = db
    with factory.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        session.add(
            OperationalAlertSettings(
                scope="global",
                thresholds=AlertThresholds().model_dump(),
                activated_at=datetime.now(UTC),
                updated_by=actor.id,
            )
        )
        job = enqueue_job(
            session, batch_id, actor.id, "operational_alerts", "test", "sources", pinned=True
        )

    assert run_next_job(url) is None

    with factory() as session:
        waiting = session.get(RecalculationJob, job.id)
        successor = session.scalar(
            select(RecalculationTrigger).where(
                RecalculationTrigger.entity_type == "deferred_job",
                RecalculationTrigger.entity_id == str(job.id),
            )
        )
        pending = session.scalars(
            select(RecalculationJob).where(RecalculationJob.status == "pending")
        ).all()
        assert waiting.status == "failed" and waiting.calculation_run_id is None
        assert {entry.job_type: entry.target_mode for entry in pending} == {
            "component_compatibility": "pinned",
            "operational_alerts": "pinned",
            "preventive_status": "pinned",
        }
        assert session.get(RecalculationJob, successor.job_id).job_type == "operational_alerts"
