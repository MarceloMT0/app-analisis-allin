from datetime import UTC, datetime, timedelta
from uuid import uuid4

from allin_persistence import CalculationRun
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CalculationProductReference,
    PublishedQueryData,
)
from sqlalchemy import event
from test_compatibility_api import db as db
from test_compatibility_api import request

PATH = "/preventivos/publicaciones/cobertura"
PRODUCTS = "/preventivos/publicaciones/{}/productos"


def test_latest_state_and_coverage_wait_for_a_publication_timestamp(db):
    factory, _, batch = db
    identity = uuid4()
    with factory.begin() as session:
        session.add(
            CalculationRun(
                id=identity,
                batch_id=batch,
                calculation_type="preventive_status",
                status="published",
                rules_version="qa",
                operations_cutoff_at=datetime.now(UTC),
                published_at=None,
            )
        )
    state = request("GET", "/preventivos/publicaciones/estado")
    assert state.status_code == 200, state.text
    assert state.json()["publications"]["preventive_status"]["calculation_id"] is None
    assert request("GET", PATH).json()["calculation_id"] is None
    for path in (PATH, "/ficha/componentes"):
        assert request("GET", path, params={"calculation_id": identity}).status_code == 404


def test_alert_coverage_follows_its_frozen_preventive_source_not_latest(db):
    factory, _, batch = db
    now = datetime.now(UTC)
    with factory() as session:
        source, latest, alerts, incomplete = [
            CalculationRun(
                batch_id=batch,
                calculation_type=kind,
                status="published",
                rules_version="qa",
                operations_cutoff_at=now,
                published_at=now + timedelta(seconds=index),
            )
            for index, kind in enumerate(
                [
                    "preventive_status",
                    "preventive_status",
                    "operational_alerts",
                    "operational_alerts",
                ]
            )
        ]
        session.add_all([source, latest, alerts, incomplete])
        session.flush()
        session.add(
            CalculationInputSnapshot(
                calculation_run_id=alerts.id,
                signature="qa",
                payload={"preventive_run_id": str(source.id)},
            )
        )
        for run, day in [(source, "2026-09-01"), (latest, "2026-11-01")]:
            session.add_all(
                [
                    PublishedQueryData(
                        calculation_run_id=run.id,
                        kind="ready",
                        identity="",
                        payload={"version": "qa"},
                    ),
                    PublishedQueryData(
                        calculation_run_id=run.id,
                        kind="analysis-options",
                        identity="",
                        payload={"max_date": day},
                    ),
                    PublishedQueryData(
                        calculation_run_id=run.id,
                        kind="ficha-vehicle",
                        identity="500",
                        payload={"sheet": {"last_reading_date": day}},
                    ),
                ]
            )
        alert_id, incomplete_id = alerts.id, incomplete.id
        session.commit()
    response = request("GET", PATH, params={"calculation_id": alert_id})
    assert response.status_code == 200, response.text
    assert response.json() == {
        "stock_captured_at": None,
        "demand_cutoff": None,
        "stock_scope": None,
        "calculation_id": str(alert_id),
        "batch_key": "QA",
        "salidas_through": "2026-09-01",
        "kilometraje_through": "2026-09-01",
    }
    # Older alert publications without a frozen source must not fall back to latest.
    assert request("GET", PATH, params={"calculation_id": incomplete_id}).status_code == 404


