from datetime import date

from allin_persistence import DerivedAnalysisMovement
from sqlalchemy import select
from test_analysis_outputs import seed
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/analisis/panel"


def test_panel_counts_distinct_components_and_prices_across_exact_inclusive_periods(db):
    factory, _, batch = db
    run = seed(factory, batch, 5)
    with factory.begin() as session:
        rows = session.scalars(
            select(DerivedAnalysisMovement)
            .where(DerivedAnalysisMovement.calculation_run_id == run)
            .order_by(DerivedAnalysisMovement.id)
        ).all()
        for row, (day, component, system, cost) in zip(
            rows,
            (
                (date(2026, 10, 5), "", "", None),
                (date(2026, 10, 5), "FILTRO", "", 0),
                (date(2026, 10, 6), "FILTRO", "", None),
                (date(2026, 12, 8), "ACEITE", "MOTOR", None),
                (date(2026, 12, 9), "CORREA", "MOTOR", 4),
            ),
            strict=True,
        ):
            row.movement_date = day
            row.movement_month = day.isoformat()[:7]
            row.component, row.system, row.estimated_cost = component, system, cost

    def read(path, **params):
        result = request("GET", BASE + path, params={"calculation_id": str(run), **params})
        assert result.status_code == 200, result.text
        return result.json()

    summary = read("/resumen")
    assert summary["kpis"] == {
        "outputs": 5,
        "estimated_cost": 4,
        "priced_outputs": 2,
        "unpriced_outputs": 3,
    }
    assert summary["details"]["components"] == 3
    assert summary["evolution"][1] == {
        "month": "2026-11",
        "outputs": 0,
        "estimated_cost": 0,
        "priced_outputs": 0,
        "unpriced_outputs": 0,
    }
    day = read("/resumen", date_from="2026-10-05", date_to="2026-10-05")
    assert [(row["month"], row["outputs"]) for row in day["evolution"]] == [("2026-10", 2)]
    systems = read("/ranking", dimension="system")
    assert {row["system"] for row in systems["items"]} == {"", "MOTOR"}
    outputs = read("/ranking")
    assert {row["component"] for row in outputs["items"]} == {"FILTRO", "ACEITE", "CORREA"}
    costs = read("/ranking", metric="cost")
    assert costs["unpriced_groups"] == 1
    assert [(row["component"], row["estimated_cost"]) for row in costs["items"]] == [
        ("CORREA", 4),
        ("FILTRO", 0),
    ]
    empty_groups = read("/ranking", family="NO HAY", metric="cost")
    assert empty_groups["items"] == []
    assert empty_groups["unpriced_groups"] == 0


def test_panel_empty_publication_returns_empty_evolution(db):
    factory, _, batch = db
    run = seed(factory, batch, 0)
    response = request("GET", BASE + "/resumen", params={"calculation_id": str(run)})
    assert response.status_code == 200, response.text
    assert response.json()["evolution"] == []
    assert response.json()["kpis"]["outputs"] == 0
