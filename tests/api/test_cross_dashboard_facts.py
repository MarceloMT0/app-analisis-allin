from allin_api import dashboard_data
from allin_persistence import (
    CalculationRun,
    DerivedPreventiveStatus,
    ImportedMaintenance,
    ImportedVehicle,
)
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CalculationProductReference,
    PublishedQueryData,
)
from sqlalchemy import select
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
        imported = session.scalar(
            select(ImportedVehicle).where(
                ImportedVehicle.batch_id == batch, ImportedVehicle.padron == "1"
            )
        )
        imported.plate = "QA-001"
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
                last_maintenance_date=date(2026, 10, 1),
                next_maintenance_type="MP2",
                remaining_km=-5,
                display_state="Vencido MP1",
                base_state="Vencido MP1",
                issues=[{"code": "ANCLA", "message": "Revisar"}],
                next_maintenance_package={
                    "status": "ready",
                    "changes": [{"code": "A", "system": "MOTOR"}],
                    "tasks": [{"code": "B", "system": "CAJA"}],
                },
            )
        )
        session.add(
            DerivedPreventiveStatus(
                calculation_run_id=identity,
                batch_id=batch,
                padron="2",
                family="F",
                operational_status="OPERATIVO",
                current_odometer_km=100,
                last_maintenance_type="MP1",
                last_maintenance_date=date(2026, 10, 1),
                last_maintenance_odometer_km=100,
                next_maintenance_type="MP2",
                remaining_km=1,
                display_state="Revisar",
                base_state="Revisar",
                issues=[],
            )
        )
        session.add(
            DerivedPreventiveStatus(
                calculation_run_id=identity,
                batch_id=batch,
                padron="3",
                family="F",
                operational_status="OPERATIVO",
                current_odometer_km=100,
                last_maintenance_type="MP1",
                next_maintenance_type="MP2",
                display_state="Revisar",
                base_state="Revisar",
                issues=[],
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
        session.add(
            PublishedQueryData(
                calculation_run_id=identity,
                kind="projection-vehicle",
                identity="3",
                payload={"padron": "3", "projected_date": "2026-10-12", "daily_average_km": 200},
            )
        )
    with factory() as session:
        run = session.get(CalculationRun, identity)

        def facts(domain, filters):
            return dashboard_data.fact_rows(session, run, domain, filters, None, None, "2026-10-10")

        (row,) = facts("fleet", {"padron": ["1"]})
        assert (row["days"], row["delay_days"], row["reading_age"], row["excess"]) == (-2, 2, 3, 5)
        assert row["odometer"] == row["daily_average"] == 0
        assert row["state"] == "OPERATIVO" and row["missing_anchor"] and not row["missing_package"]
        assert row["overdue"] and row["plate"] == "QA-001"
        (other,) = facts("fleet", {"padron": ["2"]})
        assert not other["missing_anchor"] and not other["overdue"]
        assert (other["excess"], other["days"], other["reading_age"]) == (0, None, None)
        (future,) = facts("fleet", {"padron": ["3"]})
        assert (future["days"], future["delay_days"]) == (2, 0)
        assert facts("preventive", {"states": ["al_dia"]}) == []
        assert [r["issue"] for r in facts("issues", {})] == ["ANCLA"]
        assert [(r["kind"], r["code"]) for r in facts("package", {"system": "CAJA"})] == [
            ("tasks", "B")
        ]


def test_dashboard_publication_dates_follow_each_product_origin(db):
    factory, _, batch = db
    analysis, fichas, selected = [seed(factory, batch, 0) for _ in range(3)]
    with factory.begin() as session:
        session.add_all(
            CalculationProductReference(
                calculation_run_id=selected,
                product=product,
                source_run_id=source,
                signature=product,
            )
            for product, source in (("analysis_queries", analysis), ("ficha_queries", fichas))
        )
        for source, kind, day in (
            (analysis, "analysis-options", "2026-10-06"),
            (analysis, "other", "2026-12-01"),
            (fichas, "ficha-vehicle", "2026-10-08"),
            (fichas, "other", "2026-12-01"),
            (selected, "analysis-options", "2026-11-01"),
            (selected, "ficha-vehicle", "2026-11-20"),
        ):
            session.add(
                PublishedQueryData(
                    calculation_run_id=source,
                    kind=kind,
                    identity="",
                    payload={"max_date": day, "sheet": {"last_reading_date": day}},
                )
            )

    with factory() as session:
        run = session.get(CalculationRun, selected)
        facts = dashboard_data.fact_rows(session, run, "publication", {}, None, None, "2026-10-10")
        assert [(row["source"], row["through"]) for row in facts] == [
            ("Salidas ERP", "2026-10-06"),
            ("Kilometraje", "2026-10-08"),
            ("Publicación preventiva", "2026-10-10"),
        ]
        assert {row["generated"] for row in facts} == {run.published_at.isoformat()}


def test_dashboard_history_merges_only_the_matching_frozen_checklist(db):
    from datetime import date

    factory, _, batch = db
    selected = seed(factory, batch, 0)
    with factory.begin() as session:
        imported = session.scalar(
            select(ImportedVehicle).where(
                ImportedVehicle.batch_id == batch, ImportedVehicle.padron == "1"
            )
        )
        imported.family = "FAMILIA IMPORTADA"
        session.add_all(
            ImportedMaintenance(
                batch_id=batch,
                source_row_number=number,
                padron="1",
                performed_on=date(2026, 10, number),
                maintenance_type="MP1",
                work_order=order,
            )
            for number, order in ((1, None), (2, "OT-QA"), (3, None))
        )
        session.add(
            CalculationInputSnapshot(
                calculation_run_id=selected,
                signature="test-history",
                payload={
                    "operations": {
                        "operation_maintenance_records": [
                            {
                                "id": "confirmed",
                                "padron": "1",
                                "status": "confirmed",
                                "performed_on": "2026-10-01",
                                "maintenance_type": "MP1",
                                "work_order": "",
                                "plan_family": "PLAN VIGENTE",
                            }
                        ],
                        "operation_component_interventions": [
                            {
                                "padron": "1",
                                "code": condition,
                                "condition": condition,
                                "is_active": condition == "new",
                            }
                            for condition in ("new", "repair")
                        ],
                    }
                },
            )
        )

    with factory() as session:
        run = session.get(CalculationRun, selected)
        records = dashboard_data.fact_rows(
            session, run, "maintenance_history", {}, None, None, None
        )
        assert sorted(
            (row["date"], row["work_order"], row["family"], row["origin"]) for row in records
        ) == [
            ("2026-10-01", "", "PLAN VIGENTE", "Checklist Allin"),
            ("2026-10-02", "OT-QA", "FAMILIA IMPORTADA", "Excel · sin checklist"),
            ("2026-10-03", "", "FAMILIA IMPORTADA", "Excel · sin checklist"),
        ]
        interventions = dashboard_data.fact_rows(
            session, run, "interventions", {}, None, None, None
        )
        assert [(row["condition"], row["state"], row["family"]) for row in interventions] == [
            ("Nuevo", "Activo", "FAMILIA IMPORTADA"),
            ("Reparado", "Anulado", "FAMILIA IMPORTADA"),
        ]
