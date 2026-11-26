import json
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

from allin_persistence import Actor, AuditEvent, CalculationRun, RecalculationJob
from allin_persistence.office_models import SourceCapture, StockRow, StockSnapshot
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CalculationProductReference,
    PublishedQueryData,
)
from allin_persistence.stock import enqueue_stock, stock_origin, stock_scope_key
from allin_worker import main as worker
from allin_worker.stock import prepare_stock, publish_coverage_inputs
from sqlalchemy import event, select
from test_compatibility_api import db as db
from test_compatibility_api import request


def seed_stock(factory, batch, count=60, *, unresolved=False):
    now = datetime.now(UTC)
    with factory() as s:
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=now,
            published_at=now,
        )
        s.add(run)
        s.flush()
        s.add(
            CalculationInputSnapshot(
                calculation_run_id=run.id,
                signature="qa",
                payload={
                    "preventive_cutoff": {"effective_date": "2026-10-28"},
                    "projection_selection_inputs": {
                        "catalog": {},
                        "policies": [],
                        "technical_profiles": {},
                    },
                },
            )
        )
        capture = SourceCapture(
            identity=uuid4().hex,
            source="stock",
            target_day=now.date(),
            captured_at=now,
            status="stored",
            manifest={"evidence": {"scope": {"kind": "all"}}},
            packet_path="private",
        )
        s.add(capture)
        s.flush()
        stock = StockSnapshot(
            capture_id=capture.id,
            captured_at=now,
            row_count=count,
            original_sha256="qa",
            headers=[],
        )
        s.add(stock)
        s.flush()
        s.add(
            PublishedQueryData(
                calculation_run_id=run.id,
                kind="historical-demand-ready",
                identity="",
                payload={"cutoff": "2026-10-28"},
            )
        )
        for i in range(count):
            code = f"P{i:03}.N"
            s.add(
                StockRow(
                    snapshot_id=stock.id,
                    row_number=i + 2,
                    quantity=6,
                    payload={
                        "Producto": code,
                        "Descripción": f"Producto {i:03}",
                        "Unidad": "UN",
                        "Depósito": "A",
                        "Sector": "1",
                    },
                )
            )
            s.add(
                PublishedQueryData(
                    calculation_run_id=run.id,
                    kind="historical-demand-row",
                    identity=str(i),
                    payload={
                        "kind": "need",
                        "horizon": 90,
                        "code": "" if unresolved and i == 0 else code,
                        "unit": "UN",
                        "description": f"Producto {i:03}",
                        "component": "C",
                        "system": "" if i == 0 else "M",
                        "padron": "805",
                        "family": "F",
                        "total_quantity": "10",
                        "preventive_quantity": "8",
                        "additional_quantity": None if unresolved else "2",
                        "unit_price": "2",
                    },
                )
            )
        s.flush()
        identity = prepare_stock(s, stock.id, run.id)
        s.commit()
        return identity, stock.id, run.id


def test_equivalent_coverage_keeps_distinct_pinned_publications(db, monkeypatch):
    factory, _, batch = db
    _, stock, first = seed_stock(factory, batch, count=1)
    with factory() as session:
        inputs = session.get(CalculationInputSnapshot, first).payload
        selection = inputs["projection_selection_inputs"]
        cutoff = date(2026, 10, 28)

        def preventive(quantity):
            now = datetime.now(UTC)
            run = CalculationRun(
                batch_id=batch,
                calculation_type="preventive_status",
                status="published",
                rules_version="qa",
                operations_cutoff_at=now,
                published_at=now,
            )
            session.add(run)
            session.flush()
            session.add(
                CalculationInputSnapshot(
                    calculation_run_id=run.id,
                    signature="qa",
                    payload=inputs,
                )
            )
            for kind, identity in (("historical-demand-ready", ""), ("historical-demand-row", "0")):
                original = session.get(PublishedQueryData, (first, kind, identity))
                payload = (
                    original.payload
                    if not identity
                    else {
                        **original.payload,
                        "total_quantity": quantity,
                    }
                )
                session.add(
                    PublishedQueryData(
                        calculation_run_id=run.id,
                        kind=kind,
                        identity=identity,
                        payload=payload,
                    )
                )
            publish_coverage_inputs(session, run, cutoff, selection)
            session.flush()
            return run.id

        publish_coverage_inputs(session, session.get(CalculationRun, first), cutoff, selection)
        a = prepare_stock(session, stock, first)
        second = preventive("10")
        with monkeypatch.context() as patch:

            def unexpected(*args, **kwargs):
                raise AssertionError("equivalent coverage recalculated")

            patch.setattr("allin_worker.stock.build_scope", unexpected)
            b = prepare_stock(session, stock, second)
        third = preventive("5")
        c = prepare_stock(session, stock, third)
        assert stock_origin(session, b) == a
        assert stock_origin(session, c) == c
        assert prepare_stock(session, stock, second) == b
        session.commit()

    def products(identity):
        response = request("GET", "/stock/productos", params={"calculation_id": str(identity)})
        assert response.status_code == 200
        return response.json()

    previous, equivalent, changed = map(products, (a, b, c))
    assert previous["items"] == equivalent["items"]
    assert previous["items"][0]["state"] == "shortage"
    assert changed["items"][0]["state"] == "covered"
    assert previous["preventive_calculation_id"] == str(first)
    assert equivalent["preventive_calculation_id"] == str(second)


