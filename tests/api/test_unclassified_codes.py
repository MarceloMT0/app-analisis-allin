"""Published ERP universe and placeholder classifications stay in the review inbox."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from allin_persistence import CompatibilitySubject, ImportBatch, ImportedSourceRow
from allin_persistence.erp_summary import prepare_erp
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/preventivos/componentes"


def add_output(session, batch, row, code, day):
    session.add(
        ImportedSourceRow(
            batch_id=batch,
            source_alias="Salidas",
            source_row_number=row,
            payload={
                "Codigo Producto": code,
                "Descripcion": "Referencia QA",
                "Fecha Movimiento": day,
            },
        )
    )


@pytest.mark.parametrize("prepared", [False, True])
def test_placeholder_and_output_only_codes_are_unclassified_across_the_whole_history(db, prepared):
    factory, _, batch = db
    original = {
        "Codigo Producto": "HOLD.N",
        "Componente Controlado": "PENDIENTE DE CLASIFICAR",
        "Sistema": "MOTOR",
        "Activo en Ficha": "SI",
    }
    with factory() as session:
        source = ImportedSourceRow(
            batch_id=batch, source_alias="Maestro", source_row_number=100, payload=original
        )
        session.add(source)
        # An existing empty container must not bring the placeholder back as a real component.
        session.add(CompatibilitySubject(component="PENDIENTE DE CLASIFICAR", system="MOTOR"))
        add_output(session, batch, 100, "HOLD.N", "2020-01-01")
        add_output(session, batch, 101, "ONLY.N", "2026-10-28")
        add_output(session, batch, 102, " only.n ", "2026-10-28")
        add_output(session, batch, 103, "ONLY.R", "2026-10-28")
        session.flush()
        source_id = source.id
        if prepared:
            prepare_erp(session, batch)
        session.commit()
    response = request("GET", BASE, params={"status": "unclassified", "limit": 100})
    assert response.status_code == 200, response.text
    rows = {r["code"]: r for r in response.json()["items"]}
    assert set(rows) == {"HOLD.N", "ONLY.N", "ONLY.R"}
    assert response.json()["unclassified_total"] == response.json()["total"] == 3
    assert rows["HOLD.N"]["erp_last_movement_date"] == "2020-01-01"
    assert rows["HOLD.N"]["imported_component"] == "PENDIENTE DE CLASIFICAR"
    assert rows["ONLY.N"]["erp_movement_count"] == 2
    assert all(r["effective_component"] == r["effective_system"] == "" for r in rows.values())
    groups = request("GET", BASE + "/agrupados", params={"query": "PENDIENTE DE CLASIFICAR"})
    assert groups.json()["total"] == 0
    inbox = request(
        "GET",
        BASE + "/mesa/bandeja",
        params={"component": "ACEITE MOTOR", "system": "MOTOR", "view": "all", "limit": 100},
    )
    assert inbox.status_code == 200, inbox.text
    assert {r["code"] for r in inbox.json()["items"]} == set(rows)
    with factory() as session:
        assert session.get(ImportedSourceRow, source_id).payload == original


def test_new_published_batch_adds_new_output_codes_after_catalog_is_warm(db):
    factory, _, batch = db
    with factory() as session:
        add_output(session, batch, 200, "OLD.N", "2020-01-01")
        session.flush()
        prepare_erp(session, batch)
        session.commit()
    first = request("GET", BASE, params={"status": "unclassified"})
    assert [r["code"] for r in first.json()["items"]] == ["OLD.N"]
    # The worker prepares summaries before publishing a fresh import; no manual classification.
    with factory() as session:
        source_batch = session.get(ImportBatch, batch)
        next_batch = ImportBatch(
            id=uuid4(),
            batch_key="QA-NEXT",
            source_path="private",
            status="published",
            source_created_at=datetime.now(UTC),
            manifest={},
            published_at=source_batch.published_at + timedelta(days=1),
        )
        session.add(next_batch)
        session.flush()
        add_output(session, next_batch.id, 200, "OLD.N", "2020-01-01")
        add_output(session, next_batch.id, 201, "FRESH.N", "2026-10-28")
        session.flush()
        prepare_erp(session, next_batch.id)
        session.commit()
    response = request("GET", BASE, params={"status": "unclassified"})
    assert response.status_code == 200, response.text
    assert {r["code"] for r in response.json()["items"]} == {"OLD.N", "FRESH.N"}
    assert response.json()["total"] == 2
