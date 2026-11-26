from decimal import Decimal

import pytest
from allin_persistence import DerivedAnalysisMovement
from allin_persistence.models import DerivedAnalysisSite
from allin_persistence.performance_models import PublishedQueryData
from sqlalchemy import select
from test_analysis_outputs import seed
from test_compatibility_api import db as db
from test_compatibility_api import request


def test_site_or_filters_amounts_without_multiplying_parent_rows(db):
    factory, _, batch = db
    run = seed(factory, batch, 3)
    with factory() as session:
        row = session.scalar(select(DerivedAnalysisMovement).order_by(DerivedAnalysisMovement.id))
        row.quantity, row.estimated_cost = 10, 100
        row.system = "MOTOR"
        session.add(
            PublishedQueryData(
                calculation_run_id=run,
                kind="sites-ready",
                identity="",
                payload={
                    "sites_available": True,
                    "sites": [
                        {"value": "COGORNO", "label": "COGORNO"},
                        {"value": "BERLIN", "label": "BERLIN"},
                    ],
                },
            )
        )
        for site, qty in (("COGORNO", 6), ("BERLIN", 4)):
            session.add(
                DerivedAnalysisSite(
                    calculation_run_id=run,
                    movement_id=row.id,
                    site=site,
                    quantity=qty,
                    estimated_cost=qty * 10,
                    movement_count=1,
                    source_rows=[],
                )
            )
        session.commit()
    p = {"calculation_id": str(run), "site": ["COGORNO"]}
    response = request("GET", "/analisis/movimientos", params=p)
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["quantity"] == 6
    detail = request(
        "GET",
        "/analisis/movimientos/" + str(response.json()["items"][0]["id"]),
        params={"calculation_id": str(run)},
    ).json()["item"]
    assert set(detail["sites"]) == {"BERLIN", "COGORNO"}
    assert len(detail["site_attributions"]) == 2
    assert sum(Decimal(a["quantity"]) for a in detail["site_attributions"]) == 10
    summary = request("GET", "/analisis/panel/resumen", params=p)
    assert summary.status_code == 200, summary.text
    assert Decimal(str(summary.json()["kpis"]["estimated_cost"])) == 60
    component = request(
        "GET", "/analisis/componentes", params={**p, "component": "FILTRO", "system": "MOTOR"}
    )
    assert component.status_code == 200, component.text
    assert component.json()["kpis"]["estimated_cost"] == 60
    general = request("GET", "/analisis/general", params=p)
    assert general.status_code == 200, general.text
    assert general.json()["kpis"]["estimated_cost"] == 60
    combined = request(
        "GET", "/analisis/panel/resumen", params={**p, "site": ["COGORNO", "BERLIN"]}
    ).json()
    assert combined["kpis"]["outputs"] == 1
    assert combined["kpis"]["estimated_cost"] == 100
    from datetime import UTC, datetime

    from allin_persistence import CalculationRun
    from allin_persistence.performance_models import CalculationProductReference
    from allin_persistence.sites import prepare_sites

    with factory() as session:
        b = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(b)
        session.flush()
        session.add(
            CalculationProductReference(
                calculation_run_id=b.id, product="analysis", source_run_id=run, signature="same"
            )
        )
        session.flush()
        prepare_sites(session, b, [])
        b_id = b.id
        session.commit()
    assert (
        request("GET", "/analisis/panel/resumen", params={**p, "calculation_id": str(b_id)}).json()[
            "kpis"
        ]
        == summary.json()["kpis"]
    )
    assert request("GET", "/analisis/panel/resumen", params=p).json() == summary.json()
    assert (
        request("GET", "/analisis/movimientos", params={**p, "site": ["NO EXISTE"]}).json()["total"]
        == 0
    )