def test_shared_review_preserves_scope_filters_and_pagination(db):
    factory, _, batch = db
    identity, _, _ = seed_stock(factory, batch, count=2, unresolved=True)

    def review(**params):
        response = request(
            "GET", "/stock/por-revisar", params={"calculation_id": str(identity), **params}
        )
        assert response.status_code == 200
        return response.json()

    all_rows = review()
    local = review(warehouse="A", sector="1")
    assert all_rows["total"] == local["total"] == 2
    assert [row["reason_code"] for row in local["items"]] == ["unresolved", "partial"]
    assert review(warehouse="A", offset=1, limit=1)["items"] == local["items"][1:]
    assert review(warehouse="A", reason="unresolved")["items"] == local["items"][:1]
    assert review(site="__none__")["items"] == local["items"]
    assert (
        review(warehouse="A", reason="unresolved", query="Prod*000")["items"] == local["items"][:1]
    )
    assert review(warehouse="A", sector="INEXISTENTE")["total"] == 0
    assert review(warehouse="INEXISTENTE")["total"] == 0
    assert review(horizon=30)["total"] == 0
    with factory.begin() as s:
        shared = s.scalars(
            select(PublishedQueryData).where(
                PublishedQueryData.calculation_run_id == identity,
                PublishedQueryData.kind == "stock-review-global",
            )
        ).all()
        assert len(shared) == 1
        shared[0].identity = "090|900000000"
    # Global evidence precedes location-specific evidence even with a later identity.
    assert review(warehouse="A", sector="1")["items"] == local["items"]


def test_prepared_pagination_filters_global_totals_and_exact_scope(db):
    factory, _, batch = db
    identity, _, _ = seed_stock(factory, batch)
    p = {"calculation_id": str(identity)}
    response = request("GET", "/stock/productos", params=p)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 60 and len(body["items"]) == 50
    assert Decimal(body["items"][0]["shortage"]) == 4
    assert (
        request("GET", "/stock/productos", params={**p, "offset": 50}).json()["items"][0]["code"]
        == "P050.N"
    )
    assert request("GET", "/stock/resumen", params=p).json()["shortage"] == 60
    freshness = request("GET", "/preventivos/publicaciones/cobertura", params=p).json()
    assert freshness["calculation_id"] == str(identity)
    assert freshness["demand_cutoff"] == "2026-10-28" and freshness["stock_captured_at"]
    assert freshness["stock_scope"] == {"kind": "all"}
    filtered = request("GET", "/stock/productos", params={**p, "component_scope": '["C",""]'})
    assert filtered.json()["total"] == 1
    assert request("GET", "/stock/productos", params={**p, "query": "P*059"}).json()["total"] == 1
    assert request("GET", "/stock/productos", params={**p, "horizon": 30}).json()["total"] == 0
    assert (
        request(
            "GET",
            "/stock/detalle/necesidades",
            params={**p, "code": "P000.N", "unit": "UN", "query_padron": "8*5"},
        ).json()["total"]
        == 1
    )


