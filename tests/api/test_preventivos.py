import asyncio
from collections.abc import Iterator
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from allin_api.database import get_session
from allin_api.main import app
from allin_api.routes.components import _set_frequency_record
from allin_core import build_preventive_plan, calculate_preventive_status
from allin_core.maintenance_package import next_maintenance_package
from allin_persistence import (
    Actor,
    AlertAction,
    AlertCase,
    AuditEvent,
    Base,
    CalculationRun,
    ComponentClassificationOverride,
    ComponentFrequencyOverride,
    DerivedAlertOccurrence,
    DerivedAnalysisMovement,
    DerivedPreventiveStatus,
    DerivedRepeatedOutputCase,
    ImportBatch,
    ImportedMaintenance,
    ImportedOdometerReading,
    ImportedSourceRow,
    ImportedVehicle,
    IndependentComponentPolicy,
    MaintenanceExecutionItem,
    MaintenanceRecord,
    PlanCodeSubstitution,
    PlanSequenceIntervalOverride,
    RecalculationJob,
    build_session_factory,
)
from allin_persistence.performance_models import PublishedQueryData, RecalculationTrigger
from allin_worker.calculate_preventivos import _status_row
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    batch_id = uuid4()
    with factory() as session:
        session.add(
            ImportBatch(
                id=batch_id,
                batch_key="test-batch",
                source_path="private",
                status="published",
                source_created_at=datetime.now(UTC),
                manifest={},
                row_count=3,
                published_at=datetime.now(UTC),
            )
        )
        session.add(
            ImportedVehicle(
                batch_id=batch_id,
                source_row_number=2,
                padron="500",
                plate="ABC-123",
                operational_status="OPERATIVO",
                family="FAMILIA A",
                brand="MARCA QA",
                manufacture_year=2024,
                fuel="DIESEL",
            )
        )
        session.add(
            ImportedOdometerReading(
                batch_id=batch_id,
                source_row_number=2,
                padron="500",
                reading_date=date(2026, 9, 1),
                distance_km=Decimal("120000"),
            )
        )
        session.add(
            ImportedMaintenance(
                batch_id=batch_id,
                source_row_number=2,
                padron="500",
                performed_on=date(2026, 8, 1),
                maintenance_type="MP1",
                work_order="OT-OLD",
            )
        )
        session.commit()

    def override_session() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    yield factory
    app.dependency_overrides.clear()
    engine.dispose()


async def _request(method: str, path: str, **kwargs) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(method, path, **kwargs)


def test_detail_exposes_only_published_package_and_its_provenance(session_factory):
    publication_time = datetime(2026, 9, 3, 16, tzinfo=UTC)
    with session_factory() as session:
        batch = session.scalar(select(ImportBatch))
        run = CalculationRun(
            batch_id=batch.id,
            calculation_type="preventive_status",
            status="published",
            rules_version="test",
            operations_cutoff_at=datetime.now(UTC),
            started_at=publication_time - timedelta(hours=2),
            published_at=publication_time,
        )
        session.add(run)
        session.flush()
        status = calculate_preventive_status(
            padron="500",
            family="FAMILIA A",
            operational_status="OPERATIVO",
            readings=[],
            maintenance_events=[],
            plan=build_preventive_plan([], []),
            cutoff_date=date(2026, 9, 3),
        )
        package = {
            **asdict(next_maintenance_package("FAMILIA A", "Sin registro", False, {})),
            "sources": [],
        }
        session.add(
            DerivedPreventiveStatus(
                **_status_row(status, run.id, batch.id), next_maintenance_package=package
            )
        )
        session.commit()
        run_id = run.id
    detail = asyncio.run(_request("GET", "/preventivos/padrones/500"))
    assert detail.status_code == 200
    package = detail.json()["next_maintenance_package"]
    assert package["status"] == "no_next_mp"
    assert package["calculation_id"] == str(run_id)
    assert package["batch_key"] == "test-batch"
    assert package["changes"] == []
    for calculated in (package, detail.json()["preventive_status"]):
        calculated_at = datetime.fromisoformat(calculated["calculated_at"]).replace(tzinfo=UTC)
        assert calculated_at == publication_time
    with session_factory.begin() as session:
        session.delete(session.scalar(select(DerivedPreventiveStatus)))
    empty = asyncio.run(_request("GET", "/preventivos/padrones/500"))
    assert empty.status_code == 200, empty.text
    assert empty.json()["preventive_status"] is None
    assert empty.json()["next_maintenance_package"] is None
    with session_factory() as session:
        session.get(CalculationRun, run_id).status = "failed"
        session.commit()
    detail = asyncio.run(_request("GET", "/preventivos/padrones/500"))
    assert detail.json()["next_maintenance_package"] is None


