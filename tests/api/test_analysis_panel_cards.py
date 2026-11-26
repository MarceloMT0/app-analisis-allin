from datetime import UTC, date, datetime

import pytest
from allin_api import dashboard_data
from allin_api.analysis_panel_cards import aggregate_card
from allin_persistence import (
    Base,
    CalculationRun,
    DerivedHistoricalLifeInterval,
    DerivedPreventiveStatus,
    DerivedProjectionSnapshot,
    ImportBatch,
)
from allin_persistence.performance_models import PublishedQueryData
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


@pytest.fixture(scope="module")
def card_engine():
    engine = create_engine("sqlite+pysqlite://")
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def publication(card_engine):
    cutoff = datetime(2026, 10, 1, tzinfo=UTC)
    with Session(card_engine) as session:
        batch = ImportBatch(
            batch_key="QA-CARDS",
            source_path="synthetic",
            status="published",
            source_created_at=cutoff,
            published_at=cutoff,
            manifest={},
        )
        session.add(batch)
        session.flush()
        run = CalculationRun(
            batch_id=batch.id,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=cutoff,
            published_at=cutoff,
        )
        session.add(run)
        session.flush()
        yield session, run


def card(publication, domain, **filters):
    session, run = publication
    scope = dict.fromkeys(
        (
            "family",
            "padron",
            "scope",
            "system",
            "condition",
            "date_from",
            "date_to",
            "states",
            "unit",
            "origin",
        )
    )
    return aggregate_card(session, run, domain, **{**scope, "horizon": 30, **filters})


def test_historical_card_includes_both_dates_and_separates_excluded_intervals(publication):
    session, run = publication
    for day, valid in (
        (date(2026, 9, 30), True),
        (date(2026, 10, 1), True),
        (date(2026, 10, 10), False),
        (date(2026, 10, 31), True),
        (date(2026, 11, 1), True),
    ):
        session.add(
            DerivedHistoricalLifeInterval(
                calculation_run_id=run.id,
                batch_id=run.batch_id,
                component="FILTRO QA",
                system="MOTOR",
                padron="QA-001",
                family="QA",
                code="QA.N",
                condition="NUEVO",
                start_date=date(2026, 9, 1),
                end_date=day,
                valid=valid,
                issue="" if valid else "falta kilometraje",
                evidence={},
            )
        )
    session.flush()

    result = card(
        publication,
        "historical",
        system="MOTOR",
        condition="NUEVO",
        date_from=date(2026, 10, 1),
        date_to=date(2026, 10, 31),
    )
    assert (result["value"], result["excluded"]) == (2, 1)
    invalid_only = card(
        publication, "historical", date_from=date(2026, 10, 10), date_to=date(2026, 10, 10)
    )
    assert (invalid_only["value"], invalid_only["excluded"]) == (0, 1)
    expected = {"2026-10-01", "2026-10-31"}
    intervals = dashboard_data.fact_rows(
        session, run, "historical", {"system": "MOTOR"}, "2026-10-01", "2026-10-31", None
    )
    assert {row["date"] for row in intervals} == expected


def test_composition_groups_empty_operational_states_under_the_missing_label(publication):
    session, run = publication
    for padron, state in (("QA-001", ""), ("QA-002", "OPERATIVO")):
        session.add(
            DerivedPreventiveStatus(
                calculation_run_id=run.id,
                batch_id=run.batch_id,
                padron=padron,
                family="QA",
                operational_status=state,
                current_odometer_km=0,
                last_maintenance_type="MP1",
                next_maintenance_type="MP2",
                base_state="Vigente",
                display_state="Vigente",
                issues=[],
            )
        )
    session.flush()

    result = card(publication, "composition")
    assert result["value"] == 2
    assert result["rows"] == [{"label": "Sin dato", "value": 1}, {"label": "OPERATIVO", "value": 1}]


def test_parts_card_treats_an_empty_system_as_an_exact_identity(publication):
    session, run = publication
    for padron, system, state in (("QA-001", "", "Vencido"), ("QA-002", "MOTOR", "Vigente")):
        session.add(
            PublishedQueryData(
                calculation_run_id=run.id,
                kind="ficha-source",
                identity=padron,
                payload={
                    "padron": padron,
                    "family": "QA",
                    "sheet": {
                        "components": [
                            {
                                "component": "FILTRO QA",
                                "system": system,
                                "state": state,
                                "progress": {"remaining_km": -1 if state == "Vencido" else 0},
                            }
                        ]
                    },
                },
            )
        )
    session.flush()
    with pytest.raises(dashboard_data.MissingDashboardFacts, match="fichas preparadas"):
        dashboard_data.fact_rows(session, run, "parts", {}, None, None, None)
    session.add(
        PublishedQueryData(
            calculation_run_id=run.id, kind="ready", identity="", payload={"version": "qa"}
        )
    )
    session.flush()

    assert card(publication, "parts")["value"] == 2
    assert card(publication, "parts", system="")["rows"] == [{"label": "Vencido", "value": 1}]
    facts = dashboard_data.fact_rows(session, run, "parts", {}, None, None, None)
    assert {row["padron"]: (row["overdue"], row["excess"]) for row in facts} == {
        "QA-001": (True, 1),
        "QA-002": (False, 0),
    }


