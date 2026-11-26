import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from allin_api.database import get_session
from allin_api.main import app
from allin_api.routes import compatibility as compatibility_routes
from allin_core.compatibility import evaluate
from allin_persistence import (
    Actor,
    Base,
    CalculationRun,
    CompatibilityPolicy,
    DerivedCompatibility,
    DerivedTechnicalProfile,
    ImportBatch,
    ImportedSourceRow,
    ImportedVehicle,
    RecalculationJob,
    TechnicalValue,
    build_session_factory,
)
from allin_persistence.compatibility import declarations, profiles
from allin_worker.compatibility import calculate_compatibility, seed_oils
from sqlalchemy import create_engine, func, select

PREFIX = "/preventivos/componentes/compatibilidades"


@pytest.fixture
def db(tmp_path):
    url = "sqlite+pysqlite:///" + str(tmp_path / "compatibility.sqlite")
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    batch_id = uuid4()
    with factory() as session:
        session.add(
            ImportBatch(
                id=batch_id,
                batch_key="QA",
                source_path="private",
                status="published",
                source_created_at=datetime.now(UTC),
                manifest={},
                published_at=datetime.now(UTC),
            )
        )
        for i, (motor, fuel, gearbox) in enumerate(
            [
                ("FPT", "GNV", "FAST GEAR"),
                ("FPT", "GNV", "ZF"),
                ("CUMMINS", "GNV", "EATON"),
                ("BYD", "ELECTRICO", "ELECTRICO"),
                ("", "GNV", "ZF"),
                ("WEICHAI", "GNV", "ZF"),
                ("MWM CONVERTIDO", "GNV", "ZF"),
            ]
        ):
            padron = str(i + 1)
            payload = {
                "PADRON": padron,
                "PLACA": "QA-" + padron,
                "MOTOR": motor,
                "COMBUSTIBLE": fuel,
                "FAMILIA_BUS": "MISMA FAMILIA",
                "TIPO DE CAJA": gearbox,
                "CHASIS": "17210",
            }
            session.add(
                ImportedVehicle(
                    batch_id=batch_id,
                    source_row_number=i + 2,
                    padron=padron,
                    family="MISMA FAMILIA",
                    fuel=fuel,
                )
            )
            session.add(
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="Flota",
                    source_row_number=i + 2,
                    payload=payload,
                )
            )
        for i, (code, description) in enumerate(
            [
                ("OIL15", "ACEITE MOTOR 15W40"),
                ("OIL10", "ACEITE MOTOR 10W-40"),
                ("OTHER", "ACEITE 10W-30-50"),
            ]
        ):
            session.add(
                ImportedSourceRow(
                    batch_id=batch_id,
                    source_alias="Maestro",
                    source_row_number=i + 2,
                    payload={
                        "Codigo Producto": code,
                        "Descripcion ERP": description,
                        "Componente Controlado": "ACEITE MOTOR",
                        "Sistema": "MOTOR",
                        "Activo en Ficha": "SI",
                        "Frecuencia Km": 15000,
                    },
                )
            )
        session.commit()

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override
    yield factory, url, batch_id
    app.dependency_overrides.clear()
    engine.dispose()


def request(method, path, **kwargs):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(run())


def test_seed_publication_and_no_rule(db):
    factory, url, batch = db
    assert len(seed_oils(url)["proposals"]) == 3
    assert len(seed_oils(url, apply=True)["applied"]) == 2
    assert seed_oils(url, apply=True)["applied"] == []
    result = calculate_compatibility(url, batch)
    assert result.result_count == 14
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(CalculationRun)) == 1
        assert session.scalar(select(func.count()).select_from(DerivedTechnicalProfile)) == 7
        states = {
            (r.padron, r.code): r.state for r in session.scalars(select(DerivedCompatibility))
        }
        assert states["1", "OIL15"] == "compatible"
        assert states["1", "OIL10"] == "incompatible"
        assert states["3", "OIL10"] == "compatible"
        assert states["4", "OIL15"] == "incompatible"
        assert states["5", "OIL15"] == "missing_data"
    response = request("GET", PREFIX, params={"code": "OTHER", "padron": "1"})
    assert response.status_code == 200, response.text
    assert response.json()["items"][0]["state"] == "undefined"
    response = request("GET", PREFIX, params={"code": "OTHER", "padron": "4"})
    assert response.json()["items"][0]["state"] == "undefined"


def test_output_only_codes_join_catalog_and_can_be_reviewed_without_import_writes(db):
    from allin_persistence import AuditEvent

    factory, _, batch = db
    with factory() as session:
        for i, code in enumerate([" NEW.N ", "new.n", "NEW.R", "OIL15", "", None]):
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Salidas",
                    source_row_number=100 + i,
                    payload={
                        "Codigo Producto": code,
                        "Descripcion": "PUERTA FPT QA",
                        "Cantidad": 1,
                        "Fecha Movimiento": "2026-10-20",
                    },
                )
            )
        session.commit()
        source_count = session.scalar(select(func.count()).select_from(ImportedSourceRow))
    panel = request(
        "GET", "/preventivos/componentes", params={"activity": "all", "limit": 100}
    ).json()
    codes = [item["code"] for item in panel["items"]]
    assert codes.count("OIL15") == codes.count("NEW.N") == codes.count("NEW.R") == 1
    assert len(codes) == 5
    pending = request(
        "GET", "/preventivos/componentes", params={"status": "unclassified", "query": "NEW"}
    ).json()
    assert pending["total"] == 2
    for code in ("NEW.N", "NEW.R"):
        detail = request("GET", f"/preventivos/componentes/{code}")
        assert detail.status_code == 200, detail.text
        assert detail.json()["item"]["effective_component"] == ""
        assert detail.json()["item"]["status"] == "unclassified"
        assert detail.json()["erp_descriptions"][0]["description"] == "PUERTA FPT QA"
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 0
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == 0
        assert session.scalar(select(func.count()).select_from(ImportedSourceRow)) == source_count
    saved = request(
        "POST",
        "/preventivos/componentes/NEW.N/correccion",
        json={
            "component": "PUERTA",
            "system": "CARROCERIA",
            "recalculate": False,
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["item"]["effective_component"] == "PUERTA"
    group = request(
        "GET", "/preventivos/componentes/agrupados/detalle", params={"component": "PUERTA"}
    ).json()
    assert group["group"]["codes"] == ["NEW.N"]
    assert (
        request(
            "PATCH", "/preventivos/componentes/NEW.N/estado", json={"active": False}
        ).status_code
        == 200
    )
    assert (
        request("GET", "/preventivos/componentes", params={"query": "NEW.N"}).json()["total"] == 0
    )
    assert (
        request(
            "GET", "/preventivos/componentes", params={"query": "NEW.N", "activity": "inactive"}
        ).json()["total"]
        == 1
    )


def test_next_published_outputs_add_codes_and_preserve_classification_and_activity(db):
    factory, _, batch = db
    with factory() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Salidas",
                source_row_number=1,
                payload={"Codigo Producto": "FIRST.N", "Descripcion": "QA FIRST"},
            )
        )
        session.commit()
    assert (
        request("GET", "/preventivos/componentes", params={"query": "FIRST.N"}).json()["total"] == 1
    )
    assert (
        request(
            "POST",
            "/preventivos/componentes/FIRST.N/correccion",
            json={"component": "PUERTA", "system": "CARROCERIA", "recalculate": False},
        ).status_code
        == 200
    )
    assert (
        request(
            "PATCH", "/preventivos/componentes/FIRST.N/estado", json={"active": False}
        ).status_code
        == 200
    )
    with factory() as session:
        old_rows = list(
            session.scalars(select(ImportedSourceRow).where(ImportedSourceRow.batch_id == batch))
        )
        following = ImportBatch(
            id=uuid4(),
            batch_key="NEXT-OUTPUTS",
            source_path="private",
            status="published",
            source_created_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
            manifest={},
        )
        failed = ImportBatch(
            id=uuid4(),
            batch_key="FAILED-OUTPUTS",
            source_path="private",
            status="failed",
            source_created_at=datetime.now(UTC),
            manifest={},
        )
        session.add_all([following, failed])
        for row in old_rows:
            session.add(
                ImportedSourceRow(
                    batch_id=following.id,
                    source_alias=row.source_alias,
                    source_row_number=row.source_row_number,
                    payload=row.payload,
                )
            )
        session.add(
            ImportedSourceRow(
                batch_id=following.id,
                source_alias="Salidas",
                source_row_number=2,
                payload={"Codigo Producto": "FUTURE.N", "Descripcion": "QA FUTURE"},
            )
        )
        session.add(
            ImportedSourceRow(
                batch_id=failed.id,
                source_alias="Salidas",
                source_row_number=1,
                payload={"Codigo Producto": "FAILED.N"},
            )
        )
        session.commit()
    assert (
        request("GET", "/preventivos/componentes", params={"query": "FUTURE.N"}).json()["total"]
        == 1
    )
    assert (
        request("GET", "/preventivos/componentes", params={"query": "FAILED.N"}).json()["total"]
        == 0
    )
    detail = request("GET", "/preventivos/componentes/FIRST.N").json()["item"]
    assert detail["effective_component"] == "PUERTA" and detail["classification_version"] == 1
    assert detail["is_active"] is False and detail["activity_version"] == 1


