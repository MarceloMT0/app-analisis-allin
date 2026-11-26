from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from allin_persistence import (
    AlertCase,
    CalculationRun,
    DerivedAlertOccurrence,
    DerivedPreventiveStatus,
    ImportBatch,
    RecalculationJob,
)
from allin_persistence.alert_models import OperationalAlertSettings
from allin_persistence.operational_alerts import latest_run
from allin_persistence.performance_models import CalculationInputSnapshot, PublishedQueryData
from allin_worker import operational_alerts
from sqlalchemy import func, select
from test_compatibility_api import db as db
from test_operational_alerts_api import alert_db as alert_db


def test_alert_reuse_requires_the_current_batch_policy_and_dependencies(alert_db):
    factory, _, batch, _ = alert_db
    reuse = operational_alerts._reusable_publication
    with factory.begin() as session:
        previous = latest_run(session, "operational_alerts")
        assert reuse(session, batch) is previous

        with session.begin_nested() as branch:
            foreign = ImportBatch(
                batch_key="foreign-alert-batch",
                source_path="synthetic",
                status="published",
                source_created_at=previous.published_at,
                published_at=previous.published_at,
                manifest={},
            )
            session.add(foreign)
            session.flush()
            # Keep the valid fingerprint and ready marker to isolate the batch guard.
            previous.batch_id = foreign.id
            assert latest_run(session, "operational_alerts").batch_id == foreign.id
            assert reuse(session, batch) is None
            branch.rollback()

        settings = session.get(OperationalAlertSettings, "global")
        with session.begin_nested() as branch:
            settings.thresholds = {
                **settings.thresholds,
                "overdue_percent": settings.thresholds["overdue_percent"] + 10,
            }
            assert reuse(session, batch) is None
            branch.rollback()

        with session.begin_nested() as branch:
            settings.activated_at = None
            assert reuse(session, batch) is None
            branch.rollback()

        with session.begin_nested() as branch:
            latest_run(session, "component_compatibility", batch).status = "failed"
            assert reuse(session, batch) is None
            branch.rollback()

        assert reuse(session, batch) is previous


def test_alert_reuse_declines_incomplete_or_outdated_publication_metadata(alert_db):
    factory, _, batch, _ = alert_db
    reuse = operational_alerts._reusable_publication
    with factory.begin() as session:
        previous = latest_run(session, "operational_alerts")
        marker = session.get(PublishedQueryData, (previous.id, "operational-alerts-ready", ""))
        snapshot = session.get(CalculationInputSnapshot, previous.id)
        assert reuse(session, batch) is previous

        with session.begin_nested() as branch:
            previous.published_at = None
            assert reuse(session, batch) is None
            branch.rollback()

        with session.begin_nested() as branch:
            snapshot.payload = {**snapshot.payload, "execution_signature": ""}
            assert reuse(session, batch) is None
            branch.rollback()

        with session.begin_nested() as branch:
            marker.payload = {**marker.payload, "technical_snapshot_id": str(uuid4())}
            assert reuse(session, batch) is None
            branch.rollback()

        session.delete(marker)
        session.flush()
        assert reuse(session, batch) is None


def test_capture_keeps_liquid_evidence_pinned_to_the_operational_window(alert_db, monkeypatch):
    factory, _, batch, _ = alert_db
    with factory.begin() as session:
        source = latest_run(session, "preventive_status").id
        prepared = session.get(PublishedQueryData, (source, "liquid-consumption-ready", ""))
        published_liquid = {"id": "QA", "component": "RADIADOR", "system": "MOTOR"}
        prepared.payload = {
            **prepared.payload,
            "coverage_end": "2026-11-02",
            "liquids": [published_liquid, {**published_liquid, "component": "NO EXISTE"}],
        }

    def windows(session, source_id, metadata, liquid, unit, cutoff):
        assert source_id == source and liquid == published_liquid
        assert (unit, cutoff) == ("GLN", date(2026, 11, 2))
        row = {
            "padron": "1",
            "family": "F",
            "window_start": date(2026, 10, 21),
            "rate_per_15000_km": 10,
            "family_rate": {"value": 1, "count": 12},
        }
        return [row, {**row, "padron": "NO OPERATIVO"}]

    monkeypatch.setattr(operational_alerts, "window_rows", windows)
    with factory() as session:
        observations, manifest, _ = operational_alerts.capture(session, batch)
    liquid = [row for row in observations.values() if row["kind"] == "liquid"]
    assert len(liquid) == 1
    assert liquid[0]["condition_state"] == "detected"
    assert liquid[0]["evidence_reference"] == {
        "source_run_id": str(source),
        "liquid_id": "QA",
        "padron": "1",
        "start": "2026-10-21",
        "end": "2026-11-02",
    }
    assert manifest["liquid_coverage_end"] == "2026-11-02"