def test_old_publication_does_not_fall_back_or_claim_missing_site(db):
    factory, _, batch = db
    run = seed(factory, batch, 2)
    p = {"calculation_id": str(run)}
    assert request("GET", "/analisis/movimientos", params=p).json()["total"] == 2
    options = request("GET", "/analisis/panel/opciones", params=p).json()
    assert options["sites_available"] is False
    assert (
        request("GET", "/analisis/panel/resumen", params={**p, "site": ["COGORNO"]}).status_code
        == 409
    )


def test_worker_publication_keeps_mixed_cases_and_interval_boundaries(db, monkeypatch):
    from dataclasses import fields
    from datetime import date

    from allin_core.analysis import AnalysisMovement
    from allin_core.repeated_outputs import build_repeated_output_cases
    from allin_persistence import (
        CalculationRun,
        DerivedHistoricalLifeInterval,
        DerivedRepeatedOutputCase,
        sites,
    )
    from allin_worker.calculate_preventivos import _repeated_case_row

    factory, _, batch = db
    run_id = seed(factory, batch, 2)
    with factory() as session:
        rows = list(
            session.scalars(select(DerivedAnalysisMovement).order_by(DerivedAnalysisMovement.id))
        )
        movements = []
        for i, row in enumerate(rows):
            row.padron, row.component, row.system, row.code = "888", "FILTRO", "MOTOR", "A.N"
            row.movement_date = date(2026, 10, i + 1)
            row.quantity, row.odometer_km, row.frequency_km = 1, 1000 * (i + 1), 10000
            data = {
                f.name: getattr(row, f.name)
                for f in fields(AnalysisMovement)
                if f.name != "site_slices"
            }
            for key, value in data.items():
                if isinstance(value, Decimal):
                    data[key] = float(value)
            movements.append(
                AnalysisMovement(
                    **data,
                    site_slices=(
                        {
                            "site": "COGORNO" if i == 0 else "BERLIN",
                            "quantity": "1",
                            "movement_count": 1,
                            "estimated_cost": None,
                            "source_rows": [{"row": i + 2}],
                        },
                    ),
                )
            )
        for case in build_repeated_output_cases(movements):
            session.add(DerivedRepeatedOutputCase(**_repeated_case_row(case, run_id, batch)))
        session.add(
            DerivedHistoricalLifeInterval(
                calculation_run_id=run_id,
                batch_id=batch,
                component="FILTRO",
                system="MOTOR",
                padron="888",
                family="QA",
                code="A.N",
                condition="NUEVO",
                start_date=rows[0].movement_date,
                end_date=rows[1].movement_date,
                start_km=1000,
                end_km=2000,
                distance_km=1000,
                valid=True,
                issue="",
                evidence={
                    "start_work_order": rows[0].work_order,
                    "end_work_order": rows[1].work_order,
                    "start_codes": ["A.N"],
                    "end_codes": ["A.N"],
                    "start_description": "A",
                    "end_description": "B",
                    "event_resolution": "Codigo unico",
                },
            )
        )
        # Force the boundary with two evidence records and a deterministic clock.
        monkeypatch.setattr(sites, "ATTRIBUTION_BATCH", 1)
        ticks = iter([100.000, 100.003, 100.005, 100.006, 100.007, 100.010, 100.012, 100.020])
        monkeypatch.setattr(sites, "perf_counter", lambda: next(ticks))
        stored_batches = []
        attribution_batches = []
        execute = session.execute

        def record_batches(statement, params=None, **options):
            if isinstance(params, list) and params:
                first = params[0]
                if first.get("kind") == "site-evidence":
                    stored_batches.append(len(params))
                elif "movement_id" in first:
                    attribution_batches.append(len(params))
            return execute(statement, params, **options)

        monkeypatch.setattr(session, "execute", record_batches)
        metrics = sites.prepare_sites(session, session.get(CalculationRun, run_id), movements)
        assert stored_batches == [1, 1]
        assert attribution_batches == [1, 1]
        assert metrics["rebuilt_evidence"] == 2
        assert metrics["reused_domains"] == 0
        assert metrics["status"] == "calculated"
        assert metrics["match_and_copy_evidence_ms"] == pytest.approx(3)
        assert metrics["write_evidence_ms"] == pytest.approx(3)
        assert metrics["prepare_evidence_ms"] == pytest.approx(12)
        session.commit()
    p = {"calculation_id": str(run_id), "site": ["COGORNO"]}
    response = request("GET", "/analisis/salidas-repetidas", params=p)
    assert response.status_code == 200, response.text
    assert response.json()["total"] > 0
    for case in response.json()["items"]:
        assert set(case["sites"]) == {"BERLIN", "COGORNO"}
        assert len(case["events"]) == 2
    history = request(
        "GET",
        "/analisis/vida-historica/intervalos",
        params={**p, "component": "FILTRO", "system": "MOTOR"},
    )
    assert history.status_code == 200, history.text
    item = history.json()["items"][0]
    assert item["distance_km"] == 1000 and item["valid"]
    assert item["start_sites"] == ["COGORNO"] and item["end_sites"] == ["BERLIN"]
    combined = request(
        "GET",
        "/analisis/vida-historica/intervalos",
        params={**p, "site": ["COGORNO", "BERLIN"], "component": "FILTRO", "system": "MOTOR"},
    ).json()
    assert combined["total"] == 1


