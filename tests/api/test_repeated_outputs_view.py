from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from allin_persistence import (
    AuditEvent,
    CalculationRun,
    DerivedAnalysisMovement,
    DerivedRepeatedOutputCase,
    ImportBatch,
    RecalculationJob,
)
from allin_persistence.performance_models import CalculationProductReference
from sqlalchemy import event, func, select
from test_analysis_outputs import seed as seed_movements
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/analisis/salidas-repetidas"


def seed(factory, batch, count=63, *, status="published", kind="preventive_status"):
    with factory() as session:
        run = CalculationRun(
            batch_id=batch,
            calculation_type=kind,
            status=status,
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC) if status == "published" else None,
        )
        session.add(run)
        session.flush()
        identity = run.id
        for i in range(count):
            day = date(2026, 10, 1) + timedelta(days=i % 5)
            session.add(
                DerivedRepeatedOutputCase(
                    calculation_run_id=identity,
                    batch_id=batch,
                    case_key=f"qa-{i}",
                    case_type="REPEATED" if i % 2 else "LIQUID_OVERUSE",
                    reason_code="QA",
                    severity=["critical", "HIGH", "medium", "review", "unknown"][i % 5],
                    padron="805" if i % 2 else "814",
                    family="QA",
                    component="ACEITE MOTOR",
                    system="MOTOR",
                    start_date=day,
                    end_date=day,
                    unit="GLN",
                    event_count=2,
                    codes=[f"OIL-{i}.N"],
                    quantity_total=0 if i == 0 else None,
                    days_between=0,
                    km_between=0 if i == 0 else None,
                    median_scope="",
                    median_sample_count=0,
                    incomplete=i % 5 == 3,
                    issues=[],
                    events=[
                        dict(
                            date=day.isoformat(),
                            work_order=f"OT-{i}",
                            padron="805",
                            family="QA",
                            component="ACEITE MOTOR",
                            system="MOTOR",
                            codes=[f"OIL-{i}.N"],
                            descriptions=["ACEITE TOTAL 10W40"],
                            quantity=0,
                            unit="GLN",
                            odometer_km=0,
                            frequency_km=None,
                            condition="NUEVO",
                        )
                    ],
                )
            )
        session.commit()
    return identity


@pytest.mark.parametrize(
    (
        "evidence_code",
        "evidence_price",
        "other_price",
        "median",
        "count",
        "expected_cost",
        "expected_total",
        "expected_ratio",
        "expected_multiplicity",
    ),
    [
        ("OIL-1.N", 25, 5, 4, 3, 25, 30, 2, "Triple"),
        ("SIN-MOVIMIENTO", 25, 5, 0, 2, None, 30, None, "Doble"),
        ("OIL-1.N", 25, None, 4, 4, 25, None, 2, "Múltiple"),
        ("OIL-1.N", None, 5, 4, 2, None, None, 2, "Doble"),
    ],
)
def test_case_cost_deduplicates_evidence_and_prices_the_rest_of_the_order_separately(
    db,
    evidence_code,
    evidence_price,
    other_price,
    median,
    count,
    expected_cost,
    expected_total,
    expected_ratio,
    expected_multiplicity,
):
    from allin_api.dashboard_data import fact_rows

    factory, _, batch = db
    calculation = seed(factory, batch, count=2)
    source = seed_movements(factory, batch, count=6)
    with factory.begin() as session:
        session.add(
            CalculationProductReference(
                calculation_run_id=calculation,
                product="analysis",
                source_run_id=source,
                signature="qa",
            )
        )
        item = session.scalar(
            select(DerivedAnalysisMovement).where(
                DerivedAnalysisMovement.calculation_run_id == source,
                DerivedAnalysisMovement.work_order == "OT-1",
            )
        )
        item.code, item.estimated_cost = "OIL-1.N", evidence_price
        other = session.scalar(
            select(DerivedAnalysisMovement).where(
                DerivedAnalysisMovement.calculation_run_id == source,
                DerivedAnalysisMovement.work_order == "OT-4",
            )
        )
        other.work_order, other.estimated_cost = "OT-1", 50
        same_order = session.scalar(
            select(DerivedAnalysisMovement).where(
                DerivedAnalysisMovement.calculation_run_id == source,
                DerivedAnalysisMovement.work_order == "OT-3",
            )
        )
        same_order.movement_date = item.movement_date
        same_order.work_order = item.work_order
        same_order.estimated_cost = other_price
        earlier = session.scalar(
            select(DerivedAnalysisMovement).where(
                DerivedAnalysisMovement.calculation_run_id == source,
                DerivedAnalysisMovement.work_order == "OT-5",
            )
        )
        earlier.movement_date = item.movement_date - timedelta(days=1)
        earlier.estimated_cost = 0
        case = session.scalar(
            select(DerivedRepeatedOutputCase).where(
                DerivedRepeatedOutputCase.calculation_run_id == calculation,
                DerivedRepeatedOutputCase.padron == "805",
            )
        )
        case_id = case.id
        case.start_date = earlier.movement_date
        first_condition = "REPARADO" if evidence_code == "SIN-MOVIMIENTO" else "NUEVO"
        first = {
            **case.events[0],
            "date": earlier.movement_date.isoformat(),
            "work_order": earlier.work_order,
            "codes": [earlier.code],
            "condition": first_condition,
        }
        last = {**case.events[0], "codes": [evidence_code]}
        case.events = [first, *([last] * (count - 1))]
        case.event_count = count
        case.quantity_total = 8
        case.median_quantity = median
    statements = []

    def track(connection, cursor, statement, parameters, context, executemany):
        if DerivedAnalysisMovement.__tablename__ in statement:
            statements.append(statement)

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", track)
    try:
        with factory() as session:
            run = session.get(CalculationRun, calculation)
            rows = fact_rows(session, run, "cases", {"case_id": case_id}, None, None, None)
            liquids = fact_rows(session, run, "liquids", {}, "2026-10-01", "2026-10-01", None)
    finally:
        event.remove(engine, "before_cursor_execute", track)
    assert len(rows) == 1
    row = rows[0]
    assert row["padron"] == "805"
    assert row["cost"] == expected_cost
    assert row["ot_cost"] == expected_total
    assert row["cost_complete"] is (expected_cost is not None)
    assert row["ratio"] == expected_ratio
    assert row["multiplicity"] == expected_multiplicity
    assert row["condition"] == ("Mixto" if evidence_code == "SIN-MOVIMIENTO" else "NUEVO")
    assert [(liquid["padron"], liquid["case_type"]) for liquid in liquids] == [
        ("814", "LIQUID_OVERUSE")
    ]
    assert len(statements) == 1
    assert DerivedRepeatedOutputCase.__tablename__ in statements[0]