@pytest.mark.parametrize("remove_settings", [False, True])
def test_capture_and_reuse_require_activated_alert_settings(alert_db, remove_settings):
    factory, _, batch, _ = alert_db
    with factory.begin() as session:
        alert_run = latest_run(session, "operational_alerts")
        snapshot = session.get(CalculationInputSnapshot, alert_run.id)
        signature = snapshot.payload["execution_signature"]
        assert operational_alerts._matching_alert_execution(session, batch, signature)
        settings = session.get(OperationalAlertSettings, "global")
        if remove_settings:
            session.delete(settings)
        else:
            settings.activated_at = None
        session.flush()

        assert not operational_alerts._matching_alert_execution(session, batch, signature)
        with pytest.raises(ValueError, match="todavía no está activado"):
            operational_alerts.capture(session, batch)
        assert session.scalars(select(RecalculationJob)).all() == []


def test_capture_accepts_legacy_zero_revision_and_defers_stale_or_missing_sources(alert_db):
    factory, _, batch, _ = alert_db
    with factory.begin() as session:
        preventive = latest_run(session, "preventive_status", batch)
        compatibility = latest_run(session, "component_compatibility", batch)
        assert operational_alerts.source_revisions(session)["classification"] == 0
        for run in (preventive, compatibility):
            source = session.get(CalculationInputSnapshot, run.id)
            revisions = dict(source.payload["revisions"])
            revisions.pop("classification", None)
            source.payload = {**source.payload, "revisions": list(revisions.items())}
        session.flush()

        _, manifest, _ = operational_alerts.capture(session, batch, enqueue_dependencies=False)
        assert manifest["preventive_run_id"] == str(preventive.id)
        assert manifest["compatibility_run_id"] == str(compatibility.id)

        source = session.get(CalculationInputSnapshot, preventive.id)
        revisions = dict(source.payload["revisions"])
        domain = next(
            key for key in operational_alerts.PREVENTIVE_DOMAINS if key != "classification"
        )
        revisions[domain] += 1
        source.payload = {**source.payload, "revisions": list(revisions.items())}
        compatibility.status = "failed"

    error = "Esperando publicaciones vigentes: preventive_status, component_compatibility"
    with factory() as session:
        with pytest.raises(operational_alerts.AlertDependenciesPending) as unresolved:
            operational_alerts.capture(session, batch, enqueue_dependencies=False)
        assert str(unresolved.value) == error
        assert session.scalars(select(RecalculationJob)).all() == []
        with pytest.raises(operational_alerts.AlertDependenciesPending) as queued:
            operational_alerts.capture(session, batch)
        assert str(queued.value) == error

    with factory() as session:
        jobs = list(session.scalars(select(RecalculationJob)))
        assert {(job.job_type, job.batch_id, job.target_mode) for job in jobs} == {
            ("preventive_status", batch, "pinned"),
            ("component_compatibility", batch, "pinned"),
            ("operational_alerts", batch, "pinned"),
        }
        assert len(jobs) == 3


def test_alert_capture_refuses_a_published_run_without_a_ficha_cutoff(alert_db):
    factory, _, batch, _ = alert_db
    with factory.begin() as session:
        run = latest_run(session, "preventive_status", batch)
        status = session.scalars(
            select(DerivedPreventiveStatus).where(
                DerivedPreventiveStatus.calculation_run_id == run.id
            )
        ).one()
        status.vehicle_component_sheet = None
        session.flush()
        with pytest.raises(ValueError, match="No hay corte publicado de Ficha"):
            operational_alerts.capture(session, batch)