def test_correction_concurrency_restore_and_import_survival(db):
    factory, url, batch = db
    seed_oils(url, apply=True)
    catalog = request("GET", "/ficha/catalogo-tecnico").json()["values"]
    cummins = next(
        v["id"] for v in catalog if v["attribute"] == "engine_make" and v["label"] == "CUMMINS"
    )
    path = "/ficha/padrones/1/datos-tecnicos"
    body = {"changes": [{"attribute": "engine_make", "value_id": cummins}]}
    response = request("PATCH", path, json=body)
    assert response.status_code == 200, response.text
    field = response.json()["fields"]["engine_make"]
    assert field["value"] == "CUMMINS" and field["differs_from_excel"]
    assert request("PATCH", path, json=body).status_code == 409
    with factory() as session:
        raw = session.scalar(
            select(ImportedSourceRow).where(
                ImportedSourceRow.batch_id == batch,
                ImportedSourceRow.source_alias == "Flota",
                ImportedSourceRow.source_row_number == 2,
            )
        )
        raw.payload = {**raw.payload, "MOTOR": "WEICHAI"}
        session.commit()
    profile = request("GET", path).json()
    assert profile["fields"]["engine_make"]["value"] == "CUMMINS"
    assert profile["fields"]["engine_make"]["imported"] == "WEICHAI"
    restored = request(
        "POST", path + "/restaurar", json={"attribute": "engine_make", "expected_version": 1}
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["fields"]["engine_make"]["value"] == "WEICHAI"


def test_component_context_filters_system_and_undefined_codes(db):
    _, url, batch = db
    seed_oils(url, apply=True)
    calculate_compatibility(url, batch)
    scope = {"component": "ACEITE MOTOR", "padron": "1"}
    motor = request("GET", PREFIX, params={**scope, "system": "MOTOR"}).json()
    assert len(motor["items"]) == 2
    assert len(motor["policies"]) == 2
    assert len(motor["candidates"]) == 3
    other = request("GET", PREFIX, params={**scope, "system": "CAJA"}).json()
    assert other["items"] == []
    assert other["counts"] == {}
    assert other["policies"] == []
    assert other["candidates"] == []
    undefined = request("GET", PREFIX, params={**scope, "system": "CAJA", "code": "OTHER"}).json()
    assert undefined["items"] == []


def test_compatibility_results_pages_undeclared_codes_with_published_exclusions(db):
    factory, url, batch = db
    seed_oils(url, apply=True)
    run = calculate_compatibility(url, batch).calculation_run_id
    with factory.begin() as session:
        profile = session.get(DerivedTechnicalProfile, (run, "1"))
        engine = profile.payload["fields"]["engine_make"]["value_id"]
        exclusions = [[{"attribute": "engine_make", "values": [engine]}]]
        rows = session.scalars(
            select(DerivedCompatibility).where(DerivedCompatibility.calculation_run_id == run)
        )
        for row in rows:
            row.policy_snapshot_id = None
            row.payload = {**row.payload, "declared_policy": {"exclusions": exclusions}}

    def page(**params):
        response = request(
            "GET",
            PREFIX + "/resultados",
            params={"component": "ACEITE MOTOR", "system": "MOTOR", "code": "other", **params},
        )
        assert response.status_code == 200, response.text
        return response.json()

    second = page(offset=1, limit=1)
    assert second["total"] == 7
    assert second["counts"] == {"not_applicable": 2, "undefined": 5}
    assert [item["padron"] for item in second["items"]] == ["2"]
    assert second["items"][0]["code"] == "OTHER"
    assert second["items"][0]["state"] == "not_applicable"
    assert page(state="undefined", limit=1)["items"][0]["padron"] == "3"
    exact = page(state="not_applicable", padron="1", engine=engine)
    assert exact["total"] == 1 and exact["counts"] == {"not_applicable": 1}
    assert [item["padron"] for item in exact["items"]] == ["1"]
    assert page(state="undefined", padron="1")["items"] == []

    with factory.begin() as session:
        saved = session.get(DerivedCompatibility, (run, "1", "OIL15"))
        session.add(
            DerivedCompatibility(
                calculation_run_id=run,
                batch_id=batch,
                padron=saved.padron,
                code="OTHER",
                subject_id=saved.subject_id,
                component=saved.component,
                system=saved.system,
                state=saved.state,
                payload=saved.payload,
            )
        )
    snapshot = page()
    assert snapshot["counts"] == {"compatible": 1}
    assert [(item["padron"], item["state"]) for item in snapshot["items"]] == [("1", "compatible")]


def test_compatibility_results_apply_state_only_after_a_publication(db):
    _, url, batch = db
    path = PREFIX + "/resultados"
    before = request("GET", path, params={"code": "OIL15"})
    assert before.status_code == 200, before.text
    assert before.json()["items"] == [] and before.json()["total"] == 0

    seed_oils(url, apply=True)
    calculate_compatibility(url, batch)
    filters = {"code": "OIL15", "component": "ACEITE MOTOR", "system": "MOTOR"}
    compatible = request("GET", path, params={**filters, "state": "compatible"})
    assert compatible.status_code == 200, compatible.text
    result = compatible.json()
    assert result["total"] == len(result["items"]) == result["counts"]["compatible"]
    assert {item["state"] for item in result["items"]} == {"compatible"}
    assert result["counts"]["incompatible"] > 0
    missing = request("GET", path, params={**filters, "state": "absent-state"}).json()
    assert missing["total"] == 0 and missing["items"] == []
    assert missing["counts"] == result["counts"]

    configuration = request("GET", PREFIX + "/configuracion", params={"component": "ACEITE MOTOR"})
    assert configuration.status_code == 200, configuration.text
    assert configuration.json()["items"] == [] and configuration.json()["total"] == 0
    assert configuration.json()["counts"] == {}


def test_compatibility_full_view_loads_proposals_only_for_oils_and_scoped_suggestions(
    db, monkeypatch
):
    calls = []

    def proposals(*_args, **_kwargs):
        calls.append("proposals")
        return []

    def suggestions(*_args, **_kwargs):
        calls.append("suggestions")
        return {}

    monkeypatch.setattr(compatibility_routes, "_cached_oil_proposals", proposals)
    monkeypatch.setattr(compatibility_routes, "suggestions", suggestions)
    for path, params, expected in (
        (PREFIX, {"component": "ACEITE MOTOR"}, ["proposals", "suggestions"]),
        (PREFIX, {"component": "FILTRO"}, ["suggestions"]),
        (PREFIX, {}, []),
        (PREFIX + "/configuracion", {"component": "ACEITE MOTOR"}, []),
        (PREFIX + "/resultados", {"component": "ACEITE MOTOR"}, []),
    ):
        response = request("GET", path, params=params)
        assert response.status_code == 200, response.text
        assert calls == expected
        calls.clear()


def test_simulation_multiple_motors_and_gearboxes_without_writes(db):
    factory, url, batch = db
    seed_oils(url, apply=True)
    with factory() as session:
        rules = declarations(session)
        values = {
            (v.attribute, v.label): str(v.id) for v in session.scalars(select(TechnicalValue))
        }
        before = session.scalar(select(func.count()).select_from(RecalculationJob))
    rule = next(r for r in rules if r["code"] == "OIL15")
    body = {
        "component": rule["component"],
        "system": rule["system"],
        "code": rule["code"],
        "expected_version": rule["version"],
        "alternatives": [
            [
                {
                    "attribute": "engine_make",
                    "values": [values["engine_make", "FPT"], values["engine_make", "CUMMINS"]],
                },
                {"attribute": "gearbox_make", "values": [values["gearbox_make", "FAST GEAR"]]},
            ]
        ],
    }
    response = request("POST", PREFIX + "/simular", json=body)
    assert response.status_code == 200, response.text
    complete = response.json()
    states = {r["padron"]: r["state"] for r in complete["items"]}
    assert states["1"] == "compatible" and states["2"] == "incompatible"
    page = request("POST", PREFIX + "/simular", params={"offset": 1, "limit": 1}, json=body)
    assert page.status_code == 200, page.text
    assert page.json()["items"] == complete["items"][1:2]
    assert page.json()["counts"] == complete["counts"]
    assert page.json()["total"] == complete["total"]
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == before
    body["alternatives"] = [
        [
            {
                "attribute": "engine_make",
                "values": [values["engine_make", "FPT"], values["engine_make", "CUMMINS"]],
            }
        ]
    ]
    response = request("PUT", PREFIX + "/" + rule["id"], json=body)
    assert response.status_code == 200, response.text
    assert request("PUT", PREFIX + "/" + rule["id"], json=body).status_code == 409
    assert seed_oils(url, apply=True)["applied"] == []
    with factory() as session:
        configured = next(p for p in declarations(session) if p["code"] == "OIL15")
        profile = profiles(session, batch)["3"]["fields"]
        assert evaluate(profile, configured, configured["exclusions"])["state"] == "compatible"


def test_failed_publication_keeps_last_valid_run(db, monkeypatch):
    factory, url, batch = db
    seed_oils(url, apply=True)
    first = calculate_compatibility(url, batch)

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr("allin_worker.compatibility.evaluate", fail)
    with pytest.raises(RuntimeError):
        calculate_compatibility(url, batch, force_full=True)
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(DerivedCompatibility)) == 14
        runs = list(session.scalars(select(CalculationRun)))
        assert sorted(r.status for r in runs) == ["failed", "published"]
        assert next(r.id for r in runs if r.status == "published") == first.calculation_run_id