@pytest.mark.parametrize("area", ["preventivos", "ficha"])
def test_vehicle_detail_reads_identity_and_status_in_one_query(session_factory, area):
    with session_factory.begin() as session:
        batch = session.scalar(select(ImportBatch))
        run = CalculationRun(
            batch_id=batch.id,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        run_id = str(run.id)
        engine = session.get_bind()
    reads = []

    def track(connection, cursor, statement, parameters, context, executemany):
        if (
            ImportedVehicle.__tablename__ in statement
            or DerivedPreventiveStatus.__tablename__ in statement
        ):
            reads.append(statement)

    event.listen(engine, "before_cursor_execute", track)
    try:
        response = asyncio.run(
            _request("GET", f"/{area}/padrones/500", params={"calculation_id": run_id})
        )
    finally:
        event.remove(engine, "before_cursor_execute", track)
    assert response.status_code == 200, response.text
    assert response.json()["vehicle"]["padron"] == "500"
    assert len(reads) == 1


def test_search_detail_and_register_maintenance(session_factory) -> None:
    search = asyncio.run(_request("GET", "/preventivos/padrones", params={"query": "ABC"}))
    assert search.status_code == 200
    assert search.json()[0]["padron"] == "500"

    created = asyncio.run(
        _request(
            "POST",
            "/preventivos/mantenimientos",
            json={
                "padron": "500",
                "maintenance_type": "mp 2",
                "performed_on": "2026-09-03",
                "work_order": "OT-100",
                "status": "draft",
            },
        )
    )
    assert created.status_code == 201
    payload = created.json()
    assert payload["maintenance_type"] == "MP2"
    assert payload["odometer_km"] is None
    assert payload["version"] == 1

    confirmed = asyncio.run(
        _request(
            "PATCH",
            f"/preventivos/mantenimientos/{payload['id']}/estado",
            json={"status": "confirmed", "expected_version": 1},
        )
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["version"] == 2

    detail = asyncio.run(_request("GET", "/preventivos/padrones/500"))
    assert detail.status_code == 200
    assert detail.json()["current_odometer_km"] == 120000
    assert {item["source"] for item in detail.json()["maintenance_history"]} == {
        "app",
        "excel",
    }
    assert [item["work_order"] for item in detail.json()["maintenance_history"]] == [
        "OT-100",
        "OT-OLD",
    ]
    app_record = next(
        item for item in detail.json()["maintenance_history"] if item["source"] == "app"
    )
    assert app_record["version"] == 2
    assert app_record["allowed_statuses"] == ["voided"]
    excel_record = next(
        item for item in detail.json()["maintenance_history"] if item["source"] == "excel"
    )
    assert excel_record["version"] is None
    assert excel_record["allowed_statuses"] == []

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(MaintenanceRecord)) == 1
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 2
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 1


def test_ficha_lists_identity_and_published_component_sheet(session_factory) -> None:
    with session_factory() as session:
        batch = session.scalar(select(ImportBatch))
        run = CalculationRun(
            batch_id=batch.id,
            calculation_type="preventive_status",
            status="published",
            rules_version="test",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        calculated = calculate_preventive_status(
            padron="500",
            family="FAMILIA A",
            operational_status="OPERATIVO",
            readings=[],
            maintenance_events=[],
            plan=build_preventive_plan([], []),
            cutoff_date=date(2026, 9, 3),
        )
        sheet = {
            "rules_version": "vehicle-sheet-v1",
            "cutoff_date": "2026-09-03",
            "current_odometer_km": 120000,
            "last_reading_date": "2026-09-01",
            "upcoming_threshold": 0.1,
            "state_counts": {"Vencido": 1},
            "components": [
                {
                    "component": "Filtro",
                    "system": "Motor",
                    "state": "Vencido",
                    "planned": True,
                    "catalog_codes": ["FILTER.N"],
                    "plan_codes": ["FILTER.N"],
                    "last_codes": ["FILTER.N"],
                    "progress": {
                        "frequency_km": 10000,
                        "frequency_source": "Plan familiar por codigo",
                        "frequency_source_rows": [2],
                        "distance_km": 12000,
                        "percent": 120,
                        "bar_percent": 100,
                        "remaining_km": -2000,
                        "over_plan": True,
                        "distance_label": "Revisar",
                        "reason": "",
                        "evidence": {
                            "date": "2026-08-01",
                            "work_order": "OT-FILTER",
                            "odometer_km": 108000,
                            "quantity": 1,
                            "unit": "UN",
                            "codes": ["FILTER.N"],
                            "condition": "Nuevo",
                            "resolution": "Codigo unico",
                            "source_rows": [20],
                            "cancellation_rows": [],
                            "kind": "erp_evidence",
                        },
                    },
                }
            ],
        }
        session.add(
            DerivedPreventiveStatus(
                **_status_row(calculated, run.id, batch.id),
                next_maintenance_package=None,
                vehicle_component_sheet=sheet,
            )
        )
        session.commit()

    panel = asyncio.run(_request("GET", "/ficha/padrones", params={"query": "500"}))
    assert panel.status_code == 200
    assert panel.json()["items"][0] == {
        "padron": "500",
        "plate": "ABC-123",
        "operational_status": "OPERATIVO",
        "family": "FAMILIA A",
        "brand": "MARCA QA",
        "manufacture_year": 2024,
        "fuel": "DIESEL",
        "preventive_state": "Sin plan de mantenimiento",
        "next_maintenance_type": "Sin plan de mantenimiento",
        "remaining_km": None,
        "overdue_special": None,
        "component_attention_count": 1,
    }
    detail = asyncio.run(_request("GET", "/ficha/padrones/500"))
    assert detail.status_code == 200
    assert detail.json()["component_sheet"]["components"][0]["state"] == "Vencido"
    assert (
        detail.json()["component_sheet"]["components"][0]["progress"]["evidence"]["work_order"]
        == "OT-FILTER"
    )

    component_panel = asyncio.run(_request("GET", "/ficha/componentes"))
    assert component_panel.status_code == 200, component_panel.text
    assert component_panel.json()["items"][0]["component"] == "Filtro"
    assert component_panel.json()["items"][0]["vehicle_count"] == 1
    assert component_panel.json()["items"][0]["attention_count"] == 1

    component_detail = asyncio.run(
        _request(
            "GET",
            "/ficha/componentes/detalle",
            params={"component": "Filtro", "system": "Motor"},
        )
    )
    assert component_detail.status_code == 200, component_detail.text
    assert component_detail.json()["items"][0]["padron"] == "500"
    assert component_detail.json()["items"][0]["progress"]["evidence"]["work_order"] == "OT-FILTER"

    comparison = asyncio.run(
        _request(
            "GET",
            "/ficha/componentes/comparacion",
            params=[("component", "Filtro"), ("system", "Motor")],
        )
    )
    assert comparison.status_code == 200, comparison.text
    assert comparison.json()["selection_count"] == 1
    assert comparison.json()["total"] == 1
    assert comparison.json()["items"][0]["padron"] == "500"
    assert comparison.json()["items"][0]["overdue_count"] == 1
    assert comparison.json()["items"][0]["worst_overdue_km"] == 2000

    for path, parameters in [
        ("/ficha/componentes", [("system", "OTRO"), ("system", "Motor")]),
        (
            "/ficha/componentes/detalle",
            [
                ("component", "Filtro"),
                ("system", "Motor"),
                ("family", "OTRA"),
                ("family", "FAMILIA A"),
                ("state", "Al dia"),
                ("state", "Vencido"),
            ],
        ),
        (
            "/ficha/componentes/comparacion",
            [
                ("component", "Filtro"),
                ("system", "Motor"),
                ("family", "OTRA"),
                ("family", "FAMILIA A"),
                ("operational_status", "INOPERATIVO"),
                ("operational_status", "OPERATIVO"),
            ],
        ),
    ]:
        response = asyncio.run(_request("GET", path, params=parameters))
        assert response.status_code == 200, response.text
        assert response.json()["total"] == 1


def test_plan_checklist_is_loaded_from_family_and_saved_with_exceptions(session_factory) -> None:
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        actor = Actor(id=uuid4(), display_name="QA catálogo")
        session.add(actor)
        session.flush()
        session.add_all(
            [
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="PlanComponentes",
                    source_row_number=12,
                    payload={
                        "FAMILIA": "FAMILIA A",
                        "ACTIVO_PLAN": "SI",
                        "CODIGO_PRODUCTO": "FILTRO.N",
                        "DESCRIPCION_ERP": "Filtro principal",
                        "TIPOS_ACTIVIDAD": "CAMBIO",
                        "ACTIVIDADES": "Cambiar filtro principal",
                        "MP_APLICA": "MP2",
                        "CANTIDAD": 1,
                        "UNIDAD": "UN",
                    },
                ),
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="PlanComponentes",
                    source_row_number=13,
                    payload={
                        "FAMILIA": "FAMILIA A",
                        "ACTIVO_PLAN": "SI",
                        "CODIGO_PRODUCTO": "",
                        "DESCRIPCION_ERP": "Inspección general",
                        "TIPOS_ACTIVIDAD": "INSPECCION",
                        "ACTIVIDADES": "Inspeccionar conexiones",
                        "MP_APLICA": "MP2",
                        "UNIDAD": "",
                    },
                ),
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="Maestro",
                    source_row_number=20,
                    payload={
                        "Codigo Producto": "FILTRO.N",
                        "Activo en Ficha": "SI",
                        "Componente Controlado": "Filtro importado",
                        "Sistema": "Motor",
                        "Descripcion ERP": "Filtro principal",
                    },
                ),
                ComponentClassificationOverride(
                    code="FILTRO.N",
                    component="FILTRO CONTROLADO",
                    system="MOTOR",
                    reason="Clasificación vigente",
                    is_active=True,
                    created_by=actor.id,
                    updated_by=actor.id,
                ),
                ComponentFrequencyOverride(
                    component="FILTRO CONTROLADO",
                    family="FAMILIA A",
                    frequency_km=0,
                    reason="Fila histórica retirada",
                    is_active=False,
                    created_by=actor.id,
                    updated_by=actor.id,
                ),
            ]
        )
        session.commit()

    plan = asyncio.run(
        _request(
            "GET",
            "/preventivos/padrones/500/plan-mantenimiento",
            params={"maintenance_type": "MP2"},
        )
    )
    assert plan.status_code == 200
    assert plan.json()["family"] == "FAMILIA A"
    assert plan.json()["available_mps"] == ["MP2"]
    assert [item["source_row"] for item in plan.json()["items"]] == [12, 13]
    assert [group["activity"] for group in plan.json()["part_groups"]] == [
        "Cambiar filtro principal"
    ]
    assert plan.json()["part_groups"][0]["items"][0]["component"] == "FILTRO CONTROLADO"
    assert [item["source_row"] for item in plan.json()["independent_tasks"]] == [13]
    route = "/preventivos/padrones/500/plan-mantenimiento"
    default_plan = asyncio.run(_request("GET", route))
    assert default_plan.json()["maintenance_type"] == "MP2"
    explicit = asyncio.run(_request("GET", route, params={"maintenance_type": "MP9"}))
    assert explicit.status_code == 200, explicit.text
    assert explicit.json()["maintenance_type"] == "MP9"
    assert explicit.json()["items"] == []

    payload = {
        "padron": "500",
        "maintenance_type": "MP2",
        "performed_on": "2026-09-04",
        "work_order": "OT-CHECK",
        "execution_items": [
            {"source_row": 12, "completed": True},
            {"source_row": 13, "completed": False, "observation": "No hubo acceso."},
        ],
    }
    created = asyncio.run(_request("POST", "/preventivos/mantenimientos", json=payload))
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["plan_family"] == "FAMILIA A"
    assert body["status"] == "confirmed"
    assert body["odometer_km"] is None
    assert [item["completed"] for item in body["execution_items"]] == [True, False]
    assert body["execution_items"][1]["observation"] == "No hubo acceso."

    invalid = {**payload, "work_order": "OT-INVALID"}
    invalid["execution_items"] = [
        {"source_row": 12, "completed": True},
        {"source_row": 13, "completed": False},
    ]
    response = asyncio.run(_request("POST", "/preventivos/mantenimientos", json=invalid))
    assert response.status_code == 422
    assert "observación" in response.text
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(MaintenanceRecord)) == 1
        assert session.scalar(select(func.count()).select_from(MaintenanceExecutionItem)) == 2
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 1
        audit = session.scalar(select(AuditEvent))
        assert len(audit.new_values["execution_items"]) == 2

    automatic = {key: value for key, value in payload.items() if key != "execution_items"}
    automatic["work_order"] = "OT-AUTO"
    response = asyncio.run(_request("POST", "/preventivos/mantenimientos", json=automatic))
    assert response.status_code == 201, response.text
    assert [item["completed"] for item in response.json()["execution_items"]] == [True, True]


def test_rejects_stale_update_version(session_factory) -> None:
    created = asyncio.run(
        _request(
            "POST",
            "/preventivos/mantenimientos",
            json={
                "padron": "500",
                "maintenance_type": "MP2",
                "performed_on": "2026-09-03",
                "work_order": "OT-101",
            },
        )
    ).json()
    response = asyncio.run(
        _request(
            "PATCH",
            f"/preventivos/mantenimientos/{created['id']}/estado",
            json={"status": "confirmed", "expected_version": 99},
        )
    )
    assert response.status_code == 409


