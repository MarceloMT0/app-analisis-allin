import json
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from allin_persistence import CalculationRun, DerivedAnalysisMovement, ImportBatch
from allin_persistence.performance_models import CalculationProductReference
from sqlalchemy import event, select
from test_analysis_outputs import seed
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/analisis/panel"


def test_monthly_summary_can_include_the_last_representable_month(db):
    factory, _, batch = db
    identity = seed(factory, batch, 2)
    with factory.begin() as session:
        rows = list(
            session.scalars(select(DerivedAnalysisMovement).order_by(DerivedAnalysisMovement.id))
        )
        rows[0].movement_date, rows[0].movement_month = date(9999, 10, 1), "9999-10"
        rows[1].movement_date, rows[1].movement_month = date(9999, 12, 31), "9999-12"
    response = request("GET", BASE + "/resumen", params={"calculation_id": str(identity)})
    assert response.status_code == 200, response.text
    assert [(p["month"], p["outputs"]) for p in response.json()["evolution"]] == [
        ("9999-10", 1),
        ("9999-11", 0),
        ("9999-12", 1),
    ]


def test_month_gaps_missing_costs_exact_scopes_and_server_top_ten(db):
    factory, _, batch = db
    identity = seed(factory, batch, 28)
    with factory() as session:
        rows = list(session.scalars(select(DerivedAnalysisMovement)))
        for i, row in enumerate(rows):
            row.component = f"C{i % 14:02}"
            row.system = "" if i < 14 else "MOTOR"
            row.family = "F1" if i < 14 else "F2"
            row.movement_date = date(2026, 1 if i < 14 else 3, 5)
            row.movement_month = row.movement_date.strftime("%Y-%m")
            row.estimated_cost = None if i < 14 else 0
        session.commit()
    params = {"calculation_id": str(identity)}
    result = request("GET", BASE + "/resumen", params=params).json()
    assert [p["month"] for p in result["evolution"]] == ["2026-01", "2026-02", "2026-03"]
    assert [p["estimated_cost"] for p in result["evolution"]] == [None, 0, 0]
    ranking = request("GET", BASE + "/ranking", params=params).json()
    assert len(ranking["items"]) == 10
    assert [(r["component"], r["system"]) for r in ranking["items"][:2]] == [
        ("C00", ""),
        ("C00", "MOTOR"),
    ]
    money = request("GET", BASE + "/ranking", params={**params, "metric": "cost"}).json()
    assert money["unpriced_groups"] == 14
    assert len(money["items"]) == 10 and all(r["system"] == "MOTOR" for r in money["items"])
    scoped = {**params, "component_scope": '["C00",""]'}
    assert request("GET", BASE + "/resumen", params=scoped).json()["kpis"]["outputs"] == 1
    assert (
        request("GET", BASE + "/ranking", params={**scoped, "family": ["F2"]}).json()["items"] == []
    )
    outside = {**params, "date_from": "2026-03-06", "date_to": "2026-03-31"}
    assert request("GET", BASE + "/resumen", params=outside).json()["evolution"] == []


