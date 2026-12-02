import asyncio
from datetime import UTC, date, datetime
from uuid import uuid4

import httpx
import pytest
from allin_api.database import get_session
from allin_api.main import app
from allin_contracts.historical_life import HistoricalLifeSummaryRead
from allin_persistence import (
    Base,
    CalculationRun,
    DerivedHistoricalLifeInterval,
    DerivedHistoricalLifeSnapshot,
    ImportBatch,
    ImportedSourceRow,
    build_session_factory,
)
from allin_persistence.performance_models import CalculationProductReference
from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool


@pytest.fixture
def historical_database():
    engine = create_engine(
        "sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    batch_id, run_id = uuid4(), uuid4()
    now = datetime.now(UTC)
    with factory() as session:
        session.add(
            ImportBatch(
                id=batch_id,
                batch_key="QA",
                source_path="private",
                status="published",
                source_created_at=now,
                published_at=now,
                manifest={},
                row_count=0,
            )
        )
        session.flush()
        session.add(
            CalculationRun(
                id=run_id,
                batch_id=batch_id,
                calculation_type="preventive_status",
                rules_version="test",
                status="published",
                published_at=now,
                operations_cutoff_at=now,
            )
        )
        session.flush()
        session.add(
            DerivedHistoricalLifeSnapshot(
                calculation_run_id=run_id,
                batch_id=batch_id,
                component="",
                system="",
                payload={"rules_version": "historical-life-v1", "cutoff_date": "2026-10-01"},
            )
        )
        scopes = [
            HistoricalLifeSummaryRead(
                family=f,
                code=c,
                condition=condition,
                valid_intervals=n,
                median_km=20000 if n >= 4 else None,
                frequency_min_km=40000,
                frequency_max_km=40000,
            ).model_dump()
            for f, c, condition, n in [
                ("", "", "GLOBAL", 9),
                ("", "", "NUEVO", 5),
                ("FAMILIA A", "ALT.N", "NUEVO", 4),
                ("FAMILIA B", "ALT.N", "NUEVO", 1),
                ("FAMILIA A", "", "NUEVO", 4),
                ("", "ALT.N", "NUEVO", 5),
                ("FAMILIA A", "ALT.N", "GLOBAL", 4),
                ("FAMILIA A", "ALT.R", "REPARADO", 2),
                ("FAMILIA A", "SIN-INTERVALOS.N", "NUEVO", 0),
            ]
        ]
        for system in ("ELECTRICO", "OTRO", ""):
            session.add(
                DerivedHistoricalLifeSnapshot(
                    calculation_run_id=run_id,
                    batch_id=batch_id,
                    component="ALTERNADOR",
                    system=system,
                    payload={
                        "minimum_intervals": 4,
                        "summaries": scopes if system != "OTRO" else [],
                    },
                )
            )
        for system, valid in (("ELECTRICO", True), ("ELECTRICO", False), ("", True)):
            session.add(
                DerivedHistoricalLifeInterval(
                    calculation_run_id=run_id,
                    batch_id=batch_id,
                    component="ALTERNADOR",
                    system=system,
                    padron="500",
                    family="FAMILIA A",
                    code="ALT.N",
                    condition="NUEVO",
                    start_date=date(2026, 1, 1),
                    end_date=date(2026, 2, 1),
                    start_km=10000,
                    end_km=30000,
                    distance_km=20000,
                    valid=valid,
                    issue="" if valid else "Revisar datos",
                    evidence={
                        "start_work_order": "OT-1",
                        "end_work_order": "OT-2",
                        "start_codes": ["ALT.N"],
                        "end_codes": ["ALT.R"],
                        "start_description": "ERP",
                        "end_description": "ERP",
                        "event_resolution": "Codigo unico",
                    },
                )
            )
        session.commit()

    def dependency():
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = dependency
    yield factory, run_id, batch_id
    app.dependency_overrides.clear()
    engine.dispose()


def request(path, params=None):
    async def get():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.get(path, params=params)

    return asyncio.run(get())


def test_historical_scope_filters_and_exact_published_summary(historical_database):
    picker = request("/analisis/vida-historica").json()
    assert picker["selection_required"]
    assert len(picker["component_options"]) == 3
    params = {
        "component": "alternador",
        "system": "electrico",
        "family": "familia a",
        "code": "alt.n",
        "condition": "NUEVO",
    }
    response = request("/analisis/vida-historica", params)
    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    assert response.json()["summary"]["median_km"] == 20000
    assert response.json()["summary"]["metric_kind"] == "observed_life"
    assert response.json()["summary"]["quantity_rates"] == []
    params.update(family="", code="", group_by="code")
    assert request("/analisis/vida-historica", params).json()["items"][0]["valid_intervals"] == 5
    params.update(system="OTRO")
    assert request("/analisis/vida-historica", params).json()["items"] == []
    assert request("/analisis/vida-historica", {"component": "ALTERNADOR"}).status_code == 422
    assert (
        request(
            "/analisis/vida-historica", {"component": "ALTERNADOR", "system": "MISSING"}
        ).status_code
        == 404
    )
    assert request("/analisis/vida-historica", {"condition": "bad"}).status_code == 422
    all_codes = request(
        "/analisis/vida-historica",
        {"component": "ALTERNADOR", "system": "ELECTRICO", "group_by": "family_code"},
    ).json()
    assert [row["valid_intervals"] for row in all_codes["items"]] == [4, 2, 1]
    assert all(row["code"] != "SIN-INTERVALOS.N" for row in all_codes["items"])


def test_historical_comparisons_and_exclusions_use_exact_groups(historical_database):
    factory, run, _ = historical_database
    with factory.begin() as session:
        snapshot = session.scalar(
            select(DerivedHistoricalLifeSnapshot).where(
                DerivedHistoricalLifeSnapshot.calculation_run_id == run,
                DerivedHistoricalLifeSnapshot.component == "ALTERNADOR",
                DerivedHistoricalLifeSnapshot.system == "ELECTRICO",
            )
        )
        summaries = snapshot.payload["summaries"]
        extra = [
            HistoricalLifeSummaryRead(
                family=family, code=code, condition=condition, excluded_intervals=excluded
            ).model_dump()
            for family, code, condition, excluded in (
                ("FAMILIA A", "ALT.N", "NO RESUELTA", 2),
                ("FAMILIA A", "ALT.R", "NUEVO", 1),
                ("FAMILIA A", "ALT.OLD", "NUEVO", 3),
                ("FAMILIA B", "ALT.OLD", "NUEVO", 8),
            )
        ]
        snapshot.payload = {**snapshot.payload, "summaries": [*summaries, *extra]}

    params = {
        "component": "ALTERNADOR",
        "system": "ELECTRICO",
        "family": "FAMILIA A",
        "code": "ALT.N",
        "group_by": "family_code",
    }
    exact = request("/analisis/vida-historica", params)
    assert exact.status_code == 200, exact.text
    assert [(r["family"], r["code"], r["condition"]) for r in exact.json()["comparisons"]] == [
        ("FAMILIA A", "ALT.N", "NUEVO"),
        ("FAMILIA A", "ALT.N", "GLOBAL"),
    ]
    assert {row["code"] for row in exact.json()["items"]} == {"ALT.N"}

    ordered = request("/analisis/vida-historica", {**params, "code": "", "condition": "NUEVO"})
    assert ordered.status_code == 200, ordered.text
    assert [(r["code"], r["excluded_intervals"]) for r in ordered.json()["items"]] == [
        ("ALT.N", 0),
        ("ALT.OLD", 3),
        ("ALT.R", 1),
    ]


def test_multi_code_summary_and_detail_use_the_same_exact_observations(historical_database):
    factory, run_id, batch_id = historical_database
    model = DerivedHistoricalLifeInterval
    with factory.begin() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch_id,
                source_alias="Maestro",
                source_row_number=2,
                payload={"Codigo Producto": "ALT.N", "Descripcion ERP": "Alternador nuevo"},
            )
        )
        snapshot = session.scalar(
            select(DerivedHistoricalLifeSnapshot).where(
                DerivedHistoricalLifeSnapshot.calculation_run_id == run_id,
                DerivedHistoricalLifeSnapshot.component == "ALTERNADOR",
                DerivedHistoricalLifeSnapshot.system == "ELECTRICO",
            )
        )
        payload = snapshot.payload
        repaired = HistoricalLifeSummaryRead(
            family="FAMILIA A",
            code="ALT.R",
            frequency_min_km=30000,
            frequency_max_km=35000,
            missing_references=1,
        ).model_dump()
        snapshot.payload = {**payload, "summaries": [*payload["summaries"], repaired]}
        sample = session.scalar(select(model).where(model.system == "ELECTRICO", model.valid))
        for code, padron, distance, condition in (
            ("ALT.N", "500", 30000, "NUEVO"),
            ("ALT.R", "500", 40000, "REPARADO"),
            ("ALT.R", "501", 60000, "REPARADO"),
            ("", "501", 90000, "REPARADO"),
        ):
            session.add(
                model(
                    **{
                        field: getattr(sample, field)
                        for field in (
                            "calculation_run_id",
                            "batch_id",
                            "component",
                            "system",
                            "family",
                            "start_date",
                            "end_date",
                            "start_km",
                            "valid",
                            "issue",
                            "evidence",
                        )
                    },
                    code=code,
                    padron=padron,
                    condition=condition,
                    end_km=10000 + distance,
                    distance_km=distance,
                )
            )
    params = {
        "calculation_id": str(run_id),
        "component": "ALTERNADOR",
        "system": "ELECTRICO",
        "family": "FAMILIA A",
        "code": ["ALT.N", "alt.r", "alt.n"],
    }
    path = "/analisis/vida-historica"
    response = request(path, params)
    assert response.status_code == 200, response.text
    body = response.json()
    summary = body["summary"]
    assert summary["median_km"] == 35000
    assert summary["valid_intervals"] == 4
    assert summary["excluded_intervals"] == 1
    assert summary["affected_vehicles"] == 2
    assert summary["unattributed_intervals"] == 0
    assert summary["frequency_min_km"] == 30000
    assert summary["frequency_max_km"] == 40000
    assert summary["missing_references"] == 1
    assert body["code_descriptions"] == {"ALT.N": "Alternador nuevo"}
    assert "SIN-INTERVALOS.N" in body["codes"]
    grouped = request(path, {**params, "group_by": "family_code"}).json()
    assert {row["code"] for row in grouped["items"]} == {"ALT.N", "ALT.R"}
    detail = request(path + "/intervalos", {**params, "valid": "true"}).json()
    assert detail["total"] == summary["valid_intervals"]
    assert {row["code"] for row in detail["items"]} == {"ALT.N", "ALT.R"}