def projection_summary(publication, *, prepared=True, version="preventive-projection-v2"):
    session, run = publication
    if prepared:
        session.add(
            PublishedQueryData(
                calculation_run_id=run.id,
                kind="projection-summary",
                identity="",
                payload={"horizon_days": 90},
            )
        )
    if version is not None:
        session.add(
            DerivedProjectionSnapshot(
                calculation_run_id=run.id,
                batch_id=run.batch_id,
                horizon_days=90,
                payload={"cutoff_date": "2026-10-01", "rules_version": version},
            )
        )


def projection_need(publication, padron, day, cost, *, pending=False, **dimensions):
    session, run = publication
    payload = {
        "need_id": padron,
        "family": "QA",
        "padron": padron,
        "component": "FILTRO QA",
        "system": "MOTOR",
        "unit": "UN",
        "selection_origin": "unresolved" if pending else "padron",
        "projected_date": day,
        "estimated_cost": cost,
        **dimensions,
    }
    session.add(
        PublishedQueryData(
            calculation_run_id=run.id, kind="projection-need", identity=padron, payload=payload
        )
    )
    if pending:
        session.add(
            PublishedQueryData(
                calculation_run_id=run.id,
                kind="projection-unresolved",
                identity=f"030|{padron}",
                payload=payload,
            )
        )


@pytest.mark.parametrize(
    ("prepared", "version", "detail"),
    [
        (False, "preventive-projection-v2", "todavía no está preparada"),
        (True, None, "no contiene necesidades trazables"),
        (True, "preventive-projection-v1", "no contiene necesidades trazables"),
    ],
)
def test_projection_requires_its_prepared_summary_and_traceable_snapshot(
    publication, prepared, version, detail
):
    session, _ = publication
    projection_summary(publication, prepared=prepared, version=version)
    projection_need(publication, "QA-001", "2026-10-15", 25)
    session.flush()

    with pytest.raises(HTTPException) as raised:
        card(publication, "projection")
    assert raised.value.status_code == 409
    assert detail in raised.value.detail
    with pytest.raises(dashboard_data.MissingDashboardFacts, match="necesidades trazables"):
        dashboard_data.fact_rows(
            session, publication[1], "demand", {"horizon": 30}, None, None, None
        )


def test_projection_includes_the_horizon_end_and_counts_only_resolved_prices(publication):
    session, _ = publication
    projection_summary(publication)
    projection_need(publication, "QA-001", "2026-10-31", 12)
    projection_need(
        publication, "QA-002", "2026-10-20", None, system="", unit="KIT", selection_origin="flota"
    )
    projection_need(publication, "QA-003", "2026-10-30", 40, pending=True)
    projection_need(publication, "QA-004", "2026-11-01", 80)
    session.flush()

    def totals(**filters):
        result = card(publication, "projection", **filters)
        return tuple(result[key] for key in ("value", "unresolved", "unpriced", "cost"))

    assert totals() == (3, 1, 1, 12)
    assert totals(padron=["QA-001"]) == (1, 0, 0, 12)
    assert totals(padron=["QA-003"]) == (1, 1, 0, None)
    assert totals(scope='["FILTRO QA","MOTOR"]') == (2, 1, 0, 12)
    assert totals(system="") == (1, 0, 1, None)
    assert totals(unit="KIT") == (1, 0, 1, None)
    assert totals(origin="padron") == (1, 0, 0, 12)


def test_dashboard_demand_keeps_deadline_inclusive_and_marks_unpriced_or_pending(publication):
    session, run = publication
    projection_summary(publication)
    projection_need(publication, "QA-001", "2026-10-31", 12)
    projection_need(publication, "QA-002", "2026-10-01", None)
    projection_need(publication, "QA-003", "2026-10-30", 40, pending=True)
    projection_need(publication, "QA-004", "2026-11-01", 80)
    session.flush()
    rows = dashboard_data.fact_rows(
        session, run, "demand", {"horizon": 30, "system": "MOTOR"}, None, None, None
    )
    assert {
        row["padron"]: (row["immediate"], row["problem"], row["price_status"]) for row in rows
    } == {
        "QA-001": (False, False, "Con precio"),
        "QA-002": (True, True, "Sin precio"),
        "QA-003": (False, True, "Sin precio"),
    }