@pytest.mark.parametrize("status", ["draft", "confirmed"])
def test_resaving_the_same_maintenance_status_keeps_queue_size(session_factory, status):
    created = asyncio.run(
        _request(
            "POST",
            "/preventivos/mantenimientos",
            json={
                "padron": "500",
                "maintenance_type": "MP2",
                "performed_on": "2026-09-04",
                "work_order": "OT-SAME-STATUS",
                "status": status,
            },
        )
    )
    assert created.status_code == 201, created.text
    body = created.json()
    response = asyncio.run(
        _request(
            "PATCH",
            f"/preventivos/mantenimientos/{body['id']}/estado",
            json={"status": status, "expected_version": body["version"]},
        )
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == status
    with session_factory() as session:
        expected = int(status == "confirmed")
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == expected
        assert session.scalar(select(func.count()).select_from(RecalculationTrigger)) == expected


def test_panel_reads_only_summary_columns_without_per_vehicle_queries(session_factory):
    """A list must not deserialize the full component sheets and maintenance packages."""
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        run = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            status="published",
            rules_version="test",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        session.add(
            PublishedQueryData(
                calculation_run_id=run.id,
                kind="projection-summary",
                identity="",
                payload={"cutoff_date": "2026-11-11", "unused": "x" * 10000},
            )
        )
        for index in range(30):
            padron = f"PERF-{index:03d}"
            session.add(
                ImportedVehicle(
                    batch_id=batch_id, source_row_number=100 + index, padron=padron, family="QA"
                )
            )
            status = calculate_preventive_status(
                padron=padron,
                family="QA",
                operational_status="OPERATIVO",
                readings=[],
                maintenance_events=[],
                plan=build_preventive_plan([], []),
                cutoff_date=date(2026, 11, 11),
            )
            values = _status_row(status, run.id, batch_id)
            values["vehicle_component_sheet"] = {"large": "x" * 10000}
            values["next_maintenance_package"] = {"large": "x" * 10000}
            session.add(DerivedPreventiveStatus(**values))
            session.add(
                PublishedQueryData(
                    calculation_run_id=run.id,
                    kind="projection-vehicle",
                    identity=padron,
                    payload={"projected_date": "2026-11-20", "issues": [], "unused": "x" * 10000},
                )
            )
        session.commit()
        engine = session.bind
    statements = []

    def observed(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", observed)
    try:
        counts = []
        for limit in (1, 25):
            statements.clear()
            response = asyncio.run(_request("GET", "/preventivos/panel", params={"limit": limit}))
            assert response.status_code == 200, response.text
            assert len(response.json()["items"]) == limit
            assert response.json()["total"] == 31
            assert all(sql.lstrip().upper().startswith("SELECT") for sql in statements)
            assert not any(
                "vehicle_component_sheet" in sql or "next_maintenance_package" in sql
                for sql in statements
            )
            assert not any("SELECT published_query_data.payload \n" in sql for sql in statements)
            counts.append(len(statements))
        assert counts[0] == counts[1]  # no lazy loads when the page grows
    finally:
        event.remove(engine, "before_cursor_execute", observed)


def test_panel_priority_before_first_calculation_returns_imported_vehicles(session_factory):
    response = asyncio.run(_request("GET", "/preventivos/panel", params={"sort": "priority"}))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["calculation_id"] is None
    assert [item["padron"] for item in body["items"]] == ["500"]


def test_panel_paginates_all_vehicles_and_escapes_search(session_factory) -> None:
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        session.add_all(
            [
                ImportedVehicle(
                    batch_id=batch_id,
                    source_row_number=100 + index,
                    padron=f"QA-{index:03d}",
                    plate=f"TEST-{index}",
                    family="FAMILIA QA",
                    operational_status="OPERATIVO",
                )
                for index in range(105)
            ]
        )
        session.commit()
    response = asyncio.run(_request("GET", "/preventivos/panel", params={"offset": 100}))
    assert response.status_code == 200
    assert response.json()["total"] == 106
    assert len(response.json()["items"]) == 6
    filtered = asyncio.run(_request("GET", "/preventivos/panel", params={"query": "QA-104"}))
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["padron"] == "QA-104"
    literal = asyncio.run(_request("GET", "/preventivos/panel", params={"query": "%"}))
    assert literal.json()["total"] == 0
    family = asyncio.run(_request("GET", "/preventivos/panel", params={"family": "FAMILIA A"}))
    assert family.json()["total"] == 1
    assert family.json()["fleet_total"] == 106


def test_panel_multi_filters_before_pagination_with_global_options_and_no_writes(session_factory):
    cases = [
        ("Vencido MP1", "MP1"),
        ("Proximo MP1", "MP1"),
        ("Vencido MP2", "MP2"),
        ("Proximo MP2", "MP2"),
        ("Al dia", "MP3"),
        ("Sin plan de mantenimiento", "Sin plan de mantenimiento"),
        ("Revisar", "MP10"),
        ("Sin registro", "Sin registro"),
        ("Corresponde MP4", "MP4"),
        ("Inoperativo", "MP2"),
    ]
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        run = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            status="published",
            rules_version="test",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        for i in range(100):
            state, mp = cases[i % len(cases)]
            padron = f"QA-{i:03d}"
            session.add(
                ImportedVehicle(
                    batch_id=batch_id,
                    source_row_number=i + 10,
                    padron=padron,
                    family="FAMILIA QA",
                    plate=f"PLACA-{i}",
                    operational_status="OPERATIVO",
                )
            )
            result = calculate_preventive_status(
                padron=padron,
                family="FAMILIA QA",
                operational_status="OPERATIVO",
                readings=[],
                maintenance_events=[],
                plan=build_preventive_plan([], []),
                cutoff_date=date(2026, 9, 4),
            )
            values = _status_row(result, run.id, batch_id)
            if state.startswith("Vencido"):
                remaining_km = Decimal(str(-i - 1))
            elif state.startswith("Corresponde"):
                remaining_km = Decimal("0")
            else:
                remaining_km = Decimal(str(1000 + i))
            values.update(
                display_state=state,
                base_state=state,
                next_maintenance_type=mp,
                remaining_km=remaining_km,
            )
            session.add(DerivedPreventiveStatus(**values))
        session.commit()

    def get(params=()):
        response = asyncio.run(_request("GET", "/preventivos/panel", params=params))
        assert response.status_code == 200, response.text
        return response.json()

    all_rows = get()
    assert all_rows["total"] == 101  # includes uncalculated 500 and inoperative vehicles
    assert [o["label"] for o in all_rows["state_options"]] == [
        "Vencido",
        "Próximo",
        "Al día",
        "Sin plan",
        "Revisar",
        "Sin registro",
    ]
    assert all_rows["next_mps"] == ["MP1", "MP2", "MP3", "MP4", "MP10"]
    assert [o["label"] for o in all_rows["sort_options"]] == [
        "Padrón: A a Z",
        "Padrón: Z a A",
        "Prioridad de atención",
        "Km restantes: menor a mayor",
        "Km restantes: mayor a menor",
        "Fecha estimada: más próxima",
    ]
    assert get([("sort", "padron_desc")])["items"][0]["padron"] == "QA-099"
    priority_rows = get([("sort", "priority")])["items"]
    assert all(
        row["preventive_state"].startswith(("Vencido", "Corresponde")) for row in priority_rows
    )
    assert [row["remaining_km"] for row in priority_rows] == sorted(
        row["remaining_km"] for row in priority_rows
    )
    assert get([("sort", "remaining_asc")])["items"][0]["padron"] == "QA-092"
    remaining_desc = get([("sort", "remaining_desc")])["items"][0]
    assert remaining_desc["padron"] == "QA-099" and remaining_desc["remaining_km"] == 1099
    filters = [
        ("states", "vencido"),
        ("states", "proximo"),
        ("next_mp", "MP1"),
        ("next_mp", "MP2"),
        ("offset", "25"),
    ]
    data = get(filters)
    assert data["total"] == 40 and len(data["items"]) == 15
    assert all(row["next_maintenance_type"] in {"MP1", "MP2"} for row in data["items"])
    assert all(row["preventive_state"].startswith(("Vencido", "Proximo")) for row in data["items"])
    assert data["fleet_total"] == 101
    assert data["next_mps"] == all_rows["next_mps"]
    assert data["state_options"] == all_rows["state_options"]
    assert get([("states", "vencido")])["total"] == 30  # includes exactly due MP4
    due = get([("states", "vencido"), ("next_mp", "MP4")])
    assert due["total"] == 10 and due["items"][0]["preventive_state"] == "Corresponde MP4"
    assert get([("next_mp", "MP2")])["total"] == 30  # includes Inoperativo, not reclassified
    assert get([("states", "sin_registro")])["total"] == 10  # missing calculation is distinct
    assert get([("states", "al_dia"), ("next_mp", "MP1")])["total"] == 0
    assert get([("next_mp", "MP99")])["total"] == 0
    assert get([("states", "proximo"), ("family", "FAMILIA A")])["total"] == 0
    assert get([("states", "proximo"), ("query", "QA-001")])["total"] == 1
    assert get([("state", "Proximo MP1")])["total"] == 10  # legacy exact parameter
    assert get([("states", "vencido"), ("states", "vencido")])["total"] == 30
    for params in (
        [("states", "Vencido MP1")],
        [("next_mp", "Sin registro")],
        [("state", "Proximo MP1"), ("states", "proximo")],
        [("sort", "unknown")],
    ):
        assert asyncio.run(_request("GET", "/preventivos/panel", params=params)).status_code == 422
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(CalculationRun)) == 1
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 0
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 0


def test_detail_reuses_calculated_status_in_vehicle_summary(session_factory) -> None:
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        run = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            status="published",
            rules_version="test",
            operations_cutoff_at=datetime.now(UTC),
            row_count=1,
            published_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        session.add(
            DerivedPreventiveStatus(
                calculation_run_id=run.id,
                batch_id=batch_id,
                padron="500",
                family="FAMILIA A",
                operational_status="OPERATIVO",
                current_odometer_km=Decimal("120000"),
                last_odometer_date=date(2026, 9, 1),
                last_maintenance_type="MP1",
                last_maintenance_date=date(2026, 8, 1),
                next_maintenance_type="MP2",
                interval_km=Decimal("15000"),
                target_odometer_km=Decimal("125000"),
                remaining_km=Decimal("5000"),
                base_state="Al dia",
                display_state="Al dia",
                issues=[],
            )
        )
        session.commit()

    detail = asyncio.run(_request("GET", "/preventivos/padrones/500"))
    assert detail.status_code == 200
    assert detail.json()["vehicle"]["preventive_state"] == "Al dia"
    assert detail.json()["vehicle"]["next_maintenance_type"] == "MP2"
    assert detail.json()["vehicle"]["remaining_km"] == 5000
    assert detail.json()["preventive_status"]["state"] == "Al dia"


@pytest.mark.parametrize("recommended, selected", [("MP2", "MP2"), ("MP9", "MP1")])
def test_plan_recommendation_comes_from_current_run_and_vehicle(
    session_factory, recommended, selected
):
    now = datetime.now(UTC)
    with session_factory.begin() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        for position in (1, 2):
            session.add(
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="PlanComponentes",
                    source_row_number=position + 10,
                    payload={
                        "FAMILIA": "FAMILIA A",
                        "ACTIVO_PLAN": "SI",
                        "DESCRIPCION_ERP": f"Inspección {position}",
                        "TIPOS_ACTIVIDAD": "INSPECCION",
                        "ACTIVIDADES": "Inspeccionar",
                        "MP_APLICA": f"MP{position}",
                    },
                )
            )
        runs = [
            CalculationRun(
                batch_id=batch_id,
                calculation_type="preventive_status",
                status="published",
                rules_version="qa",
                operations_cutoff_at=now,
                published_at=now - timedelta(days=age),
            )
            for age in (1, 0)
        ]
        session.add_all(runs)
        session.flush()
        for run, padron, recommendation in (
            (runs[0], "500", "MP1"),
            (runs[1], "501", "MP1"),
            (runs[1], "500", recommended),
        ):
            session.add(
                DerivedPreventiveStatus(
                    calculation_run_id=run.id,
                    batch_id=batch_id,
                    padron=padron,
                    family="FAMILIA A",
                    operational_status="OPERATIVO",
                    current_odometer_km=0,
                    last_maintenance_type="MP1",
                    next_maintenance_type=recommendation,
                    base_state="qa",
                    display_state="qa",
                    issues=[],
                )
            )
    response = asyncio.run(_request("GET", "/preventivos/padrones/500/plan-mantenimiento"))
    assert response.status_code == 200, response.text
    assert response.json()["available_mps"] == ["MP1", "MP2"]
    assert response.json()["maintenance_type"] == selected