def test_site_summary_keeps_global_and_specific_intervals_disjoint(historical_database):
    from allin_persistence.models import DerivedSiteMembership
    from allin_persistence.performance_models import PublishedQueryData
    from sqlalchemy import select

    factory, run_id, _ = historical_database
    with factory.begin() as session:
        session.add(
            PublishedQueryData(
                calculation_run_id=run_id,
                kind="sites-ready",
                identity="",
                payload={"sites_available": True},
            )
        )
        intervals = session.scalars(
            select(DerivedHistoricalLifeInterval).where(
                DerivedHistoricalLifeInterval.system == "ELECTRICO"
            )
        )
        for interval in intervals:
            session.add(
                DerivedSiteMembership(
                    calculation_run_id=run_id,
                    domain="historical",
                    identity=str(interval.id),
                    site="BERLIN" if interval.valid else "COGORNO",
                )
            )
    path = "/analisis/vida-historica"
    params = dict(component="ALTERNADOR", system="ELECTRICO", site="BERLIN")
    global_summary = request(path, params).json()["summary"]
    assert global_summary["valid_intervals"] == 1 and global_summary["excluded_intervals"] == 0
    selected = request(path, dict(**params, family="FAMILIA A", code="ALT.N", condition="NUEVO"))
    assert selected.json()["summary"]["valid_intervals"] == 1
    multiple = request(path, dict(**params, family="FAMILIA A", code=["ALT.N", "ALT.R"]))
    assert multiple.json()["summary"]["valid_intervals"] == 1
    assert multiple.json()["summary"]["excluded_intervals"] == 0
    assert (
        request(path, dict(**params, family="FAMILIA B")).json()["summary"]["valid_intervals"] == 0
    )


