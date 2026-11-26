from datetime import UTC, date, datetime, timedelta

from allin_persistence import (
    DerivedAnalysisMovement,
    DerivedHistoricalLifeInterval,
    DerivedPreventiveStatus,
    DerivedProjectionSnapshot,
    DerivedRepeatedOutputCase,
    ImportBatch,
    ImportedMaintenance,
)
from allin_persistence.performance_models import PublishedQueryData
from sqlalchemy import event, select
from test_analysis_outputs import seed
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/analisis/panel"


def test_panel_options_take_each_domain_from_the_selected_publication(db):
    factory, _, batch = db
    now = datetime.now(UTC)
    cutoff = date(2026, 10, 1)
    with factory.begin() as session:
        peer = ImportBatch(
            batch_key="OPCIONES-POSTERIORES",
            source_path="sintético",
            status="published",
            manifest={},
            source_created_at=now,
            published_at=now + timedelta(days=1),
        )
        session.add(peer)
        session.flush()
        peer_batch = peer.id
    run, peer_run = seed(factory, batch, 2), seed(factory, peer_batch, 2)

    with factory.begin() as session:
        for identity, source_batch, namespace in (
            (run, batch, "BASE"),
            (peer_run, peer_batch, "OTRO"),
        ):
            known, blank = session.scalars(
                select(DerivedAnalysisMovement)
                .where(DerivedAnalysisMovement.calculation_run_id == identity)
                .order_by(DerivedAnalysisMovement.id)
            ).all()
            known.family, known.component = f"{namespace}-ERP", f"{namespace}-SALIDA"
            blank.family = blank.padron = blank.component = ""
            blank.system = "DEBE IGNORARSE"
            session.add_all(
                [
                    DerivedHistoricalLifeInterval(
                        calculation_run_id=identity,
                        batch_id=source_batch,
                        component=f"{namespace}-HISTORIA",
                        system="MOTOR",
                        padron=f"{namespace}-H",
                        family=f"{namespace}-HISTÓRICA",
                        code="A.N",
                        condition="NUEVO",
                        start_date=cutoff,
                        end_date=cutoff + timedelta(days=1),
                        valid=True,
                        issue="",
                        evidence={},
                    ),
                    DerivedRepeatedOutputCase(
                        calculation_run_id=identity,
                        batch_id=source_batch,
                        case_key=namespace,
                        case_type="repeated" if namespace == "BASE" else "quota",
                        severity="high" if namespace == "BASE" else "critical",
                        reason_code="QA",
                        padron="814",
                        family="QA",
                        component="MOTOR",
                        system="",
                        start_date=cutoff,
                        end_date=cutoff,
                        unit=f"{namespace}-CASO",
                        event_count=1,
                        codes=[],
                        median_scope="",
                        median_sample_count=0,
                        incomplete=False,
                        issues=[],
                        events=[],
                    ),
                    ImportedMaintenance(
                        batch_id=source_batch,
                        source_row_number=1,
                        padron="814",
                        performed_on=cutoff,
                        maintenance_type="MP6" if namespace == "BASE" else "MP7",
                    ),
                ]
            )
            for padron, mp in (
                (f"{namespace}-P", "MP2" if namespace == "BASE" else "MP3"),
                ("0", ""),
            ):
                session.add(
                    DerivedPreventiveStatus(
                        calculation_run_id=identity,
                        batch_id=source_batch,
                        padron=padron,
                        family=f"{namespace}-FLOTA",
                        operational_status="OPERATIVO",
                        current_odometer_km=0,
                        last_maintenance_type="MP1",
                        next_maintenance_type=mp,
                        base_state="Al día",
                        display_state="Al día",
                        issues=[],
                    )
                )
            for kind, payload in (
                ("ready", {"version": "qa"}),
                ("projection-summary", {"horizon_days": 90}),
                (
                    "projection-need",
                    {
                        "component": f"{namespace}-PROYECCIÓN",
                        "system": "",
                        "unit": "KIT" if namespace == "BASE" else "CAJA",
                    },
                ),
                ("projection-unresolved", {"component": "AJENO", "system": "", "unit": "AJENA"}),
                (
                    "ficha-source",
                    {
                        "sheet": {
                            "components": [
                                {
                                    "component": f"{namespace}-FICHA",
                                    "system": "",
                                    "state": "Vigente" if namespace == "BASE" else "Vencido",
                                }
                            ]
                        }
                    },
                ),
            ):
                session.add(
                    PublishedQueryData(
                        calculation_run_id=identity, kind=kind, identity="", payload=payload
                    )
                )

    result = request("GET", BASE + "/opciones", params={"calculation_id": str(run)})
    assert result.status_code == 200, result.text
    options = result.json()
    assert options["families"] == ["BASE-ERP", "BASE-FLOTA", "BASE-HISTÓRICA"]
    assert {(row["component"], row["system"]) for row in options["components"]} == {
        ("BASE-FICHA", ""),
        ("BASE-HISTORIA", "MOTOR"),
        ("BASE-PROYECCIÓN", ""),
        ("BASE-SALIDA", ""),
    }
    assert {row["padron"] for row in options["padrones"]} == {"0", "814", "BASE-H", "BASE-P"}
    assert options["systems"] == ["", "MOTOR"]
    assert options["part_states"] == ["Vigente"]
    assert options["projection_units"] == ["KIT"]
    assert options["case_units"] == ["BASE-CASO"]
    assert options["case_types"] == ["repeated"] and options["severities"] == ["high"]
    assert options["maintenance_types"] == ["MP2", "MP6"]