def test_alert_action_is_separate_and_audited(session_factory) -> None:
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        run = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            status="published",
            rules_version="test",
            operations_cutoff_at=datetime.now(UTC),
            row_count=1,
            published_at=datetime.now(UTC),
        )
        alert = AlertCase(
            padron="500",
            alert_code="TEST_ALERT",
            source_key="test:500",
        )
        session.add_all([run, alert])
        session.flush()
        session.add(
            DerivedAlertOccurrence(
                calculation_run_id=run.id,
                alert_case_id=alert.id,
                title="Alerta de prueba",
                severity="review",
            )
        )
        session.commit()
        alert_id = alert.id

    rejected = asyncio.run(
        _request(
            "POST",
            f"/preventivos/alertas/{alert_id}/acciones",
            json={"status": "dismissed"},
        )
    )
    assert rejected.status_code == 422

    accepted = asyncio.run(
        _request(
            "POST",
            f"/preventivos/alertas/{alert_id}/acciones",
            json={"status": "dismissed", "dismissal_reason": "No corresponde."},
        )
    )
    assert accepted.status_code == 200
    assert accepted.json()["current_status"] == "dismissed"

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(AlertAction)) == 1
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 1


def test_component_catalog_correction_frequency_history_and_undo(session_factory) -> None:
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        actor_id = UUID("00000000-0000-0000-0000-000000000001")
        actor = Actor(id=actor_id, display_name="Administrador local")
        current_frequency = ComponentFrequencyOverride(
            component="ACEITE MOTOR",
            family="FAMILIA A",
            frequency_km=Decimal("60000"),
            reason="Valor inicial importado del plan.",
            created_by=actor_id,
            updated_by=actor_id,
        )
        session.add(actor)
        session.add(current_frequency)
        session.flush()
        session.add(
            AuditEvent(
                actor_id=actor_id,
                entity_type="component_frequency",
                entity_id=str(current_frequency.id),
                action="frequency_seeded",
                previous_values=None,
                new_values={
                    "frequency_km": 60000,
                    "active": True,
                    "version": 1,
                },
            )
        )
        session.add_all(
            [
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="Maestro",
                    source_row_number=22,
                    payload={
                        "Codigo Producto": "2801.0011.N",
                        "Descripcion ERP": "ACEITE SAE 50",
                        "Componente Controlado": "ACEITE MOTOR",
                        "Sistema": "SISTEMAS GENERALES",
                        "Activo en Ficha": "SI",
                    },
                ),
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="PlanComponentes",
                    source_row_number=33,
                    payload={
                        "FAMILIA": "FAMILIA A",
                        "ACTIVO_PLAN": "SI",
                        "CODIGO_PRODUCTO": "2801.0011.N",
                        "DESCRIPCION_ERP": "ACEITE SAE 50",
                        "TIPOS_ACTIVIDAD": "CAMBIO",
                        "ACTIVIDADES": "CAMBIAR ACEITE DE CAJA",
                        "FRECUENCIA_KM": 60000,
                        "MP_APLICA": "MP4",
                    },
                ),
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="Salidas",
                    source_row_number=44,
                    payload={
                        "Fecha Movimiento": "2026-08-28T00:00:00",
                        "Orden Mantenimiento": 12345,
                        "Codigo Producto": "2801.0011.N",
                        "Descripcion": "ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90",
                        "Cantidad": 2.5,
                        "Padron": 564,
                    },
                ),
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="PlanSecuencia",
                    source_row_number=2,
                    payload={
                        "FAMILIA": "FAMILIA A",
                        "MP_ACTUAL": "MP4",
                        "MP_SIGUIENTE_BASE": "MP1",
                        "INTERVALO_KM": 15000,
                        "ACTIVO": "SI",
                    },
                ),
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="PlanEspeciales",
                    source_row_number=2,
                    payload={
                        "FAMILIA": "FAMILIA A",
                        "MP_BASE": "MP4",
                        "MP_ESPECIAL": "MP5",
                        "KM_HITO_ESPECIAL": 120000,
                        "MULTIPLO_REPETICION_KM": 240000,
                        "TOLERANCIA_KM": 7500,
                        "ACTIVO": "SI",
                    },
                ),
            ]
        )
        session.commit()

    panel = asyncio.run(_request("GET", "/preventivos/componentes", params={"status": "correct"}))
    assert panel.status_code == 200, panel.text
    unfiltered = asyncio.run(_request("GET", "/preventivos/componentes", params={"sort": "status"}))
    assert unfiltered.status_code == 200, unfiltered.text
    item = next(row for row in panel.json()["items"] if row["code"] == "2801.0011.N")
    assert item["imported_component"] == "ACEITE MOTOR"
    assert item["status"] == "correct"
    assert item["observations"] == []
    pending = asyncio.run(_request("GET", "/preventivos/componentes", params={"status": "pending"}))
    assert "2801.0011.N" not in {row["code"] for row in pending.json()["items"]}
    assert item["plan_usages"][0]["maintenance_types"] == ["MP4"]
    assert item["erp_description"] == "ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90"
    assert item["erp_movement_count"] == 1
    assert item["erp_last_movement_date"] == "2026-08-28"
    assert item["erp_description_variants"] == 1

    description_search = asyncio.run(
        _request("GET", "/preventivos/componentes", params={"query": "GL-4"})
    )
    assert [row["code"] for row in description_search.json()["items"]] == ["2801.0011.N"]

    family_plan = asyncio.run(
        _request(
            "GET",
            "/preventivos/componentes/planes",
            params={"family": "FAMILIA A"},
        )
    )
    assert family_plan.status_code == 200, family_plan.text
    family_body = family_plan.json()
    assert family_body["family"] == "FAMILIA A"
    assert family_body["maintenance_types"] == ["MP1", "MP4", "MP5"]
    assert family_body["activities"][0]["parts"][0] == {
        "code": "2801.0011.N",
        "associated_codes": [],
        "is_active": True,
        "inactive_associated_codes": [],
        "substitution_version": None,
        "description": "ACEITE SAE 50",
        "component": "ACEITE MOTOR",
        "quantity_by_mp": {"MP4": None},
        "unit": "",
        "source_row": 33,
    }
    assert family_body["vehicle_count"] >= 0
    assert family_body["sequence_steps"] == [
        {
            "current_maintenance": "MP4",
            "next_maintenance": "MP1",
            "interval_km": 15000.0,
            "imported_interval_km": 15000.0,
            "override_version": None,
        }
    ]
    changed_interval = asyncio.run(
        _request(
            "POST",
            "/preventivos/componentes/planes/secuencia/intervalo",
            json={
                "family": "FAMILIA A",
                "current_maintenance": "MP4",
                "next_maintenance": "MP1",
                "interval_km": 18000,
                "reason": "Cambio aprobado para la familia.",
                "expected_version": None,
                "recalculate": True,
            },
        )
    )
    assert changed_interval.status_code == 200, changed_interval.text
    assert changed_interval.json()["interval_km"] == 18000
    assert changed_interval.json()["imported_interval_km"] == 15000
    override_version = changed_interval.json()["override_version"]
    sequence_path = "/preventivos/componentes/planes/secuencia/intervalo"
    sequence_scope = {
        "family": "FAMILIA A",
        "current_maintenance": "MP4",
        "next_maintenance": "MP1",
        "reason": "Prueba de revisión de intervalo.",
        "recalculate": False,
    }
    for value, status in (({"expected_version": None}, 409), ({"next_maintenance": "MP2"}, 404)):
        rejected = asyncio.run(
            _request(
                "POST",
                sequence_path,
                json={
                    **sequence_scope,
                    "interval_km": 19000,
                    "expected_version": override_version,
                    **value,
                },
            )
        )
        assert rejected.status_code == status, rejected.text
    with session_factory() as session:
        stored_interval = session.scalar(select(PlanSequenceIntervalOverride))
        assert stored_interval is not None
        assert float(stored_interval.interval_km) == 18000
        assert (
            session.scalar(
                select(func.count())
                .select_from(RecalculationJob)
                .where(RecalculationJob.trigger_entity_type == "plan_sequence_interval")
            )
            == 1
        )

    effective_plan = asyncio.run(
        _request(
            "GET",
            "/preventivos/componentes/planes",
            params={"family": "FAMILIA A"},
        )
    )
    assert effective_plan.json()["sequence_steps"][0]["interval_km"] == 18000

    restored_interval = asyncio.run(
        _request(
            "POST",
            "/preventivos/componentes/planes/secuencia/intervalo/restaurar",
            json={
                "family": "FAMILIA A",
                "current_maintenance": "MP4",
                "next_maintenance": "MP1",
                "reason": "Se restablece el plan importado.",
                "expected_version": override_version,
                "recalculate": True,
            },
        )
    )
    assert restored_interval.status_code == 200, restored_interval.text
    assert restored_interval.json()["interval_km"] == 15000
    assert restored_interval.json()["override_version"] is None
    with session_factory() as session:
        stored_interval = session.scalar(select(PlanSequenceIntervalOverride))
        assert not stored_interval.is_active and stored_interval.version == override_version + 1

    restore_again = asyncio.run(
        _request(
            "POST",
            sequence_path + "/restaurar",
            json={**sequence_scope, "expected_version": override_version + 1},
        )
    )
    assert restore_again.status_code == 404, restore_again.text
    replaced = {**sequence_scope, "interval_km": 19000}
    stale = asyncio.run(
        _request("POST", sequence_path, json={**replaced, "expected_version": override_version})
    )
    assert stale.status_code == 409, stale.text
    reactivated = asyncio.run(
        _request("POST", sequence_path, json={**replaced, "expected_version": None})
    )
    assert reactivated.status_code == 200, reactivated.text
    assert reactivated.json()["override_version"] == override_version + 2
    with session_factory() as session:
        stored_interval = session.scalars(select(PlanSequenceIntervalOverride)).one()
        assert stored_interval.is_active and stored_interval.interval_km == 19000
    assert family_body["special_maintenances"][0]["special_maintenance"] == "MP5"
    assert family_body["activities"][0]["component"] == "ACEITE MOTOR"
    assert family_body["activities"][0]["frequency_km"] == 60000
    assert family_body["activities"][0]["frequency_role"] == "component_interval"

    detail = asyncio.run(_request("GET", "/preventivos/componentes/2801.0011.N"))
    assert detail.status_code == 200, detail.text
    assert detail.json()["erp_descriptions"] == [
        {
            "description": "ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90",
            "movement_count": 1,
            "last_movement_date": "2026-08-28",
        }
    ]

    saved = asyncio.run(
        _request(
            "POST",
            "/preventivos/componentes/2801.0011.N/correccion",
            json={
                "component": "ACEITE CAJA",
                "system": "TRANSMISION",
                "equivalent_codes": ["0109.0012.N"],
                "frequency": {
                    "family": "FAMILIA A",
                    "frequency_km": 40000,
                },
            },
        )
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["item"]["effective_component"] == "ACEITE CAJA"
    assert body["item"]["status"] == "corrected"
    assert body["frequency_overrides"][0]["frequency_km"] == 40000
    assert body["erp_descriptions"][0]["description"].startswith("ACEITE DE TRANSMISIÓN")

    history = asyncio.run(_request("GET", "/preventivos/componentes/historial"))
    assert history.status_code == 200
    assert {row["entity_kind"] for row in history.json()} == {
        "classification",
        "frequency",
    }

    with session_factory() as session:
        classification = session.scalar(select(ComponentClassificationOverride))
        assert classification.equivalent_codes == ["0109.0012.N"]
        assert classification.reason == ""
        assert session.scalar(select(func.count()).select_from(ComponentFrequencyOverride)) == 2
        assert (
            session.scalar(
                select(func.count())
                .select_from(ComponentFrequencyOverride)
                .where(ComponentFrequencyOverride.is_active.is_(True))
            )
            == 2
        )
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 6
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 1
        from allin_persistence.performance_models import RecalculationTrigger

        assert session.scalar(select(func.count()).select_from(RecalculationTrigger)) == 3
        classification_id = classification.id
        version = classification.version

    undone = asyncio.run(
        _request(
            "POST",
            f"/preventivos/componentes/correcciones/classification/{classification_id}/deshacer",
            json={
                "expected_version": version,
                "reason": "Se requiere una revisión adicional.",
            },
        )
    )
    assert undone.status_code == 200, undone.text
    with session_factory() as session:
        classification = session.get(ComponentClassificationOverride, classification_id)
        assert classification.is_active is False
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 7
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 1
        assert session.scalar(select(func.count()).select_from(RecalculationTrigger)) == 4


def test_plan_substitutes_start_from_component_codes_and_save_per_primary(
    session_factory, monkeypatch
) -> None:
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        session.add_all(
            [
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="Maestro",
                    source_row_number=10 + index,
                    payload={
                        "Codigo Producto": code,
                        "Componente Controlado": component,
                        "Sistema": "MOTOR",
                        "Activo en Ficha": "SI",
                    },
                )
                for index, (code, component) in enumerate(
                    [
                        ("OIL-BASE", "ACEITE RUBIA"),
                        ("OIL-ALT-1", "ACEITE RUBIA"),
                        ("OIL-ALT-2", "ACEITE DISTINTO"),
                    ]
                )
            ]
        )
        session.add(
            ImportedSourceRow(
                batch_id=batch_id,
                source_alias="PlanComponentes",
                source_row_number=20,
                payload={
                    "FAMILIA": "FAMILIA A",
                    "ACTIVO_PLAN": "SI",
                    "CODIGO_PRODUCTO": "OIL-BASE",
                    "DESCRIPCION_ERP": "Aceite Rubia",
                    "ACTIVIDADES": "CAMBIAR ACEITE",
                    "TIPOS_ACTIVIDAD": "CAMBIO",
                    "MP_APLICA": "MP1",
                    "FRECUENCIA_KM": 15000,
                },
            )
        )
        session.commit()

    def plan_part():
        response = asyncio.run(_request("GET", "/preventivos/componentes/planes"))
        assert response.status_code == 200, response.text
        return response.json()["activities"][0]["parts"][0]

    assert plan_part()["associated_codes"] == ["OIL-ALT-1"]
    for invalid_codes in ([" oil-base "], ["OIL-ALT-1", " oil-alt-1 "], [" "]):
        rejected = asyncio.run(
            _request(
                "POST",
                "/preventivos/componentes/planes/sustitutos",
                json={"primary_code": "OIL-BASE", "substitute_codes": invalid_codes},
            )
        )
        assert rejected.status_code == 422
        assert plan_part()["associated_codes"] == ["OIL-ALT-1"]

    refresh = Session.refresh
    actor_locks = []

    def observe_actor_lock(session, instance, *args, **kwargs):
        if isinstance(instance, Actor) and "with_for_update" in kwargs:
            actor_locks.append(kwargs["with_for_update"])
        return refresh(session, instance, *args, **kwargs)

    monkeypatch.setattr(Session, "refresh", observe_actor_lock)
    saved = asyncio.run(
        _request(
            "POST",
            "/preventivos/componentes/planes/sustitutos",
            json={
                "primary_code": "OIL-BASE",
                "substitute_codes": ["OIL-ALT-2"],
                "expected_version": None,
            },
        )
    )
    assert saved.status_code == 200, saved.text
    assert actor_locks == [True]
    assert saved.json()["version"] == 1
    assert plan_part()["associated_codes"] == ["OIL-ALT-2"]
    assert plan_part()["substitution_version"] == 1
    inactive = asyncio.run(
        _request("PATCH", "/preventivos/componentes/OIL-ALT-2/estado", json={"active": False})
    )
    assert inactive.status_code == 200, inactive.text
    assert plan_part()["associated_codes"] == ["OIL-ALT-2"]
    assert plan_part()["inactive_associated_codes"] == ["OIL-ALT-2"]
    with session_factory() as session:
        assert session.scalar(select(PlanCodeSubstitution)).substitute_codes == ["OIL-ALT-2"]
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.entity_type == "plan_code_substitution")
            )
            == 1
        )
    stale = asyncio.run(
        _request(
            "POST",
            "/preventivos/componentes/planes/sustitutos",
            json={
                "primary_code": "OIL-BASE",
                "substitute_codes": [],
                "expected_version": None,
            },
        )
    )
    assert stale.status_code == 409
    removed = asyncio.run(
        _request(
            "POST",
            "/preventivos/componentes/planes/sustitutos",
            json={
                "primary_code": "OIL-BASE",
                "substitute_codes": [],
                "expected_version": 1,
            },
        )
    )
    assert removed.status_code == 200, removed.text
    assert removed.json()["version"] == 2
    assert plan_part()["associated_codes"] == []
    assert plan_part()["substitution_version"] == 2
    rejected = asyncio.run(
        _request(
            "POST",
            "/preventivos/componentes/planes/sustitutos",
            json={
                "primary_code": "OIL-BASE",
                "substitute_codes": ["OIL-ALT-2"],
                "expected_version": 2,
            },
        )
    )
    assert rejected.status_code == 422
    assert plan_part()["associated_codes"] == []
    assert (
        asyncio.run(
            _request("PATCH", "/preventivos/componentes/OIL-BASE/estado", json={"active": False})
        ).status_code
        == 200
    )
    assert plan_part()["is_active"] is False


