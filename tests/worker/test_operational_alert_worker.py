from datetime import date
from uuid import uuid4

from allin_persistence import ImportBatch
from allin_persistence.alert_models import OperationalAlertSettings
from allin_persistence.operational_alerts import latest_run
from allin_persistence.performance_models import CalculationInputSnapshot, PublishedQueryData
from allin_worker import operational_alerts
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
