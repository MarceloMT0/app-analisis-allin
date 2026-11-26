from datetime import UTC, datetime

import pytest
from allin_persistence import CalculationRun, DerivedPreventiveStatus, ImportedVehicle
from allin_persistence.published_queries import prepare_publication
from sqlalchemy import event, select
from test_compatibility_api import db as db
from test_compatibility_api import request
from test_component_fleet_sheet import comparison_vehicle


@pytest.mark.parametrize("prepared", [False, True])
def test_critical_scope_selects_all_published_planned_components_without_manual_limit(db, prepared):
    factory, _, batch = db
    source = comparison_vehicle(
        "1",
        [(f"COMPONENTE {i}", "MOTOR", "Vencido", -1000, 110) for i in range(25)]
        + [("FUERA", "MOTOR", "Vencido", -50000, 600)],
    )
    source["sheet"]["components"][-1]["planned"] = False
    with factory() as session:
        vehicle = session.scalar(select(ImportedVehicle).where(ImportedVehicle.padron == "1"))
        vehicle.operational_status = "OPERATIVO"
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        session.add(
            DerivedPreventiveStatus(
                calculation_run_id=run.id,
                batch_id=batch,
                padron="1",
                family="MISMA FAMILIA",
                operational_status="OPERATIVO",
                current_odometer_km=50000,
                last_maintenance_type="MP1",
                next_maintenance_type="MP2",
                base_state="qa",
                display_state="qa",
                issues=[],
                vehicle_component_sheet=source["sheet"],
            )
        )
        session.flush()
        if prepared:
            prepare_publication(session, run)
        session.commit()
        engine = session.get_bind()
    queries = []

    def track(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            queries.append(statement)

    event.listen(engine, "before_cursor_execute", track)
    try:
        response = request(
            "GET", "/ficha/componentes/comparacion", params={"scope": "preventive_plan"}
        )
    finally:
        event.remove(engine, "before_cursor_execute", track)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["selection_count"] == 25
    assert body["total"] == 1
    assert body["items"][0]["overdue_count"] == 25
    assert {r["component"] for r in body["items"][0]["components"]} == {
        f"COMPONENTE {i}" for i in range(25)
    }
    found = request("GET", "/ficha/componentes", params={"query": "COMPONENTE 1 MOTOR"})
    assert found.status_code == 200, found.text
    assert [(item["component"], item["system"]) for item in found.json()["items"]] == [
        ("COMPONENTE 1", "MOTOR")
    ]
    detail_params = {"component": "COMPONENTE 1", "system": "MOTOR"}
    for selectors, total in [
        ({"family": "misma familia", "state": "vencido"}, 1),
        ({"family": "otra familia", "state": "vencido"}, 0),
        ({"family": "misma familia", "state": "vigente"}, 0),
    ]:
        detail = request("GET", "/ficha/componentes/detalle", params={**detail_params, **selectors})
        assert detail.status_code == 200, detail.text
        assert detail.json()["total"] == total
    if prepared:
        assert len(queries) <= 12
        assert not any("import_source_rows" in query for query in queries)
    assert (
        request(
            "GET",
            "/ficha/componentes/comparacion",
            params={"scope": "preventive_plan", "family": "OTRA"},
        ).json()["total"]
        == 0
    )
    for status, total in (("operativo", 1), ("inactivo", 0)):
        filtered = request(
            "GET",
            "/ficha/componentes/comparacion",
            params={"scope": "preventive_plan", "operational_status": status},
        )
        assert filtered.status_code == 200, filtered.text
        assert filtered.json()["total"] == total
    assert (
        request(
            "GET",
            "/ficha/componentes/comparacion",
            params={"scope": "preventive_plan", "component": "FUERA", "system": "MOTOR"},
        ).status_code
        == 422
    )


def test_manual_comparison_checks_both_selectors_and_the_exact_length_limit(db):
    path = "/ficha/componentes/comparacion"
    for field in ("component", "system"):
        response = request("GET", path, params={"scope": "preventive_plan", field: "QA"})
        assert response.status_code == 422
        assert response.json()["detail"] == "Elige planes preventivos o componentes individuales."

    accepted = request("GET", path, params={"component": "A" * 200, "system": "B" * 200})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["items"] == []
    assert accepted.json()["total"] == 0

    for component, system in (("A" * 201, "B"), ("A", "B" * 201)):
        response = request("GET", path, params={"component": component, "system": system})
        assert response.status_code == 422
        assert response.json()["detail"] == "El nombre del componente o sistema es demasiado largo."


def test_ficha_reports_empty_counts_before_first_publication(db):
    components = request("GET", "/ficha/componentes")
    assert components.status_code == 200, components.text
    assert components.json()["total"] == 0
    assert components.json()["code_search_available"] is False

    vehicle = request("GET", "/ficha/padrones/1")
    assert vehicle.status_code == 200, vehicle.text
    assert vehicle.json()["vehicle"]["component_attention_count"] == 0

    empty = request("GET", "/ficha/padrones", params={"query": "MISSING"})
    assert empty.status_code == 200, empty.text
    assert empty.json()["items"] == []
    assert empty.json()["total"] == 0
