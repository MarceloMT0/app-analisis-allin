from uuid import uuid4

from allin_contracts.dashboard import CATALOG
from sqlalchemy import event
from test_analysis_outputs import seed
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/analisis/panel/elemento"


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


def test_advanced_readers_follow_reused_products_and_never_adopt_a_newer_run(db):
    from allin_persistence.performance_models import CalculationProductReference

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


def test_cost_of_selected_case_keeps_zero_and_deduplicates_window_events(db):
    from allin_persistence import DerivedAnalysisMovement, DerivedRepeatedOutputCase
    from allin_persistence.performance_models import CalculationProductReference
    from sqlalchemy import select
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
    from allin_persistence.performance_models import CalculationInputSnapshot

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
