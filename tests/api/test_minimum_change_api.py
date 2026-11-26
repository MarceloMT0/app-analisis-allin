from datetime import UTC, datetime, timedelta
from uuid import uuid4

from allin_persistence import (
    AuditEvent,
    ComponentMinimumQuantity,
    DerivedAnalysisMovement,
    ImportBatch,
    ImportedSourceRow,
    RecalculationJob,
)
from allin_persistence.minimum_change import ComponentMinimumSettings
from sqlalchemy import func, select
from test_analysis_outputs import seed as seed_analysis
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/preventivos/componentes/mesa/cantidades-minimas"
SCOPE = {"component": "ACEITE MOTOR", "system": "MOTOR"}


def test_minimum_change_audit_restore_import_precedence_and_concurrency(db):
    factory, _, batch = db
    with factory() as session:
        raw = session.scalar(
            select(ImportedSourceRow).where(
                ImportedSourceRow.batch_id == batch,
                ImportedSourceRow.source_alias == "Maestro",
                ImportedSourceRow.payload["Codigo Producto"].as_string() == "OIL15",
            )
        )
        raw.payload = {**raw.payload, "Cantidad Minima Cambio": 2}
        session.commit()
    response = request("GET", BASE, params=SCOPE)
    assert response.status_code == 200, response.text
    item = response.json()["general"]
    assert item["quantity"] == 2
    assert response.json()["settings_version"] is None
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ComponentMinimumQuantity)) == 0
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 0
    payload = {
        **SCOPE,
        "scope": "component",
        "quantity": 1,
        "expected_version": None,
        "expected_batch_key": "QA",
    }
    response = request("PUT", BASE, json=payload)
    assert response.status_code == 200, response.text
    saved = response.json()["general"]
    assert (saved["quantity"], saved["source"], response.json()["settings_version"]) == (
        1,
        "component",
        1,
    )
    assert request("PUT", BASE, json=payload).status_code == 409
    with factory() as session:
        assert session.scalar(select(ComponentMinimumSettings.default_quantity)) == 1
        assert session.scalar(select(func.count()).select_from(ComponentMinimumQuantity)) == 0
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 1
        assert session.scalar(select(RecalculationJob.job_type)) == "preventive_status"
        assert (
            session.scalar(
                select(ImportedSourceRow.payload["Cantidad Minima Cambio"]).where(
                    ImportedSourceRow.batch_id == batch,
                    ImportedSourceRow.source_alias == "Maestro",
                    ImportedSourceRow.payload["Codigo Producto"].as_string() == "OIL15",
                )
            )
            == 2
        )
        new_batch = ImportBatch(
            id=uuid4(),
            batch_key="NEXT",
            source_path="private",
            status="published",
            source_created_at=datetime.now(UTC),
            manifest={},
            published_at=datetime.now(UTC) + timedelta(seconds=1),
        )
        session.add(new_batch)
        session.flush()
        session.add(
            ImportedSourceRow(
                batch_id=new_batch.id,
                source_alias="Maestro",
                source_row_number=2,
                payload={**raw.payload, "Cantidad Minima Cambio": 3},
            )
        )
        session.commit()
    later = request("GET", BASE, params=SCOPE).json()
    assert (later["general"]["quantity"], later["imported_quantities"]) == (1, [3])
    assert request("PUT", BASE, json={**payload, "expected_version": 1}).status_code == 409
    response = request(
        "PUT",
        BASE,
        json={**payload, "quantity": None, "expected_version": 1, "expected_batch_key": "NEXT"},
    )
    assert response.status_code == 200, response.text
    restored = response.json()["general"]
    assert (restored["quantity"], restored["source"], response.json()["settings_version"]) == (
        3,
        "excel",
        2,
    )
    with factory() as session:
        assert session.scalar(select(ComponentMinimumSettings.default_quantity)) is None
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.entity_type == "component_minimum_quantity")
            )
            == 2
        )
    history = request("GET", "/preventivos/componentes/historial")
    assert history.status_code == 200
    assert history.json()[0]["entity_kind"] == "minimum_quantity"


