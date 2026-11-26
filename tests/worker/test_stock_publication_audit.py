from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from allin_core.sites import MISSING_SITE, SITE_WAREHOUSES, site_options
from allin_persistence import CalculationRun
from allin_persistence.office_models import SourceCapture, StockSnapshot
from allin_persistence.performance_models import CalculationInputSnapshot, PublishedQueryData
from allin_persistence.stock import stock_scope_key
from allin_worker import stock
from sqlalchemy import event, func, select
from test_compatibility_api import db as db
from test_stock_view import seed_stock


def test_stock_publishes_supplemental_needs_at_each_cutoff_and_keeps_known_costs(db):
    factory, _, batch = db
    _, snapshot_id, preventive_id = seed_stock(factory, batch, count=0)
    cutoff = date(2026, 10, 28)
    with factory.begin() as session:
        source = session.get(CalculationInputSnapshot, preventive_id)
        snapshot = session.get(StockSnapshot, snapshot_id)
        snapshot.captured_at = datetime(2026, 10, 29, 2, 30)
        capture = session.get(SourceCapture, snapshot.capture_id)
        capture.manifest = {"evidence": {"scope": {"kind": "partial", "warehouse": "QA-EMPTY"}}}
        for identity, offset, quantity, cost in (
            ("AT-LIMIT", 30, 4, 12),
            ("DUPLICATE", 30, 2, 18),
            ("NO-PRICE", 60, 3, None),
            ("ZERO", 90, 0, 9),
            ("AFTER", 91, 7, 70),
        ):
            session.add(
                PublishedQueryData(
                    calculation_run_id=preventive_id,
                    kind="projection-need",
                    identity=identity,
                    payload={
                        "need_id": identity,
                        "projected_date": (cutoff + timedelta(days=offset)).isoformat(),
                        "code": identity,
                        "component": "FILTRO",
                        "system": "MOTOR",
                        "unit": "UN",
                        "family": "PROYECTADA",
                        "padron": "1",
                        "quantity": quantity,
                        "estimated_cost": cost,
                    },
                )
            )
        session.add(
            PublishedQueryData(
                calculation_run_id=preventive_id,
                kind="historical-demand-row",
                identity="qa",
                payload={
                    "kind": "need",
                    "horizon": 30,
                    "code": "HISTORICAL",
                    "unit": "UN",
                    "total_quantity": "2",
                    "additional_quantity": "1",
                    "family": "HISTÓRICA",
                    "preventive_needs": ["DUPLICATE"],
                },
            )
        )
        session.flush()
        stock.publish_coverage_inputs(
            session,
            session.get(CalculationRun, preventive_id),
            cutoff,
            source.payload["projection_selection_inputs"],
        )
        session.flush()
        identity = stock.prepare_stock(session, snapshot_id, preventive_id)
        rows = list(
            session.scalars(
                select(PublishedQueryData)
                .where(
                    PublishedQueryData.calculation_run_id == identity,
                    PublishedQueryData.kind == "stock-need",
                )
                .order_by(PublishedQueryData.identity)
            )
        )
        by_horizon = {
            horizon: {
                row.payload["code"]: row.payload
                for row in rows
                if row.identity.startswith(f"{horizon:03}|")
            }
            for horizon in (30, 60, 90)
        }
        assert set(by_horizon[30]) == {"HISTORICAL", "AT-LIMIT"}
        assert set(by_horizon[60]) == {"AT-LIMIT", "DUPLICATE", "NO-PRICE"}
        assert set(by_horizon[90]) == {"AT-LIMIT", "DUPLICATE", "NO-PRICE", "ZERO"}
        assert rows[0].identity == "030|000000000"
        exact = by_horizon[30]["AT-LIMIT"]
        assert exact["additional_quantity"] is None and exact["total_quantity"] == 4
        assert Decimal(exact["unit_price"]) == 3
        assert by_horizon[60]["NO-PRICE"]["unit_price"] is None
        assert by_horizon[90]["ZERO"]["unit_price"] is None
        ready = session.get(PublishedQueryData, (identity, "stock-ready", "")).payload
        assert ready["different_dates"] is False
        assert ready["warehouses"] == ["QA-EMPTY"]
        assert ready["families"] == ["HISTÓRICA", "PROYECTADA"]
        sites = {site["value"]: site["label"] for site in ready["sites"]}
        expected_sites = {site["value"]: site["label"] for site in site_options(SITE_WAREHOUSES)}
        assert sites == {**expected_sites, MISSING_SITE: "Sin sede asignada"}