def test_publication_reuse_read_only_validation_and_no_source_queries(db):
    factory, _, batch = db
    a = seed(factory, batch, 3)
    with factory() as session:
        newer = ImportBatch(
            batch_key="DASHBOARD-B",
            source_path="private",
            status="published",
            source_created_at=datetime.now(UTC),
            published_at=datetime.now(UTC) + timedelta(days=1),
            manifest={},
        )
        session.add(newer)
        session.flush()
        b = CalculationRun(
            batch_id=newer.id,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(b)
        session.flush()
        identity = b.id
        session.add(
            CalculationProductReference(
                calculation_run_id=b.id, product="analysis", source_run_id=a, signature="same"
            )
        )
        invalid = CalculationRun(
            batch_id=newer.id,
            calculation_type="other",
            status="published",
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(invalid)
        session.flush()
        wrong = invalid.id
        session.commit()
    sql = []

    def capture(conn, cursor, statement, params, context, many):
        sql.append(statement)

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", capture)
    try:
        for endpoint in ["opciones", "resumen", "ranking"]:
            result = request("GET", BASE + "/" + endpoint, params={"calculation_id": str(identity)})
            assert result.status_code == 200, result.text
            assert result.json()["calculation_id"] == str(identity)
            assert result.json()["batch_key"] == "DASHBOARD-B"
            assert (
                request(
                    "GET", BASE + "/" + endpoint, params={"calculation_id": str(wrong)}
                ).status_code
                == 404
            )
            assert (
                request("GET", BASE + "/" + endpoint, params={"calculation_id": "bad"}).status_code
                == 422
            )
        assert (
            request("GET", BASE + "/resumen", params={"calculation_id": str(identity)}).json()[
                "kpis"
            ]["outputs"]
            == 3
        )
        assert not any(s.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")) for s in sql)
        assert not any("import_source_rows" in s.lower() for s in sql)
    finally:
        event.remove(engine, "before_cursor_execute", capture)


def test_repeated_exact_scope_is_additive_and_limits_do_not_change_total(db):
    from test_repeated_outputs_view import seed as repeated_seed

    factory, _, batch = db
    run = repeated_seed(factory, batch, 12)
    params = {"calculation_id": str(run), "include_events": "false", "sort": "priority", "limit": 5}
    result = request("GET", "/analisis/salidas-repetidas", params=params).json()
    assert result["total"] == 12 and len(result["items"]) == 5
    assert (
        request(
            "GET",
            "/analisis/salidas-repetidas",
            params={**params, "component_scope": '["ACEITE MOTOR",""]'},
        ).json()["total"]
        == 0
    )
    assert (
        request(
            "GET",
            "/analisis/salidas-repetidas",
            params={**params, "component_scope": '["ACEITE MOTOR","MOTOR"]'},
        ).json()["total"]
        == 12
    )


def test_snapshot_summary_rankings_exact_empty_system_and_partial_prices(db):
    factory, _, batch = db
    identity = seed(factory, batch, count=30)
    with factory() as session:
        rows = list(
            session.scalars(select(DerivedAnalysisMovement).order_by(DerivedAnalysisMovement.id))
        )
        rows[0].estimated_cost = 0
        rows[1].estimated_cost = 12
        session.commit()
    params = {"calculation_id": str(identity)}
    options = request("GET", BASE + "/opciones", params=params)
    assert options.status_code == 200, options.text
    assert {"component": "FILTRO", "system": ""} in options.json()["components"]
    summary = request("GET", BASE + "/resumen", params=params)
    assert summary.status_code == 200, summary.text
    assert summary.json()["kpis"] == dict(
        outputs=30, estimated_cost=12, priced_outputs=2, unpriced_outputs=28
    )
    filtered = {**params, "component_scope": json.dumps(["FILTRO", ""])}
    assert request("GET", BASE + "/resumen", params=filtered).json()["kpis"]["outputs"] == 15
    assert request("GET", "/analisis/movimientos", params=filtered).json()["total"] == 15
    ranks = request("GET", BASE + "/ranking", params={**params, "metric": "cost"}).json()
    assert ranks["items"][0]["component"] == "ACEITE MOTOR"
    assert ranks["items"][1]["estimated_cost"] == 0
    seed(factory, batch, count=1)
    assert request("GET", BASE + "/resumen", params=params).json()["kpis"]["outputs"] == 30
    for invalid in ["[]", "{}", '["A"]', '["A",2]']:
        assert (
            request(
                "GET", BASE + "/resumen", params={**params, "component_scope": invalid}
            ).status_code
            == 422
        )
    assert (
        request("GET", BASE + "/resumen", params={"calculation_id": str(uuid4())}).status_code
        == 404
    )
    assert (
        request(
            "GET",
            BASE + "/ranking",
            params={**params, "date_from": "2026-11-01", "date_to": "2026-10-01"},
        ).status_code
        == 422
    )