def test_stock_order_and_totals_use_all_published_states(db):
    factory, _, batch = db
    identity, _, _ = seed_stock(factory, batch, count=1)
    scope = stock_scope_key("", "")
    rows = (
        ("P000.N", "Zulu", "shortage"),
        ("P001.N", "Sierra", "review"),
        ("P002.N", "Lima", "unknown"),
        ("P003.N", "Alfa", "covered"),
    )
    with factory.begin() as session:
        for number, (code, description, state) in enumerate(rows):
            session.merge(
                PublishedQueryData(
                    calculation_run_id=identity,
                    kind="stock-product",
                    identity=f"090|{scope}|{number:09}",
                    payload={"code": code, "description": description, "state": state},
                )
            )

    params = {"calculation_id": str(identity)}
    path = "/stock/productos"
    expected = [state for _, _, state in rows]
    for filters, states in (
        ({}, expected),
        ({"sort": "code"}, expected),
        ({"sort": "description"}, expected[::-1]),
        ({"state": "review"}, ["review"]),
    ):
        result = request("GET", path, params={**params, **filters})
        assert result.status_code == 200, result.text
        assert result.json()["offset"] == 0
        assert [row["state"] for row in result.json()["items"]] == states

    for filters, count in (({}, 4), ({"query": "*inexistente*"}, 0)):
        summary = request("GET", "/stock/resumen", params={**params, **filters}).json()
        assert summary["products"] == count
        assert [summary[state] for state in expected] == [count // 4] * 4

    for path, extra in (
        ("/stock/productos", {}),
        ("/stock/por-revisar", {}),
        ("/stock/detalle/posiciones", {"code": "P000.N"}),
        ("/stock/detalle/necesidades", {"code": "P000.N", "unit": "UN"}),
    ):
        first_page = request("GET", path, params={**params, **extra})
        assert first_page.status_code == 200, first_page.text
        assert first_page.json()["offset"] == 0
        for pagination in ({"offset": 0}, {"offset": -1}, {"limit": 0}):
            result = request("GET", path, params={**params, **extra, **pagination})
            assert result.status_code == (200 if pagination == {"offset": 0} else 422), result.text
            if result.status_code == 200:
                assert result.json()["offset"] == 0


def test_stock_options_show_latest_stock_job_and_keep_the_selected_publication(db):
    factory, _, batch = db
    path = "/stock/opciones"
    assert request("GET", path).json()["status"] == "no_stock"
    first, _, _ = seed_stock(factory, batch, count=1)
    latest, _, _ = seed_stock(factory, batch, count=2)
    without_job = request("GET", path).json()
    assert without_job["status"] == "pending"
    assert without_job["job_id"] is None
    assert without_job["calculation_id"] == str(latest)
    assert without_job["latest_calculation_id"] == str(latest)

    now = datetime.now(UTC)
    actor, failed = uuid4(), uuid4()
    with factory.begin() as session:
        session.add(Actor(id=actor, display_name="QA opciones Stock"))
        for identity, kind, status, age in (
            (uuid4(), "stock_coverage", "completed", 2),
            (failed, "stock_coverage", "failed", 1),
            (uuid4(), "preventive_status", "completed", 0),
        ):
            session.add(
                RecalculationJob(
                    id=identity,
                    batch_id=batch,
                    requested_by=actor,
                    job_type=kind,
                    status=status,
                    requested_at=now - timedelta(minutes=age),
                )
            )

    current = request("GET", path, params={"calculation_id": str(first)}).json()
    assert current["calculation_id"] == str(first)
    assert current["latest_calculation_id"] == str(latest)
    assert current["job_id"] == str(failed)
    assert current["status"] == "failed"
    assert current["error"] == "No se pudo preparar la cobertura. Revisa la actualización."


def test_stock_publication_is_fixed_and_validates_without_fallback(db):
    factory, _, batch = db
    a, _, _ = seed_stock(factory, batch, 2)
    b, _, _ = seed_stock(factory, batch, 3)
    assert a != b
    assert (
        request("GET", "/stock/productos", params={"calculation_id": str(a)}).json()["total"] == 2
    )
    for identity, status in (("invalid", 422), (str(uuid4()), 404)):
        assert (
            request("GET", "/stock/opciones", params={"calculation_id": identity}).status_code
            == status
        )
    assert (
        request(
            "GET", "/stock/productos", params={"calculation_id": str(a), "component_scope": '["C"]'}
        ).status_code
        == 422
    )
    assert (
        request(
            "GET", "/stock/productos", params={"calculation_id": str(a), "horizon": 15}
        ).status_code
        == 422
    )
    assert (
        request(
            "GET", "/stock/productos", params={"calculation_id": str(a), "sector": "1"}
        ).status_code
        == 422
    )


def test_stock_component_identity_requires_two_exact_strings(db):
    factory, _, batch = db
    identity, _, _ = seed_stock(factory, batch, count=2)
    path = "/stock/productos"
    params = {"calculation_id": str(identity)}
    for identity_scope, expected in (
        (["C", ""], ["P000.N"]),
        (["C", "M"], ["P001.N"]),
        (["c", ""], []),
        (["C" * 300, "M" * 300], []),
    ):
        response = request(
            "GET", path, params={**params, "component_scope": json.dumps(identity_scope)}
        )
        assert response.status_code == 200, response.text
        assert [row["code"] for row in response.json()["items"]] == expected
    for invalid in (
        "no es json",
        json.dumps({"C": "", "M": ""}),
        json.dumps(["C"]),
        json.dumps(["C", "", "M"]),
        json.dumps(["C", 1]),
        json.dumps(["C" * 301, ""]),
    ):
        response = request("GET", path, params={**params, "component_scope": invalid})
        assert response.status_code == 422, response.text


def test_stock_positions_keep_exact_location_and_pagination(db):
    factory, _, batch = db
    identity, _, _ = seed_stock(factory, batch, 2)
    params = {"calculation_id": str(identity), "code": "P000.N", "limit": 1}
    route = "/stock/detalle/posiciones"
    for scope in ({}, {"warehouse": "A", "sector": "1"}, {"site": "__none__"}):
        response = request("GET", route, params={**params, **scope})
        assert response.status_code == 200, response.text
        positions = response.json()
        assert positions["total"] == 1
        assert [(row["code"], row["warehouse"], row["sector"]) for row in positions["items"]] == [
            ("P000.N", "A", "1")
        ]
    for scope in ({"offset": 1}, {"warehouse": "A", "sector": "2"}, {"code": "P000"}):
        response = request("GET", route, params={**params, **scope})
        assert response.status_code == 200, response.text
        assert response.json()["items"] == []


def test_stock_detail_preserves_publication_location_and_horizon_without_list_filters(db):
    factory, _, batch = db
    identity, _, _ = seed_stock(factory, batch, count=2)
    with factory.begin() as session:
        session.add(
            PublishedQueryData(
                calculation_run_id=stock_origin(session, identity),
                kind="stock-inventory",
                identity=f"090|{stock_scope_key('A', '1')}|fallback",
                payload={
                    "code": "FALLBACK.N",
                    "unit": "UN",
                    "description": "Sólo inventario",
                    "condition": "Nuevo",
                    "has_demand": False,
                    "recent_movement": True,
                },
            )
        )
    params = {
        "calculation_id": str(identity),
        "unit": "UN",
        "warehouse": "A",
        "sector": "1",
        "query": "SIN COINCIDENCIA",
        "component_scope": '["AJENO","OTRO"]',
        "state": "covered",
        "condition": "Usado",
        "demand": "yes",
        "no_recent": "true",
    }
    for code in ("P000.N", "FALLBACK.N"):
        response = request("GET", "/stock/detalle", params={**params, "code": code})
        assert response.status_code == 200, response.text
        assert response.json()["calculation_id"] == str(identity)
        assert response.json()["item"]["code"] == code
        assert response.json()["item"]["unit"] == "UN"
    for code, unmatched in (
        ("P000.N", {"unit": "KG"}),
        ("P000.N", {"sector": "2"}),
        ("FALLBACK.N", {"horizon": 60}),
    ):
        response = request("GET", "/stock/detalle", params={**params, "code": code, **unmatched})
        assert response.status_code == 404, response.text


def test_stock_alternatives_match_product_unit_location_and_paging(db):
    factory, _, batch = db
    identity, _, _ = seed_stock(factory, batch, count=2)
    with factory.begin() as session:
        origin = stock_origin(session, identity)
        for position, (target, unit, warehouse, horizon) in enumerate(
            [
                ("P000.N", "UN", "A", 90),
                ("P000.N", "UN", "A", 90),
                ("P001.N", "UN", "A", 90),
                ("P000.N", "KG", "A", 90),
                ("P000.N", "UN", "B", 90),
                ("P000.N", "UN", "A", 60),
            ]
        ):
            session.add(
                PublishedQueryData(
                    calculation_run_id=origin,
                    kind="stock-alternative",
                    identity=f"{horizon:03}|{stock_scope_key(warehouse, '')}|{position:09}",
                    payload={
                        "target_code": target,
                        "target_unit": unit,
                        "code": f"ALT-{position}",
                        "unit": unit,
                        "description": "Alternativa preparada",
                        "condition": "Nuevo",
                        "stock": "6",
                        "compatible_buses": ["805"],
                    },
                )
            )
    path = "/stock/detalle/alternativas"
    params = {
        "calculation_id": str(identity),
        "warehouse": "A",
        "code": "P000.N",
        "unit": "UN",
        "query": "FILTRO AJENO",
        "component_scope": '["OTRO","MOTOR"]',
    }
    response = request("GET", path, params=params)
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 2
    assert response.json()["offset"] == 0
    assert [item["code"] for item in response.json()["items"]] == ["ALT-0", "ALT-1"]
    response = request("GET", path, params={**params, "offset": 1, "limit": 1})
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 2
    assert [item["code"] for item in response.json()["items"]] == ["ALT-1"]
    for outside in ({"offset": -1}, {"limit": 0}):
        assert request("GET", path, params={**params, **outside}).status_code == 422
    response = request("GET", path, params={**params, "offset": 0, "limit": 1})
    assert response.status_code == 200, response.text
    assert [item["code"] for item in response.json()["items"]] == ["ALT-0"]


def test_inventory_combines_condition_demand_and_recent_movement_filters(db):
    factory, _, batch = db
    identity, _, _ = seed_stock(factory, batch, count=3)
    with factory.begin() as session:
        rows = session.scalars(
            select(PublishedQueryData).where(
                PublishedQueryData.kind == "stock-inventory",
                PublishedQueryData.identity.like("090|%"),
            )
        ).all()
        assert {row.payload["code"] for row in rows} == {"P000.N", "P001.N", "P002.N"}
        for row in rows:
            code = row.payload["code"]
            row.payload = {
                **row.payload,
                "condition": "Usado" if code == "P002.N" else "Nuevo",
                "has_demand": code != "P001.N",
                "recent_movement": code == "P001.N",
            }

    def observed(**filters):
        response = request(
            "GET",
            "/stock/productos",
            params={"calculation_id": str(identity), "view": "inventory", **filters},
        )
        assert response.status_code == 200, response.text
        return [row["code"] for row in response.json()["items"]]

    assert observed(condition="Nuevo", demand="yes", no_recent=True) == ["P000.N"]
    assert observed(condition="Nuevo", demand="no") == ["P001.N"]
    assert observed(condition="Nuevo", demand="no", no_recent=True) == []
    assert observed(condition="Usado", demand="yes") == ["P002.N"]


def test_worker_resolves_reused_historical_product_and_failure_does_not_publish(db):
    factory, _, batch = db
    a, stock, origin = seed_stock(factory, batch, 1)
    with factory() as s:
        old = s.get(CalculationRun, origin)
        newer = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=old.operations_cutoff_at,
            published_at=datetime.now(UTC),
        )
        s.add(newer)
        s.flush()
        original = s.get(CalculationInputSnapshot, origin)
        s.add(
            CalculationInputSnapshot(
                calculation_run_id=newer.id, signature="other", payload=original.payload
            )
        )
        s.add(
            CalculationProductReference(
                calculation_run_id=newer.id,
                product="historical_demand",
                source_run_id=origin,
                signature="same",
            )
        )
        s.flush()
        b = prepare_stock(s, stock, newer.id)
        s.commit()
    assert (
        Decimal(
            request("GET", "/stock/productos", params={"calculation_id": str(b)}).json()["items"][
                0
            ]["shortage"]
        )
        == 4
    )
    with factory() as s:
        assert (
            s.scalar(select(CalculationRun).where(CalculationRun.id == UUID(str(a)))).status
            == "published"
        )