def test_frequency_undo_restores_previous_current_value(session_factory) -> None:
    actor_id = UUID("00000000-0000-0000-0000-000000000001")
    with session_factory() as session:
        actor = Actor(id=actor_id, display_name="Administrador local")
        current = ComponentFrequencyOverride(
            component="FILTRO ACEITE",
            family="FAMILIA A",
            frequency_km=Decimal("30000"),
            reason="Valor inicial importado del plan.",
            created_by=actor_id,
            updated_by=actor_id,
        )
        session.add(actor)
        session.add(current)
        session.flush()
        session.add(
            AuditEvent(
                actor_id=actor_id,
                entity_type="component_frequency",
                entity_id=str(current.id),
                action="frequency_seeded",
                previous_values=None,
                new_values={"frequency_km": 30000, "active": True, "version": 1},
            )
        )
        _set_frequency_record(
            session,
            actor,
            component="FILTRO ACEITE",
            family="FAMILIA A",
            frequency_km=45000,
            reason="Cambio de prueba.",
        )
        session.commit()
        correction_id = current.id
        current_version = current.version

    undone = asyncio.run(
        _request(
            "POST",
            f"/preventivos/componentes/correcciones/frequency/{correction_id}/deshacer",
            json={
                "expected_version": current_version,
                "reason": "Volver al valor anterior.",
                "recalculate": False,
            },
        )
    )
    assert undone.status_code == 200, undone.text
    with session_factory() as session:
        restored = session.get(ComponentFrequencyOverride, correction_id)
        assert restored.is_active is True
        assert float(restored.frequency_km) == 30000
        assert restored.version == 3


