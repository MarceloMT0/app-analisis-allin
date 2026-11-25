from allin_api import dashboard_data
from allin_persistence import CalculationRun, DerivedPreventiveStatus
from allin_persistence.performance_models import PublishedQueryData
from test_analysis_outputs import seed
from test_compatibility_api import db as db


def test_cross_cards_keep_scope_order_unknown_frequencies_and_bus_counts(monkeypatch):
    base = dict(padron="1", family="F", component="BOMBA", system="MOTOR")
    other = {**base, "system": "CAJA"}
    facts = {
        "parts": [
            {**base, "frequency": 100, "overdue": True},
            {**base, "frequency": 90, "overdue": False},
            {**other, "frequency": 0, "overdue": False},
        ],
        "historical": [
            {**base, "distance": 120},
            {**other, "distance": 120},
            {**other, "distance": None},
            {**base, "padron": "3", "distance": 50},
        ],
        "demand": [other, {**other, "padron": "3"}],
        "cases": [base],
        "preventive": [{"padron": "1", "overdue": True}, {"padron": "2", "overdue": False}],
        "outputs": [{"code": "A"}],
        "maintenance_history": [],
        "interventions": [{"code": "B"}],
    }

    def published(session, run, source, filters, start, end, cutoff):
        if source == "preventive":
            assert filters == {"family": ["F"]}
        return facts[source]

    monkeypatch.setattr(dashboard_data, "fact_rows", published)

    def card(domain):
        return dashboard_data._read_cross_domain(
            None, None, domain, {"family": ["F"], "system": "CAJA"}, None, None, None
        )

    history = card("life_reference")
    assert [(r["frequency"], r["difference"]) for r in history] == [
        (None, None),
        (0, 120),
        (0, None),
        (None, None),
    ]
    assert [(r["system"], r["overdue_parts"], r["needs"]) for r in card("cross_parts")] == [
        ("MOTOR", 1, 0),
        ("CAJA", 0, 2),
    ]
    assert [(r["padron"], r["needs"], r["cases"], r["both_overdue"]) for r in card("cross")] == [
        ("1", 1, 1, True),
        ("2", 0, 0, False),
    ]
    assert card("bus_timeline") == [
        {"code": "A", "origin": "outputs"},
        {"code": "B", "origin": "interventions"},
    ]


def test_fleet_facts_share_cutoff_and_keep_selected_package_items(db):
    from datetime import date

    factory, _, batch = db
    identity = seed(factory, batch, 0)
    with factory.begin() as session:
        session.add(
            DerivedPreventiveStatus(
                calculation_run_id=identity,
                batch_id=batch,
                padron="1",
                family="F",
                operational_status="OPERATIVO",
                current_odometer_km=0,
                last_odometer_date=date(2026, 10, 7),
                last_maintenance_type="MP1",
                next_maintenance_type="MP2",
                remaining_km=-5,
                display_state="Vencido",
                base_state="Vencido",
                issues=[{"code": "ANCLA", "message": "Revisar"}],
                next_maintenance_package={
                    "status": "ready",
                    "changes": [{"code": "A", "system": "MOTOR"}],
                    "tasks": [{"code": "B", "system": "CAJA"}],
                },
            )
        )
        session.add(
            PublishedQueryData(
                calculation_run_id=identity,
                kind="projection-vehicle",
                identity="1",
                payload={"padron": "1", "projected_date": "2026-10-08", "daily_average_km": 0},
            )
        )
    with factory() as session:
        run = session.get(CalculationRun, identity)

        def facts(domain, filters):
            return dashboard_data.fact_rows(session, run, domain, filters, None, None, "2026-10-10")

        (row,) = facts("fleet", {})
        assert (row["days"], row["delay_days"], row["reading_age"], row["excess"]) == (-2, 2, 3, 5)
        assert row["odometer"] == row["daily_average"] == 0
        assert row["state"] == "OPERATIVO" and row["missing_anchor"] and not row["missing_package"]
        assert facts("preventive", {"states": ["al_dia"]}) == []
        assert [r["issue"] for r in facts("issues", {})] == ["ANCLA"]
        assert [(r["kind"], r["code"]) for r in facts("package", {"system": "CAJA"})] == [
            ("tasks", "B")
        ]
