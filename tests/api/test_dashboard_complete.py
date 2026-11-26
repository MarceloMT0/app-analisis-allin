from datetime import date
from uuid import uuid4

import pytest
from allin_api import dashboard_extended
from allin_contracts.dashboard import CATALOG
from allin_persistence import DerivedAnalysisMovement
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CalculationProductReference,
)
from sqlalchemy import event, select
from test_analysis_outputs import seed
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/analisis/panel/elemento"


@pytest.mark.parametrize(
    ("dates", "begin", "end", "previous", "current"),
    [
        (tuple(date(1, 1, day) for day in range(1, 5)), "0001-01-01", "0001-01-03", 0, 3),
        (tuple(date(1, 1, day) for day in range(1, 5)), "0001-01-02", "0001-01-03", 1, 2),
        (
            (
                date(2026, 9, 28),
                date(2026, 9, 29),
                date(2026, 9, 30),
                date(2026, 10, 1),
                date(2026, 10, 2),
                date(2026, 10, 3),
            ),
            "2026-10-01",
            "2026-10-02",
            2,
            2,
        ),
    ],
)
def test_dashboard_comparison_fetches_only_representable_prior_dates(
    db, dates, begin, end, previous, current
):
    factory, _, batch = db
    identity = seed(factory, batch, len(dates))
    with factory.begin() as session:
        movements = session.scalars(
            select(DerivedAnalysisMovement)
            .where(DerivedAnalysisMovement.calculation_run_id == identity)
            .order_by(DerivedAnalysisMovement.id)
        )
        for row, day in zip(movements, dates, strict=True):
            row.movement_date = day

    response = request(
        "GET",
        BASE,
        params=dict(
            calculation_id=str(identity), card="doc_01_comparison", date_from=begin, date_to=end
        ),
    )

    assert response.status_code == 200
    assert response.json()["rows"] == [
        {"label": "Anterior", "value": previous},
        {"label": "Actual", "value": current},
    ]


def test_catalog_readers_are_bounded_read_only_and_explicit_about_missing_sources(db):
    factory, _, batch = db
    identity = seed(factory, batch, 63)
    statements = []
    engine = factory.kw["bind"]

    def record(connection, cursor, statement, params, context, many):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        for card in CATALOG:
            response = request(
                "GET",
                BASE,
                params=dict(
                    calculation_id=str(identity),
                    card=card,
                    date_from="2026-10-01",
                    date_to="2026-10-31",
                ),
            )
            assert response.status_code == 200, (card, response.text)
            result = response.json()
            assert result["calculation_id"] == str(identity)
            assert len(result["rows"]) <= 500
            if CATALOG[card]["domain"] in ("grease", "overhaul", "historical_demand"):
                assert not result["available"] and result["value"] is None and result["reason"]
        assert not any(
            s.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")) for s in statements
        )
    finally:
        event.remove(engine, "before_cursor_execute", record)


def test_complete_card_paging_filters_and_invalid_publications(db):
    factory, _, batch = db
    identity = seed(factory, batch, 63)
    common = dict(calculation_id=str(identity), card="doc_02_movements")
    # The detail table uses filtered net movements, not five visible examples.
    card = next(
        c["id"]
        for c in CATALOG.values()
        if c["domain"] == "outputs" and c["visual"] == "table" and not c["dimension"]
    )
    common["card"] = card
    first = request("GET", BASE, params=common).json()
    second = request("GET", BASE, params={**common, "offset": 25}).json()
    assert first["total"] == 63 and second["offset"] == 25
    assert len(second["rows"]) == 25
    filtered = request("GET", BASE, params={**common, "query": "*aceite*total*"}).json()
    assert filtered["total"] == 31
    for patch, status in [
        ({"calculation_id": "bad"}, 422),
        ({"calculation_id": str(uuid4())}, 404),
        ({"component_scope": '["A"]'}, 422),
        ({"date_from": "2026-10-02", "date_to": "2026-10-01"}, 422),
    ]:
        assert request("GET", BASE, params={**common, **patch}).status_code == status


