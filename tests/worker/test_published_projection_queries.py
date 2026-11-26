from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from allin_api.routes.ficha import _prepared_detail_page, get_insufficient_outputs
from allin_api.routes.projection import projection_demand, projection_unresolved, projection_vehicle
from allin_persistence import (
    Base,
    CalculationRun,
    DerivedProjectionSnapshot,
    ImportBatch,
    ImportedVehicle,
)
from allin_persistence.performance_models import CalculationProductReference, PublishedQueryData
from allin_persistence.published_queries import (
    ficha_sources,
    get_payload,
    identity,
    prepare_publication,
    projection_query_origin,
    published_identity_prefix,
    query_rows,
    unresolved_projection_need_ids,
)
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session


def test_prepared_projection_uses_its_pinned_snapshot_and_only_its_requested_period():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            _verify_projection_query_origins(session)
    finally:
        engine.dispose()


def _verify_projection_query_origins(session):
    now = datetime.now(UTC)
    batch = ImportBatch(
        batch_key="QA",
        status="published",
        source_path="synthetic",
        source_created_at=now,
        manifest={},
    )
    session.add(batch)
    session.flush()
    origin, current, unprepared = [
        CalculationRun(
            batch_id=batch.id,
            calculation_type="preventive_status",
            status="published",
            rules_version="QA",
            operations_cutoff_at=now,
            published_at=now,
        )
        for _ in range(3)
    ]
    session.add_all([origin, current, unprepared])
    session.flush()
    vehicles = [
        {"padron": padron, "family": "QA", "within_horizon": within, "issues": issues, "lines": []}
        for padron, within, issues in [
            ("Upcoming", True, []),
            ("Review", True, ["MISSING_DATA"]),
            ("Outside", False, []),
        ]
    ]
    payload = {
        "cutoff_date": "2026-01-01",
        "horizon_days": 90,
        "vehicles": vehicles,
        "demand": [],
        "demand_periods": {"30": [{"code": "EARLY"}], "60": [{"code": "MIDDLE"}]},
        "needs": [{"need_id": f"need-{index}"} for index in range(501)],
        "unresolved": [{"need_id": "full"}],
        "unresolved_periods": {
            "30": [{"need_id": "early"}],
            "60": [{"need_id": "middle"}],
            "90": [{"need_id": "full"}],
        },
    }
    session.add_all(
        [
            DerivedProjectionSnapshot(
                calculation_run_id=origin.id, batch_id=batch.id, horizon_days=90, payload=payload
            ),
            DerivedProjectionSnapshot(
                calculation_run_id=origin.id,
                batch_id=batch.id,
                horizon_days=30,
                payload={"vehicles": [], "demand": [], "horizon_days": 30},
            ),
            CalculationProductReference(
                calculation_run_id=current.id,
                product="projection",
                source_run_id=origin.id,
                signature="QA",
            ),
        ]
    )
    assert prepare_publication(session, origin)
    assert projection_query_origin(session, current.id) == origin.id
    before = get_payload(session, current.id, "projection-summary")
    assert before["horizon_days"] == 90
    assert before["upcoming_count"] == before["review_count"] == 1
    assert get_payload(session, current.id, "ready") is None
    assert {
        row.payload["padron"]
        for row in session.scalars(query_rows(current.id, "projection-vehicle"))
    } == {"Upcoming", "Review", "Outside"}

    batches = []
    execute = session.execute

    def record_projection_inserts(statement, params=None, **options):
        if isinstance(params, list) and params and params[0]["kind"].startswith("projection-"):
            batches.append(len(params))
        return execute(statement, params, **options)

    with patch.object(session, "execute", record_projection_inserts):
        assert prepare_publication(session, current)
    assert batches == [500, 10]
    assert projection_query_origin(session, current.id) == current.id
    assert get_payload(session, current.id, "projection-summary") == before
    session.add(
        PublishedQueryData(
            calculation_run_id=origin.id,
            kind="projection-unresolved",
            identity="030|000001",
            payload={"need_id": "other-publication"},
        )
    )
    assert unresolved_projection_need_ids(session, current.id, 30) == ["early"]
    assert unresolved_projection_need_ids(session, current.id, 60) == ["middle"]
    assert unresolved_projection_need_ids(session, current.id, 90) == ["full"]
    assert unresolved_projection_need_ids(session, current.id, 15) == []
    for period, code, need in [(30, "EARLY", "early"), (60, "MIDDLE", "middle")]:
        demand = projection_demand(session, current.id, period, "", 0, 10)
        unresolved = projection_unresolved(session, current.id, period, "", 0, 10)
        assert demand["items"] == [{"code": code}] and demand["total"] == 1
        assert unresolved["items"] == [{"need_id": need}] and unresolved["total"] == 1
    assert not prepare_publication(session, current)

    assert prepare_publication(session, unprepared)
    assert session.get(CalculationProductReference, (unprepared.id, "projection_queries")) is None
    assert get_payload(session, unprepared.id, "projection-summary") is None


