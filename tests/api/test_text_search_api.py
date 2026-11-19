import pytest
from allin_persistence import ImportedSourceRow
from allin_persistence.erp_summary import prepare_erp
from test_compatibility_api import db as db
from test_compatibility_api import request
from test_operational_alerts_api import alert_db as alert_db


def test_catalog_patterns_preserve_order_and_paginate_after_filtering(db):
    result = request(
        "GET", "/preventivos/componentes", params={"query": "OIL*", "limit": 1, "offset": 1}
    )
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["total"] == 2
    assert [row["code"] for row in body["items"]] == ["OIL15"]
    groups = request(
        "GET", "/preventivos/componentes/agrupados", params={"query": "*ACEITE*MOTOR*"}
    )
    assert groups.status_code == 200, groups.text
    assert [row["component"] for row in groups.json()["items"]] == ["ACEITE MOTOR"]
    reverse = request(
        "GET", "/preventivos/componentes/agrupados", params={"query": "*MOTOR*ACEITE*"}
    )
    assert reverse.json()["total"] == 0


@pytest.mark.parametrize("prepared", [False, True])
def test_erp_description_search_uses_the_same_pattern_before_and_after_preparation(db, prepared):
    factory, _, batch = db
    with factory() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Salidas",
                source_row_number=1000,
                payload={
                    "Codigo Producto": "OTHER",
                    "Descripcion": "PRODUCTO ESPECIAL PARA CAJA",
                    "Cantidad": 1,
                },
            )
        )
        session.flush()
        if prepared:
            prepare_erp(session, batch)
        session.commit()
    result = request("GET", "/preventivos/componentes", params={"query": "*ESPECIAL*CAJA*"})
    assert result.status_code == 200, result.text
    assert [row["code"] for row in result.json()["items"]] == ["OTHER"]


def test_padron_exact_search_and_wildcard_search_are_distinct(db):
    exact = request("GET", "/ficha/padrones", params={"query": "1"})
    assert exact.status_code == 200, exact.text
    assert [row["padron"] for row in exact.json()["items"]] == ["1"]
    pattern = request("GET", "/ficha/padrones", params={"query": "*", "offset": 2, "limit": 2})
    assert pattern.json()["total"] == 7
    assert [row["padron"] for row in pattern.json()["items"]] == ["3", "4"]
    vehicles = request("GET", "/preventivos/padrones", params={"query": "1*"})
    assert vehicles.status_code == 200, vehicles.text
    assert [row["padron"] for row in vehicles.json()] == ["1"]


def test_unclassified_inbox_filters_codes_and_descriptions_with_wildcards(db):
    factory, _, batch = db
    with factory() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Salidas",
                source_row_number=999,
                payload={"Codigo Producto": "NEW.N", "Descripcion": "ACEITE ESPECIAL DE CAJA"},
            )
        )
        session.commit()
    response = request(
        "GET",
        "/preventivos/componentes/mesa/bandeja",
        params={
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "query": "*ESPECIAL*CAJA*",
            "view": "all",
        },
    )
    assert response.status_code == 200, response.text
    assert [row["code"] for row in response.json()["items"]] == ["NEW.N"]


def test_alert_search_includes_exact_code_and_work_order_prefixes(alert_db):
    summary = request("GET", "/alertas/resumen").json()
    for query in ("RAD*", "R*", "OT*", "*RAD*MOTOR*"):
        response = request(
            "GET", "/alertas", params={"calculation_id": summary["calculation_id"], "query": query}
        )
        assert response.status_code == 200, response.text
        assert response.json()["total"] == 1, query
    reverse = request(
        "GET",
        "/alertas",
        params={"calculation_id": summary["calculation_id"], "query": "*MOTOR*RAD*"},
    )
    assert reverse.json()["total"] == 0
