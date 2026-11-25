from datetime import date

from allin_persistence.operational_alerts import latest_run
from allin_persistence.performance_models import PublishedQueryData
from allin_worker import operational_alerts
from test_compatibility_api import db as db
from test_operational_alerts_api import alert_db as alert_db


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
