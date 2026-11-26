from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from allin_persistence import AuditEvent, CalculationRun, DerivedAnalysisMovement, RecalculationJob
from allin_persistence.performance_models import CalculationProductReference, PublishedQueryData
from allin_persistence.published_queries import identity
from sqlalchemy import event, select
from test_compatibility_api import db as db
from test_compatibility_api import request


def seed(factory, batch):
    now = datetime.now(UTC)
    with factory() as session:
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=now,
            published_at=now,
        )
        session.add(run)
        session.flush()

        def add(kind, key, payload):
            session.add(
                PublishedQueryData(
                    calculation_run_id=run.id, kind=kind, identity=key, payload=payload
                )
            )

        add("ready", "", {"version": "qa"})
        add("ficha-code-usage-ready", "", {"version": "qa"})
        progress = {
            "frequency_km": None,
            "frequency_source": "Sin frecuencia definida",
            "frequency_source_rows": [],
            "distance_km": None,
            "percent": None,
            "bar_percent": None,
            "remaining_km": None,
            "over_plan": False,
            "distance_label": "Km desde último cambio",
            "reason": "Sin frecuencia",
            "evidence": None,
        }
        for rank, (name, system, code) in enumerate(
            [
                ("FILTRO", "MOTOR", "0108.1.N"),
                ("FILTRO", "CABINA", "0108.2.R"),
                ("GRASA", "", "0201.N"),
            ]
        ):
            summary = {
                "component": name,
                "system": system,
                "vehicle_count": 26,
                "attention_count": 0,
                "planned_vehicle_count": 0,
                "state_counts": {"Sin referencia": 26},
                "families": ["A", "B"],
                "frequency_min_km": None,
                "frequency_max_km": None,
            }
            add("ficha-index", f"{rank:06}", summary)
            key = identity(name, system)
            add("ficha-code-options", key, {"codes": [code]})
            add(
                "ficha-detail",
                key,
                {
                    "rules_version": "qa",
                    "component": name,
                    "system": system,
                    "vehicle_count": 26,
                    "attention_count": 0,
                    "state_counts": {"Sin referencia": 26},
                    "families": ["A", "B"],
                },
            )
            for offset in range(26):
                add(
                    "ficha-detail-row",
                    key + f"|{offset:06}",
                    {
                        "padron": str(offset + 1),
                        "plate": "QA",
                        "family": "A" if offset < 25 else "B",
                        "operational_status": "OPERATIVO",
                        "current_odometer_km": 10000,
                        "last_reading_date": "2026-11-01",
                        "cutoff_date": "2026-11-01",
                        "state": "Sin referencia",
                        "planned": False,
                        "catalog_codes": [code],
                        "plan_codes": [],
                        "last_codes": [],
                        "progress": progress,
                    },
                )
        session.commit()
        return run.id, now


def test_parts_code_search_filters_before_count_and_page_without_erp_reads(db):
    factory, _, batch = db
    run, _ = seed(factory, batch)
    by_name = request("GET", "/ficha/componentes", params={"calculation_id": run, "query": "0108*"})
    assert by_name.status_code == 200, by_name.text
    assert by_name.json()["items"] == []
    assert by_name.json()["code_search_available"] is False

    statements = []
    engine = factory.kw["bind"]

    def collect(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement.lower())

    event.listen(engine, "before_cursor_execute", collect)
    try:
        result = request(
            "GET",
            "/ficha/componentes",
            params={
                "search_codes": True,
                "calculation_id": run,
                "query": "0108*",
                "offset": 1,
                "limit": 1,
            },
        )
        assert result.status_code == 200, result.text
        body = result.json()
        assert body["total"] == 2 and body["items"][0]["system"] == "CABINA"
        assert body["items"][0]["matched_codes"] == ["0108.2.R"]
        assert body["code_search_available"]
        filtered = request(
            "GET",
            "/ficha/componentes",
            params=[
                ("search_codes", "true"),
                ("calculation_id", str(run)),
                ("query", "*.R"),
                ("system", "MOTOR"),
                ("system", "CABINA"),
            ],
        ).json()
        assert filtered["total"] == 1
        assert not any("import_source_rows" in statement for statement in statements)
        assert not any(
            statement.lstrip().startswith(("insert ", "update ", "delete "))
            for statement in statements
        )
    finally:
        event.remove(engine, "before_cursor_execute", collect)