def test_preparation_recovery_is_idempotent_and_readers_do_not_write_or_scan_sources(db):
    factory, _, batch = db
    identity, stock, preventive = seed_stock(factory, batch, 2)
    with factory() as s:
        assert prepare_stock(s, stock, preventive) == identity
    engine = factory.kw["bind"]
    sql = []

    def capture(_connection, _cursor, statement, _parameters, _context, _many):
        sql.append(statement.lower())

    event.listen(engine, "before_cursor_execute", capture)
    try:
        p = {"calculation_id": str(identity)}
        for path in ("/productos", "/resumen", "/por-revisar"):
            assert request("GET", "/stock" + path, params=p).status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert not any(q.lstrip().startswith(("insert", "update", "delete")) for q in sql)
    assert not any("import_source_rows" in q or "stock_rows" in q for q in sql)


def test_fixed_pair_queue_retry_and_worker_recovery(db, monkeypatch, capsys):
    factory, url, batch = db
    identity, stock, preventive = seed_stock(factory, batch, 1)
    with factory() as session:
        session.add(Actor(id=uuid4(), display_name="Stock QA"))
        session.flush()
        job = enqueue_stock(session, stock_id=stock)
        session.flush()
        assert job.target_mode == "pinned"
        assert job.trigger_entity_id == f"{stock}:{preventive}"
        assert enqueue_stock(session, stock_id=stock) is None
        job.status = "failed"
        job_id = job.id
        session.commit()
    response = request("POST", "/stock/reintentar", params={"job_id": str(job_id)})
    assert response.status_code == 200, response.text
    monkeypatch.setattr(sys, "argv", ["allin-worker", "run-next"])
    monkeypatch.setattr(worker, "get_worker_settings", lambda: SimpleNamespace(database_url=url))
    worker.main()
    result = json.loads(capsys.readouterr().out)
    assert result["calculation_run_id"] == str(identity)
    assert result["status"] in {"published", "reused"}
    with factory() as session:
        job = session.get(RecalculationJob, job_id)
        assert job.status == "completed" and job.calculation_run_id == identity


