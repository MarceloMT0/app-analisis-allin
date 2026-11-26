from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from allin_persistence import (
    AuditEvent,
    CalculationRun,
    DerivedAnalysisMovement,
    ImportBatch,
    RecalculationJob,
)
from allin_persistence.performance_models import CalculationProductReference
from sqlalchemy import event, func, select
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/analisis/movimientos"


def seed(factory, batch_id, count=63):
    with factory() as session:
        run = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        for i in range(count):
            session.add(
                DerivedAnalysisMovement(
                    calculation_run_id=run.id,
                    batch_id=batch_id,
                    movement_date=date(2026, 10, 1) + timedelta(days=i % 3),
                    movement_month="2026-10",
                    work_order="OT-" + str(i),
                    padron="805" if i % 2 else "814",
                    family="QA",
                    code=f"OIL-{i:03}.N",
                    description="ACEITE TOTAL 10W40" if i % 2 else "FILTRO PRIMARIO",
                    quantity=0 if i == 1 else i + 0.125,
                    unit="GLN" if i % 2 else "UN",
                    condition="NUEVO",
                    movement_count=1,
                    component="ACEITE MOTOR" if i % 2 else "FILTRO",
                    system="MOTOR" if i % 2 else "",
                    currency="PEN",
                    odometer_km=0 if i == 1 else None,
                )
            )
        session.commit()
        return run.id


def test_analysis_snapshots_filter_exact_days_and_keep_signed_quantities_and_costs(db):
    factory, _, batch = db
    run = seed(factory, batch, 5)
    with factory.begin() as session:
        rows = session.scalars(select(DerivedAnalysisMovement).order_by(DerivedAnalysisMovement.id))
        for row, (family, padron, component, system, when, unit, quantity, cost) in zip(
            rows,
            [
                ("QA", "101", "FILTRO", "MOTOR", date(2026, 9, 30), "GLN", 2.5, 0),
                ("QA", "102", "FILTRO", "MOTOR", date(2026, 9, 30), "", 3, None),
                ("QB", "102", "FILTRO", "MOTOR", date(2026, 10, 1), "GLN", -1, 7),
                ("QA", "101", "FILTRO", "CABINA", date(2026, 10, 1), "UN", 40, 40),
                ("QB", "101", "BOMBA", "CABINA", date(2026, 10, 2), "UN", 70, 70),
            ],
            strict=True,
        ):
            row.family, row.padron, row.component, row.system = family, padron, component, system
            row.movement_date, row.movement_month = when, when.isoformat()[:7]
            row.unit, row.quantity, row.estimated_cost = unit, quantity, cost

    def read(path, **filters):
        response = request(
            "GET", "/analisis/" + path, params={"calculation_id": str(run), **filters}
        )
        assert response.status_code == 200, response.text
        return response.json()

    scope = {"component": "FILTRO", "system": "MOTOR"}
    general = read("general", **scope, ranking_dimension="padron", ranking_metric="cost")
    assert general["kpis"] == {
        "outputs": 3,
        "quantity": 4.5,
        "estimated_cost": 7.0,
        "priced_outputs": 2,
        "unpriced_outputs": 1,
        "affected_vehicles": 2,
        "affected_families": 2,
        "affected_systems": 1,
        "affected_components": 1,
        "erp_codes": 3,
        "latest_movement_date": "2026-10-01",
    }
    assert [(item["label"], item["estimated_cost"]) for item in general["ranking"]] == [
        ("102", 7.0),
        ("101", 0.0),
    ]
    costs = read("componentes", **scope, ranking_dimension="code", ranking_metric="cost")
    assert [(item["label"], item["estimated_cost"]) for item in costs["ranking"]] == [
        ("OIL-002.N", 7.0),
        ("OIL-000.N", 0.0),
        ("OIL-001.N", None),
    ]
    assert [(row["month"], row["outputs"], row["quantity"]) for row in general["evolution"]] == [
        ("2026-09", 2, 5.5),
        ("2026-10", 1, -1),
    ]
    same_day = read("general", **scope, date_from="2026-09-30", date_to="2026-09-30", padron="101")
    assert same_day["kpis"]["outputs"] == 1 and same_day["kpis"]["estimated_cost"] == 0
    empty = read("general", **scope, family="ausente")
    assert empty["kpis"]["estimated_cost"] is None
    assert all(value in (0, None) for value in empty["kpis"].values())
    assert empty["evolution"] == empty["ranking"] == []

    detail = read("componentes", **scope, condition=" nuevo ")
    assert detail["selection_required"] is False and detail["recent_total"] == 3
    assert detail["kpis"] == {
        "outputs": 3,
        "estimated_cost": 7.0,
        "priced_outputs": 2,
        "unpriced_outputs": 1,
        "affected_vehicles": 2,
        "affected_families": 2,
        "erp_codes": 3,
        "latest_movement_date": "2026-10-01",
    }
    assert detail["units"] == ["GLN"]
    assert {row["unit"]: row["quantity"] for row in detail["quantities_by_unit"]} == {
        "GLN": 1.5,
        "SIN UNIDAD": 3,
    }
    assert [row["unit"] for row in detail["recent_movements"]] == ["GLN", "SIN UNIDAD", "GLN"]
    exact_unit = read("componentes", **scope, unit=" gln ", family="QB")
    assert exact_unit["recent_total"] == 1 and exact_unit["recent_movements"][0]["quantity"] == -1
    pick = read("componentes")
    assert pick["selection_required"] is True and pick["recent_total"] == 0
    assert all(value in (0, None) for value in pick["kpis"].values())
    assert read("componentes", component="SIN SISTEMA")["selection_required"] is True
    empty_detail = read("componentes", **scope, family="ausente")
    assert empty_detail["selection_required"] is False and empty_detail["recent_total"] == 0
    assert all(value in (0, None) for value in empty_detail["kpis"].values())
    inferred = read("componentes", component=" BOMBA ")
    assert inferred["system"] == "CABINA" and inferred["recent_total"] == 1
    assert (
        request("GET", "/analisis/componentes", params={"component": "FILTRO"}).status_code == 422
    )
    assert request("GET", "/analisis/componentes", params={"system": "MOTOR"}).status_code == 422


