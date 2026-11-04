from datetime import UTC, datetime

import pytest
from allin_persistence import CalculationRun, ImportedSourceRow
from allin_persistence.erp_summary import prepare_erp
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.published_queries import (
    get_payload,
    identity,
    prepare_code_usages,
    prepare_publication,
)
from test_compatibility_api import db as db
from test_compatibility_api import request


def setup_publication(factory, batch):
    now = datetime.now(UTC)
    with factory() as s:
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            published_at=now,
            operations_cutoff_at=now,
        )
        s.add(run)
        s.flush()
        assert prepare_publication(s, run)
        for row, description in [
            (10000, "FILTRO ERP A"),
            (10001, "FILTRO ERP A"),
            (10002, "OTRA DESCRIPCION A"),
        ]:
            s.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Salidas",
                    source_row_number=row,
                    payload={
                        "Codigo Producto": "A",
                        "Descripcion": description,
                        "Fecha Movimiento": "2026-09-01",
                    },
                )
            )
        for row, code, description in [
            (10000, "A", "MAESTRO A IGNORADO"),
            (10001, " B ", "FILTRO MAESTRO B"),
        ]:
            s.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Maestro",
                    source_row_number=row,
                    payload={"Codigo Producto": code, "Descripcion ERP": description},
                )
            )
        s.flush()
        prepare_erp(s, batch)
        key = identity("Filtro", "Motor")
        s.add(
            PublishedQueryData(
                calculation_run_id=run.id,
                kind="ficha-detail",
                identity=key,
                payload={
                    "rules_version": "qa",
                    "component": "Filtro",
                    "system": "Motor",
                    "vehicle_count": 2,
                    "attention_count": 0,
                    "state_counts": {"Vigente": 2},
                    "families": ["QA"],
                },
            )
        )
        for padron in ["1", "2"]:
            s.add(
                PublishedQueryData(
                    calculation_run_id=run.id,
                    kind="ficha-detail-row",
                    identity=key + "|" + padron,
                    payload={
                        "padron": padron,
                        "plate": None,
                        "family": "QA",
                        "operational_status": "OPERATIVO",
                        "current_odometer_km": 1200,
                        "last_reading_date": "2026-09-05",
                        "cutoff_date": "2026-09-05",
                        "state": "Vigente",
                        "planned": True,
                        "catalog_codes": ["A", "B"],
                        "plan_codes": ["A"],
                        "last_codes": ["B"],
                        "progress": {
                            "frequency_km": 100,
                            "frequency_source": "QA",
                            "frequency_source_rows": [],
                            "distance_km": 50,
                            "percent": 50,
                            "bar_percent": 50,
                            "remaining_km": 50,
                            "over_plan": False,
                            "distance_label": "QA",
                            "reason": "",
                            "evidence": None,
                        },
                    },
                )
            )
        evidence = {
            "date": "2026-09-01",
            "work_order": "OT-1",
            "odometer_km": 1000,
            "codes": ["A"],
            "kind": "erp_evidence",
            "source_rows": [2],
            "maintenance_record_ids": [],
        }
        use = {
            "padron": "1",
            "component": "Filtro",
            "system": "Motor",
            "code": "A",
            "status": "reemplazado",
            "distance_km": 150,
            "start": evidence,
            "end": {
                **evidence,
                "date": "2026-09-03",
                "work_order": "OT-2",
                "odometer_km": 1150,
                "codes": ["B"],
            },
            "issues": [],
        }
        sheets = {
            "1": {
                "components": [
                    {"component": "Filtro", "system": "Motor", "catalog_codes": ["A", "B"]}
                ]
            }
        }
        assert prepare_code_usages(s, run, [use], sheets)
        assert not prepare_code_usages(s, run, [], {})
        run_id = run.id
        s.commit()
    return run_id


def test_exact_code_retains_empty_buses_filters_pages_and_published_metadata(db, monkeypatch):
    factory, _, batch = db
    run = setup_publication(factory, batch)
    import allin_api.routes.ficha as ficha

    monkeypatch.setattr(ficha, "_fleet_source_rows", lambda *args: pytest.fail("Full fleet read"))
    params = {"component": "Filtro", "system": "Motor"}
    normal = request("GET", "/ficha/componentes/detalle", params=params)
    assert normal.status_code == 200, normal.text
    assert normal.json()["code_options"] == ["A", "B"]
    assert normal.json()["code_descriptions"] == {"A": "FILTRO ERP A", "B": "FILTRO MAESTRO B"}
    assert all(r["code_usage"] is None for r in normal.json()["items"])
    selected = request("GET", "/ficha/componentes/detalle", params={**params, "code": " a "})
    assert selected.status_code == 200, selected.text
    body = selected.json()
    assert body["calculation_id"] == str(run)
    assert body["selected_code"] == "A" and body["total"] == 2
    assert body["items"][0]["code_usage"]["distance_km"] == 150
    assert body["items"][0]["code_usage"]["end"]["codes"] == ["B"]
    assert body["items"][1]["code_usage"]["status"] == "sin_registro"
    page = request(
        "GET", "/ficha/componentes/detalle", params={**params, "code": "A", "limit": 1, "offset": 1}
    ).json()
    assert page["items"][0]["padron"] == "2" and page["total"] == 2
    empty = request(
        "GET", "/ficha/componentes/detalle", params={**params, "code": "A", "family": "OTHER"}
    ).json()
    assert empty["items"] == [] and empty["code_options"] == ["A", "B"]
    for invalid in ["OTHER", "x" * 101]:
        assert (
            request(
                "GET", "/ficha/componentes/detalle", params={**params, "code": invalid}
            ).status_code
            == 422
        )


def test_usage_preparation_rolls_back_and_generic_backfill_preserves_evidence(db):
    factory, _, batch = db
    run_id = setup_publication(factory, batch)
    with factory() as s:
        before = s.get(
            PublishedQueryData,
            (
                run_id,
                "ficha-code-use",
                next(
                    r.identity
                    for r in s.query(PublishedQueryData).filter_by(
                        calculation_run_id=run_id, kind="ficha-code-use"
                    )
                ),
            ),
        )
        payload = dict(before.payload)
        ready = s.get(PublishedQueryData, (run_id, "ready", ""))
        s.delete(ready)
        s.flush()
        assert prepare_publication(s, s.get(CalculationRun, run_id))
        s.flush()
        assert get_payload(s, run_id, "ficha-code-usage-ready")
        assert get_payload(s, run_id, "ficha-code-use", before.identity) == payload
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="calculating",
            rules_version="qa",
            operations_cutoff_at=datetime.now(UTC),
        )
        s.add(run)
        s.flush()
        identifier = run.id
        assert prepare_code_usages(s, run, [], {})
        s.rollback()
    with factory() as s:
        assert get_payload(s, identifier, "ficha-code-usage-ready") is None