def test_stock_publishes_cost_when_historical_and_supplemental_prices_are_equal(db):
    factory, _, batch = db
    _, snapshot_id, preventive_id = seed_stock(factory, batch, count=0)
    cutoff = date(2026, 10, 28)
    with factory.begin() as session:
        source = session.get(CalculationInputSnapshot, preventive_id)
        identity = {"code": "P.N", "unit": "UN", "component": "FILTRO", "system": "MOTOR"}
        session.add_all(
            [
                PublishedQueryData(
                    calculation_run_id=preventive_id,
                    kind="historical-demand-row",
                    identity="historial",
                    payload={
                        **identity,
                        "kind": "need",
                        "horizon": 30,
                        "total_quantity": "2",
                        "additional_quantity": "1",
                        "unit_price": "50",
                        "preventive_needs": [],
                    },
                ),
                PublishedQueryData(
                    calculation_run_id=preventive_id,
                    kind="projection-need",
                    identity="suplementaria",
                    payload={
                        **identity,
                        "need_id": "suplementaria",
                        "quantity": 3,
                        "estimated_cost": 150,
                        "projected_date": cutoff.isoformat(),
                    },
                ),
            ]
        )
        session.flush()
        stock.publish_coverage_inputs(
            session,
            session.get(CalculationRun, preventive_id),
            cutoff,
            source.payload["projection_selection_inputs"],
        )
        session.flush()
        run = stock.prepare_stock(session, snapshot_id, preventive_id)
        prefix = f"030|{stock_scope_key('', '')}|"
        product = (
            session.scalars(
                select(PublishedQueryData).where(
                    PublishedQueryData.calculation_run_id == run,
                    PublishedQueryData.kind == "stock-product",
                    PublishedQueryData.identity.startswith(prefix),
                )
            )
            .one()
            .payload
        )
        assert product["shortage"] == "5"
        assert product["partial"] is True
        assert product["shortage_cost"] == "250"


def test_stock_metadata_keeps_the_capture_offset_when_converting_to_office_time():
    cutoff = date(2026, 10, 28)
    snapshot = SimpleNamespace(
        id=uuid4(),
        captured_at=datetime(2026, 10, 28, 0, 30, tzinfo=timezone(timedelta(hours=-5))),
        row_count=0,
    )
    inputs = SimpleNamespace(
        capture=SimpleNamespace(manifest={"evidence": {"timezone": "America/Lima"}}),
        cutoff=cutoff,
        scope={"kind": "all"},
        history_ready=False,
        historical=[],
        projection=[],
        positions=[],
    )
    metadata = stock._stock_metadata(snapshot, uuid4(), inputs, {"A": {"1"}, "@site:QA": set()})
    assert metadata["different_dates"] is False
    assert metadata["warehouses"] == ["A"] and metadata["sectors"] == {"A": ["1"]}


def test_stock_writes_in_bounded_batches_and_counts_the_rows_it_published(db):
    factory, _, batch = db
    engine = factory.kw["bind"]
    groups = []

    def observe(_connection, _cursor, statement, parameters, _context, executemany):
        if executemany and statement.startswith("INSERT INTO published_query_data"):
            groups.append(len(parameters))

    event.listen(engine, "before_cursor_execute", observe)
    try:
        identity, _, _ = seed_stock(factory, batch, count=81)
    finally:
        event.remove(engine, "before_cursor_execute", observe)

    assert max(groups) == 500
    with factory() as session:
        run = session.get(CalculationRun, identity)
        materialized = session.scalar(
            select(func.count())
            .select_from(PublishedQueryData)
            .where(PublishedQueryData.calculation_run_id == identity)
        )
        assert run.status == "published" and run.row_count == materialized > 500
        assert session.get(PublishedQueryData, (identity, "stock-position", "000000002"))
        assert session.get(PublishedQueryData, (identity, "stock-ready", ""))


def test_stock_local_review_numbering_follows_the_shared_review_rows(db):
    factory, _, batch = db
    identity, _, _ = seed_stock(factory, batch, count=3, unresolved=True)
    prefix = f"090|{stock_scope_key('A', '1')}|"
    with factory() as session:
        global_review = session.get(
            PublishedQueryData, (identity, "stock-review-global", "090|000000000")
        )
        assert global_review.payload["reason_code"] == "unresolved"
        local = {
            row.identity: row.payload
            for row in session.scalars(
                select(PublishedQueryData).where(
                    PublishedQueryData.calculation_run_id == identity,
                    PublishedQueryData.kind == "stock-review",
                    PublishedQueryData.identity.startswith(prefix, autoescape=True),
                )
            )
        }
        assert set(local) == {prefix + "000000001", prefix + "000000002"}
        assert [local[prefix + f"{index:09}"]["code"] for index in (1, 2)] == ["P001.N", "P002.N"]
        assert all(item["reason_code"] == "partial" for item in local.values())
        coverage = session.get(
            PublishedQueryData, (identity, "stock-product", prefix + "000000000")
        )
        inventory = session.get(
            PublishedQueryData, (identity, "stock-inventory", prefix + "000000000")
        )
        assert coverage.payload["code"] == "P001.N"
        assert inventory.payload["code"] == "P000.N"