def test_compatibility_publication_keeps_the_current_result_and_scopes_job_states(db):
    factory, _, batch = db
    now = datetime.now(UTC)
    old, actor, run = uuid4(), uuid4(), uuid4()
    live_job, pinned_job, current_job = uuid4(), uuid4(), uuid4()

    def job(identity, source, *, mode="pinned", status="pending", kind="component_compatibility"):
        return RecalculationJob(
            id=identity,
            batch_id=source,
            job_type=kind,
            status=status,
            requested_by=actor,
            target_mode=mode,
            requested_at=now + timedelta(minutes=1 if source == batch else 0),
        )

    with factory.begin() as session:
        session.add(Actor(id=actor, display_name="Fixture"))
        session.add(
            ImportBatch(
                id=old,
                batch_key="OLDER",
                source_path="synthetic",
                status="published",
                manifest={},
                source_created_at=now - timedelta(days=1),
                published_at=now - timedelta(days=1),
            )
        )
        session.add(
            CalculationRun(
                id=run,
                batch_id=batch,
                calculation_type="component_compatibility",
                status="published",
                rules_version="fixture",
                operations_cutoff_at=now,
                published_at=now,
            )
        )
        session.add_all(
            [
                job(pinned_job, old),
                job(live_job, old, mode="live", status="completed"),
                job(current_job, batch, status="completed"),
                job(uuid4(), batch, kind="stock_coverage", status="running"),
            ]
        )

    def publication(status):
        response = request("GET", PREFIX + "/configuracion")
        assert response.status_code == 200, response.text
        current = response.json()["publication"]
        assert current["status"] == status
        assert current["batch_key"] == "QA" and current["calculation_id"] == str(run)
        assert current["rules_version"] == "fixture" and current["calculated_at"] is not None

    publication("updated")
    with factory.begin() as session:
        session.get(RecalculationJob, live_job).status = "pending"
    publication("pending")
    with factory.begin() as session:
        pinned = session.get(RecalculationJob, pinned_job)
        pinned.effective_batch_id = batch
        pinned.status = "running"
    publication("calculating")
    with factory.begin() as session:
        session.get(RecalculationJob, live_job).status = "failed"
        session.get(RecalculationJob, pinned_job).status = "completed"
    publication("updated")
    with factory.begin() as session:
        session.get(RecalculationJob, current_job).status = "failed"
    publication("failed")


def test_bulk_conflict_rolls_back_all_codes(db):
    factory, url, batch = db
    seed_oils(url, apply=True)
    policies = request("GET", PREFIX).json()["policies"]
    changes = []
    for policy in policies:
        changes.append(
            {
                "component": policy["component"],
                "system": policy["system"],
                "code": policy["code"],
                "alternatives": policy["alternatives"],
                "expected_version": policy["version"],
                "reason": "Atomic bulk QA",
            }
        )
    changes[-1]["expected_version"] = 99
    response = request("POST", PREFIX + "/lote", json={"declarations": changes})
    assert response.status_code == 409, response.text
    with factory() as session:
        assert all(row.version == 1 for row in session.scalars(select(CompatibilityPolicy)))


def test_aliases_preserve_rule_meaning_and_reject_cycles(db):
    factory, url, batch = db
    seed_oils(url, apply=True)
    values = request("GET", "/ficha/catalogo-tecnico").json()["values"]
    fpt = next(row for row in values if row["attribute"] == "engine_make" and row["label"] == "FPT")
    created = request(
        "POST",
        "/ficha/catalogo-tecnico",
        json={"attribute": "engine_make", "label": "FPT INDUSTRIAL"},
    )
    assert created.status_code == 201
    target_id = created.json()["id"]
    response = request(
        "POST",
        "/ficha/catalogo-tecnico/alias",
        json={"attribute": "engine_make", "label": "FPT", "value_id": target_id},
    )
    assert response.status_code == 200, response.text
    with factory() as session:
        rule = next(row for row in declarations(session) if row["code"] == "OIL15")
        profile = profiles(session, batch)["1"]["fields"]
        assert profile["engine_make"]["value_id"] == target_id
        assert evaluate(profile, rule, rule["exclusions"])["state"] == "compatible"
    cycle = request(
        "POST",
        "/ficha/catalogo-tecnico/alias",
        json={"attribute": "engine_make", "label": "FPT INDUSTRIAL", "value_id": fpt["id"]},
    )
    assert cycle.status_code == 422, cycle.text


def test_technical_catalog_and_aliases_validate_each_input_and_preserve_saved_identity(db):
    root = "/ficha/catalogo-tecnico"
    for data in (
        {"attribute": "unknown", "label": "QA VALUE"},
        {"attribute": "engine_make", "label": " "},
    ):
        assert request("POST", root, json=data).status_code == 422

    created = request("POST", root, json={"attribute": "engine_make", "label": "QA VALUE"})
    assert created.status_code == 201
    duplicate = request("POST", root, json={"attribute": "engine_make", "label": " qa value "})
    assert duplicate.status_code == 201 and duplicate.json() == created.json()

    alias_url = root + "/alias"
    data = {
        "attribute": "engine_make",
        "label": "QA ALIAS",
        "value_id": created.json()["id"],
    }
    for invalid in (
        {"value_id": str(uuid4())},
        {"attribute": "fuel"},
        {"label": " "},
    ):
        assert request("POST", alias_url, json={**data, **invalid}).status_code == 422

    saved = request("POST", alias_url, json=data)
    assert saved.status_code == 200
    assert saved.json()["value_id"] == data["value_id"] and saved.json()["version"] == 1
    stale = request("POST", alias_url, json={**data, "expected_version": 7})
    assert stale.status_code == 409
    updated = request("POST", alias_url, json={**data, "expected_version": 1})
    assert updated.status_code == 200
    assert updated.json()["id"] == saved.json()["id"] and updated.json()["version"] == 2
    aliases = request("GET", root).json()["aliases"]
    assert [row for row in aliases if row["label"] == "QA ALIAS"] == [updated.json()]