def test_controlled_component_mode_renames_and_manages_codes_atomically(
    session_factory,
) -> None:
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        session.add_all(
            [
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="Maestro",
                    source_row_number=10,
                    payload={
                        "Codigo Producto": "A.N",
                        "Descripcion ERP": "ACEITE A",
                        "Componente Controlado": "ACEITE MOTOR",
                        "Sistema": "SISTEMAS GENERALES",
                        "Activo en Ficha": "SI",
                    },
                ),
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="Maestro",
                    source_row_number=11,
                    payload={
                        "Codigo Producto": "B.N",
                        "Descripcion ERP": "ACEITE B",
                        "Componente Controlado": "ACEITE MOTOR",
                        "Sistema": "SISTEMAS GENERALES",
                        "Activo en Ficha": "SI",
                    },
                ),
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="Maestro",
                    source_row_number=12,
                    payload={
                        "Codigo Producto": "C.N",
                        "Descripcion ERP": "ACEITE C",
                        "Componente Controlado": None,
                        "Sistema": None,
                        "Activo en Ficha": "SI",
                    },
                ),
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="PlanComponentes",
                    source_row_number=20,
                    payload={
                        "FAMILIA": "FAMILIA A",
                        "ACTIVO_PLAN": "SI",
                        "CODIGO_PRODUCTO": "A.N",
                        "DESCRIPCION_ERP": "ACEITE A",
                        "TIPOS_ACTIVIDAD": "CAMBIO",
                        "ACTIVIDADES": "CAMBIAR ACEITE",
                        "FRECUENCIA_KM": 10000,
                        "MP_APLICA": "MP1",
                    },
                ),
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="Salidas",
                    source_row_number=30,
                    payload={
                        "Codigo Producto": "A.N",
                        "Descripcion": "ACEITE MOTOR SAE 15W40",
                        "Fecha Movimiento": "2026-08-20T00:00:00",
                    },
                ),
            ]
        )
        session.commit()

    panel = asyncio.run(_request("GET", "/preventivos/componentes/agrupados"))
    assert panel.status_code == 200, panel.text
    group = next(value for value in panel.json()["items"] if value["component"] == "ACEITE MOTOR")
    assert group["codes"] == ["A.N", "B.N"]

    detail = asyncio.run(
        _request(
            "GET",
            "/preventivos/componentes/agrupados/detalle",
            params={"component": "ACEITE MOTOR"},
        )
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["codes"][0]["erp_descriptions"][0]["description"] == (
        "ACEITE MOTOR SAE 15W40"
    )

    saved = asyncio.run(
        _request(
            "POST",
            "/preventivos/componentes/agrupados/correccion",
            json={
                "current_component": "ACEITE MOTOR",
                "component": "LUBRICANTE MOTOR",
                "system": "MOTOR",
                "codes": ["A.N", "C.N"],
                "expected_codes": ["A.N", "B.N"],
                "classification_versions": {"A.N": None, "B.N": None},
                "frequencies": [
                    {
                        "family": "FAMILIA A",
                        "frequency_km": 12000,
                        "expected_version": None,
                    }
                ],
            },
        )
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["group"]["component"] == "LUBRICANTE MOTOR"
    assert saved.json()["group"]["codes"] == ["A.N", "C.N"]
    assert saved.json()["frequencies"][0]["frequency_km"] == 12000

    refreshed = asyncio.run(_request("GET", "/preventivos/componentes/agrupados"))
    assert refreshed.status_code == 200, refreshed.text
    assert any(value["component"] == "LUBRICANTE MOTOR" for value in refreshed.json()["items"])
    assert not any(value["component"] == "ACEITE MOTOR" for value in refreshed.json()["items"])

    removed = asyncio.run(_request("GET", "/preventivos/componentes/B.N"))
    assert removed.json()["item"]["status"] == "unclassified"
    assert removed.json()["item"]["effective_component"] == ""
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 1
        assert session.scalar(select(func.count()).select_from(ComponentFrequencyOverride)) == 1
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 4


def test_outside_plan_component_saves_independent_frequency_and_compatibility(
    session_factory,
) -> None:
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        session.add_all(
            [
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="Maestro",
                    source_row_number=60,
                    payload={
                        "Codigo Producto": "ALT-A.N",
                        "Descripcion ERP": "ALTERNADOR A",
                        "Componente Controlado": "ALTERNADOR",
                        "Sistema": "ELECTRICO",
                        "Activo en Ficha": "SI",
                    },
                ),
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="Maestro",
                    source_row_number=61,
                    payload={
                        "Codigo Producto": "ALT-B.N",
                        "Descripcion ERP": "ALTERNADOR B",
                        "Componente Controlado": "ALTERNADOR",
                        "Sistema": "ELECTRICO",
                        "Activo en Ficha": "SI",
                    },
                ),
            ]
        )
        session.commit()

    detail = asyncio.run(
        _request(
            "GET",
            "/preventivos/componentes/agrupados/detalle",
            params={"component": "ALTERNADOR"},
        )
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["is_in_plan"] is False
    assert detail.json()["available_families"] == ["FAMILIA A"]
    assert detail.json()["independent_policy"] is None

    saved = asyncio.run(
        _request(
            "POST",
            "/preventivos/componentes/agrupados/correccion",
            json={
                "current_component": "ALTERNADOR",
                "component": "ALTERNADOR",
                "system": "ELECTRICO",
                "codes": ["ALT-A.N", "ALT-B.N"],
                "expected_codes": ["ALT-A.N", "ALT-B.N"],
                "classification_versions": {"ALT-A.N": None, "ALT-B.N": None},
                "frequencies": [],
                "independent_policy": {
                    "default_frequency_km": 180000,
                    "vary_by_code": True,
                    "vary_by_family": True,
                    "restrict_codes_by_family": True,
                    "frequency_rules": [
                        {
                            "code": "ALT-B.N",
                            "family": "FAMILIA A",
                            "frequency_km": 150000,
                        }
                    ],
                    "code_families": [
                        {"code": "ALT-A.N", "families": ["FAMILIA A"]},
                        {"code": "ALT-B.N", "families": ["FAMILIA A"]},
                    ],
                    "expected_version": None,
                },
                "reason": "Se define el control independiente.",
            },
        )
    )
    assert saved.status_code == 200, saved.text
    policy = saved.json()["independent_policy"]
    assert policy["default_frequency_km"] == 180000
    assert policy["frequency_rules"][0]["frequency_km"] == 150000
    assert policy["restrict_codes_by_family"] is True
    with session_factory() as session:
        stored = session.scalar(select(IndependentComponentPolicy))
        assert stored is not None
        assert stored.version == 1
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 1
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.entity_type == "independent_component_policy")
            )
            == 1
        )