def test_priority_search_dates_paging_and_lazy_evidence_are_published_read_only(db):
    factory, _, batch = db
    calculation = seed(factory, batch)
    queries = []

    def capture(conn, cursor, statement, params, context, many):
        queries.append(statement)

    engine = factory.kw["bind"]
    with factory() as session:
        counts = [
            session.scalar(select(func.count()).select_from(model))
            for model in (AuditEvent, RecalculationJob, DerivedRepeatedOutputCase)
        ]
    event.listen(engine, "before_cursor_execute", capture)
    try:
        params = {
            "calculation_id": str(calculation),
            "sort": "priority",
            "limit": 25,
            "include_events": "false",
        }
        result = request("GET", BASE, params=params)
        assert result.status_code == 200, result.text
        first = result.json()
        assert first["total"] == 63 and len(first["items"]) == 25
        case_counts = [
            sql
            for sql in queries
            if "count(" in sql.lower() and "derived_repeated_output_cases" in sql
        ]
        assert len(case_counts) == 1
        assert all(not item["events"] for item in first["items"])
        assert not any("derived_repeated_output_cases.events" in sql.lower() for sql in queries)
        assert request("GET", BASE, params={**params, "limit": 0}).status_code == 422
        rows = (
            first["items"]
            + request("GET", BASE, params={**params, "offset": 25}).json()["items"]
            + request("GET", BASE, params={**params, "offset": 50}).json()["items"]
        )
        assert len({row["id"] for row in rows}) == 63
        rank = {"critical": 0, "high": 1, "medium": 2, "review": 3, "unknown": 4}
        assert [rank[row["severity"].lower()] for row in rows] == sorted(
            rank[row["severity"].lower()] for row in rows
        )
        assert set(first["padrones"]) == {"805", "814"}
        filtered = request(
            "GET",
            BASE,
            params={
                **params,
                "query": "*aceite*total*",
                "padron": ["805"],
                "case_type": ["repeated"],
                "severity": ["high", "medium"],
            },
        ).json()
        assert filtered["total"] == 13 and sum(filtered["counts"].values()) == 13
        assert set(filtered["padrones"]) == {"805", "814"}
        assert request("GET", BASE, params={**params, "query": "OT-62"}).json()["total"] == 1
        assert request("GET", BASE, params={**params, "query": "missing"}).json()["total"] == 0
        dates = request(
            "GET", BASE, params={**params, "date_from": "2026-10-02", "date_to": "2026-10-02"}
        ).json()
        assert dates["total"] == 13 and all(
            row["start_date"] == "2026-10-02" for row in dates["items"]
        )
        old = request("GET", BASE).json()
        assert len(old["items"]) == 30 and old["items"][0]["events"]
        assert [(row["end_date"], row["id"]) for row in old["items"]] == sorted(
            [(row["end_date"], row["id"]) for row in old["items"]], reverse=True
        )
        zero = request("GET", BASE, params={**params, "query": "OT-0"}).json()["items"][0]
        detail = request(
            "GET", f"{BASE}/{zero['id']}", params={"calculation_id": str(calculation)}
        ).json()
        assert detail["item"]["quantity_total"] == 0 and detail["item"]["km_between"] == 0
        assert detail["item"]["events"][0]["odometer_km"] == 0
        assert detail["source_calculation_id"] == str(calculation)
        assert not any(
            sql.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")) for sql in queries
        )
        assert not any("import_source_rows" in sql.lower() for sql in queries)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    with factory() as session:
        assert counts == [
            session.scalar(select(func.count()).select_from(model))
            for model in (AuditEvent, RecalculationJob, DerivedRepeatedOutputCase)
        ]