def test_reclassified_code_requires_review_and_worker_dispatch(db):
    factory, url, batch = db
    from allin_worker.calculate_preventivos import run_next_job

    seed_oils(url, apply=True)
    # The new queue debounces ordinary edits. Advance eligibility without sleeping.
    with factory() as session:
        for job in session.scalars(select(RecalculationJob)):
            job.not_before = datetime(2000, 1, 1, tzinfo=UTC)
        session.commit()
    result = run_next_job(url)
    assert result.result_count == 14
    assert run_next_job(url) is None
    moved = request(
        "POST",
        "/preventivos/componentes/OIL15/correccion",
        json={
            "component": "OTRO ACEITE",
            "system": "MOTOR",
            "equivalent_codes": [],
            "expected_version": None,
            "recalculate": True,
        },
    )
    assert moved.status_code == 200, moved.text
    calculate_compatibility(url, batch)
    response = request("GET", PREFIX, params={"code": "OIL15", "padron": "1"})
    assert response.json()["items"][0]["state"] == "conflict"
    panel = request("GET", PREFIX, params={"component": "OTRO ACEITE", "code": "OIL15"}).json()
    assert panel["items"][0]["state"] == "conflict"
    existing = panel["policies"][0]
    assert existing["association_conflict"]
    adopted = request(
        "PUT",
        PREFIX + "/" + existing["id"],
        json={
            "component": "OTRO ACEITE",
            "system": "MOTOR",
            "code": "OIL15",
            "alternatives": existing["alternatives"],
            "exclusions": [],
            "expected_version": existing["version"],
            "subject_expected_version": existing["target_subject_version"],
        },
    )
    assert adopted.status_code == 200, adopted.text


def test_deactivated_policy_has_undefined_results(db):
    factory, url, batch = db
    seed_oils(url, apply=True)
    policy = next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "OIL15")
    response = request(
        "PUT",
        PREFIX + "/" + policy["id"],
        json={
            "component": policy["component"],
            "system": policy["system"],
            "code": policy["code"],
            "alternatives": policy["alternatives"],
            "expected_version": policy["version"],
            "active": False,
        },
    )
    assert response.status_code == 200, response.text
    calculate_compatibility(url, batch)
    panel = request("GET", PREFIX, params={"code": "OIL15", "padron": "1"}).json()
    assert panel["items"][0]["state"] == "undefined"


def test_new_batch_never_uses_old_compatibility_and_filters_are_exact(db):
    factory, url, batch = db
    seed_oils(url, apply=True)
    calculate_compatibility(url, batch)
    values = request("GET", "/ficha/catalogo-tecnico").json()["values"]
    gearbox = next(
        v["id"] for v in values if v["attribute"] == "gearbox_make" and v["label"] == "FAST GEAR"
    )
    panel = request("GET", PREFIX, params={"gearbox": gearbox}).json()
    assert panel["total"] == 2 and {r["padron"] for r in panel["items"]} == {"1"}
    undeclared = request("GET", PREFIX, params={"code": "OTHER", "gearbox": gearbox}).json()
    assert undeclared["total"] == 1
    assert [row["padron"] for row in undeclared["items"]] == ["1"]
    with factory() as session:
        session.add(
            ImportBatch(
                batch_key="QA-NEW",
                source_path="private",
                status="published",
                source_created_at=datetime.now(UTC),
                manifest={},
                published_at=datetime.now(UTC),
            )
        )
        session.commit()
    panel = request("GET", PREFIX).json()
    assert panel["items"] == [] and panel["publication"]["calculation_id"] is None
    assert panel["publication"]["status"] == "pending"


def test_component_rename_preserves_subject_and_enqueues_compatibility(db):
    factory, url, batch = db
    seed_oils(url, apply=True)
    before = request("GET", PREFIX).json()["policies"][0]
    response = request(
        "POST",
        "/preventivos/componentes/agrupados/correccion",
        json={
            "current_component": "ACEITE MOTOR",
            "component": "ACEITE LUBRICACION",
            "system": "MOTOR",
            "codes": ["OIL15", "OIL10", "OTHER"],
            "expected_codes": ["OIL15", "OIL10", "OTHER"],
            "classification_versions": {"OIL15": None, "OIL10": None, "OTHER": None},
            "frequencies": [],
            "output_quota_policies": [],
            "recalculate": False,
        },
    )
    assert response.status_code == 200, response.text
    panel = request("GET", PREFIX, params={"component": "ACEITE LUBRICACION"}).json()
    assert panel["policies"][0]["subject_id"] == before["subject_id"]
    assert panel["policies"][0]["exclusions"] == before["exclusions"]
    with factory() as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(RecalculationJob)
                .where(RecalculationJob.job_type == "preventive_status")
            )
            == 1
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(RecalculationJob)
                .where(RecalculationJob.job_type == "component_compatibility")
            )
            == 1
        )
    history = request("GET", "/preventivos/componentes/historial")
    assert history.status_code == 200, history.text
    assert any(row["action"] == "compatibility_renamed" for row in history.json())

    with factory() as session:
        from allin_persistence.performance_models import RecalculationTrigger

        assert session.scalar(select(func.count()).select_from(RecalculationTrigger)) == 3


def test_grouped_correction_detaches_one_equivalent_and_keeps_primary_classification(db):
    path = "/preventivos/componentes"
    classified = request(
        "POST",
        path + "/OIL15/correccion",
        json={
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "equivalent_codes": ["OIL10"],
            "frequency": {"family": "MISMA FAMILIA", "frequency_km": 16000},
            "recalculate": False,
        },
    )
    assert classified.status_code == 200, classified.text
    group = request("GET", path + "/agrupados/detalle", params={"component": "ACEITE MOTOR"})
    assert group.status_code == 200, group.text
    body = group.json()
    codes = body["group"]["codes"]
    assert "OIL10" in codes
    changed = request(
        "POST",
        path + "/agrupados/correccion",
        json={
            "current_component": "ACEITE MOTOR",
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "codes": [code for code in codes if code != "OIL10"],
            "expected_codes": codes,
            "classification_versions": body["classification_versions"],
            "recalculate": False,
        },
    )
    assert changed.status_code == 200, changed.text
    assert sorted(changed.json()["group"]["codes"]) == ["OIL15", "OTHER"]
    primary = request("GET", path + "/OIL15").json()
    detached = request("GET", path + "/OIL10").json()
    assert primary["classification_id"] == classified.json()["classification_id"]
    assert detached["classification_id"] != primary["classification_id"]
    assert primary["item"]["effective_component"] == "ACEITE MOTOR"
    assert detached["item"]["effective_component"] == ""
    body = changed.json()
    renamed = request(
        "POST",
        path + "/agrupados/correccion",
        json={
            "current_component": "ACEITE MOTOR",
            "component": "LUBRICACIÓN",
            "system": "MOTOR",
            "codes": body["group"]["codes"],
            "expected_codes": body["group"]["codes"],
            "classification_versions": body["classification_versions"],
            "recalculate": False,
        },
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["group"]["component"] == "LUBRICACIÓN"
    assert renamed.json()["frequencies"][0]["frequency_km"] == 16000


def test_consumption_removal_checks_the_whole_seen_version_set(db):
    base = "/preventivos/componentes/agrupados"
    detail = request("GET", base + "/detalle", params={"component": "ACEITE MOTOR"}).json()
    body = {
        "current_component": "ACEITE MOTOR",
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "codes": detail["group"]["codes"],
        "expected_codes": detail["group"]["codes"],
        "classification_versions": detail["classification_versions"],
        "expected_output_quota_versions": {},
        "output_quota_policies": [
            {
                "family": "MISMA FAMILIA",
                "policy_type": "liquid",
                "unit": "GLN",
                "window_km": 15000,
                "tolerance_percent": 20,
                "minimum_samples": 10,
            }
        ],
        "recalculate": False,
    }
    created = request("POST", base + "/correccion", json=body)
    assert created.status_code == 200, created.text
    current = created.json()
    body.update(
        classification_versions=current["classification_versions"], output_quota_policies=[]
    )
    stale = request("POST", base + "/correccion", json=body)
    assert stale.status_code == 409
    after = request("GET", base + "/detalle", params={"component": "ACEITE MOTOR"}).json()
    assert len(after["output_quota_policies"]) == 1
    body["expected_output_quota_versions"] = {
        "MISMA FAMILIA": after["output_quota_policies"][0]["version"]
    }
    removed = request("POST", base + "/correccion", json=body)
    assert removed.status_code == 200, removed.text
    assert removed.json()["output_quota_policies"] == []


def test_focused_independent_frequency_edit_does_not_rewrite_other_operations(db):
    factory, _, _ = db
    base = "/preventivos/componentes/agrupados"
    detail = request("GET", base + "/detalle", params={"component": "ACEITE MOTOR"}).json()
    body = {
        "current_component": "ACEITE MOTOR",
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "codes": detail["group"]["codes"],
        "expected_codes": detail["group"]["codes"],
        "classification_versions": detail["classification_versions"],
        "output_quota_policies": [
            {
                "family": "MISMA FAMILIA",
                "policy_type": "liquid",
                "unit": "GLN",
                "window_km": 15000,
                "tolerance_percent": 20,
                "minimum_samples": 10,
            }
        ],
        "recalculate": False,
    }
    created = request("POST", base + "/correccion", json=body)
    assert created.status_code == 200, created.text
    current = created.json()
    quota_version = current["output_quota_policies"][0]["version"]
    body["classification_versions"] = current["classification_versions"]
    body["output_quota_policies"][0]["expected_version"] = quota_version
    body["expected_output_quota_versions"] = {"MISMA FAMILIA": quota_version}
    body["independent_policy"] = {"default_frequency_km": 18000}
    saved = request("POST", base + "/correccion", json=body)
    assert saved.status_code == 200, saved.text
    assert saved.json()["output_quota_policies"][0]["version"] == quota_version
    assert saved.json()["classification_versions"] == detail["classification_versions"]
    history = request("GET", "/preventivos/componentes/historial").json()
    assert not any(row["entity_kind"] == "classification" for row in history)
    assert sum(row["entity_kind"] == "output_quota" for row in history) == 1
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ImportedSourceRow)) == 10