def test_global_intersection_local_condition_distinct_counts_and_drill(db):
    factory, _, batch = db
    run = seed(factory, batch, 6)
    with factory() as session:
        rows = list(
            session.scalars(select(DerivedAnalysisMovement).order_by(DerivedAnalysisMovement.id))
        )
        rows[0].condition = "REPARADO"
        rows[0].estimated_cost = 0
        rows[2].estimated_cost = 12
        session.commit()
    common = {"calculation_id": str(run), "padron": ["814"], "family": ["QA"]}
    result = request("GET", BASE + "/resumen", params=common).json()
    assert result["kpis"]["outputs"] == 3
    assert result["details"] == dict(buses=1, codes=3, orders=3, components=1, latest="2026-10-03")
    filtered = {**common, "condition": "REPARADO", "system": ""}
    summary = request("GET", BASE + "/resumen", params=filtered).json()
    assert summary["kpis"]["outputs"] == 1 and summary["kpis"]["estimated_cost"] == 0
    assert (
        request("GET", BASE + "/resumen", params={**common, "family": ["missing"]}).json()["kpis"][
            "outputs"
        ]
        == 0
    )
    for dimension in ["family", "system"]:
        ranking = request(
            "GET", BASE + "/ranking", params={**common, "dimension": dimension}
        ).json()
        # Empty systems are exact identities too; the system ranking includes them.
        assert ranking["dimension"] == dimension
    drill = request(
        "GET",
        "/analisis/movimientos",
        params={**common, "condition": "REPARADO", "exact_system": ""},
    ).json()
    assert drill["total"] == 1
    options = request("GET", BASE + "/opciones", params={"calculation_id": str(run)}).json()
    assert {"padron": "814", "family": "QA"} in options["padrones"]


def test_panel_movement_period_includes_both_requested_boundary_days(db):
    factory, _, batch = db
    run = seed(factory, batch, 6)
    params = {
        "calculation_id": str(run),
        "date_from": "2026-10-02",
        "date_to": "2026-10-02",
    }
    result = request("GET", BASE + "/resumen", params=params)
    assert result.status_code == 200, result.text
    assert result.json()["kpis"]["outputs"] == 2
    assert result.json()["details"]["latest"] == "2026-10-02"


def test_panel_padron_ranking_keeps_the_vehicle_and_family_identities(db):
    factory, _, batch = db
    run = seed(factory, batch, 6)
    result = request(
        "GET",
        BASE + "/ranking",
        params={"calculation_id": str(run), "dimension": "padron", "metric": "outputs"},
    )
    assert result.status_code == 200, result.text
    assert {(row["padron"], row["family"], row["outputs"]) for row in result.json()["items"]} == {
        ("805", "QA", 3),
        ("814", "QA", 3),
    }


def test_panel_cards_check_component_and_condition_filters_in_their_own_domains(db):
    factory, _, batch = db
    run = seed(factory, batch, 2)
    common = {"calculation_id": str(run)}
    for scope in ({"component_scope": '["FILTRO",""]'}, {"system": ""}):
        result = request(
            "GET", BASE + "/tarjeta", params={**common, "domain": "preventive", **scope}
        )
        assert result.status_code == 422
        assert result.json()["detail"] == (
            "Esta tarjeta no admite filtros de componente, sistema o condición."
        )
    historical = request(
        "GET", BASE + "/tarjeta", params={**common, "domain": "historical", "condition": "NUEVO"}
    )
    assert historical.status_code == 200, historical.text
    incompatible = request(
        "GET", BASE + "/tarjeta", params={**common, "domain": "parts", "condition": "NUEVO"}
    )
    assert incompatible.status_code == 422
    assert incompatible.json()["detail"] == "Esta tarjeta no admite condición."