def test_parts_pins_old_publication_across_filters_and_rejects_unpublished_ids(db):
    factory, _, batch = db
    old, now = seed(factory, batch)
    with factory() as session:
        new = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            operations_cutoff_at=now,
            published_at=now + timedelta(seconds=10),
        )
        invalid = CalculationRun(
            batch_id=batch,
            calculation_type="component_compatibility",
            status="published",
            rules_version="qa",
            operations_cutoff_at=now,
            published_at=now,
        )
        session.add_all([new, invalid])
        session.commit()
        new_id, invalid_id = new.id, invalid.id
    latest = request("GET", "/ficha/componentes", params={"search_codes": True}).json()
    assert latest["calculation_id"] == str(new_id)
    selected = request(
        "GET",
        "/ficha/componentes/detalle",
        params={
            "component": "FILTRO",
            "system": "MOTOR",
            "calculation_id": old,
            "family": "B",
            "state": "Sin referencia",
            "limit": 1,
        },
    ).json()
    assert selected["calculation_id"] == str(old) and selected["total"] == 1
    assert selected["items"][0]["padron"] == "26"
    assert selected["items"][0]["progress"]["percent"] is None
    empty_system = request(
        "GET",
        "/ficha/componentes/detalle",
        params={
            "component": "GRASA",
            "system": "",
            "calculation_id": old,
            "offset": 25,
            "limit": 25,
        },
    )
    assert empty_system.status_code == 200 and len(empty_system.json()["items"]) == 1
    for path in ("/ficha/componentes", "/ficha/componentes/detalle"):
        for value in (invalid_id, uuid4()):
            response = request(
                "GET",
                path,
                params={"component": "FILTRO", "system": "MOTOR", "calculation_id": value},
            )
            assert response.status_code == 404
    with factory() as session:
        assert not list(session.scalars(select(AuditEvent)))
        assert not list(session.scalars(select(RecalculationJob)))


def test_older_publication_code_search_preserves_case_insensitive_group_identity(db):
    from allin_api.fleet_parts import search_parts
    from test_component_fleet_sheet import vehicle

    factory, _, batch = db
    rows = [
        vehicle("1", "Filtro", "Motor", "Vigente", 1000),
        vehicle("2", "FILTRO", "MOTOR", "Vigente", 1000),
    ]
    rows[0]["sheet"]["components"][0]["catalog_codes"] = ["FIRST.N"]
    rows[1]["sheet"]["components"][0]["catalog_codes"] = ["SECOND.N"]
    with factory() as session:
        run = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="old",
            operations_cutoff_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
        )
        session.add(run)
        session.commit()
        result, _, available = search_parts(session, run, lambda: rows, "SECOND*", [])
        assert len(result) == 1
        assert result[0]["vehicle_count"] == 2
        assert result[0]["matched_codes"] == ["SECOND.N"]
        assert not available


def recent_outputs_seed(factory, batch):
    now = datetime.now(UTC)
    with factory() as session:
        runs = [
            CalculationRun(
                batch_id=batch,
                calculation_type="preventive_status",
                status="published",
                rules_version="qa",
                operations_cutoff_at=now,
                published_at=now + timedelta(seconds=i),
            )
            for i in range(3)
        ]
        session.add_all(runs)
        session.flush()
        origin, selected, latest = runs
        session.add(
            CalculationProductReference(
                calculation_run_id=selected.id,
                product="analysis",
                source_run_id=origin.id,
                signature="qa",
            )
        )

        def movement(run, code, day, padron="1", component="FILTRO", system="MOTOR"):
            row = DerivedAnalysisMovement(
                calculation_run_id=run.id,
                batch_id=batch,
                movement_date=date(2026, 11, day),
                movement_month="2026-11",
                work_order="OT-" + code,
                padron=padron,
                family="QA",
                code=code,
                description="PRODUCTO " + code,
                quantity=Decimal("0.25"),
                unit="UN",
                condition="NUEVO",
                movement_count=1,
                component=component,
                system=system,
                currency="PEN",
            )
            session.add(row)
            session.flush()
            return row.id

        ids = [movement(origin, f"ALT-{i}.N", min(i, 6)) for i in range(1, 8)]
        movement(origin, "OTHER-BUS.N", 7, padron="2")
        movement(origin, "OTHER-COMPONENT.N", 7, component="OTRO")
        movement(origin, "OTHER-SYSTEM.N", 7, system="CABINA")
        movement(origin, "NO-SYSTEM.N", 7, component="GRASA", system="")
        movement(latest, "LATEST.N", 7)
        session.commit()
        return selected.id, origin.id, latest.id, ids