def test_variant_inheritance_own_exception_and_immutable_publication(db):
    factory, url, batch = db
    seed_oils(url, apply=True)
    policies = request("GET", PREFIX).json()["policies"]
    original = next(p for p in policies if p["code"] == "OIL15")
    variant = request(
        "POST",
        PREFIX + "/variantes",
        json={
            **original,
            "name": "Aceite compartido",
            "expected_version": None,
            "assignments": [{"code": "OIL15", "expected_version": 1}, {"code": "OTHER"}],
        },
    )
    assert variant.status_code == 201, variant.text
    variant = variant.json()
    calculate_compatibility(url, batch)
    with factory() as session:
        before = list(session.scalars(select(DerivedCompatibility)))
        assert (
            next(r for r in before if r.code == "OTHER" and r.padron == "1").state == "compatible"
        )
    panel = request("GET", PREFIX).json()
    member = next(p for p in panel["policies"] if p["code"] == "OIL15")
    assert member["inherit_variant"] and member["variant_version"] == 1
    draft = {**member, "alternatives": [], "variant_expected_version": member["variant_version"]}
    preview = request("POST", PREFIX + "/simular", json=draft)
    assert preview.status_code == 200, preview.text
    assert {item["padron"]: item["state"] for item in preview.json()["items"]}["1"] == "compatible"
    stale = request("POST", PREFIX + "/simular", json={**draft, "variant_expected_version": 2})
    assert stale.status_code == 409
    values = request("GET", "/ficha/catalogo-tecnico").json()["values"]
    cummins = next(
        v["id"] for v in values if v["label"] == "CUMMINS" and v["attribute"] == "engine_make"
    )
    own = request(
        "PUT",
        PREFIX + "/" + member["id"],
        json={
            **member,
            "expected_version": member["version"],
            "inherit_variant": False,
            "alternatives": [[{"attribute": "engine_make", "values": [cummins]}]],
        },
    )
    assert own.status_code == 200, own.text
    edited = request(
        "PUT",
        PREFIX + "/variantes/" + variant["id"],
        json={
            **variant,
            "expected_version": 1,
            "name": "Aceite compartido renombrado",
            "alternatives": [[{"attribute": "engine_make", "values": [cummins]}]],
        },
    )
    assert edited.status_code == 200, edited.text
    panel = request("GET", PREFIX).json()
    members = {p["code"]: p for p in panel["policies"]}
    assert members["OTHER"]["variant_version"] == 2
    assert members["OTHER"]["inherit_variant"]
    assert members["OIL15"]["variant_id"] == variant["id"]
    assert not members["OIL15"]["inherit_variant"]
    # Distinct own use survives the next shared edit.
    edited = request(
        "PUT",
        PREFIX + "/variantes/" + variant["id"],
        json={
            **edited.json(),
            "expected_version": 2,
            "alternatives": original["alternatives"],
        },
    )
    assert edited.status_code == 200, edited.text
    calculate_compatibility(url, batch)
    panel = request("GET", PREFIX, params={"padron": "1"}).json()
    states = {i["code"]: i["state"] for i in panel["items"]}
    assert states["OIL15"] == "incompatible" and states["OTHER"] == "compatible"
    inherited = next(i for i in panel["items"] if i["code"] == "OTHER")
    assert inherited["variant_version"] == 3 and inherited["inherit_variant"]
    with factory() as session:
        for old in before:
            row = session.get(DerivedCompatibility, (old.calculation_run_id, old.padron, old.code))
            assert row.payload == old.payload
    # Restoring inheritance explicitly drops the exception's authority.
    member = next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "OIL15")
    response = request(
        "PUT",
        PREFIX + "/" + member["id"],
        json={
            **member,
            "expected_version": member["version"],
            "inherit_variant": True,
            "variant_expected_version": 3,
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["alternatives"] == original["alternatives"]


def test_variant_concurrency_and_atomic_assignment(db):
    _, url, _ = db
    seed_oils(url, apply=True)
    rule = next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "OIL15")
    body = {**rule, "name": "Compartido", "expected_version": None}
    bad = request(
        "POST",
        PREFIX + "/variantes",
        json={
            **body,
            "assignments": [
                {"code": "OIL15", "expected_version": 1},
                {"code": "NO-EXISTE"},
            ],
        },
    )
    assert bad.status_code == 422
    assert request("GET", PREFIX).json()["variants"] == []
    assert (
        next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "OIL15")[
            "version"
        ]
        == 1
    )
    variant = request("POST", PREFIX + "/variantes", json=body).json()
    response = request(
        "PUT", PREFIX + "/variantes/" + variant["id"], json={**body, "expected_version": 1}
    )
    assert response.status_code == 200
    assert (
        request(
            "PUT", PREFIX + "/variantes/" + variant["id"], json={**body, "expected_version": 1}
        ).status_code
        == 409
    )
    stale = {
        **rule,
        "expected_version": 1,
        "variant_id": variant["id"],
        "inherit_variant": True,
        "variant_expected_version": 1,
    }
    assert request("PUT", PREFIX + "/" + rule["id"], json=stale).status_code == 409
    assert request("POST", PREFIX + "/simular", json=stale).status_code == 409
    wrong = request("POST", PREFIX + "/variantes", json={**body, "system": "CAJA"})
    assert wrong.status_code == 422


def test_organizing_oils_is_explicit_idempotent_and_preserves_rules(db):
    from allin_worker.compatibility import organize_seeded_oils

    _, url, _ = db
    seed_oils(url, apply=True)
    before = request("GET", PREFIX).json()["policies"]
    assert len(organize_seeded_oils(url)["proposals"]) == 2
    assert request("GET", PREFIX).json()["variants"] == []
    assert len(organize_seeded_oils(url, apply=True)["applied"]) == 2
    assert organize_seeded_oils(url, apply=True)["applied"] == []
    panel = request("GET", PREFIX).json()
    assert len(panel["variants"]) == 2
    after = {p["code"]: p for p in panel["policies"]}
    for p in before:
        assert after[p["code"]]["alternatives"] == p["alternatives"]
        assert after[p["code"]]["exclusions"] == p["exclusions"]
        assert after[p["code"]]["inherit_variant"]