def test_coverage_uses_pinned_published_metadata_and_reused_analysis_without_raw_reads(db):
    factory, _, batch = db
    now = datetime.now(UTC)
    with factory() as session:
        runs = [
            CalculationRun(
                batch_id=batch,
                calculation_type="preventive_status",
                status="published",
                rules_version="qa",
                operations_cutoff_at=now,
                published_at=now + timedelta(seconds=i),
            )
            for i in range(3)
        ]
        session.add_all(runs)
        session.flush()
        origin, old, latest = runs
        session.add(
            CalculationProductReference(
                calculation_run_id=old.id,
                product="analysis",
                source_run_id=origin.id,
                signature="qa",
            )
        )
        session.add(
            CalculationInputSnapshot(calculation_run_id=old.id, signature="input-qa", payload={})
        )
        for run, day in [(origin, "2026-10-30"), (latest, "2026-11-04")]:
            session.add(
                PublishedQueryData(
                    calculation_run_id=run.id,
                    kind="analysis-options",
                    identity="",
                    payload={"max_date": day},
                )
            )
        for run, day in [(old, "2026-10-29"), (latest, "2026-11-03")]:
            session.add(
                PublishedQueryData(
                    calculation_run_id=run.id, kind="ready", identity="", payload={"version": "qa"}
                )
            )
            for padron, reading in [("1", "2026-01-01"), ("2", day), ("3", None)]:
                session.add(
                    PublishedQueryData(
                        calculation_run_id=run.id,
                        kind="ficha-vehicle",
                        identity=padron,
                        payload={"sheet": {"last_reading_date": reading}},
                    )
                )
        origin_id, old_id, latest_id = origin.id, old.id, latest.id
        session.commit()
    statements = []
    engine = factory.kw["bind"]

    def collect(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement.lower())

    event.listen(engine, "before_cursor_execute", collect)
    try:
        old = request("GET", PATH, params={"calculation_id": old_id})
        assert old.status_code == 200, old.text
        assert old.json() == {
            "stock_captured_at": None,
            "demand_cutoff": None,
            "stock_scope": None,
            "calculation_id": str(old_id),
            "batch_key": "QA",
            "salidas_through": "2026-10-30",
            "kilometraje_through": "2026-10-29",
        }
        latest = request("GET", PATH)
        assert latest.status_code == 200, latest.text
        assert latest.json() == {
            "stock_captured_at": None,
            "demand_cutoff": None,
            "stock_scope": None,
            "calculation_id": str(latest_id),
            "batch_key": "QA",
            "salidas_through": "2026-11-04",
            "kilometraje_through": "2026-11-03",
        }
        products = request("GET", PRODUCTS.format(old_id))
        assert products.status_code == 200, products.text
        assert products.json() == {
            "calculation_id": str(old_id),
            "rules_version": "qa",
            "input_signature": "input-qa",
            "products": [
                {"product": "analysis", "source_calculation_id": str(origin_id), "signature": "qa"}
            ],
        }
        empty = request("GET", PRODUCTS.format(latest_id))
        assert empty.status_code == 200, empty.text
        assert empty.json()["input_signature"] is None
        assert empty.json()["products"] == []
    finally:
        event.remove(engine, "before_cursor_execute", collect)
    assert not any(
        name in sql
        for sql in statements
        for name in ("import_source_rows", "import_odometer_readings", "derived_analysis_movements")
    )
    assert not any(sql.lstrip().startswith(("insert ", "update ", "delete ")) for sql in statements)


def test_coverage_never_substitutes_publish_date_for_missing_data_and_validates_publication(db):
    factory, _, batch = db
    empty = request("GET", PATH)
    assert empty.status_code == 200
    assert empty.json()["calculation_id"] is None
    assert empty.json()["salidas_through"] is None
    assert empty.json()["kilometraje_through"] is None
    now = datetime.now(UTC)
    with factory() as session:
        published = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=now,
            published_at=now,
        )
        failed = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="failed",
            rules_version="qa",
            operations_cutoff_at=now,
        )
        other = CalculationRun(
            batch_id=batch,
            calculation_type="component_compatibility",
            status="published",
            rules_version="qa",
            operations_cutoff_at=now,
            published_at=now,
        )
        session.add_all([published, failed, other])
        session.flush()
        identities = published.id, failed.id, other.id
        session.commit()
    response = request("GET", PATH, params={"calculation_id": identities[0]})
    assert response.status_code == 200
    assert (
        response.json()["salidas_through"] is None
        and response.json()["kilometraje_through"] is None
    )
    for identity in [identities[1], identities[2], uuid4()]:
        assert request("GET", PATH, params={"calculation_id": identity}).status_code == 404
    assert request("GET", PATH, params={"calculation_id": "invalid"}).status_code == 422
    assert request("GET", PRODUCTS.format(uuid4())).status_code == 404
    assert request("GET", PRODUCTS.format("invalid")).status_code == 422
