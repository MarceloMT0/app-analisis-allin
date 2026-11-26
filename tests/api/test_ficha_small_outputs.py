from datetime import UTC, datetime
from uuid import uuid4

from allin_persistence import CalculationRun
from allin_persistence.published_queries import prepare_insufficient_outputs, prepare_publication
from test_compatibility_api import db as db
from test_compatibility_api import request


def test_small_outputs_are_pinned_paginated_and_preserved_by_backfill(db):
    factory, _, batch = db
    now = datetime.now(UTC)
    with factory() as session:
        runs = [
            CalculationRun(
                batch_id=batch,
                calculation_type="preventive_status",
                status="published",
                rules_version="qa",
                operations_cutoff_at=now,
                published_at=now,
            )
            for _ in range(3)
        ]
        session.add_all(runs)
        session.flush()
        rows = [
            {
                "padron": "1",
                "component": "HIDROLINA",
                "system": "DIRECCION",
                "date": f"2026-01-{day:02}",
                "work_order": f"OT-{day}",
                "code": "OIL",
                "description": "Hidrolina",
                "quantity": 0.5,
                "minimum_quantity": 2,
                "units": ["GLN"],
                "movement_count": 1,
                "source_rows": [day + 2],
            }
            for day in range(1, 13)
        ]
        duplicate = dict(reversed(rows[0].items()))
        assert prepare_insufficient_outputs(
            session, runs[0], [*rows, duplicate, {**rows[0], "padron": "2"}]
        )
        assert not prepare_insufficient_outputs(session, runs[0], [])
        # Generic read-model repair must leave captured rejection evidence intact.
        assert prepare_publication(session, runs[0])
        assert prepare_insufficient_outputs(session, runs[1], [])
        ids = [str(run.id) for run in runs]
        session.commit()
    path = "/ficha/padrones/1/salidas-bajo-minimo"
    params = {"calculation_id": ids[0], "component": "HIDROLINA", "system": "DIRECCION"}
    page = request("GET", path, params=params)
    assert page.status_code == 200, page.text
    assert page.json()["available"] and page.json()["total"] == 12
    assert len(page.json()["items"]) == 10
    assert page.json()["items"][0]["work_order"] == "OT-12"
    assert page.json()["items"][0]["minimum_quantity"] == 2
    last = request("GET", path, params={**params, "offset": 10}).json()
    assert [r["work_order"] for r in last["items"]] == ["OT-2", "OT-1"]
    assert last["calculation_id"] == ids[0]
    empty = request("GET", path, params={**params, "calculation_id": ids[1]}).json()
    assert empty["available"] and empty["total"] == 0
    old = request("GET", path, params={**params, "calculation_id": ids[2]}).json()
    assert not old["available"] and old["total"] == 0 and old["items"] == []
    other = request("GET", path, params={**params, "system": "OTHER"}).json()
    assert other["available"] and other["total"] == 0
    assert request("GET", path, params={**params, "limit": 101}).status_code == 422
    assert request("GET", path, params={**params, "limit": 0}).status_code == 422
    assert request("GET", path, params={**params, "component": ""}).status_code == 422
    assert request("GET", path, params={**params, "offset": 0}).json()["offset"] == 0
    assert (
        request("GET", path, params={**params, "calculation_id": str(uuid4())}).status_code == 404
    )
    assert (
        request("GET", "/ficha/padrones/missing/salidas-bajo-minimo", params=params).status_code
        == 404
    )