def test_grouped_code_assignment_is_atomic_with_variant_version(db):
    _, url, _ = db
    seed_oils(url, apply=True)
    rule = next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "OIL15")
    variant = request(
        "POST", PREFIX + "/variantes", json={**rule, "name": "Compartido", "expected_version": None}
    ).json()
    detail = request(
        "GET", "/preventivos/componentes/agrupados/detalle", params={"component": "ACEITE MOTOR"}
    ).json()
    body = {
        "current_component": "ACEITE MOTOR",
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "codes": detail["group"]["codes"],
        "expected_codes": detail["group"]["codes"],
        "classification_versions": detail["classification_versions"],
        "recalculate": False,
        "variant_assignments": [
            {"code": "OTHER", "variant_id": variant["id"], "variant_expected_version": 9}
        ],
    }
    assert (
        request("POST", "/preventivos/componentes/agrupados/correccion", json=body).status_code
        == 409
    )
    assert not any(p["code"] == "OTHER" for p in request("GET", PREFIX).json()["policies"])
    body["variant_assignments"][0]["variant_expected_version"] = 1
    response = request("POST", "/preventivos/componentes/agrupados/correccion", json=body)
    assert response.status_code == 200, response.text
    member = next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "OTHER")
    assert member["inherit_variant"] and member["variant_id"] == variant["id"]


def test_oil_variant_initialization_skips_an_edited_code(db):
    from allin_worker.compatibility import organize_seeded_oils

    _, url, _ = db
    seed_oils(url, apply=True)
    rule = next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "OIL15")
    response = request(
        "PUT", PREFIX + "/" + rule["id"], json={**rule, "expected_version": 1, "active": False}
    )
    assert response.status_code == 200
    assert organize_seeded_oils(url, apply=True)["applied"] == ["OIL10"]
    edited = next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "OIL15")
    assert not edited["active"] and edited["version"] == 2 and edited["variant_id"] is None


def test_code_inactivation_preserves_classification_rules_history_and_versions(db):
    from allin_persistence import AuditEvent
    from allin_worker.compatibility import organize_seeded_oils

    factory, url, batch = db
    seed_oils(url, apply=True)
    organize_seeded_oils(url, apply=True)
    calculate_compatibility(url, batch)
    before = request("GET", "/preventivos/componentes/OIL15").json()
    rules = request("GET", PREFIX).json()["policies"]
    with factory() as session:
        jobs = session.scalar(select(func.count()).select_from(RecalculationJob))
        runs = session.scalar(select(func.count()).select_from(CalculationRun))
        source_count = session.scalar(select(func.count()).select_from(ImportedSourceRow))
    path = "/preventivos/componentes/OIL15/estado"
    response = request("PATCH", path, json={"active": False, "reason": "Ya no se usa"})
    assert response.status_code == 200, response.text
    item = response.json()["item"]
    assert item["is_active"] is False and item["activity_version"] == 1
    for key in (
        "effective_component",
        "effective_system",
        "classification_version",
        "families",
        "frequency_km",
    ):
        assert item[key] == before["item"][key]
    assert request("GET", PREFIX).json()["policies"] == rules
    assert "OIL15" not in [
        r["code"] for r in request("GET", "/preventivos/componentes").json()["items"]
    ]
    assert "OIL15" in [
        r["code"]
        for r in request("GET", "/preventivos/componentes", params={"activity": "all"}).json()[
            "items"
        ]
    ]
    assert [
        r["code"]
        for r in request("GET", "/preventivos/componentes", params={"activity": "inactive"}).json()[
            "items"
        ]
    ] == ["OIL15"]
    group = request(
        "GET", "/preventivos/componentes/agrupados/detalle", params={"component": "ACEITE MOTOR"}
    ).json()
    assert "OIL15" in group["group"]["codes"]
    assert (
        next(r["item"] for r in group["codes"] if r["item"]["code"] == "OIL15")["is_active"]
        is False
    )
    candidates = request("GET", PREFIX, params={"component": "ACEITE MOTOR"}).json()["candidates"]
    assert "OIL15" not in [c["code"] for c in candidates]
    assert request("PATCH", path, json={"active": True}).status_code == 409
    assert (
        request(
            "PATCH", "/preventivos/componentes/UNKNOWN/estado", json={"active": False}
        ).status_code
        == 404
    )
    history = request("GET", "/preventivos/componentes/historial").json()
    entry = next(e for e in history if e["entity_kind"] == "code_state")
    assert entry["action"] == "code_deactivated" and entry["new_values"]["code"] == "OIL15"
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == jobs + 1
        assert session.scalar(select(func.count()).select_from(CalculationRun)) == runs
        assert session.scalar(select(func.count()).select_from(ImportedSourceRow)) == source_count
        audits = session.scalar(select(func.count()).select_from(AuditEvent))
    # No-op does not create another version or history entry.
    response = request("PATCH", path, json={"active": False, "expected_version": 1})
    assert response.json()["item"]["activity_version"] == 1
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == audits
    response = request("PATCH", path, json={"active": True, "expected_version": 1})
    assert response.status_code == 200
    assert response.json()["item"]["is_active"] and response.json()["item"]["activity_version"] == 2
    with factory() as session:
        # The pending job is coalesced, while its recalculation trigger records both edits.
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == jobs + 1


def test_inactive_codes_survive_imports_and_cannot_be_new_variant_members(db):
    factory, url, _ = db
    seed_oils(url, apply=True)
    assert (
        request(
            "PATCH", "/preventivos/componentes/OIL15/estado", json={"active": False}
        ).status_code
        == 200
    )
    rule = next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "OIL15")
    response = request(
        "POST",
        PREFIX + "/variantes",
        json={
            **rule,
            "name": "Inactivos",
            "expected_version": None,
            "assignments": [{"code": "OIL15", "expected_version": 1}],
        },
    )
    assert response.status_code == 422
    assert request("GET", PREFIX).json()["variants"] == []
    with factory() as session:
        new_batch = ImportBatch(
            id=uuid4(),
            batch_key="QA-NEXT",
            source_path="private",
            status="published",
            source_created_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
            manifest={},
        )
        session.add(new_batch)
        old_rows = list(session.scalars(select(ImportedSourceRow)))
        for row in old_rows:
            session.add(
                ImportedSourceRow(
                    batch_id=new_batch.id,
                    source_alias=row.source_alias,
                    source_row_number=row.source_row_number,
                    payload=row.payload,
                )
            )
        session.commit()
    detail = request("GET", "/preventivos/componentes/OIL15").json()
    assert (
        detail["item"]["is_active"] is False
        and detail["item"]["effective_component"] == "ACEITE MOTOR"
    )


def keyword_setup(db):
    from allin_worker.compatibility import organize_seeded_oils

    factory, url, batch = db
    seed_oils(url, apply=True)
    organize_seeded_oils(url, apply=True)
    with factory() as session:
        for i, (code, description) in enumerate(
            [
                ("NEW10", "ACEITE 10W-40"),
                ("NEW10", "OTRA DESCRIPCION"),
                ("BAD", "ACEITE 10W-30-50"),
                ("INACTIVE10", "ACEITE 10W40"),
                ("OIL10", "ACEITE 10W40"),
            ]
        ):
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Salidas",
                    source_row_number=i + 1,
                    payload={"Codigo Producto": code, "Descripcion": description},
                )
            )
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Maestro",
                source_row_number=99,
                payload={
                    "Codigo Producto": "MASTER10",
                    "Descripcion ERP": "ACEITE 10 W40",
                    "Componente Controlado": "",
                    "Sistema": "",
                },
            )
        )
        session.commit()
    assert (
        request(
            "PATCH", "/preventivos/componentes/INACTIVE10/estado", json={"active": False}
        ).status_code
        == 200
    )
    return next(
        v
        for v in request("GET", PREFIX, params={"component": "ACEITE MOTOR"}).json()["variants"]
        if v["name"] == "ACEITE 10W40"
    )


