from datetime import UTC, datetime, timedelta
from uuid import uuid4

from allin_persistence import (
    Actor,
    CalculationRun,
    CompatibilityPolicy,
    ComponentCodeState,
    ImportBatch,
    ImportedSourceRow,
    ImportedVehicle,
)
from allin_persistence.erp_summary import prepare_erp
from allin_worker.compatibility import calculate_compatibility, seed_oils
from sqlalchemy import event, select
from test_compatibility_api import db as db
from test_compatibility_api import request


def schedule(factory, batch):
    with factory() as session:
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(run)
        session.commit()
        return run.id


def alternatives(run, padron="1", **params):
    return request(
        "GET",
        f"/preventivos/padrones/{padron}/repuestos-compatibles",
        params={
            "calculation_id": run,
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            **params,
        },
    )


def test_all_active_compatible_products_across_codes_without_writes_or_page_limit(db):
    factory, url, batch = db
    with factory() as session:
        for i in range(105):
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Maestro",
                    source_row_number=i + 10,
                    payload={
                        "Codigo Producto": f"ALT-{i:03}",
                        "Descripcion ERP": f"ACEITE 15W40 {i}",
                        "Componente Controlado": "ACEITE MOTOR",
                        "Sistema": "MOTOR",
                    },
                )
            )
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Salidas",
                source_row_number=2,
                payload={"Codigo Producto": "OIL15", "Descripcion": "ACEITE 15W40 EN SALIDAS"},
            )
        )
        session.flush()
        assert prepare_erp(session, batch)
        session.commit()
    seed_oils(url, apply=True)
    compatibility = calculate_compatibility(url, batch)
    run = schedule(factory, batch)
    with factory() as session:
        actor = session.scalar(select(Actor))
        session.add(
            ComponentCodeState(
                code="ALT-003",
                is_active=False,
                reason="QA retirado",
                updated_by=actor.id,
            )
        )
        session.commit()
    statements = []

    def collect(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement.lower())

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", collect)
    try:
        response = alternatives(run)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["status"] == "ready"
        assert body["calculation_id"] == str(run)
        assert body["compatibility_calculation_id"] == str(compatibility.calculation_run_id)
        assert len(body["items"]) == 105
        codes = {row["code"] for row in body["items"]}
        assert "OIL15" in codes and "ALT-104" in codes
        descriptions = {row["code"]: row["description"] for row in body["items"]}
        assert descriptions["OIL15"] == "ACEITE 15W40 EN SALIDAS"
        assert not {"ALT-003", "OIL10", "OTHER"} & codes
        assert all(row["description"] for row in body["items"])
        assert not any(
            sql.lstrip().startswith(("insert ", "update ", "delete ")) for sql in statements
        )
    finally:
        event.remove(engine, "before_cursor_execute", collect)
    for bus in ("4", "5"):
        body = alternatives(run, padron=bus).json()
        assert body["status"] == "ready" and body["items"] == []
    assert alternatives(run, system="CABINA").json()["items"] == []
    assert alternatives(run, component="FILTRO").json()["items"] == []


def test_missing_or_obsolete_compatibility_is_pending_and_recomputed_rules_take_effect(db):
    factory, url, batch = db
    run = schedule(factory, batch)
    assert alternatives(run).json()["status"] == "pending"
    seed_oils(url, apply=True)
    calculate_compatibility(url, batch)
    assert alternatives(run).json()["items"][0]["code"] == "OIL15"
    with factory() as session:
        policy = session.scalar(
            select(CompatibilityPolicy).where(CompatibilityPolicy.code == "OIL15")
        )
        policy.is_active = False
        policy.version += 1
        session.commit()
    result = alternatives(run).json()
    assert result["status"] == "pending" and result["items"] == []
    calculate_compatibility(url, batch)
    result = alternatives(run).json()
    assert result["status"] == "ready" and result["items"] == []


def test_scope_validation_and_other_batches_never_supply_compatible_products(db):
    factory, url, batch = db
    seed_oils(url, apply=True)
    calculated = calculate_compatibility(url, batch)
    run = schedule(factory, batch)
    assert alternatives(run, padron="999").status_code == 404
    assert alternatives(uuid4()).status_code == 404
    assert alternatives("invalid").status_code == 422
    assert alternatives(calculated.calculation_run_id).status_code == 404
    assert alternatives(run, component="").status_code == 422
    with factory() as session:
        later = ImportBatch(
            batch_key="OTHER",
            status="published",
            source_path="private",
            manifest={},
            source_created_at=datetime.now(UTC),
            published_at=datetime.now(UTC) + timedelta(days=1),
        )
        session.add(later)
        session.flush()
        session.add(ImportedVehicle(batch_id=later.id, source_row_number=2, padron="1"))
        session.commit()
        batch_id = later.id
    other_run = schedule(factory, batch_id)
    result = alternatives(other_run).json()
    assert result["status"] == "pending" and result["items"] == []
    assert alternatives(run).json()["items"][0]["code"] == "OIL15"
    with factory() as session:
        session.get(CalculationRun, run).status = "failed"
        session.commit()
    assert alternatives(run).status_code == 404