@pytest.mark.parametrize("page", ["projection", "ficha"])
def test_published_detail_uses_the_exact_padron_when_identities_share_a_prefix(page):
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            _verify_published_detail_identity(session, page)
    finally:
        engine.dispose()


def _verify_published_detail_identity(session, page):
    now = datetime.now(UTC)
    batch = ImportBatch(
        batch_key="QA-DETAIL",
        status="published",
        source_path="synthetic",
        source_created_at=now,
        manifest={},
    )
    session.add(batch)
    session.flush()
    run = CalculationRun(
        batch_id=batch.id,
        calculation_type="preventive_status",
        status="published",
        rules_version="QA",
        operations_cutoff_at=now,
        published_at=now,
    )
    session.add(run)
    session.flush()
    exact_padron = "QA%_x"
    padrones = [exact_padron, exact_padron + "|OTRO", "QA%_X", "QA12x"]
    key = identity("FILTRO", "MOTOR")
    other_key = identity("FILTRO", "FRENOS")

    def publish(kind, name, payload):
        session.add(
            PublishedQueryData(
                calculation_run_id=run.id,
                kind=kind,
                identity=name,
                payload=payload,
            )
        )

    for position, padron in enumerate(padrones):
        session.add(
            ImportedVehicle(batch_id=batch.id, source_row_number=position + 2, padron=padron)
        )
        publish("projection-vehicle", padron, {"padron": padron, "line_count": 1})
        publish("projection-line", padron + "|000000", {"padron": padron})
        publish(
            "ficha-small-output",
            key + "|" + padron + "|000000000",
            {
                "padron": padron,
                "date": "2026-01-01",
                "work_order": f"OT-{position}",
                "code": "F",
                "description": "Filtro",
                "component": "FILTRO",
                "system": "MOTOR",
                "quantity": 1,
                "minimum_quantity": 2,
                "units": ["UN"],
                "movement_count": 1,
                "source_rows": [position + 2],
            },
        )
    publish("ficha-small-outputs-ready", "", {"version": "insufficient-outputs-v1"})
    publish("ficha-vehicle", exact_padron, {"padron": exact_padron, "sheet": {}})
    for scope, system in [(key, "MOTOR"), (other_key, "FRENOS")]:
        component = {"component": "FILTRO", "system": system}
        publish("ficha-detail-row", scope + "|000000", {"padron": exact_padron, **component})
        publish(
            "ficha-source",
            scope + "|" + exact_padron,
            {
                "padron": exact_padron,
                "sheet": {"components": [component]},
            },
        )
    session.flush()

    matched = session.scalars(
        select(PublishedQueryData.identity).where(
            PublishedQueryData.calculation_run_id == run.id,
            PublishedQueryData.kind == "projection-line",
            published_identity_prefix(session, exact_padron + "|"),
        )
    )
    assert set(matched) == {exact_padron + "|000000", exact_padron + "|OTRO|000000"}

    if page == "projection":
        result = projection_vehicle(exact_padron, session, run.id, offset=0, limit=10)
        assert result["total"] == 1
        assert result["items"] == [{"padron": exact_padron}]
    else:
        output = get_insufficient_outputs(exact_padron, session, run.id, "FILTRO", "MOTOR", 0, 10)
        assert output.total == 1
        assert [item.work_order for item in output.items] == ["OT-0"]
        rows, total = _prepared_detail_page(session, run, "FILTRO", "MOTOR", [], [], 0, 10)
        assert rows == [{"padron": exact_padron, "component": "FILTRO", "system": "MOTOR"}]
        assert total == 1
        sources = ficha_sources(session, run.id, [("FILTRO", "MOTOR")])
        assert sources == [
            {
                "padron": exact_padron,
                "sheet": {"components": [{"component": "FILTRO", "system": "MOTOR"}]},
            }
        ]
