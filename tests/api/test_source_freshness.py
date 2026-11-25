from datetime import UTC, date, datetime, timedelta

import pytest
from allin_api import office_status
from allin_persistence.office_models import SourceCapture
from allin_worker.office_ingestion import process_office_ingestion
from test_compatibility_api import db as db
from test_compatibility_api import request


@pytest.mark.parametrize("contents", ["[", "[]", '{"salidas": null}'])
def test_invalid_bridge_status_keeps_last_capture_visible(db, tmp_path, monkeypatch, contents):
    factory, url, _ = db
    monkeypatch.setattr(office_status, "get_session_factory", lambda: factory)
    monkeypatch.setattr(office_status.get_settings(), "allin_shared_root", tmp_path)
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "inbox").mkdir()
    (bridge / "bridge-status.json").write_text(contents, encoding="utf8")
    now = datetime.now(UTC)
    with factory.begin() as session:
        for i, status in enumerate(["published", "verified"]):
            session.add(
                SourceCapture(
                    identity=str(i),
                    source="salidas",
                    target_day=date(2026, 1, 1 + i),
                    captured_at=now + timedelta(hours=i),
                    published_at=now if i == 0 else None,
                    status=status,
                    manifest={},
                    packet_path="synthetic",
                )
            )
    response = request("GET", "/system/sources")
    assert response.status_code == 200, response.text
    rows = {item["source"]: item for item in response.json()}
    assert rows["salidas"]["status"] == "verified"
    assert rows["salidas"]["target_day"] == "2026-01-02"
    assert rows["salidas"]["last_success_day"] == "2026-01-01"
    assert rows["stock"]["status"] == "pending"
    process_office_ingestion(url, tmp_path, tmp_path / "sources")
    with factory() as session:
        assert session.query(SourceCapture).filter(SourceCapture.job_id.is_not(None)).count() == 0