def test_empty_system_is_an_exact_published_scope(historical_database):
    _, run_id, _ = historical_database
    params = {"calculation_id": str(run_id), "component": "ALTERNADOR", "system": ""}
    panel = request("/analisis/vida-historica", params)
    assert panel.status_code == 200
    assert not panel.json()["selection_required"]
    assert panel.json()["system"] == ""
    assert panel.json()["summary"]["median_km"] == 20000
    assert {"component": "ALTERNADOR", "system": ""} in panel.json()["component_options"]

    path = "/analisis/vida-historica/intervalos"
    intervals = request(path, params)
    assert intervals.status_code == 200
    assert intervals.json()["total"] == 1
    assert intervals.json()["items"][0]["valid"]
    assert request(path, {**params, "system": "ELECTRICO"}).json()["total"] == 2
    del params["system"]
    assert request(path, params).status_code == 422


def test_api_preserves_worker_metric_kind_for_liquid_scopes(historical_database):
    factory, _, _ = historical_database
    with factory() as session:
        snapshot = (
            session.query(DerivedHistoricalLifeSnapshot)
            .filter_by(component="ALTERNADOR", system="ELECTRICO")
            .one()
        )
        rate = {
            "unit": "LT",
            "total_quantity": 100,
            "total_distance_km": 20000,
            "intervals": 4,
            "affected_vehicles": 2,
            "rate_per_15000_km": 75,
        }
        snapshot.payload = {
            **snapshot.payload,
            "summaries": [
                {**row, "metric_kind": "output_interval", "quantity_rates": [rate]}
                for row in snapshot.payload["summaries"]
            ],
        }
        session.commit()
    data = request(
        "/analisis/vida-historica", {"component": "ALTERNADOR", "system": "ELECTRICO"}
    ).json()
    assert data["summary"]["metric_kind"] == "output_interval"
    assert data["summary"]["quantity_rates"] == [rate]
    assert all(
        row["metric_kind"] == "output_interval" for row in data["items"] + data["comparisons"]
    )