def test_dashboard_reader_distinguishes_period_horizon_and_site_context(db, monkeypatch):
    factory, _, batch = db
    identity = seed(factory, batch, 3)
    other = seed(factory, batch, 1)
    with factory.begin() as session:
        for run, cutoff in ((other, "2026-09-01"), (identity, "2026-10-04")):
            session.add(
                CalculationInputSnapshot(
                    calculation_run_id=run,
                    signature="x" * 64,
                    payload={"preventive_cutoff": {"effective_date": cutoff}},
                )
            )
    reads = []

    def fact_rows(_session, _run, domain, filters, start, end, cutoff):
        reads.append((domain, filters["site"], start, end, cutoff))
        return []

    monkeypatch.setattr(dashboard_extended, "fact_rows", fact_rows)
    for card, filters, expected in (
        ("doc_01_quantity", {"site": ["NORTE"]}, "Período seleccionado · Con salidas en NORTE"),
        ("doc_06_odometer", {"site": ["NORTE"]}, "Al corte · Global · Sede no aplica"),
        ("doc_12_quantity_component", {"horizon": 60}, "Próximos 60 días"),
        ("doc_01_comparison", {"date_from": "2026-10-02"}, "Período seleccionado"),
    ):
        response = request(
            "GET", BASE, params={"calculation_id": str(identity), "card": card, **filters}
        )
        assert response.status_code == 200, response.text
        assert response.json()["context"] == expected
        assert response.json()["cutoff"] == "2026-10-04"
    assert reads[0] == ("outputs", ["NORTE"], None, None, "2026-10-04")
    assert reads[1] == ("fleet", None, None, None, "2026-10-04")
    assert reads[-1] == ("outputs", None, "2026-10-02", None, "2026-10-04")


def test_dashboard_reader_validates_card_specific_filters_and_enables_cost_lookup(db, monkeypatch):
    factory, _, batch = db
    identity = seed(factory, batch, 3)
    common = {"calculation_id": str(identity)}
    for filters, detail in (
        ({"card": "doc_01_quantity", "evidence": True}, "evidencia de demanda histórica"),
        ({"card": "doc_06_odometer", "system": "FRENOS"}, "filtro de componente o sistema"),
    ):
        response = request("GET", BASE, params={**common, **filters})
        assert response.status_code == 422
        assert detail in response.json()["detail"]
    response = request("GET", BASE, params={**common, "card": "doc_10_cost", "case_id": 0})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "case_id"]

    lookups = []

    def fact_rows(_session, _run, domain, filters, _start, _end, _cutoff):
        lookups.append((domain, filters["need_case_cost"], filters["evidence"]))
        return []

    monkeypatch.setattr(dashboard_extended, "fact_rows", fact_rows)
    for card, filters in (
        ("doc_01_quantity", {}),
        ("doc_10_cost", {}),
        ("doc_10_missing_cost", {}),
        ("doc_12_historical", {"evidence": True}),
    ):
        response = request("GET", BASE, params={**common, "card": card, **filters})
        assert response.status_code == 200, response.text
        if filters:
            assert response.json()["context"].endswith(
                "respaldo automático de 12/24 meses al corte"
            )
    assert lookups == [
        ("outputs", False, False),
        ("cases", True, False),
        ("cases", True, False),
        ("historical_demand", False, True),
    ]


def test_advanced_readers_follow_reused_products_and_never_adopt_a_newer_run(db):
    factory, _, batch = db
    a = seed(factory, batch, 30)
    b = seed(factory, batch, 1)
    with factory() as session:
        session.add(
            CalculationProductReference(
                calculation_run_id=b, product="analysis", source_run_id=a, signature="same"
            )
        )
        session.commit()
    for identity in [a, b]:
        result = request(
            "GET", BASE, params=dict(calculation_id=str(identity), card="doc_01_quantity")
        ).json()
        assert result["calculation_id"] == str(identity)
        assert result["sample"] == 30
    seed(factory, batch, 2)
    assert (
        request("GET", BASE, params=dict(calculation_id=str(a), card="doc_01_quantity")).json()[
            "sample"
        ]
        == 30
    )


def test_advanced_movement_scope_intersects_published_exact_filters(db):
    factory, _, batch = db
    alternatives = [
        {},
        {"system": "CABINA"},
        {"component": "PREFILTRO"},
        {"condition": "REPARADO"},
        {"padron": "805"},
        {"family": "OTHER"},
        {"movement_date": date(2026, 10, 1)},
        {"movement_date": date(2026, 10, 3)},
    ]
    source = seed(factory, batch, len(alternatives))
    selected = seed(factory, batch, 1)
    exact = {
        "movement_date": date(2026, 10, 2),
        "padron": "814",
        "family": "QA",
        "component": "FILTRO",
        "system": "",
        "condition": "NUEVO",
    }
    with factory.begin() as session:
        rows = session.scalars(
            select(DerivedAnalysisMovement)
            .where(DerivedAnalysisMovement.calculation_run_id == source)
            .order_by(DerivedAnalysisMovement.id)
        )
        for row, alternative in zip(rows, alternatives, strict=True):
            for field, value in {**exact, **alternative}.items():
                setattr(row, field, value)
        session.add(
            CalculationProductReference(
                calculation_run_id=selected,
                product="analysis",
                source_run_id=source,
                signature="same",
            )
        )

    common = {
        "calculation_id": str(selected),
        "card": "doc_01_movements",
        "date_from": "2026-10-02",
        "date_to": "2026-10-02",
        "padron": ["814"],
        "family": ["QA"],
    }
    for filters, codes in (
        ({"component_scope": '["FILTRO",""]', "condition": "NUEVO"}, {"OIL-000.N"}),
        ({"component_scope": '["FILTRO",""]'}, {"OIL-000.N", "OIL-003.N"}),
        ({"system": "", "condition": "NUEVO"}, {"OIL-000.N", "OIL-002.N"}),
    ):
        response = request("GET", BASE, params={**common, **filters})
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["calculation_id"] == str(selected)
        assert {r["code"] for r in result["rows"]} == codes
        assert result["total"] == len(codes)