def test_keyword_preview_save_pagination_and_overlap_are_only_suggestions(db):
    from allin_persistence import AuditEvent

    factory, _, _ = db
    variant = keyword_setup(db)
    path = PREFIX + "/variantes/" + variant["id"]
    with factory() as session:
        jobs = session.scalar(select(func.count()).select_from(RecalculationJob))
        original = declarations(session)
    preview = request("POST", path + "/sugerencias", json={"patterns": ["*10*w*40*"]})
    assert preview.status_code == 200, preview.text
    assert {i["code"] for i in preview.json()["items"]} == {"NEW10", "MASTER10"}
    assert request("GET", path + "/sugerencias").json()["total"] == 0
    saved = request(
        "PUT", path + "/palabras-clave", json={"patterns": [" *10*w*40* ", "*10*W*40*"]}
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["patterns"] == ["*10*w*40*"] and saved.json()["version"] == 1
    page = request("GET", path + "/sugerencias", params={"limit": 1}).json()
    assert page["total"] == 2 and len(page["items"]) == 1
    assert page["items"][0]["matches"][0]["source"] in {"Salidas ERP", "Maestro/Plan"}
    panel = request("GET", PREFIX, params={"component": "ACEITE MOTOR"}).json()
    assert next(v for v in panel["variants"] if v["id"] == variant["id"])["suggestion_count"] == 2
    other = next(v for v in panel["variants"] if v["id"] != variant["id"])
    assert (
        request(
            "PUT",
            PREFIX + "/variantes/" + other["id"] + "/palabras-clave",
            json={"patterns": ["*10*w*40*"]},
        ).status_code
        == 200
    )
    assert request("GET", path + "/sugerencias").json()["items"][0]["also_variants"] == [
        {"id": other["id"], "name": other["name"]}
    ]
    assert (
        request("PUT", path + "/palabras-clave", json={"patterns": ["aceite"]}).status_code == 409
    )
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(RecalculationJob)) == jobs
        assert declarations(session) == original
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.entity_type == "variant_keywords")
            )
            == 2
        )
    assert (
        request("GET", "/preventivos/componentes/NEW10").json()["item"]["status"] == "unclassified"
    )
    for invalid in ([""], ["a"] * 21, ["a" * 201]):
        assert (
            request(
                "PUT", path + "/palabras-clave", json={"patterns": invalid, "expected_version": 1}
            ).status_code
            == 422
        )

    # A later published import is searched with the saved keywords, without new settings.
    with factory() as session:
        rows = list(session.scalars(select(ImportedSourceRow)))
        following = ImportBatch(
            id=uuid4(),
            batch_key="KEYWORDS-NEXT",
            source_path="private",
            status="published",
            source_created_at=datetime.now(UTC),
            published_at=datetime.now(UTC),
            manifest={},
        )
        session.add(following)
        for row in rows:
            session.add(
                ImportedSourceRow(
                    batch_id=following.id,
                    source_alias=row.source_alias,
                    source_row_number=row.source_row_number,
                    payload=row.payload,
                )
            )
        session.add(
            ImportedSourceRow(
                batch_id=following.id,
                source_alias="Salidas",
                source_row_number=999,
                payload={"Codigo Producto": "FUTURE10", "Descripcion": "ACEITE 10W40"},
            )
        )
        session.commit()
    future = request("GET", path + "/sugerencias").json()
    assert future["keyword_version"] == 1 and future["batch_key"] == "KEYWORDS-NEXT"
    assert {i["code"] for i in future["items"]} == {"NEW10", "MASTER10", "FUTURE10"}


def test_associating_suggestion_is_explicit_atomic_and_preserves_other_classifications(db):
    variant = keyword_setup(db)
    path = PREFIX + "/variantes/" + variant["id"]
    assert (
        request("PUT", path + "/palabras-clave", json={"patterns": ["*10*w*40*"]}).status_code
        == 200
    )
    item = next(
        i for i in request("GET", path + "/sugerencias").json()["items"] if i["code"] == "NEW10"
    )
    factory, _, batch = db
    with factory() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Maestro",
                source_row_number=130,
                payload={
                    "Codigo Producto": "OTHER-SYSTEM",
                    "Descripcion ERP": "OTRO",
                    "Componente Controlado": "ACEITE MOTOR",
                    "Sistema": "CAJA",
                    "Activo en Ficha": "SI",
                },
            )
        )
        session.commit()
    existing = next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "OIL15")
    other = request(
        "POST",
        PREFIX,
        json={
            "component": "ACEITE MOTOR",
            "system": "CAJA",
            "code": "OTHER-SYSTEM",
            "alternatives": existing["alternatives"],
        },
    )
    assert other.status_code == 201, other.text
    other = other.json()
    detail = request(
        "GET", "/preventivos/componentes/agrupados/detalle", params={"component": "ACEITE MOTOR"}
    ).json()
    body = {
        "current_component": "ACEITE MOTOR",
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "codes": [*detail["group"]["codes"], item["code"]],
        "expected_codes": detail["group"]["codes"],
        "classification_versions": {
            **detail["classification_versions"],
            item["code"]: item["classification_version"],
        },
        "require_unclassified_codes": [item["code"]],
        "variant_assignments": [
            {
                "code": item["code"],
                "variant_id": variant["id"],
                "variant_expected_version": 999,
                "expected_version": item["policy_version"],
            }
        ],
        "recalculate": False,
    }
    assert (
        request("POST", "/preventivos/componentes/agrupados/correccion", json=body).status_code
        == 409
    )
    assert (
        request("GET", "/preventivos/componentes/NEW10").json()["item"]["status"] == "unclassified"
    )
    body["expected_batch_key"] = "OLD"
    assert (
        request("POST", "/preventivos/componentes/agrupados/correccion", json=body).status_code
        == 409
    )
    body["expected_batch_key"] = "QA"
    body["variant_assignments"][0]["variant_expected_version"] = variant["version"]
    saved = request("POST", "/preventivos/componentes/agrupados/correccion", json=body)
    assert saved.status_code == 200, saved.text
    assigned = request("GET", "/preventivos/componentes/NEW10").json()["item"]
    assert (
        request("GET", "/preventivos/componentes/OTHER-SYSTEM").json()["item"]["effective_system"]
        == "CAJA"
    )
    untouched = next(
        p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "OTHER-SYSTEM"
    )
    assert (untouched["subject_id"], untouched["subject_version"], untouched["system"]) == (
        other["subject_id"],
        other["subject_version"],
        "CAJA",
    )
    assert assigned["effective_component"] == "ACEITE MOTOR"
    policy = next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "NEW10")
    assert policy["variant_id"] == variant["id"] and policy["inherit_variant"]
    assert "NEW10" not in [i["code"] for i in request("GET", path + "/sugerencias").json()["items"]]
    # Already-classified suggestions cannot overwrite another operator's decision.
    detail = request(
        "GET", "/preventivos/componentes/agrupados/detalle", params={"component": "ACEITE MOTOR"}
    ).json()
    body["codes"] = body["expected_codes"] = detail["group"]["codes"]
    body["classification_versions"] = detail["classification_versions"]
    assert (
        request("POST", "/preventivos/componentes/agrupados/correccion", json=body).status_code
        == 409
    )


@pytest.mark.parametrize("systems", [[], ["CAJA"], ["CAJA", "MOTOR"]])
def test_code_classification_system_options_and_optional_system_persist(db, systems):
    factory, _, batch = db
    with factory() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Salidas",
                source_row_number=9910,
                payload={"Codigo Producto": "QA-CLASSIFY.N", "Descripcion": "QA CLASIFICACION"},
            )
        )
        for index, system in enumerate(systems or [""]):
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Maestro",
                    source_row_number=9900 + index,
                    payload={
                        "Codigo Producto": f"QA-SYSTEM-{index}",
                        "Componente Controlado": "QA GRASA",
                        "Sistema": system,
                        "Activo en Ficha": "SI",
                    },
                )
            )
        session.commit()
    # Metadata must be complete even when the page/query contains no matching rows.
    panel = request(
        "GET",
        "/preventivos/componentes",
        params={"activity": "all", "limit": 1, "query": "NOT-FOUND"},
    )
    assert panel.status_code == 200
    assert panel.json()["items"] == []
    assert panel.json()["component_systems"]["QA GRASA"] == sorted(systems)
    payload = {"component": "QA GRASA", "system": "", "recalculate": False}
    response = request("POST", "/preventivos/componentes/QA-CLASSIFY.N/correccion", json=payload)
    if len(systems) > 1:
        assert response.status_code == 422
        assert "varios sistemas" in response.json()["detail"]
        detail = request("GET", "/preventivos/componentes/QA-CLASSIFY.N").json()
        assert detail["item"]["classification_version"] is None
        payload["system"] = "MOTOR"
        response = request(
            "POST", "/preventivos/componentes/QA-CLASSIFY.N/correccion", json=payload
        )
    assert response.status_code == 200, response.text
    item = request("GET", "/preventivos/componentes/QA-CLASSIFY.N").json()["item"]
    assert item["effective_component"] == "QA GRASA"
    assert item["effective_system"] == (payload["system"] or (systems[0] if systems else ""))
    assert item["status"] == "corrected"
    assert item["classification_version"] == 1