def test_outputs_filters_before_paging_exact_sort_wildcards_and_read_only(db):
    factory, _, batch = db
    engine = factory.kw["bind"]
    identity = seed(factory, batch)
    with factory() as session:
        models = (AuditEvent, RecalculationJob, DerivedAnalysisMovement)
        before = [session.scalar(select(func.count()).select_from(m)) for m in models]
    queries = []

    def capture(conn, cursor, statement, params, context, many):
        queries.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        first = request("GET", BASE, params={"calculation_id": str(identity)})
        assert first.status_code == 200, first.text
        first = first.json()
        assert first["total"] == 63 and len(first["items"]) == 25
        assert first["source_calculation_id"] == str(identity)
        second = request("GET", BASE, params={"calculation_id": str(identity), "offset": 25}).json()
        third = request("GET", BASE, params={"calculation_id": str(identity), "offset": 50}).json()
        rows = first["items"] + second["items"] + third["items"]
        assert len({row["id"] for row in rows}) == 63
        assert [(r["movement_date"], r["id"]) for r in rows] == sorted(
            [(r["movement_date"], r["id"]) for r in rows], reverse=True
        )
        params = {
            "calculation_id": str(identity),
            "query": "*aceite*total*",
            "component": ["ACEITE MOTOR"],
            "padron": ["805"],
            "system": ["MOTOR"],
            "family": ["QA"],
        }
        scoped = request("GET", BASE, params=params).json()
        assert scoped["total"] == 31 and len(scoped["items"]) == 25
        assert set(scoped["options"]["components"]) == {"ACEITE MOTOR", "FILTRO"}
        assert request("GET", BASE, params={**params, "offset": 25}).json()["total"] == 31
        exact = request(
            "GET", BASE, params={"calculation_id": str(identity), "query": "OIL-001.N"}
        ).json()["items"][0]
        assert exact["quantity"] == 0 and exact["odometer_km"] == 0
        detail = request("GET", f"{BASE}/{exact['id']}", params={"calculation_id": str(identity)})
        assert detail.status_code == 200 and detail.json()["item"] == exact
        assert request("GET", BASE, params={"query": "OT-62"}).json()["total"] == 1
        assert request("GET", BASE, params={"query": "814 OT-62"}).json()["total"] == 1
        assert request("GET", BASE, params={"query": "814"}).json()["total"] == 32
        assert request("GET", BASE, params={"query": "*no existe*"}).json()["total"] == 0
        ascending = request("GET", BASE, params={"sort": "date_asc", "limit": 100}).json()["items"]
        assert [r["id"] for r in ascending] == [r["id"] for r in reversed(rows)]
        dates = request(
            "GET", BASE, params={"date_from": "2026-10-02", "date_to": "2026-10-02"}
        ).json()
        assert dates["total"] == 21
        assert all(r["movement_date"] == "2026-10-02" for r in dates["items"])
        assert not any(
            sql.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")) for sql in queries
        )
        assert not any("import_source_rows" in sql.lower() for sql in queries)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    with factory() as session:
        assert [session.scalar(select(func.count()).select_from(m)) for m in models] == before