def test_advanced_recurrence_uses_the_antecedent_before_the_inclusive_period(db):
    factory, _, batch = db
    identity = seed(factory, batch, 3)
    with factory.begin() as session:
        rows = session.scalars(
            select(DerivedAnalysisMovement).order_by(DerivedAnalysisMovement.movement_date)
        )
        for row in rows:
            row.padron = "814"
            row.component = "FILTRO"
            row.system = ""
            row.odometer_km = row.movement_date.day * 100

    response = request(
        "GET",
        BASE,
        params={
            "calculation_id": str(identity),
            "card": "doc_03_intervals",
            "date_from": "2026-10-02",
            "date_to": "2026-10-02",
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["total"] == 1
    assert [(r["start"], r["date"], r["days"], r["distance"]) for r in result["rows"]] == [
        ("2026-10-01", "2026-10-02", 1, 100)
    ]


def test_cost_of_selected_case_keeps_zero_and_deduplicates_window_events(db):
    from allin_persistence import DerivedRepeatedOutputCase
    from test_repeated_outputs_view import seed as case_seed

    factory, _, batch = db
    movements = seed(factory, batch, 1)
    cases = case_seed(factory, batch, 2)
    with factory() as session:
        movement = session.scalar(select(DerivedAnalysisMovement))
        movement.code = "OIL-0.N"
        movement.estimated_cost = 0
        case = session.scalar(
            select(DerivedRepeatedOutputCase).order_by(DerivedRepeatedOutputCase.id)
        )
        case.events = case.events * 2
        identity = case.id
        session.add(
            CalculationProductReference(
                calculation_run_id=cases,
                product="analysis",
                source_run_id=movements,
                signature="same",
            )
        )
        session.commit()
    params = dict(calculation_id=str(cases), card="doc_10_cost")
    assert request("GET", BASE, params=params).json()["available"] is False
    selected = request("GET", BASE, params={**params, "case_id": identity}).json()
    assert selected["value"] == 0 and selected["unpriced"] == 0


def test_compliance_is_frozen_checklist_not_physical_verification(db):
    factory, _, batch = db
    identity = seed(factory, batch, 0)
    record = str(uuid4())
    with factory() as session:
        session.add(
            CalculationInputSnapshot(
                calculation_run_id=identity,
                signature="x" * 64,
                payload={
                    "operations": {
                        "operation_maintenance_records": [
                            {
                                "id": record,
                                "padron": "1",
                                "performed_on": "2026-10-01",
                                "maintenance_type": "MP1",
                                "work_order": "OT1",
                                "status": "confirmed",
                                "plan_family": "QA",
                            }
                        ],
                        "operation_maintenance_execution_items": [
                            {
                                "maintenance_record_id": record,
                                "component": "A",
                                "system": "",
                                "completed": True,
                            },
                            {
                                "maintenance_record_id": record,
                                "component": "B",
                                "system": "",
                                "completed": False,
                                "observation": "No realizado",
                            },
                        ],
                    }
                },
            )
        )
        session.commit()
    common = dict(calculation_id=str(identity), date_from="2026-10-01", date_to="2026-10-31")
    result = request("GET", BASE, params={**common, "card": "doc_08_compliance"}).json()
    assert result["available"] and result["value"] == 50
    omissions = request(
        "GET", BASE, params={**common, "card": "doc_08_omissions", "component_scope": '["B",""]'}
    )
    assert omissions.status_code == 200, omissions.text
    assert [(row["label"], row["value"]) for row in omissions.json()["rows"]] == [
        ("B · Sin sistema", 1)
    ]
    completed = request(
        "GET", BASE, params={**common, "card": "doc_08_omissions", "component_scope": '["A",""]'}
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["sample"] == 0
    verification = next(c["id"] for c in CATALOG.values() if c["domain"] == "verification")
    assert not request("GET", BASE, params={**common, "card": verification}).json()["available"]