def test_evidence_is_paginated_and_pinned_to_published_run(historical_database):
    factory, run_id, batch_id = historical_database
    params = {
        "calculation_id": str(run_id),
        "component": "ALTERNADOR",
        "system": "ELECTRICO",
        "valid": "false",
        "limit": 1,
    }
    response = request("/analisis/vida-historica/intervalos", params)
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["issue"] == "Revisar datos"
    assert response.json()["items"][0]["start_quantities"] == []
    filtered = {**params, "family": " familia a ", "code": " alt.n ", "condition": "NUEVO"}
    exact = request("/analisis/vida-historica/intervalos", filtered)
    assert exact.status_code == 200, exact.text
    assert exact.json()["items"] == response.json()["items"]
    for field, other in (("family", "FAMILIA B"), ("code", "ALT.R"), ("condition", "REPARADO")):
        empty = request("/analisis/vida-historica/intervalos", {**filtered, field: other})
        assert empty.status_code == 200, empty.text
        assert empty.json()["total"] == 0 and empty.json()["items"] == []
    params.update(valid="true", offset=1)
    assert request("/analisis/vida-historica/intervalos", params).json()["items"] == []
    with factory() as session:
        unfinished = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            rules_version="test",
            status="calculating",
            operations_cutoff_at=datetime.now(UTC),
        )
        session.add(unfinished)
        session.commit()
        params["calculation_id"] = str(unfinished.id)
    assert request("/analisis/vida-historica/intervalos", params).status_code == 404
    params["calculation_id"] = str(run_id)
    assert request("/analisis/vida-historica/intervalos", params).status_code == 200


def test_history_summary_pins_publication_and_evidence_follows_reused_product(historical_database):
    factory, original, batch_id = historical_database
    now = datetime.now(UTC)
    with factory() as session:
        reused = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            rules_version="reuse-test",
            status="published",
            published_at=now,
            operations_cutoff_at=now,
        )
        session.add(reused)
        session.flush()
        reused_id = reused.id
        session.add(
            CalculationProductReference(
                calculation_run_id=reused_id,
                product="historical",
                source_run_id=original,
                signature="historical-test",
            )
        )
        session.commit()
    params = {"calculation_id": str(reused_id), "component": "ALTERNADOR", "system": "ELECTRICO"}
    summary = request("/analisis/vida-historica", params)
    assert summary.status_code == 200
    assert summary.json()["calculation_id"] == str(reused_id)
    assert summary.json()["summary"]["median_km"] == 20000
    evidence = request("/analisis/vida-historica/intervalos", {**params, "valid": "true"})
    assert evidence.status_code == 200
    assert evidence.json()["total"] == 1
    assert evidence.json()["items"][0]["start_work_order"] == "OT-1"
    assert evidence.json()["calculation_id"] == str(reused_id)
    params["calculation_id"] = str(original)
    assert request("/analisis/vida-historica", params).json()["summary"]["median_km"] == 20000


def test_pinned_history_rejects_unknown_unpublished_and_wrong_kind(historical_database):
    factory, _, batch_id = historical_database
    identities = [uuid4()]
    with factory() as session:
        for status, kind in [
            ("failed", "preventive_status"),
            ("published", "component_compatibility"),
        ]:
            run = CalculationRun(
                batch_id=batch_id,
                calculation_type=kind,
                rules_version="test",
                status=status,
                published_at=datetime.now(UTC),
                operations_cutoff_at=datetime.now(UTC),
            )
            session.add(run)
            session.flush()
            identities.append(run.id)
        session.commit()
    for identity in identities:
        params = {"calculation_id": str(identity), "component": "ALTERNADOR", "system": "ELECTRICO"}
        assert request("/analisis/vida-historica", params).status_code == 404
        assert request("/analisis/vida-historica/intervalos", params).status_code == 404
    assert request("/analisis/vida-historica", {"calculation_id": "invalid"}).status_code == 422


def test_missing_historical_publication_reports_pending(historical_database):
    factory, run, _ = historical_database
    with factory() as session:
        marker = (
            session.query(DerivedHistoricalLifeSnapshot).filter_by(component="", system="").one()
        )
        session.delete(marker)
        session.commit()
    assert request("/analisis/vida-historica").status_code == 503
    with factory.begin() as session:
        session.get(CalculationRun, run).status = "failed"
    unavailable = request("/analisis/vida-historica")
    assert unavailable.status_code == 503, unavailable.text
    assert unavailable.json()["detail"] == "No hay cálculo publicado."