def test_analysis_general_filters_published_movements_and_builds_ranking(session_factory):
    with session_factory() as session:
        batch = session.scalar(select(ImportBatch))
        run = CalculationRun(
            batch_id=batch.id,
            calculation_type="preventive_status",
            status="published",
            rules_version="test",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        common = {
            "calculation_run_id": run.id,
            "batch_id": batch.id,
            "family": "FAMILIA A",
            "description": "REPUESTO ERP",
            "quantity": Decimal("1"),
            "unit": "GLN",
            "condition": "NUEVO",
            "movement_count": 1,
            "frequency_km": Decimal("15000"),
            "reference_price": Decimal("100"),
            "currency": "PEN",
            "odometer_km": Decimal("50000"),
        }
        session.add_all(
            [
                DerivedAnalysisMovement(
                    **common,
                    movement_date=date(2026, 8, 1),
                    movement_month="2026-08",
                    work_order="OT-1",
                    padron="500",
                    code="A.N",
                    component="ACEITE MOTOR",
                    system="MOTOR",
                    estimated_cost=Decimal("100"),
                ),
                DerivedAnalysisMovement(
                    **common,
                    movement_date=date(2026, 9, 1),
                    movement_month="2026-09",
                    work_order="OT-2",
                    padron="501",
                    code="B.N",
                    component="ACEITE MOTOR",
                    system="MOTOR",
                    estimated_cost=None,
                ),
                DerivedAnalysisMovement(
                    **common,
                    movement_date=date(2026, 9, 2),
                    movement_month="2026-09",
                    work_order="OT-3",
                    padron="500",
                    code="C.N",
                    component="FORRO",
                    system="FRENOS",
                    estimated_cost=Decimal("200"),
                ),
            ]
        )
        session.commit()

    response = asyncio.run(
        _request(
            "GET",
            "/analisis/general?component=ACEITE%20MOTOR&ranking_dimension=padron",
        )
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["rules_version"] == "analysis-general-v4-all-net-outputs"
    assert payload["kpis"]["outputs"] == 2
    assert payload["kpis"]["estimated_cost"] == 100
    assert payload["kpis"]["priced_outputs"] == 1
    assert payload["kpis"]["unpriced_outputs"] == 1
    assert [point["month"] for point in payload["evolution"]] == ["2026-08", "2026-09"]
    assert [item["label"] for item in payload["ranking"]] == ["500", "501"]
    assert payload["options"]["components"] == ["ACEITE MOTOR", "FORRO"]

    component = asyncio.run(
        _request(
            "GET",
            "/analisis/componentes?component=ACEITE%20MOTOR&system=MOTOR&ranking_dimension=code",
        )
    )
    assert component.status_code == 200, component.text
    component_payload = component.json()
    assert component_payload["rules_version"] == "analysis-component-v2"
    assert component_payload["selection_required"] is False
    assert component_payload["component"] == "ACEITE MOTOR"
    assert component_payload["system"] == "MOTOR"
    assert component_payload["kpis"]["outputs"] == 2
    assert component_payload["kpis"]["unpriced_outputs"] == 1
    assert component_payload["quantities_by_unit"] == [
        {"unit": "GLN", "quantity": 2.0, "outputs": 2}
    ]
    assert [item["label"] for item in component_payload["ranking"]] == ["A.N", "B.N"]
    assert component_payload["recent_total"] == 2
    assert len(component_payload["recent_movements"]) == 2

    component_picker = asyncio.run(_request("GET", "/analisis/componentes"))
    assert component_picker.status_code == 200
    assert component_picker.json()["selection_required"] is True
    assert component_picker.json()["component_options"] == [
        {"component": "ACEITE MOTOR", "system": "MOTOR"},
        {"component": "FORRO", "system": "FRENOS"},
    ]

    invalid = asyncio.run(
        _request("GET", "/analisis/general?date_from=2026-09-02&date_to=2026-09-01")
    )
    assert invalid.status_code == 422

    multi = asyncio.run(
        _request(
            "GET",
            "/analisis/general",
            params=[
                ("component", "ACEITE MOTOR"),
                ("component", "FORRO"),
                ("component", "FORRO"),
                ("system", "MOTOR"),
                ("system", "FRENOS"),
                ("padron", "500"),
            ],
        )
    )
    assert multi.status_code == 200, multi.text
    assert multi.json()["kpis"]["outputs"] == 2
    assert multi.json()["kpis"]["estimated_cost"] == 300
    assert multi.json()["options"]["padrones"] == ["500", "501"]

    multi_component = asyncio.run(
        _request(
            "GET",
            "/analisis/componentes",
            params=[
                ("component", "ACEITE MOTOR"),
                ("system", "MOTOR"),
                ("family", "OTRA"),
                ("family", "FAMILIA A"),
                ("padron", "500"),
                ("padron", "501"),
                ("condition", "nuevo"),
                ("condition", "reparado"),
                ("unit", "gln"),
                ("unit", "un"),
            ],
        )
    )
    assert multi_component.status_code == 200, multi_component.text
    assert multi_component.json()["kpis"]["outputs"] == 2


@pytest.mark.parametrize(
    "query,expected",
    [
        ("828", ["828"]),
        (" 828 ", ["828"]),
        ("82", []),
        ("AWE-828", []),
        ("", ["2032", "500", "828", "8280"]),
    ],
)
def test_ficha_search_matches_only_exact_padron(session_factory, query, expected):
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        session.add_all(
            ImportedVehicle(
                batch_id=batch_id,
                source_row_number=20 + index,
                padron=padron,
                plate=plate,
                family="FAMILIA A",
                operational_status="OPERATIVO",
            )
            for index, (padron, plate) in enumerate(
                [("828", "AXF-949"), ("2032", "AWE-828"), ("8280", "QA-123")]
            )
        )
        session.commit()
    response = asyncio.run(_request("GET", "/ficha/padrones", params={"query": query}))
    assert response.status_code == 200, response.text
    assert response.json()["total"] == len(expected)
    assert [item["padron"] for item in response.json()["items"]] == expected


@pytest.mark.parametrize("path", ["/preventivos/panel", "/ficha/padrones"])
def test_multiple_families_filter_before_pagination(session_factory, path):
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        session.add_all(
            [
                ImportedVehicle(
                    batch_id=batch_id,
                    source_row_number=20 + i,
                    padron=str(600 + i),
                    family=family,
                    operational_status=state,
                )
                for i, (family, state) in enumerate(
                    [
                        ("FAMILIA B", "OPERATIVO"),
                        ("FAMILIA C", "INOPERATIVO"),
                        ("FAMILIA B", "OPERATIVO"),
                    ]
                )
            ]
        )
        session.commit()
    response = asyncio.run(
        _request(
            "GET",
            path,
            params=[
                ("family", "FAMILIA A"),
                ("family", "FAMILIA B"),
                ("operational_status", "OPERATIVO"),
                ("operational_status", "OTRO"),
                ("offset", "1"),
                ("limit", "1"),
            ],
        )
    )
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 3
    assert response.json()["items"][0]["padron"] == "600"
    assert response.json()["families"] == ["FAMILIA A", "FAMILIA B", "FAMILIA C"]
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 0
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 0


def test_repeated_outputs_combines_multiple_types_and_severities(session_factory):
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        run = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            status="published",
            rules_version="test",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        for i, (case_type, severity, padron) in enumerate(
            [
                ("REPEATED", "HIGH", "500"),
                ("CLOSE_OUTPUT", "MEDIUM", "501"),
                ("REVIEW", "REVIEW", "500"),
                ("REPEATED", "HIGH", "502"),
            ]
        ):
            session.add(
                DerivedRepeatedOutputCase(
                    calculation_run_id=run.id,
                    batch_id=batch_id,
                    case_key=f"case-{i}",
                    case_type=case_type,
                    reason_code="QA",
                    severity=severity,
                    padron=padron,
                    family="FAMILIA A",
                    component="FILTRO",
                    system="MOTOR",
                    start_date=date(2026, 9, 1),
                    end_date=date(2026, 9, 2),
                    unit="UN",
                    event_count=2,
                    codes=["FILTRO.N"],
                    median_scope="",
                    median_sample_count=0,
                    incomplete=False,
                    issues=[],
                    events=[],
                )
            )
        session.commit()
    response = asyncio.run(
        _request(
            "GET",
            "/analisis/salidas-repetidas",
            params=[
                ("case_type", "repeated"),
                ("case_type", "close_output"),
                ("severity", "high"),
                ("severity", "medium"),
                ("padron", "500"),
                ("padron", "501"),
                ("limit", "1"),
            ],
        )
    )
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 2
    assert len(response.json()["items"]) == 1
    assert response.json()["counts"] == {"REPEATED": 1, "CLOSE_OUTPUT": 1}
    assert response.json()["padrones"] == ["500", "501", "502"]


def test_alert_lists_batch_latest_actions_without_per_alert_queries(session_factory):
    with session_factory() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        run = CalculationRun(
            batch_id=batch_id,
            calculation_type="preventive_status",
            status="published",
            rules_version="test",
            operations_cutoff_at=datetime.now(UTC),
            row_count=12,
            published_at=datetime.now(UTC),
        )
        actor = Actor(id=uuid4(), display_name="Test")
        session.add_all([run, actor])
        session.flush()
        for i in range(12):
            alert = AlertCase(padron="500", alert_code=f"TEST_{i:02d}", source_key=f"alert:{i}")
            session.add(alert)
            session.flush()
            session.add(
                DerivedAlertOccurrence(
                    calculation_run_id=run.id,
                    alert_case_id=alert.id,
                    title="Test",
                    severity="review",
                )
            )
            if i:
                for age, status in ((2, "reviewed"), (1, "resolved")):
                    session.add(
                        AlertAction(
                            alert_case_id=alert.id,
                            actor_id=actor.id,
                            status=status,
                            occurred_at=datetime.now(UTC) - timedelta(days=age),
                        )
                    )
        session.commit()
        engine = session.bind
    queries = []

    def observed(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            queries.append(True)

    event.listen(engine, "before_cursor_execute", observed)
    try:
        for path in ("/preventivos/alertas", "/preventivos/padrones/500/alertas"):
            queries.clear()
            response = asyncio.run(_request("GET", path))
            assert response.status_code == 200
            assert len(queries) == 4
            values = {row["alert_code"]: row for row in response.json()}
            assert len(values) == 12
            assert values["TEST_00"]["current_status"] == "pending"
            assert all(
                values[f"TEST_{i:02d}"]["current_status"] == "resolved" for i in range(1, 12)
            )
    finally:
        event.remove(engine, "before_cursor_execute", observed)


def test_alert_reads_scope_and_audits_previous_and_latest_values(session_factory):
    now = datetime.now(UTC)
    with session_factory.begin() as session:
        batch_id = session.scalar(select(ImportBatch.id))
        runs = [
            CalculationRun(
                batch_id=batch_id,
                calculation_type="preventive_status",
                status="published",
                rules_version="qa",
                operations_cutoff_at=now,
                published_at=now - timedelta(days=age),
            )
            for age in (1, 0)
        ]
        cases = [
            AlertCase(padron=padron, alert_code=code, source_key=f"qa:{code}")
            for padron, code in (("500", "OWN"), ("500", "OLD"), ("501", "OTHER"))
        ]
        session.add_all([*runs, *cases])
        session.flush()
        for run, case, title, age in (
            (runs[0], cases[0], "Versión anterior", 2),
            (runs[1], cases[0], "Versión actual", 1),
            (runs[0], cases[1], "Solo anterior", 2),
            (runs[1], cases[2], "Otro padrón", 1),
        ):
            session.add(
                DerivedAlertOccurrence(
                    calculation_run_id=run.id,
                    alert_case_id=case.id,
                    title=title,
                    severity="review",
                    created_at=now - timedelta(days=age),
                )
            )
        own_id = cases[0].id

    own = asyncio.run(_request("GET", "/preventivos/padrones/500/alertas"))
    all_alerts = asyncio.run(_request("GET", "/preventivos/alertas"))
    assert own.status_code == all_alerts.status_code == 200
    assert [row["alert_code"] for row in own.json()] == ["OWN"]
    assert [row["alert_code"] for row in all_alerts.json()] == ["OWN", "OTHER"]

    for status, previous in (("reviewed", "pending"), ("resolved", "reviewed")):
        action = asyncio.run(
            _request("POST", f"/preventivos/alertas/{own_id}/acciones", json={"status": status})
        )
        assert action.status_code == 200, action.text
        assert action.json()["title"] == "Versión actual"
        with session_factory() as session:
            audit = session.scalar(
                select(AuditEvent).where(AuditEvent.new_values["status"].as_string() == status)
            )
            assert audit.previous_values["status"] == previous


def test_package_descriptions_follow_selected_batch_and_include_other_recorded_codes(
    session_factory,
):
    """The evidence code is not necessarily the planned reference; never borrow latest labels."""
    now = datetime.now(UTC)
    run_ids = []
    with session_factory() as session:
        first_batch = session.scalar(select(ImportBatch))
        second_batch = ImportBatch(
            batch_key="later-labels",
            source_path="private",
            status="published",
            source_created_at=now,
            manifest={},
            row_count=2,
            published_at=now + timedelta(days=1),
        )
        session.add(second_batch)
        session.flush()
        session.add(
            ImportedVehicle(
                batch_id=second_batch.id,
                source_row_number=2,
                padron="500",
                family="FAMILIA A",
            )
        )
        for index, batch in enumerate((first_batch, second_batch)):
            run = CalculationRun(
                batch_id=batch.id,
                calculation_type="preventive_status",
                status="published",
                rules_version="qa",
                operations_cutoff_at=now,
                published_at=now + timedelta(days=index),
            )
            session.add(run)
            session.flush()
            run_ids.append(run.id)
            for row, code in enumerate(("PLAN.N", "RECORDED.N"), 2):
                session.add(
                    ImportedSourceRow(
                        batch_id=batch.id,
                        source_alias="Maestro",
                        source_row_number=row,
                        payload={
                            "Codigo Producto": code,
                            "Descripcion ERP": f"{code} batch {index}",
                        },
                    )
                )
            progress = {
                "frequency_km": 15000,
                "frequency_source": "Componente",
                "frequency_source_rows": [],
                "distance_km": 6000,
                "percent": 40,
                "bar_percent": 40,
                "remaining_km": 9000,
                "over_plan": False,
                "distance_label": "",
                "reason": "",
                "evidence": {
                    "date": "2026-09-01",
                    "work_order": "QA",
                    "odometer_km": 100000,
                    "quantity": 1,
                    "unit": "UN",
                    "codes": ["RECORDED.N", "UNKNOWN.N"],
                    "condition": "Nuevo",
                    "resolution": "qa",
                    "source_rows": [],
                    "cancellation_rows": [],
                    "kind": "erp_evidence",
                },
            }
            package = {
                **asdict(next_maintenance_package("FAMILIA A", "Sin registro", False, {})),
                "sources": [],
                "changes": [
                    {
                        "source_row": 2,
                        "master_source_rows": [],
                        "kind": "change",
                        "code": "PLAN.N",
                        "description": "PLANNED PRODUCT",
                        "component": "FILTRO",
                        "system": "MOTOR",
                        "activity": "Cambio",
                        "activity_types": ["CAMBIO"],
                        "quantity": 1,
                        "unit": "UN",
                        "warnings": [],
                        "progress": progress,
                    }
                ],
            }
            calculated = calculate_preventive_status(
                padron="500",
                family="FAMILIA A",
                operational_status="OPERATIVO",
                readings=[],
                maintenance_events=[],
                plan=build_preventive_plan([], []),
                cutoff_date=date(2026, 9, 3),
            )
            session.add(
                DerivedPreventiveStatus(
                    **_status_row(calculated, run.id, batch.id),
                    next_maintenance_package=package,
                )
            )
        session.commit()

    for index, run_id in enumerate(run_ids):
        response = asyncio.run(
            _request(
                "GET",
                "/preventivos/padrones/500",
                params={"calculation_id": str(run_id)},
            )
        )
        assert response.status_code == 200, response.text
        package = response.json()["next_maintenance_package"]
        assert package["calculation_id"] == str(run_id)
        assert package["code_descriptions"] == {
            "PLAN.N": f"PLAN.N batch {index}",
            "RECORDED.N": f"RECORDED.N batch {index}",
        }
        assert package["changes"][0]["progress"]["evidence"]["codes"] == [
            "RECORDED.N",
            "UNKNOWN.N",
        ]
    latest = asyncio.run(_request("GET", "/preventivos/padrones/500"))
    assert latest.json()["next_maintenance_package"]["code_descriptions"]["RECORDED.N"] == (
        "RECORDED.N batch 1"
    )