@pytest.mark.parametrize("code", ["OTHER", "OIL10"])
def test_individual_classification_assigns_existing_variant_atomically_and_preserves_own_rule(
    db, code
):
    _, url, _ = db
    seed_oils(url, apply=True)
    policies = request("GET", PREFIX).json()["policies"]
    oil = next(p for p in policies if p["code"] == "OIL15")
    before = next((p for p in policies if p["code"] == code), None)
    variant = request(
        "POST",
        PREFIX + "/variantes",
        json={
            **oil,
            "name": "Variante existente",
            "expected_version": None,
        },
    ).json()
    path = f"/preventivos/componentes/{code}"
    options = request(
        "GET",
        path + "/clasificacion-variantes",
        params={
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
        },
    )
    assert options.status_code == 200, options.text
    assert options.json()["variants"] == [
        {
            "id": variant["id"],
            "name": variant["name"],
            "version": variant["version"],
        }
    ]
    assert options.json()["policy_version"] == (before["version"] if before else None)
    assert (
        request(
            "GET",
            path + "/clasificacion-variantes",
            params={
                "component": "ACEITE MOTOR",
                "system": "CAJA",
            },
        ).json()["variants"]
        == []
    )
    initial = request("GET", path).json()["item"]
    body = {
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "recalculate": False,
        "equivalent_codes": initial["equivalent_codes"],
        "expected_version": initial["classification_version"],
        "variant_assignment": {
            "variant_id": variant["id"],
            "variant_expected_version": 99,
            "expected_version": before["version"] if before else None,
        },
    }
    failed = request("POST", path + "/correccion", json=body)
    assert failed.status_code == 409, failed.text
    assert (
        request("GET", path).json()["item"]["classification_version"]
        == initial["classification_version"]
    )
    body["variant_assignment"]["variant_expected_version"] = variant["version"]
    body["variant_assignment"]["expected_version"] = 99
    failed = request("POST", path + "/correccion", json=body)
    assert failed.status_code == 409, failed.text
    assert (
        request("GET", path).json()["item"]["classification_version"]
        == initial["classification_version"]
    )
    body["variant_assignment"]["expected_version"] = before["version"] if before else None
    saved = request("POST", path + "/correccion", json=body)
    assert saved.status_code == 200, saved.text
    after = next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == code)
    assert after["variant_id"] == variant["id"]
    if before:
        assert after["alternatives"] == before["alternatives"]
        assert after["active"] == before["active"]
        assert not after["inherit_variant"]
    else:
        assert after["inherit_variant"]
    options = request(
        "GET",
        path + "/clasificacion-variantes",
        params={
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
        },
    ).json()
    assert options["current_variant_id"] == variant["id"]
    assert options["policy_version"] == after["version"]
    # Explicitly selecting Sin variante detaches the code, without changing the variant.
    body["expected_version"] = saved.json()["item"]["classification_version"]
    body["variant_assignment"] = {"variant_id": None, "expected_version": after["version"]}
    detached = request("POST", path + "/correccion", json=body)
    assert detached.status_code == 200, detached.text
    options = request(
        "GET",
        path + "/clasificacion-variantes",
        params={
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
        },
    ).json()
    assert options["current_variant_id"] is None


def test_individual_classification_rejects_inactive_variant_without_changing_classification(db):
    factory, url, _ = db
    from allin_persistence import ComponentVariant

    seed_oils(url, apply=True)
    oil = next(p for p in request("GET", PREFIX).json()["policies"] if p["code"] == "OIL15")
    variant = request(
        "POST",
        PREFIX + "/variantes",
        json={
            **oil,
            "name": "Inactiva",
            "expected_version": None,
        },
    ).json()
    with factory() as session:
        session.get(ComponentVariant, UUID(variant["id"])).is_active = False
        session.commit()
    path = "/preventivos/componentes/OTHER"
    assert (
        request(
            "GET",
            path + "/clasificacion-variantes",
            params={
                "component": "ACEITE MOTOR",
                "system": "MOTOR",
            },
        ).json()["variants"]
        == []
    )
    initial = request("GET", path).json()["item"]
    response = request(
        "POST",
        path + "/correccion",
        json={
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "recalculate": False,
            "variant_assignment": {"variant_id": variant["id"], "variant_expected_version": 1},
        },
    )
    assert response.status_code == 422
    assert request("GET", path).json()["item"] == initial


def test_component_history_pagination_keeps_default_contract_and_stable_ties(db):
    from allin_persistence import Actor, AuditEvent

    factory, _, _ = db
    occurred = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)
    ids = []
    with factory() as session:
        actor = Actor(id=uuid4(), display_name="QA historial")
        session.add(actor)
        session.flush()
        for index in range(123):
            identity = uuid4()
            ids.append(str(identity))
            session.add(
                AuditEvent(
                    id=identity,
                    actor_id=actor.id,
                    entity_type="component_frequency",
                    entity_id=str(index),
                    action="frequency_updated",
                    occurred_at=occurred,
                    previous_values=None,
                    new_values={"component": "QA", "version": 1},
                )
            )
        session.commit()
    expected = sorted(ids, reverse=True)
    first = request("GET", "/preventivos/componentes/historial")
    assert first.status_code == 200
    assert isinstance(first.json(), list) and len(first.json()) == 100
    assert [entry["id"] for entry in first.json()] == expected[:100]
    seen = []
    for offset in (0, 50, 100):
        response = request(
            "GET", "/preventivos/componentes/historial", params={"offset": offset, "limit": 51}
        )
        assert response.status_code == 200
        seen.extend(entry["id"] for entry in response.json()[:50])
    assert seen == expected
    assert (
        request(
            "GET", "/preventivos/componentes/historial", params={"offset": 150, "limit": 51}
        ).json()
        == []
    )
    assert (
        request("GET", "/preventivos/componentes/historial", params={"offset": -1}).status_code
        == 422
    )


def test_observations_are_disjoint_from_unclassified_and_filter_before_pagination(db):
    factory, _, batch = db
    with factory() as session:
        for index, frequency in enumerate([10000, 20000, None], start=8500):
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="PlanComponentes",
                    source_row_number=index,
                    payload={
                        "FAMILIA": "MISMA FAMILIA",
                        "ACTIVO_PLAN": "SI",
                        "CODIGO_PRODUCTO": "OIL15",
                        "ACTIVIDADES": "CAMBIAR ACEITE DE MOTOR",
                        "TIPOS_ACTIVIDAD": "CAMBIO",
                        "MP_APLICA": "MP1",
                        "FRECUENCIA_KM": frequency,
                    },
                )
            )
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Salidas",
                source_row_number=8500,
                payload={"Codigo Producto": "QA-UNCLASSIFIED", "Descripcion": "SIN COMPONENTE"},
            )
        )
        session.commit()
    # MP gaps are neutral; actual missing technical data still needs review.
    with factory() as session:
        profiles(session, batch, initialize=True)
        fpt = str(
            session.scalar(
                select(TechnicalValue.id).where(
                    TechnicalValue.attribute == "engine_make", TechnicalValue.label == "FPT"
                )
            )
        )
        session.commit()
    declaration = request(
        "POST",
        PREFIX,
        json={
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "code": "OIL15",
            "alternatives": [[{"attribute": "engine_make", "values": [fpt]}]],
        },
    )
    assert declaration.status_code == 201, declaration.text
    saved = request(
        "POST",
        "/preventivos/componentes/OIL15/correccion",
        json={
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "recalculate": False,
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["item"]["observations"], saved.json()["item"]
    response = request(
        "GET", "/preventivos/componentes", params={"observations_only": True, "limit": 1}
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total"] == 1 and data["observation_total"] == 1
    assert data["items"][0]["code"] == "OIL15" and data["items"][0]["classification_version"] == 1
    observations = data["items"][0]["observations"]
    assert {value["kind"] for value in observations} == {"compatibility_missing_data"}
    assert (
        request(
            "GET",
            "/preventivos/componentes",
            params={"observations_only": True, "offset": 1, "limit": 1},
        ).json()["items"]
        == []
    )
    unclassified = request(
        "GET", "/preventivos/componentes", params={"status": "unclassified"}
    ).json()
    assert "QA-UNCLASSIFIED" in {item["code"] for item in unclassified["items"]}
    assert not (
        {item["code"] for item in unclassified["items"]} & {item["code"] for item in data["items"]}
    )
    assert (
        request(
            "GET",
            "/preventivos/componentes",
            params={"observations_only": True, "query": "NOT_FOUND"},
        ).json()["total"]
        == 0
    )