def test_outputs_show_unclassified_rows_with_search_detail_and_component_filters(db):
    factory, _, batch = db
    identity = seed(factory, batch, 2)
    with factory() as session:
        row = session.scalar(
            select(DerivedAnalysisMovement).where(
                DerivedAnalysisMovement.calculation_run_id == identity,
                DerivedAnalysisMovement.work_order == "OT-0",
            )
        )
        row.code, row.description = "UNKNOWN.N", "KIT FILTRO AIRE SIN CLASIFICACION"
        row.component, row.system = "", ""
        session.commit()
    params = {"calculation_id": str(identity), "query": "*kit**air*", "padron": "814"}
    result = request("GET", BASE, params=params)
    assert result.status_code == 200, result.text
    assert result.json()["total"] == 1
    row = result.json()["items"][0]
    assert row["code"] == "UNKNOWN.N"
    assert row["component"] == row["system"] == ""
    detail = request("GET", f"{BASE}/{row['id']}", params={"calculation_id": str(identity)})
    assert detail.status_code == 200
    assert detail.json()["item"] == row
    assert request("GET", BASE, params={**params, "component": "FILTRO"}).json()["total"] == 0
    assert request("GET", BASE, params={"calculation_id": str(identity)}).json()["total"] == 2


def test_publication_selection_and_reused_product_never_mix_batches(db):
    factory, _, batch = db
    a = seed(factory, batch, 1)
    old = request("GET", BASE, params={"calculation_id": str(a)}).json()
    with factory() as session:
        newer_batch = ImportBatch(
            batch_key="NEW",
            source_path="private",
            status="published",
            source_created_at=datetime.now(UTC),
            published_at=datetime.now(UTC) + timedelta(days=1),
            manifest={},
        )
        session.add(newer_batch)
        session.flush()
        batch_b = newer_batch.id
        session.commit()
    b = seed(factory, batch_b, 2)
    assert request("GET", BASE).json()["calculation_id"] == str(b)
    pinned = request("GET", BASE, params={"calculation_id": str(a)}).json()
    assert pinned == old
    b_row = request("GET", BASE).json()["items"][0]
    assert (
        request("GET", f"{BASE}/{b_row['id']}", params={"calculation_id": str(a)}).status_code
        == 404
    )
    with factory() as session:
        reused = CalculationRun(
            batch_id=batch_b,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC) + timedelta(days=2),
        )
        session.add(reused)
        session.flush()
        c = reused.id
        session.add(
            CalculationProductReference(
                calculation_run_id=c, product="analysis", source_run_id=a, signature="same"
            )
        )
        session.commit()
    product = request("GET", BASE, params={"calculation_id": str(c)}).json()
    assert product["batch_key"] == "NEW" and product["source_calculation_id"] == str(a)
    assert product["items"] == old["items"] and product["total"] == 1
    assert product["options"]["min_date"] == product["options"]["max_date"] == "2026-10-01"
    assert (
        request("GET", f"{BASE}/{old['items'][0]['id']}", params={"calculation_id": str(c)}).json()[
            "item"
        ]
        == old["items"][0]
    )
    for params in (
        {"calculation_id": "bad"},
        {"offset": -1},
        {"limit": 101},
        {"sort": "bad"},
        {"date_from": "2026-10-03", "date_to": "2026-10-01"},
    ):
        assert request("GET", BASE, params=params).status_code == 422
    assert request("GET", BASE, params={"calculation_id": str(uuid4())}).status_code == 404
    assert request("GET", BASE + "/0", params={"calculation_id": str(a)}).status_code == 422
    assert request("GET", BASE + "/1").status_code == 422


def test_unpublished_wrong_type_and_empty_publications_remain_distinct(db):
    factory, _, batch = db
    empty = seed(factory, batch, 0)
    response = request("GET", BASE, params={"calculation_id": str(empty)})
    assert response.status_code == 200
    assert response.json()["items"] == [] and response.json()["total"] == 0
    with factory() as session:
        identities = []
        for status, kind, published_at in (
            ("failed", "preventive_status", None),
            ("published", "technical_compatibility", datetime.now(UTC)),
            ("published", "preventive_status", None),
        ):
            run = CalculationRun(
                batch_id=batch,
                calculation_type=kind,
                status=status,
                rules_version="qa",
                operations_cutoff_at=datetime.now(UTC),
                published_at=published_at,
            )
            session.add(run)
            session.flush()
            identities.append(run.id)
        session.commit()
    for identity in identities:
        assert request("GET", BASE, params={"calculation_id": str(identity)}).status_code == 404
    assert request("GET", BASE).json()["calculation_id"] == str(empty)