def test_stock_retry_preserves_noneligible_jobs_and_audits_a_single_retry(db):
    factory, _, batch = db
    actor, failed, completed, other = [uuid4() for _ in range(4)]
    now = datetime.now(UTC)
    with factory.begin() as session:
        session.add(Actor(id=actor, display_name="QA reintento"))
        for identity, kind, status in (
            (failed, "stock_coverage", "failed"),
            (completed, "stock_coverage", "completed"),
            (other, "preventive_status", "failed"),
        ):
            session.add(
                RecalculationJob(
                    id=identity,
                    batch_id=batch,
                    requested_by=actor,
                    job_type=kind,
                    status=status,
                    started_at=now,
                    completed_at=now,
                    error_message="Mensaje anterior",
                )
            )
    path = "/stock/reintentar"
    for identity in (uuid4(), completed, other):
        assert request("POST", path, params={"job_id": str(identity)}).status_code == 409
    response = request("POST", path, params={"job_id": str(failed)})
    assert response.status_code == 200, response.text
    assert response.json() == {"status": "pending"}
    assert request("POST", path, params={"job_id": str(failed)}).status_code == 409
    with factory() as session:
        retry = session.get(RecalculationJob, failed)
        assert (retry.status, retry.started_at, retry.completed_at, retry.error_message) == (
            "pending",
            None,
            None,
            None,
        )
        assert session.get(RecalculationJob, completed).status == "completed"
        assert session.get(RecalculationJob, other).status == "failed"
        events = session.scalars(select(AuditEvent)).all()
        assert [(event.entity_type, event.entity_id, event.action) for event in events] == [
            ("stock_preparation", str(failed), "retry_requested")
        ]