def test_stock_site_uses_frozen_pool_against_unchanged_global_demand(db):
    from test_stock_view import seed_stock

    factory, _, batch = db
    run, _, _ = seed_stock(factory, batch, 2)
    p = {"calculation_id": str(run), "site": "COGORNO"}
    # The fixture inventory is in unmapped depot A. A complete capture confirms zero in D001.
    coverage = request("GET", "/stock/productos", params=p)
    assert coverage.status_code == 200, coverage.text
    assert coverage.json()["total"] == 2
    assert all(row["stock"] == "0" and row["prepare"] == "10" for row in coverage.json()["items"])
    unassigned = request("GET", "/stock/productos", params={**p, "site": "__none__"}).json()
    assert all(
        Decimal(row["stock"]) == 6 and Decimal(row["shortage"]) == 4 for row in unassigned["items"]
    ), [(r.get("stock"), r.get("shortage"), r.get("prepare")) for r in unassigned["items"]]
    assert request("GET", "/stock/productos", params={**p, "warehouse": "A"}).status_code == 422
    options = request("GET", "/stock/opciones", params={"calculation_id": str(run)}).json()
    assert options["warehouse_sites"]["COGORNO"] == ["D001"]


def test_liquid_site_selects_whole_windows_without_changing_peer_values(db):
    from allin_persistence.liquid_models import LiquidOutputEvidence
    from test_liquid_consumption_api import KEY, PREFIX, liquid_id, setup

    factory, _, batch = db
    run = setup(factory, batch)
    p = {"calculation_id": str(run), "liquid_id": liquid_id(KEY), "date_to": "2026-10-28"}
    original = request("GET", PREFIX + "/ranking", params=p).json()
    with factory() as session:
        session.add(
            PublishedQueryData(
                calculation_run_id=run,
                kind="sites-ready",
                identity="",
                payload={
                    "sites_available": True,
                    "sites": [{"value": "COGORNO", "label": "COGORNO"}],
                },
            )
        )
        for row in session.scalars(select(LiquidOutputEvidence)):
            row.payload = {**row.payload, "site": "COGORNO"}
        session.commit()
    response = request("GET", PREFIX + "/ranking", params={**p, "site": ["COGORNO"]})
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 1
    selected = response.json()["items"][0]
    before = next(row for row in original["items"] if row["padron"] == selected["padron"])
    for key in (
        "quantity",
        "distance_km",
        "rate_per_15000_km",
        "family_rate",
        "fleet_rate",
        "rank",
    ):
        assert before[key] == selected[key]
    assert (
        request("GET", PREFIX + "/ranking", params={**p, "site": ["BERLIN"]}).json()["items"] == []
    )