def test_endpoint_rejects_code_variant_and_invalid_quantity(db):
    payload = {**SCOPE, "quantity": 1, "expected_batch_key": "QA"}
    for value in [0, -1, "NaN", "Infinity", "0.0000001"]:
        assert request("PUT", BASE, json={**payload, "quantity": value}).status_code == 422
    for scope in ["code", "variant"]:
        assert request("PUT", BASE, json={**payload, "scope": scope}).status_code == 422
    assert request("PUT", BASE, json={**payload, "code": "OIL15"}).status_code == 422
    assert request("PUT", BASE, json={**payload, "system": "OTHER"}).status_code == 409


def test_get_shares_highest_imported_minimum_and_supports_exact_system(db):
    factory, _, batch = db
    with factory() as session:
        rows = list(
            session.scalars(
                select(ImportedSourceRow).where(
                    ImportedSourceRow.batch_id == batch,
                    ImportedSourceRow.source_alias == "Maestro",
                )
            )
        )
        for index, row in enumerate(rows, 1):
            row.payload = {**row.payload, "Cantidad Minima Cambio": index}
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Maestro",
                source_row_number=99,
                payload={
                    "Codigo Producto": "EMPTY.N",
                    "Componente Controlado": SCOPE["component"],
                    "Sistema": "",
                    "Cantidad Minima Cambio": 10,
                },
            )
        )
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Maestro",
                source_row_number=100,
                payload={
                    "Codigo Producto": "CABINA-QA.N",
                    "Componente Controlado": SCOPE["component"],
                    "Sistema": "CABINA",
                    "Activo en Ficha": "SI",
                },
            )
        )
        session.commit()
    data = request("GET", BASE, params=SCOPE).json()
    assert data["general"]["quantity"] == max(data["imported_quantities"])
    assert 10 not in data["imported_quantities"]
    assert request("GET", BASE, params={"component": SCOPE["component"]}).status_code == 422
    empty = {**SCOPE, "system": ""}
    assert request("GET", BASE, params=empty).json()["general"]["quantity"] == 10
    saved = request("PUT", BASE, json={**empty, "quantity": "0.5", "expected_batch_key": "QA"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["general"]["quantity"] == 0.5
    assert request("GET", BASE, params=SCOPE).json() == data


def test_minimum_units_follow_only_the_published_component_and_system(db):
    factory, _, batch = db
    older = seed_analysis(factory, batch, 1)
    current = seed_analysis(factory, batch, 4)
    scope = SCOPE["component"], SCOPE["system"]
    with factory.begin() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="PlanComponentes",
                source_row_number=100,
                payload={
                    "FAMILIA": "QA",
                    "MP_APLICA": "MP1",
                    "CODIGO_PRODUCTO": "OIL15",
                    "ACTIVIDADES": "Cambiar aceite",
                    "TIPOS_ACTIVIDAD": "CAMBIO",
                    "ACTIVO_PLAN": "SI",
                    "UNIDAD": "ORIGEN-PLAN",
                    "CANTIDAD": 1,
                },
            )
        )
        previous = session.scalar(
            select(DerivedAnalysisMovement).where(
                DerivedAnalysisMovement.calculation_run_id == older
            )
        )
        previous.code, previous.component, previous.system, previous.unit = (
            "OIL15",
            *scope,
            "ANTERIOR",
        )
        rows = session.scalars(
            select(DerivedAnalysisMovement)
            .where(DerivedAnalysisMovement.calculation_run_id == current)
            .order_by(DerivedAnalysisMovement.id)
        ).all()
        for row, values in zip(
            rows,
            (
                ("OIL15", *scope, "LITROS-QA"),
                ("OIL10", *scope, "UNIDADES-QA"),
                ("OIL15", scope[0], "OTRO SISTEMA", "OTRO-SISTEMA"),
                ("OIL15", "OTRO COMPONENTE", scope[1], "OTRO-COMPONENTE"),
            ),
            strict=True,
        ):
            row.code, row.component, row.system, row.unit = values

    for params in (SCOPE, {"component": SCOPE["component"]}):
        response = request("GET", BASE, params=params)
        assert response.status_code == 200, response.text
        assert response.json()["general"]["units"] == ["LITROS-QA", "UNIDADES-QA"]