def test_recent_outputs_are_latest_five_for_bus_and_component_across_codes_and_product_origins(db):
    factory, _, batch = db
    selected, origin, latest, ids = recent_outputs_seed(factory, batch)
    statements = []
    engine = factory.kw["bind"]

    def collect(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement.lower())

    event.listen(engine, "before_cursor_execute", collect)
    try:
        response = request(
            "GET",
            "/ficha/padrones/1/ultimas-salidas",
            params={"component": " filtro ", "system": " motor ", "calculation_id": selected},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["calculation_id"] == str(selected)
        assert body["source_calculation_id"] == str(origin)
        assert [row["id"] for row in body["items"]] == list(reversed(ids[-5:]))
        assert len({row["code"] for row in body["items"]}) == 5
        assert all(row["description"] == "PRODUCTO " + row["code"] for row in body["items"])
        assert body["items"][0]["quantity"] == 0.25
        assert body["items"][0]["unit"] == "UN"
        assert not any("import_source_rows" in sql or "count(" in sql for sql in statements)
        # Site provenance adds one batched lookup for the entire page, never one per row.
        assert len([sql for sql in statements if sql.lstrip().startswith("select")]) <= 6
        assert not any(
            sql.lstrip().startswith(("insert ", "update ", "delete ")) for sql in statements
        )
    finally:
        event.remove(engine, "before_cursor_execute", collect)
    newest = request(
        "GET",
        "/ficha/padrones/1/ultimas-salidas",
        params={"component": "FILTRO", "system": "MOTOR", "calculation_id": latest},
    ).json()
    assert [row["code"] for row in newest["items"]] == ["LATEST.N"]


def test_recent_outputs_preserve_empty_system_and_reject_wrong_publications_and_vehicles(db):
    factory, _, batch = db
    selected, _, _, _ = recent_outputs_seed(factory, batch)
    path = "/ficha/padrones/1/ultimas-salidas"
    params = {"component": "GRASA", "calculation_id": selected}
    assert request("GET", path, params=params).json()["items"][0]["code"] == "NO-SYSTEM.N"
    assert request("GET", path, params={**params, "component": "FILT*"}).json()["items"] == []
    assert request("GET", path, params={**params, "component": "NO EXISTE"}).json()["items"] == []
    assert request("GET", "/ficha/padrones/999/ultimas-salidas", params=params).status_code == 404
    assert request("GET", path, params={"component": "FILTRO"}).status_code == 422
    for status, kind in [("failed", "preventive_status"), ("published", "component_compatibility")]:
        with factory() as session:
            run = CalculationRun(
                batch_id=batch,
                status=status,
                calculation_type=kind,
                rules_version="qa",
                operations_cutoff_at=datetime.now(UTC),
            )
            session.add(run)
            session.commit()
            invalid = run.id
        assert request("GET", path, params={**params, "calculation_id": invalid}).status_code == 404
    assert request("GET", path, params={**params, "calculation_id": uuid4()}).status_code == 404


def test_vehicle_history_searches_before_paging_and_keeps_its_product_origin(db):
    factory, _, batch = db
    selected, origin, latest, _ = recent_outputs_seed(factory, batch)
    path = "/ficha/padrones/1/salidas"
    result = request(
        "GET", path, params={"calculation_id": selected, "query": "ALT-*", "offset": 5, "limit": 3}
    )
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["total"] == 7
    assert [row["code"] for row in body["items"]] == ["ALT-2.N", "ALT-1.N"]
    assert body["source_calculation_id"] == str(origin)
    assert body["calculation_id"] == str(selected)
    assert all(row["component"] == "FILTRO" and row["system"] == "MOTOR" for row in body["items"])
    assert all(row["odometer_km"] is None for row in body["items"])
    joined = request(
        "GET",
        path,
        params={"calculation_id": selected, "query": "ALT-1.N OT-ALT-1.N"},
    ).json()
    assert [row["code"] for row in joined["items"]] == ["ALT-1.N"]
    all_rows = request("GET", path, params={"calculation_id": selected, "limit": 100}).json()
    assert all_rows["total"] == 10
    assert "OTHER-BUS.N" not in {row["code"] for row in all_rows["items"]}
    assert (
        request("GET", path, params={"calculation_id": latest}).json()["items"][0]["code"]
        == "LATEST.N"
    )
    assert (
        request("GET", path, params={"calculation_id": selected, "offset": 999}).json()["items"]
        == []
    )
    assert (
        request("GET", path, params={"calculation_id": selected, "limit": 101}).status_code == 422
    )
    assert (
        request(
            "GET", "/ficha/padrones/999/salidas", params={"calculation_id": selected}
        ).status_code
        == 404
    )


def test_vehicle_reader_accepts_a_pinned_publication_and_preserves_default_latest(db):
    factory, _, batch = db
    selected, _, latest, _ = recent_outputs_seed(factory, batch)
    old = request("GET", "/ficha/padrones/1", params={"calculation_id": selected})
    assert old.status_code == 200, old.text
    assert old.json()["calculation_id"] == str(selected)
    assert old.json()["code_descriptions"] == {}
    assert request("GET", "/ficha/padrones/1").json()["calculation_id"] == str(latest)
    assert (
        request("GET", "/ficha/padrones/1", params={"calculation_id": uuid4()}).status_code == 404
    )


def test_critical_comparison_pins_publication_paginates_and_labels_only_page_evidence(db):
    factory, _, batch = db
    selected, _ = seed(factory, batch)
    latest, _ = seed(factory, batch)
    with factory() as session:
        for index in range(26):
            padron = str(index + 1)
            base = {
                "padron": padron,
                "plate": "PRIVATE-QA",
                "family": "A" if index < 25 else "B",
                "operational_status": "OPERATIVO",
                "sheet": {
                    "cutoff_date": "2026-11-01",
                    "current_odometer_km": 20000,
                    "last_reading_date": "2026-11-01",
                },
            }
            component = {
                "component": "FILTRO",
                "system": "MOTOR",
                "state": "Vencido",
                "planned": True,
                "catalog_codes": ["OIL15"],
                "plan_codes": [],
                "last_codes": ["OIL15"],
                "progress": {
                    "frequency_km": 10000,
                    "frequency_source": "Frecuencia del componente",
                    "frequency_source_rows": [],
                    "distance_km": 15000,
                    "percent": 150,
                    "bar_percent": 100,
                    "remaining_km": -5000,
                    "over_plan": True,
                    "distance_label": "Km desde cambio",
                    "reason": "",
                    "evidence": {
                        "date": "2026-10-01",
                        "work_order": "QA",
                        "odometer_km": 5000,
                        "quantity": 1,
                        "unit": "UN",
                        "codes": ["OIL15"],
                        "condition": "NUEVO",
                        "resolution": "direct",
                        "kind": "erp_evidence",
                        "source_rows": [],
                        "cancellation_rows": [],
                    },
                },
            }
            session.add_all(
                [
                    PublishedQueryData(
                        calculation_run_id=selected,
                        kind="ficha-vehicle",
                        identity=padron,
                        payload=base,
                    ),
                    PublishedQueryData(
                        calculation_run_id=selected,
                        kind="ficha-source",
                        identity=identity("FILTRO", "MOTOR") + "|" + padron,
                        payload={**base, "sheet": {**base["sheet"], "components": [component]}},
                    ),
                ]
            )
        session.commit()
    path = "/ficha/componentes/comparacion"
    params = {"component": "FILTRO", "system": "MOTOR", "calculation_id": selected, "offset": 25}
    response = request("GET", path, params=params)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["calculation_id"] == str(selected)
    assert body["total"] == 26 and body["items"][0]["padron"] == "26"
    assert body["items"][0]["worst_overdue_km"] == 5000
    assert body["code_descriptions"] == {"OIL15": "ACEITE MOTOR 15W40"}
    filtered = request("GET", path, params={**params, "offset": 0, "family": "B"}).json()
    assert filtered["total"] == 1 and filtered["items"][0]["padron"] == "26"
    empty = request("GET", path, params={**params, "offset": 99}).json()
    assert empty["items"] == [] and empty["code_descriptions"] == {}
    current = request("GET", path, params={"component": "FILTRO", "system": "MOTOR"}).json()
    assert current["calculation_id"] == str(latest) and current["items"] == []
    assert request("GET", path, params={**params, "calculation_id": uuid4()}).status_code == 404
    assert request("GET", path, params={**params, "limit": 101}).status_code == 422