def test_alert_publication_marks_failed_attempt_and_keeps_previous_ready_snapshot(
    alert_db, monkeypatch
):
    factory, url, batch, _ = alert_db
    with factory() as session:
        first = latest_run(session, "operational_alerts").id

    attempted = []
    publish = operational_alerts.publish

    def fail_after_preparing(session, run, observations, manifest, timeline):
        attempted.append(run.id)
        publish(session, run, observations, manifest, timeline)
        assert run.status == "published"
        raise RuntimeError("failed before committing the new publication")

    monkeypatch.setattr(operational_alerts, "publish", fail_after_preparing)
    with pytest.raises(RuntimeError, match="committing the new publication"):
        operational_alerts.calculate_alerts(url, batch)

    assert len(attempted) == 1
    with factory() as session:
        assert latest_run(session, "operational_alerts").id == first
        failed = session.get(CalculationRun, attempted[0])
        assert failed.status == "failed" and failed.published_at is None
        assert session.get(CalculationInputSnapshot, failed.id) is None
        assert session.get(PublishedQueryData, (failed.id, "operational-alerts-ready", "")) is None
        assert session.get(PublishedQueryData, (first, "operational-alerts-ready", "")) is not None


@pytest.mark.parametrize("episodes", [(2, 1), (1, 2)])
def test_alert_publication_retains_the_highest_episode_and_counts_unknown_conditions(
    alert_db, episodes
):
    factory, _, batch, _ = alert_db
    logical_key = "synthetic-consecutive-episodes"
    with factory.begin() as session:
        observations, manifest, timeline = operational_alerts.capture(session, batch)
        liquid = {**next(iter(observations.values())), "kind": "liquid"}
        liquid.pop("evidence", None)
        previous = latest_run(session, "operational_alerts")
        for number in episodes:
            case = AlertCase(
                padron="1",
                alert_code="SEVERE_LIQUID",
                source_key=f"severe:{logical_key}:{number}",
                kind="liquid",
                logical_key=logical_key,
                episode=number,
            )
            session.add(case)
            session.flush()
            session.add(
                DerivedAlertOccurrence(
                    calculation_run_id=previous.id,
                    alert_case_id=case.id,
                    title=f"Episode {number}",
                    condition_state="not_detected",
                    payload={
                        **liquid,
                        "condition_state": "not_detected",
                        "padron": "1",
                        "title": f"Episode {number}",
                    },
                )
            )
        _, previous_rows, latest = operational_alerts._previous_alert_episodes(session)
        assert sorted(
            case.episode for case, _ in previous_rows if case.logical_key == logical_key
        ) == [
            1,
            2,
        ]
        assert latest[logical_key][0].episode == 2
        observed = len(observations)
        unknown = sum(item["condition_state"] == "indeterminate" for item in observations.values())
        observations["synthetic-unknown"] = {"condition_state": "indeterminate"}
        run = CalculationRun(
            batch_id=batch,
            calculation_type="operational_alerts",
            status="calculating",
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        operational_alerts.publish(session, run, observations, manifest, timeline)
        marker = session.get(PublishedQueryData, (run.id, "operational-alerts-ready", ""))
        assert marker.payload["evaluated"] == observed + 1
        assert marker.payload["indeterminate"] == unknown + 1
        assert (
            session.scalar(select(AlertCase).where(AlertCase.logical_key == "synthetic-unknown"))
            is None
        )


def test_alert_simulation_counts_only_detected_conditions_and_compares_their_identity(monkeypatch):
    source = SimpleNamespace(id=uuid4(), batch_id=uuid4())
    request = {"thresholds": {"overdue_percent": 70}}
    simulation = SimpleNamespace(request=request, revisions={"classification": 4})
    baseline = {
        "added": {"kind": "liquid", "condition_state": "indeterminate"},
        "removed": {"kind": "repeated", "condition_state": "detected"},
        "unchanged": {"kind": "overdue", "condition_state": "detected"},
    }
    preview = {
        "added": {"kind": "liquid", "condition_state": "detected"},
        "removed": {"kind": "repeated", "condition_state": "not_detected"},
        "unchanged": {"kind": "overdue", "condition_state": "detected"},
    }

    def capture(_session, batch_id, override=None):
        assert batch_id == source.batch_id
        assert override in (None, request)
        return (
            baseline if override is None else preview,
            {
                "preventive_run_id": str(source.id),
                "cutoff": "2026-11-03",
            },
            None,
        )

    monkeypatch.setattr(operational_alerts, "capture", capture)
    monkeypatch.setattr(operational_alerts, "source_revisions", lambda _: simulation.revisions)
    assert operational_alerts._compare_alert_simulation(object(), simulation, source) == {
        "counts": {"incompatibility": 0, "liquid": 1, "repeated": 0, "overdue": 1},
        "total": 2,
        "added": 1,
        "removed": 1,
        "unchanged": 1,
        "cutoff": "2026-11-03",
    }


@pytest.mark.parametrize(
    ("available", "gap_state", "return_offset", "expected"),
    [
        (True, "not_detected", 3, [(1, "not_detected"), (2, "detected")]),
        (True, "not_detected", 2, [(1, "detected")]),
        (False, "indeterminate", 3, [(1, "detected")]),
    ],
    ids=["proven-disappearance", "same-cutoff", "missing-coverage"],
)
def test_liquid_episode_tracks_observed_disappearance_but_survives_missing_coverage(
    alert_db, available, gap_state, return_offset, expected
):
    factory, _, batch, _ = alert_db
    with factory() as session:
        observations, manifest, timeline = operational_alerts.capture(session, batch)
    observation = {**next(iter(observations.values())), "kind": "liquid", "anchor": "stable-window"}
    observation.pop("evidence", None)
    first_day = date.fromisoformat(manifest["cutoff"])
    logical_key = "synthetic-liquid-episode"

    def publish_step(day_offset, detected, *, coverage=True):
        cutoff = (first_day + timedelta(days=day_offset)).isoformat()
        with factory.begin() as session:
            run = CalculationRun(
                batch_id=batch,
                calculation_type="operational_alerts",
                status="calculating",
                rules_version="qa",
                operations_cutoff_at=datetime.now(UTC),
            )
            session.add(run)
            session.flush()
            operational_alerts.publish(
                session,
                run,
                {logical_key: deepcopy(observation)} if detected else {},
                {**manifest, "cutoff": cutoff, "liquid_coverage_end": cutoff if coverage else None},
                timeline,
            )
            assert run.status == "published"
            assert run.row_count == session.scalar(
                select(func.count())
                .select_from(DerivedAlertOccurrence)
                .where(
                    DerivedAlertOccurrence.calculation_run_id == run.id,
                )
            )
            reader = (
                select(
                    AlertCase.episode,
                    DerivedAlertOccurrence.condition_state,
                    DerivedAlertOccurrence.payload,
                )
                .join(
                    DerivedAlertOccurrence,
                    DerivedAlertOccurrence.alert_case_id == AlertCase.id,
                )
                .where(
                    DerivedAlertOccurrence.calculation_run_id == run.id,
                    AlertCase.logical_key == logical_key,
                )
                .order_by(AlertCase.episode)
            )
            rows = list(session.execute(reader))
            if not detected:
                payload = rows[0].payload
                previous_cutoff = (first_day + timedelta(days=day_offset - 1)).isoformat()
                assert payload["last_known_condition"] == (
                    "not_detected" if coverage else "detected"
                )
                assert payload["sources_cutoff"] == (cutoff if coverage else previous_cutoff)
                assert "evidence_occurrence_id" in payload
            for _, state, payload in rows:
                if state == "detected":
                    assert payload.get("last_known_condition", state) == "detected"
            return [(number, state) for number, state, _ in rows]

    assert publish_step(0, True) == [(1, "detected")]
    assert publish_step(1, True) == [(1, "detected")]
    assert publish_step(2, False, coverage=available) == [(1, gap_state)]
    current = publish_step(return_offset, True)
    assert current == expected, current
