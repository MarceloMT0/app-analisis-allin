import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from allin_persistence import (
    Actor,
    AlertCase,
    CalculationRun,
    DerivedAlertOccurrence,
    DerivedPreventiveStatus,
    ImportBatch,
    ImportedVehicle,
    RecalculationJob,
)
from allin_persistence.performance_models import PublishedQueryData
from sqlalchemy import select
from test_preventivos import _request
from test_preventivos import session_factory as session_factory


def test_panel_keeps_flags_totals_and_queue_on_the_selected_publication(session_factory):
    path = "/preventivos/panel"
    before = asyncio.run(_request("GET", path)).json()
    assert (before["alert_total"], before["attention_total"]) == (0, 0)
    assert (before["pending_jobs"], before["running_jobs"], before["latest_job_status"]) == (
        0,
        0,
        None,
    )

    now = datetime.now(UTC)
    with session_factory.begin() as session:
        batch = session.scalar(select(ImportBatch))
        older = ImportBatch(
            batch_key="qa-previous",
            source_path="synthetic",
            status="published",
            source_created_at=now - timedelta(days=3),
            manifest={},
            published_at=now - timedelta(days=3),
        )
        actor = Actor(id=uuid4(), display_name="QA Panel")
        session.add_all([older, actor])
        session.flush()
        runs = [
            CalculationRun(
                batch_id=source.id,
                calculation_type="preventive_status",
                status="published",
                rules_version="qa",
                operations_cutoff_at=now,
                published_at=source.published_at,
            )
            for source in (batch, older)
        ]
        alert = AlertCase(padron="500", alert_code="QA", source_key="qa-panel-count")
        session.add_all([*runs, alert])
        session.flush()
        current, previous = runs
        session.add_all(
            [
                ImportedVehicle(batch_id=batch.id, source_row_number=3, padron="499", family="QA"),
                PublishedQueryData(
                    calculation_run_id=current.id,
                    kind="projection-vehicle",
                    identity="500",
                    payload={"projected_date": "2026-11-30", "issues": []},
                ),
                DerivedAlertOccurrence(
                    calculation_run_id=previous.id,
                    alert_case_id=alert.id,
                    title="Otra publicación",
                ),
            ]
        )
        for run, state, padron, remainder in (
            (current, "Al día", "500", 10000),
            (current, "Estado no clasificado", "499", 1),
            (previous, "Revisar", "500", 200),
        ):
            session.add(
                DerivedPreventiveStatus(
                    calculation_run_id=run.id,
                    batch_id=run.batch_id,
                    padron=padron,
                    family="QA",
                    operational_status="OPERATIVO",
                    current_odometer_km=20000,
                    last_maintenance_type="MP1",
                    next_maintenance_type="MP2",
                    remaining_km=remainder,
                    base_state=state,
                    display_state=state,
                    issues=[],
                )
            )
        for source, status, seconds in (
            (batch, "pending", 1),
            (batch, "running", 2),
            (older, "failed", 3),
        ):
            session.add(
                RecalculationJob(
                    batch_id=source.id,
                    job_type="preventive_status",
                    requested_by=actor.id,
                    requested_at=now + timedelta(seconds=seconds),
                    status=status,
                )
            )

    response = asyncio.run(_request("GET", path, params={"sort": "priority"}))
    assert response.status_code == 200, response.text
    panel = response.json()
    assert [vehicle["padron"] for vehicle in panel["items"]] == ["500", "499"]
    assert all(vehicle["projected_date"] is None for vehicle in panel["items"])
    assert (panel["fleet_total"], panel["alert_total"], panel["attention_total"]) == (2, 0, 0)
    assert (panel["pending_jobs"], panel["running_jobs"], panel["latest_job_status"]) == (
        1,
        1,
        "running",
    )

    response = asyncio.run(_request("GET", path, params={"calculation_id": str(previous.id)}))
    assert response.status_code == 200, response.text
    older_panel = response.json()
    assert older_panel["fleet_total"] == 0
    assert older_panel["alert_total"] == older_panel["attention_total"] == 1
    assert older_panel["latest_job_status"] == "failed"