def test_wildcards_match_individual_published_values_before_paging(db):
    factory, _, batch = db
    calculation = seed(factory, batch, 3)
    with factory.begin() as session:
        case = session.scalar(
            select(DerivedRepeatedOutputCase).where(
                DerivedRepeatedOutputCase.calculation_run_id == calculation,
                DerivedRepeatedOutputCase.case_key == "qa-1",
            )
        )
        case.codes = [*case.codes, "CASE-1"]
        case.events = [{**row, "codes": [*row["codes"], "EVENT-1"]} for row in case.events]
    for query, expected in (
        ("OIL-1*", 1),
        ("CASE-1*", 1),
        ("EVENT-1*", 1),
        ("*.N", 3),
        ("OT-*2", 1),
        ("ACEITE*10W40", 3),
        ("*OT-0*ACEITE TOTAL*", 0),
        ("***", 3),
        ("MOTOR 814", 2),
    ):
        response = request(
            "GET", BASE, params={"calculation_id": str(calculation), "query": query, "limit": 1}
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["total"] == expected, query
        assert sum(body["counts"].values()) == expected
        assert len(body["items"]) == min(expected, 1)


def test_fixed_publication_reused_product_and_invalid_versions(db):
    factory, _, batch = db
    assert request("GET", BASE).status_code == 503
    a = seed(factory, batch, 1)
    params = {"calculation_id": str(a)}
    scoped = {**params, "query": "OIL-*", "component_scope": '["ACEITE MOTOR","MOTOR"]'}
    assert request("GET", BASE, params={**scoped, "system": "MOTOR"}).json()["total"] == 1
    assert request("GET", BASE, params={**scoped, "system": "CABINA"}).json()["total"] == 0
    assert request("GET", BASE, params={**scoped, "site": "QA"}).status_code == 409
    first = request("GET", BASE, params=params).json()
    with factory() as session:
        new_batch = ImportBatch(
            batch_key="NEXT",
            source_path="private",
            status="published",
            manifest={},
            source_created_at=datetime.now(UTC),
            published_at=datetime.now(UTC) + timedelta(days=1),
        )
        session.add(new_batch)
        session.flush()
        batch_b = new_batch.id
        session.commit()
    b = seed(factory, batch_b, 2)
    assert request("GET", BASE).json()["calculation_id"] == str(b)
    assert request("GET", BASE, params=params).json() == first
    foreign = request("GET", BASE).json()["items"][0]["id"]
    assert request("GET", f"{BASE}/{foreign}", params=params).status_code == 404
    c = seed(factory, batch_b, 0)
    with factory() as session:
        session.add(
            CalculationProductReference(
                calculation_run_id=c, product="repeated", source_run_id=a, signature="qa"
            )
        )
        session.commit()
    reused = request("GET", BASE, params={"calculation_id": str(c)}).json()
    assert (
        reused["batch_key"] == "NEXT"
        and reused["source_calculation_id"] == str(a)
        and reused["items"] == first["items"]
    )
    assert (
        request(
            "GET", f"{BASE}/{first['items'][0]['id']}", params={"calculation_id": str(c)}
        ).json()["item"]
        == first["items"][0]
    )
    for identity in (
        uuid4(),
        seed(factory, batch, 0, status="failed"),
        seed(factory, batch, 0, kind="technical_compatibility"),
    ):
        assert request("GET", BASE, params={"calculation_id": str(identity)}).status_code == 404
    for invalid in (
        {"calculation_id": "bad"},
        {"sort": "unknown"},
        {"offset": -1},
        {"limit": 101},
        {"date_from": "2026-10-03", "date_to": "2026-10-01"},
    ):
        assert request("GET", BASE, params=invalid).status_code == 422
    assert request("GET", BASE + "/0", params=params).status_code == 422
    assert request("GET", BASE + "/1").status_code == 422