def test_published_current_historical_and_projection_scopes_are_independent(db):
    factory, _, batch = db
    run = seed(factory, batch, 2)
    with factory() as session:
        for i, (state, family) in enumerate([("Corresponde MP1", "F1"), ("Inoperativo", "F2")]):
            session.add(
                DerivedPreventiveStatus(
                    calculation_run_id=run,
                    batch_id=batch,
                    padron=str(i + 1),
                    family=family,
                    operational_status="OPERATIVO",
                    current_odometer_km=0,
                    last_maintenance_type="MP1",
                    next_maintenance_type="MP2",
                    base_state=state,
                    display_state=state,
                    issues=[],
                )
            )
        for valid, end, system in [
            (True, date(2026, 10, 2), ""),
            (False, date(2026, 10, 2), "MOTOR"),
            (True, date(2025, 1, 1), ""),
        ]:
            session.add(
                DerivedHistoricalLifeInterval(
                    calculation_run_id=run,
                    batch_id=batch,
                    component="FILTRO",
                    system=system,
                    padron="1",
                    family="F1",
                    code="A.N",
                    condition="NUEVO",
                    start_date=date(2024, 1, 1),
                    end_date=end,
                    valid=valid,
                    issue="",
                    evidence={},
                )
            )
        session.add(
            DerivedProjectionSnapshot(
                calculation_run_id=run,
                batch_id=batch,
                horizon_days=90,
                payload={"cutoff_date": "2026-10-01", "rules_version": "preventive-projection-v2"},
            )
        )
        session.add(
            PublishedQueryData(
                calculation_run_id=run, kind="ready", identity="", payload={"version": "qa"}
            )
        )
        session.add(
            PublishedQueryData(
                calculation_run_id=run,
                kind="projection-summary",
                identity="",
                payload={"horizon_days": 90},
            )
        )
        session.add(
            PublishedQueryData(
                calculation_run_id=run,
                kind="ficha-source",
                identity="a",
                payload={
                    "padron": "1",
                    "family": "F1",
                    "sheet": {
                        "components": [
                            {
                                "component": "FILTRO",
                                "system": "",
                                "state": "Vencido",
                                "progress": {
                                    "remaining_km": -40,
                                    "evidence": {"date": "2026-10-01", "codes": ["F-1.N", "F-2.N"]},
                                },
                            },
                            {"component": "FILTRO", "system": "CABINA", "state": "Sin registro"},
                        ]
                    },
                },
            )
        )
        for i, (when, cost) in enumerate([("2026-10-05", 0), ("2026-11-15", 9)]):
            need = dict(
                need_id=str(i),
                family="F1",
                padron="1",
                component="FILTRO",
                system="",
                projected_date=when,
                estimated_cost=cost,
                code=f"FILTRO-{i}",
                original_code="PLAN",
                quantity=i + 1,
                unit="UN" if i == 0 else "KIT",
                selection_origin="Plan" if i == 0 else "Compatibilidad",
            )
            session.add(
                PublishedQueryData(
                    calculation_run_id=run, kind="projection-need", identity=str(i), payload=need
                )
            )
            if i == 1:
                for days in [60, 90]:
                    session.add(
                        PublishedQueryData(
                            calculation_run_id=run,
                            kind="projection-unresolved",
                            identity=f"{days:03}|0",
                            payload=need,
                        )
                    )
        session.commit()
    common = {
        "calculation_id": str(run),
        "family": ["F1"],
        "padron": ["1"],
        "date_from": "2026-10-01",
        "date_to": "2026-10-31",
    }
    current = request("GET", BASE + "/tarjeta", params={**common, "domain": "preventive"}).json()
    assert current["value"] == 1 and current["attention"] == 1
    assert (
        request(
            "GET",
            BASE + "/tarjeta",
            params={**common, "domain": "preventive", "states": ["vencido"]},
        ).json()["value"]
        == 1
    )
    assert (
        request(
            "GET",
            BASE + "/tarjeta",
            params={**common, "domain": "preventive", "states": ["al_dia"]},
        ).json()["value"]
        == 0
    )
    historical = request("GET", BASE + "/tarjeta", params={**common, "domain": "historical"}).json()
    assert historical["value"] == 1 and historical["excluded"] == 1
    assert (
        request(
            "GET",
            BASE + "/tarjeta",
            params={**common, "domain": "historical", "component_scope": '["FILTRO",""]'},
        ).json()["excluded"]
        == 0
    )
    parts = request(
        "GET",
        BASE + "/tarjeta",
        params={**common, "domain": "parts", "component_scope": '["FILTRO",""]'},
    )
    assert parts.status_code == 200, parts.text
    assert parts.json()["rows"] == [{"label": "Vencido", "value": 1}]
    thirty = request(
        "GET", BASE + "/tarjeta", params={**common, "domain": "projection", "horizon": 30}
    )
    assert thirty.status_code == 200, thirty.text
    assert thirty.json()["value"] == 1 and thirty.json()["cost"] == 0
    need_queries = []

    def track(connection, cursor, statement, parameters, context, executemany):
        if "projection-need" in parameters:
            need_queries.append(statement)

    with factory() as session:
        engine = session.get_bind()
    event.listen(engine, "before_cursor_execute", track)
    try:
        sixty = request(
            "GET", BASE + "/tarjeta", params={**common, "domain": "projection", "horizon": 60}
        ).json()
    finally:
        event.remove(engine, "before_cursor_execute", track)
    assert sixty["value"] == 2 and sixty["unresolved"] == 1 and sixty["cost"] == 0
    assert len(need_queries) == 1
    assert (
        request(
            "GET", BASE + "/tarjeta", params={**common, "domain": "projection", "padron": ["2"]}
        ).json()["value"]
        == 0
    )
    evidence_params = {**common, "component_scope": '["FILTRO",""]', "states": ["Vencido"]}
    evidence = request(
        "GET", BASE + "/elemento", params={**evidence_params, "card": "doc_06_evidence"}
    )
    assert evidence.status_code == 200, evidence.text
    assert evidence.json()["rows"][0]["code"] == "F-1.N · F-2.N"
    excess = request(
        "GET", BASE + "/elemento", params={**evidence_params, "card": "doc_05_excess_rank"}
    )
    assert excess.status_code == 200, excess.text
    assert [row["value"] for row in excess.json()["rows"]] == [40]
    rejected = request(
        "GET", BASE + "/elemento", params={**common, "card": "doc_05_excess", "states": ["Vigente"]}
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["sample"] == 0

    detail_params = {"calculation_id": str(run), "card": "doc_12_trace", "horizon": 60}
    detail = request("GET", BASE + "/elemento", params=detail_params)
    assert detail.status_code == 200, detail.text
    resolved, pending = sorted(detail.json()["rows"], key=lambda row: row["code"])
    assert (resolved["quantity"], pending["quantity"]) == (1, None)
    assert (resolved["original_code"], resolved["resolution"]) == ("PLAN", "Resuelta")
    assert pending["resolution"] == "Por resolver"
    values = request("GET", BASE + "/elemento", params={**detail_params, "card": "doc_12_needs"})
    assert values.status_code == 200, values.text
    assert {row["code"]: row["cost"] for row in values.json()["rows"]} == {
        "FILTRO-0": 0,
        "FILTRO-1": None,
    }
    prices = request("GET", BASE + "/elemento", params={**detail_params, "card": "doc_12_coverage"})
    assert prices.status_code == 200, prices.text
    assert {row["label"]: row["value"] for row in prices.json()["rows"]} == {
        "Con precio": 1,
        "Sin precio": 1,
    }
    for filters, codes in (
        ({"horizon": 30}, ["FILTRO-0"]),
        ({"unit": "KIT"}, ["FILTRO-1"]),
        ({"origin": "Plan"}, ["FILTRO-0"]),
        ({"component_scope": '["FILTRO","CABINA"]'}, []),
    ):
        response = request("GET", BASE + "/elemento", params={**detail_params, **filters})
        assert response.status_code == 200, response.text
        assert [row["code"] for row in response.json()["rows"]] == codes
    for extra in [{"horizon": 31}, {"component_scope": "{}"}, {"states": ["unknown"]}]:
        assert (
            request(
                "GET", BASE + "/tarjeta", params={**common, "domain": "preventive", **extra}
            ).status_code
            == 422
        )
