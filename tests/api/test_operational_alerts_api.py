from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from allin_api.routes import alerts as alert_routes
from allin_contracts.alerts import AlertThresholds
from allin_persistence import (
    Actor,
    AlertAction,
    AlertCase,
    CalculationRun,
    CompatibilitySubject,
    DerivedAlertOccurrence,
    DerivedPreventiveStatus,
    RecalculationJob,
)
from allin_persistence.alert_models import AlertSimulation, OperationalAlertSettings
from allin_persistence.operational_alerts import source_revisions
from allin_persistence.performance_models import CalculationInputSnapshot, PublishedQueryData
from allin_worker.operational_alerts import calculate_alerts
from sqlalchemy import select
from test_compatibility_api import db as db
from test_compatibility_api import request


@pytest.fixture
def alert_db(db):
    factory, url, batch = db
    actor = uuid4()
    subject = uuid4()
    now = datetime.now(UTC)
    with factory() as s:
        s.add(Actor(id=actor, display_name="QA"))
        s.add(CompatibilitySubject(id=subject, component="RADIADOR", system="MOTOR", exclusions=[]))
        s.flush()
        s.add(
            OperationalAlertSettings(
                scope="global",
                thresholds=AlertThresholds().model_dump(),
                activated_at=now,
                compatibility_from=date(2100, 1, 1),
                repeated_from=date(2026, 10, 1),
                updated_by=actor,
            )
        )
        s.flush()
        rev = source_revisions(s)
        prev = CalculationRun(
            batch_id=batch,
            calculation_type="preventive_status",
            status="published",
            rules_version="qa",
            published_at=now,
            operations_cutoff_at=now,
        )
        comp = CalculationRun(
            batch_id=batch,
            calculation_type="component_compatibility",
            status="published",
            rules_version="qa",
            published_at=now,
            operations_cutoff_at=now,
        )
        s.add_all([prev, comp])
        s.flush()
        for run in (prev, comp):
            s.add(
                CalculationInputSnapshot(
                    calculation_run_id=run.id,
                    signature="qa",
                    payload={"revisions": list(rev.items())},
                )
            )
        s.add(
            DerivedPreventiveStatus(
                batch_id=batch,
                calculation_run_id=prev.id,
                padron="1",
                family="F",
                operational_status="OPERATIVO",
                current_odometer_km=50000,
                last_odometer_date=date(2026, 11, 3),
                last_maintenance_type="MP1",
                next_maintenance_type="MP2",
                base_state="Al dia",
                display_state="Al dia",
                issues=[],
                vehicle_component_sheet={
                    "cutoff_date": "2026-11-03",
                    "components": [
                        {
                            "component": "RADIADOR",
                            "system": "MOTOR",
                            "state": "Vencido",
                            "progress": {
                                "frequency_km": 10000,
                                "distance_km": 16000,
                                "evidence": {
                                    "kind": "erp_evidence",
                                    "date": "2026-10-01",
                                    "work_order": "OT",
                                    "codes": ["R1"],
                                },
                            },
                        }
                    ],
                },
            )
        )
        s.add(
            PublishedQueryData(
                calculation_run_id=prev.id,
                kind="liquid-consumption-ready",
                identity="",
                payload={
                    "coverage_start": "2026-01-01",
                    "coverage_end": "2026-11-03",
                    "liquids": [],
                },
            )
        )
        s.commit()
    calculate_alerts(url, batch)
    return factory, url, batch, subject


def test_list_pinning_attention_conflict_and_no_automatic_reopen(alert_db):
    factory, url, batch, subject = alert_db
    summary = request("GET", "/alertas/resumen").json()
    assert summary["available"] and summary["counts"]["overdue"] == 1
    calc = summary["calculation_id"]
    listed = request("GET", "/alertas", params={"calculation_id": calc})
    assert listed.status_code == 200, listed.text
    item = listed.json()["items"][0]
    assert item["persists"] is False
    scoped = {
        "calculation_id": calc,
        "kind": "overdue",
        "subject_id": str(subject),
        "target": "component",
    }
    assert request("GET", "/alertas", params=scoped).json()["items"] == [item]
    for field, other in (("kind", "repeated"), ("subject_id", str(uuid4())), ("target", "mp")):
        assert request("GET", "/alertas", params={**scoped, field: other}).json()["total"] == 0
    body = {
        "expected_version": item["version"],
        "calculation_id": calc,
        "status": "resolved",
        "comment": "Trabajo atendido",
    }
    response = request("POST", f"/alertas/{item['id']}/acciones", json=body)
    assert response.status_code == 200, response.text
    assert response.json()["persists"]
    assert request("POST", f"/alertas/{item['id']}/acciones", json=body).status_code == 409
    assert request("GET", "/alertas", params={"calculation_id": calc}).json()["total"] == 0
    with factory() as session:
        action = session.scalar(
            select(AlertAction).where(AlertAction.alert_case_id == UUID(item["id"]))
        )
        assert action.comment == "Trabajo atendido"
        assert action.dismissal_reason is None
    calculate_alerts(url, batch)
    newer = request("GET", "/alertas/resumen").json()["calculation_id"]
    stale = {**body, "expected_version": response.json()["version"]}
    assert request("POST", f"/alertas/{item['id']}/acciones", json=stale).status_code == 409
    attended = request(
        "GET", "/alertas", params={"calculation_id": newer, "view": "attended"}
    ).json()
    assert attended["items"][0]["id"] == item["id"] and attended["items"][0]["persists"]
    assert (
        request(
            "GET",
            "/alertas",
            params={"calculation_id": newer, "view": "attended", "attention": "resolved"},
        ).json()["total"]
        == 1
    )
    assert (
        request(
            "GET",
            "/alertas",
            params={"calculation_id": newer, "view": "history", "attention": "pending"},
        ).json()["total"]
        == 0
    )
    assert (
        request("GET", "/alertas", params={"calculation_id": calc, "view": "history"}).json()[
            "items"
        ][0]["id"]
        == item["id"]
    )
    assert request("GET", "/alertas", params={"calculation_id": str(uuid4())}).status_code == 404


def test_alert_history_orders_actions_and_keeps_them_with_their_case(alert_db):
    factory, _, _, subject = alert_db
    summary = request("GET", "/alertas/resumen").json()
    calc = summary["calculation_id"]
    assert summary["components"] == [
        {"id": str(subject), "component": "RADIADOR", "system": "MOTOR"}
    ]
    assert summary["mp_total"] == 0
    assert summary["pending_update"] is False
    with factory.begin() as session:
        original = session.scalar(select(AlertCase).where(AlertCase.subject_id == subject))
        occurrence = session.scalar(
            select(DerivedAlertOccurrence).where(
                DerivedAlertOccurrence.alert_case_id == original.id
            )
        )
        other = AlertCase(
            padron="2", alert_code="QA_MP", source_key="qa-extra-mp", kind="overdue", episode=1
        )
        actor = session.scalar(select(Actor).where(Actor.display_name == "QA"))
        another_actor = Actor(id=uuid4(), display_name="QA otra persona")
        session.add_all([other, another_actor])
        session.flush()
        session.add(
            DerivedAlertOccurrence(
                calculation_run_id=occurrence.calculation_run_id,
                alert_case_id=other.id,
                title="QA seguimiento MP",
                family=occurrence.family,
                event_date=occurrence.event_date,
                condition_state="detected",
                search_text="MP DE PRUEBA",
                payload={**occurrence.payload, "metrics": {"target": "mp"}},
            )
        )
        at = datetime.now(UTC)
        for item, writer, status, age in (
            (original, actor, "reviewed", 2),
            (original, another_actor, "in_progress", 1),
            (other, another_actor, "pending", 0),
        ):
            session.add(
                AlertAction(
                    alert_case_id=item.id,
                    actor_id=writer.id,
                    status=status,
                    occurred_at=at - timedelta(days=age),
                )
            )
        metadata = session.scalar(
            select(PublishedQueryData).where(
                PublishedQueryData.kind == "operational-alerts-ready",
                PublishedQueryData.calculation_run_id == occurrence.calculation_run_id,
            )
        )
        metadata.payload = {**metadata.payload, "revisions": {"qa_changed": 8}}
        original_id, mp_id = original.id, other.id

    listed = request("GET", "/alertas", params={"calculation_id": calc})
    assert listed.status_code == 200, listed.text
    assert {row["id"]: row["status"] for row in listed.json()["items"]} == {
        str(original_id): "in_progress",
        str(mp_id): "pending",
    }
    attended = request("GET", "/alertas", params={"calculation_id": calc, "view": "attended"})
    assert attended.status_code == 200, attended.text
    assert attended.json()["items"] == []
    searched = request("GET", "/alertas", params={"calculation_id": calc, "query": "*prueba"})
    assert searched.status_code == 200, searched.text
    assert [row["id"] for row in searched.json()["items"]] == [str(mp_id)]
    detail = request("GET", f"/alertas/{original_id}", params={"calculation_id": calc})
    assert detail.status_code == 200, detail.text
    assert [(row["status"], row["actor"]) for row in detail.json()["history"]] == [
        ("in_progress", "QA otra persona"),
        ("reviewed", "QA"),
    ]
    updated = request("GET", "/alertas/resumen")
    assert updated.status_code == 200, updated.text
    assert updated.json()["mp_total"] == 1
    assert updated.json()["pending_update"] is True


def test_pending_alert_summary_distinguishes_activation_and_work_queue(db):
    factory, _, batch = db
    path = "/alertas/resumen"
    initial = request("GET", path).json()
    assert initial["available"] is False and initial["status"] == "Pendiente de activación"
    actor_id = uuid4()
    with factory.begin() as session:
        session.add(Actor(id=actor_id, display_name="QA alertas"))
        session.add(
            OperationalAlertSettings(
                scope="global",
                thresholds=AlertThresholds().model_dump(),
                activated_at=datetime.now(UTC),
                compatibility_from=date(2026, 11, 3),
                repeated_from=date(2026, 10, 3),
                updated_by=actor_id,
            )
        )
    ready = request("GET", path).json()
    assert ready["calculation_id"] is None and ready["status"] == "Pendiente de cálculo"
    with factory.begin() as session:
        session.add(
            RecalculationJob(
                batch_id=batch,
                requested_by=actor_id,
                job_type="operational_alerts",
                status="pending",
            )
        )
    pending = request("GET", path).json()
    assert pending["available"] is False and pending["status"] == "Actualización pendiente"


def test_alert_configuration_requires_component_and_restore_confirmation(alert_db, monkeypatch):
    _, _, _, subject = alert_db
    base = "/alertas/configuracion"
    version = request("GET", base).json()["version"]
    body = {"thresholds": None, "reason": "Restaurar regla original", "simulation_id": str(uuid4())}
    request_data = {"subject_id": None, "expected_version": version, "restore": True}
    simulation = SimpleNamespace(request=request_data)
    monkeypatch.setattr(alert_routes, "_current_settings_simulation", lambda *args: simulation)
    global_restore = request("PUT", base, json={**body, "expected_version": version})
    assert global_restore.status_code == 422, global_restore.text
    missing = request("PUT", f"{base}/componentes/{uuid4()}", json=body)
    assert missing.status_code == 404, missing.text

    component_path = f"{base}/componentes/{subject}"
    request_data.update(subject_id=str(subject), expected_version=None, restore=False)
    unconfirmed = request("PUT", component_path, json=body)
    assert unconfirmed.status_code == 422, unconfirmed.text
    request_data["restore"] = True
    restored = request("PUT", component_path, json=body)
    assert restored.status_code == 200, restored.text
    assert restored.json()["version"] == version


def test_evidence_pagination_and_required_resolution_reason(alert_db):
    summary = request("GET", "/alertas/resumen").json()
    calc = summary["calculation_id"]
    item = request("GET", "/alertas", params={"calculation_id": calc}).json()["items"][0]
    evidence = request(
        "GET", f"/alertas/{item['id']}/evidencia", params={"calculation_id": calc, "limit": 1}
    )
    assert evidence.json()["total"] == 1 and evidence.json()["items"][0]["work_order"] == "OT"
    assert (
        request(
            "POST",
            f"/alertas/{item['id']}/acciones",
            json={"calculation_id": calc, "expected_version": 1, "status": "resolved"},
        ).status_code
        == 422
    )


def test_pending_live_and_pinned_alert_jobs_reuse_the_same_publication(alert_db, monkeypatch):
    from allin_persistence.models import RecalculationJob
    from allin_persistence.operational_alerts import enqueue_alerts, latest_run
    from allin_persistence.performance_models import RecalculationTrigger
    from allin_worker import operational_alerts
    from allin_worker.calculate_preventivos import run_next_job

    factory, url, batch, _ = alert_db
    with factory() as session:
        published_id = latest_run(session, "operational_alerts").id
        source_id = latest_run(session, "preventive_status", batch).id
        live = enqueue_alerts(session, batch, None, "source_request", uuid4())
        live.not_before = datetime.now(UTC)
        pinned = enqueue_alerts(session, batch, None, "publication", source_id, pinned=True)
        job_ids = {live.id, pinned.id}
        session.commit()

    def unexpected_capture(*args, **kwargs):
        pytest.fail("Una solicitud equivalente no debe volver a leer las observaciones.")

    monkeypatch.setattr(operational_alerts, "capture", unexpected_capture)
    for _ in job_ids:
        result = run_next_job(url)
        assert result.status == "reused"
        assert result.calculation_run_id == published_id

    with factory() as session:
        jobs = list(
            session.scalars(select(RecalculationJob).where(RecalculationJob.id.in_(job_ids)))
        )
        triggers = list(
            session.scalars(
                select(RecalculationTrigger).where(RecalculationTrigger.job_id.in_(job_ids))
            )
        )
        assert {job.target_mode for job in jobs} == {"live", "pinned"}
        assert all(
            job.status == "completed" and job.calculation_run_id == published_id for job in jobs
        )
        assert {trigger.entity_type for trigger in triggers} == {"source_request", "publication"}
        assert session.scalars(
            select(CalculationRun.id).where(CalculationRun.calculation_type == "operational_alerts")
        ).all() == [published_id]


def test_automatic_alert_job_republishes_when_severity_rule_changes(alert_db):
    from allin_persistence.operational_alerts import enqueue_alerts, latest_run
    from allin_worker.calculate_preventivos import run_next_job

    factory, url, batch, _ = alert_db
    with factory() as session:
        previous_id = latest_run(session, "operational_alerts").id
        settings = session.get(OperationalAlertSettings, "global")
        settings.thresholds = {**settings.thresholds, "overdue_percent": 200}
        source_id = latest_run(session, "preventive_status", batch).id
        enqueue_alerts(session, batch, None, "publication", source_id, pinned=True)
        session.commit()

    result = run_next_job(url)
    assert result.status == "published"
    assert result.calculation_run_id != previous_id
    current = request("GET", "/alertas/resumen").json()
    assert current["calculation_id"] == str(result.calculation_run_id)
    assert current["counts"]["overdue"] == 0


def test_failed_publication_rolls_back_episodes_and_keeps_previous(alert_db, monkeypatch):
    import allin_worker.operational_alerts as worker

    factory, url, batch, _ = alert_db
    before = request("GET", "/alertas/resumen").json()["calculation_id"]
    original = worker.publish

    def fail(*args):
        original(*args)
        raise RuntimeError("Failure after staging")

    monkeypatch.setattr(worker, "publish", fail)
    with pytest.raises(RuntimeError):
        calculate_alerts(url, batch)
    assert request("GET", "/alertas/resumen").json()["calculation_id"] == before
    with factory() as s:
        assert len(list(s.scalars(select(AlertCase).where(AlertCase.kind.is_not(None))))) == 1


def test_simulation_matches_save_and_rejects_changed_drafts(alert_db):
    from allin_worker.calculate_preventivos import run_next_job

    factory, url, batch, _ = alert_db
    settings = request("GET", "/alertas/configuracion").json()
    draft = {**settings["thresholds"], "overdue_percent": 200}
    response = request(
        "POST",
        "/alertas/configuracion/simular",
        json={"thresholds": draft, "expected_version": settings["version"]},
    )
    assert response.status_code == 202, response.text
    simulation_id = response.json()["id"]
    assert run_next_job(url).status == "completed"
    result = request("GET", f"/alertas/configuracion/simular/{simulation_id}").json()
    assert result["status"] == "completed" and result["result"]["removed"] == 1
    body = {
        "thresholds": {**draft, "overdue_percent": 220},
        "expected_version": settings["version"],
        "simulation_id": simulation_id,
        "reason": "QA adjustment",
    }
    assert request("PUT", "/alertas/configuracion", json=body).status_code == 409
    body["thresholds"] = draft
    response = request("PUT", "/alertas/configuracion", json=body)
    assert response.status_code == 200, response.text
    assert response.json()["version"] == settings["version"] + 1
    assert request("PUT", "/alertas/configuracion", json=body).status_code == 409
    calculate_alerts(url, batch)
    assert request("GET", "/alertas/resumen").json()["total"] == 0


@pytest.mark.parametrize(
    ("changed", "detail"),
    [
        ("missing", "ya no está vigente"),
        ("pending", "ya no está vigente"),
        ("actor", "ya no está vigente"),
        ("revisions", "ya no está vigente"),
        ("source", "ya no está vigente"),
        ("no_source", "ya no está vigente"),
        ("scope", "otra configuración"),
        ("version", "otra configuración"),
    ],
)
def test_saved_settings_require_the_same_completed_preview(alert_db, changed, detail):
    factory, _, _, subject = alert_db
    settings = request("GET", "/alertas/configuracion").json()
    draft = {"thresholds": settings["thresholds"], "expected_version": settings["version"]}
    response = request("POST", "/alertas/configuracion/simular", json=draft)
    assert response.status_code == 202, response.text
    identifier = UUID(response.json()["id"])
    with factory.begin() as session:
        simulation = session.get(AlertSimulation, identifier)
        simulation.status = "pending" if changed == "pending" else "completed"
        if changed == "actor":
            simulation.actor_id = session.scalar(select(Actor.id).where(Actor.display_name == "QA"))
        elif changed == "revisions":
            simulation.revisions = {"unexpected": 7}
        elif changed == "source":
            simulation.source_run_id = session.scalar(
                select(CalculationRun.id).where(
                    CalculationRun.calculation_type == "component_compatibility"
                )
            )
        elif changed == "no_source":
            session.get(CalculationRun, simulation.source_run_id).status = "failed"
        elif changed == "scope":
            simulation.request = {**simulation.request, "subject_id": str(subject)}
        elif changed == "version":
            simulation.request = {**simulation.request, "expected_version": settings["version"] + 1}
    if changed == "missing":
        identifier = uuid4()
    response = request(
        "PUT",
        "/alertas/configuracion",
        json={**draft, "simulation_id": str(identifier), "reason": "QA exact preview"},
    )
    assert response.status_code == 409, response.text
    assert detail in response.json()["detail"]
    assert request("GET", "/alertas/configuracion").json()["version"] == settings["version"]


@pytest.mark.parametrize("missing", ["settings", "publication"])
def test_component_alert_preview_requires_both_live_inputs(alert_db, missing):
    factory, _, _, subject = alert_db
    draft = {"thresholds": AlertThresholds().model_dump(), "subject_id": str(subject)}
    path = "/alertas/configuracion/simular"
    initial = request("POST", path, json=draft)
    assert initial.status_code == 202, initial.text
    with factory.begin() as session:
        if missing == "settings":
            session.delete(session.get(OperationalAlertSettings, "global"))
        else:
            preventive = session.scalar(
                select(CalculationRun).where(CalculationRun.calculation_type == "preventive_status")
            )
            preventive.status = "failed"
    blocked = request("POST", path, json=draft)
    assert blocked.status_code == 503, blocked.text


def test_dependency_deferral_groups_without_losing_the_original_trigger(db):
    from allin_persistence.job_queue import defer_job, enqueue_job
    from allin_persistence.performance_models import RecalculationTrigger

    factory, _, batch = db
    with factory() as s:
        actor = Actor(id=uuid4(), display_name="QA")
        s.add(actor)
        s.flush()
        original = enqueue_job(
            s, batch, actor.id, "operational_alerts", "initial", "one", pinned=True
        )
        s.flush()
        original.status = "running"
        s.flush()
        successor = enqueue_job(
            s, batch, actor.id, "operational_alerts", "changed", "two", pinned=True
        )
        s.flush()
        defer_job(s, original.id, "Source not ready")
        s.commit()
        assert original.status == "failed" and successor.status == "pending"
        assert s.scalar(
            select(RecalculationTrigger).where(
                RecalculationTrigger.entity_type == "deferred_job",
                RecalculationTrigger.entity_id == str(original.id),
            )
        )


def test_liquid_evidence_reads_prepared_dates_and_never_import_rows(alert_db):
    from allin_persistence import DerivedAlertOccurrence
    from allin_persistence.liquid_models import LiquidOutputEvidence
    from allin_persistence.operational_alerts import latest_run
    from sqlalchemy import event

    factory, _, _, _ = alert_db
    summary = request("GET", "/alertas/resumen").json()
    calc = UUID(summary["calculation_id"])
    with factory() as s:
        source = latest_run(s, "preventive_status").id
        occurrence = s.scalar(
            select(DerivedAlertOccurrence).where(DerivedAlertOccurrence.calculation_run_id == calc)
        )
        occurrence.payload = {
            **occurrence.payload,
            "evidence_reference": {
                "source_run_id": str(source),
                "liquid_id": "oil",
                "padron": "1",
                "start": "2026-11-01",
                "end": "2026-11-03",
            },
        }
        s.add(
            LiquidOutputEvidence(
                calculation_run_id=source,
                liquid_id="oil",
                source_row=1,
                padron="1",
                day=date(2026, 11, 2),
                unit="GLN",
                quantity=3,
                payload={"code": "OIL", "work_order": "OT2"},
            )
        )
        alert_id = occurrence.alert_case_id
        s.commit()
        engine = s.get_bind()
    queries = []

    def record(_c, _cu, sql, _p, _ctx, _many):
        queries.append(sql)

    event.listen(engine, "before_cursor_execute", record)
    try:
        response = request(
            "GET",
            f"/alertas/{alert_id}/evidencia",
            params={"calculation_id": str(calc), "limit": 1},
        )
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert response.status_code == 200, response.text
    assert response.json()["items"][0]["work_order"] == "OT2"
    assert not any("import_source_rows" in sql for sql in queries)


def test_liquid_search_metadata_uses_prepared_evidence_in_one_batch(alert_db):
    from allin_persistence.liquid_models import LiquidOutputEvidence
    from allin_persistence.operational_alerts import latest_run
    from allin_worker.operational_alerts import enrich_search
    from sqlalchemy import event

    factory, _, batch, _ = alert_db
    with factory() as s:
        source = latest_run(s, "preventive_status").id
        s.add_all(
            LiquidOutputEvidence(
                calculation_run_id=source,
                liquid_id="oil",
                source_row=i,
                padron=padron,
                day=date(2026, 11, 2),
                unit="GLN",
                quantity=3,
                payload={"code": f"OIL-{padron}", "work_order": "OT2", "description": "ACEITE"},
            )
            for i, padron in enumerate(("1", "2"), 1)
        )
        s.commit()
        items = [
            {
                "condition_state": "detected",
                "codes": [],
                "evidence_reference": {
                    "source_run_id": str(source),
                    "liquid_id": "oil",
                    "padron": p,
                    "start": "2026-11-01",
                    "end": "2026-11-03",
                },
            }
            for p in ("1", "2")
        ]
        queries = []

        def record(_c, _cu, sql, _p, _ctx, _many):
            queries.append(sql)

        engine = s.get_bind()
        event.listen(engine, "before_cursor_execute", record)
        try:
            enrich_search(s, batch, items)
        finally:
            event.remove(engine, "before_cursor_execute", record)
        assert items[0]["codes"] == ["OIL-1"]
        assert items[1]["codes"] == ["OIL-2"]
        assert set(items[0]["search_terms"]) == {"OT2", "ACEITE"}
        assert len(queries) == 2
        assert not any("import_source_rows" in sql for sql in queries)


def test_new_component_gets_stable_identity_and_waits_for_fresh_compatibility(alert_db):
    from copy import deepcopy

    from allin_persistence.operational_alerts import latest_run
    from allin_worker.operational_alerts import AlertDependenciesPending

    factory, url, batch, _ = alert_db
    with factory() as s:
        previous_id = latest_run(s, "operational_alerts").id
        row = s.scalar(select(DerivedPreventiveStatus))
        sheet = deepcopy(row.vehicle_component_sheet)
        item = deepcopy(sheet["components"][0])
        item["component"] = "NUEVO COMPONENTE"
        sheet["components"].append(item)
        row.vehicle_component_sheet = sheet
        s.commit()
    with pytest.raises(AlertDependenciesPending):
        calculate_alerts(url, batch)
    with factory() as s:
        identity = s.scalar(
            select(CompatibilitySubject.id).where(
                CompatibilitySubject.component == "NUEVO COMPONENTE"
            )
        )
        assert identity is not None
        assert latest_run(s, "operational_alerts").id == previous_id
    with pytest.raises(AlertDependenciesPending):
        calculate_alerts(url, batch)
    with factory() as s:
        assert s.scalars(
            select(CompatibilitySubject.id).where(
                CompatibilitySubject.component == "NUEVO COMPONENTE"
            )
        ).all() == [identity]


def test_summary_can_pin_an_earlier_publication_and_rejects_invalid_ids(alert_db):
    factory, url, batch, _ = alert_db
    first = request("GET", "/alertas/resumen").json()
    calculate_alerts(url, batch)
    latest = request("GET", "/alertas/resumen").json()
    assert latest["calculation_id"] != first["calculation_id"]
    pinned = request("GET", "/alertas/resumen", params={"calculation_id": first["calculation_id"]})
    assert pinned.status_code == 200
    assert pinned.json()["calculation_id"] == first["calculation_id"]
    assert pinned.json()["counts"] == first["counts"]
    assert request("GET", "/alertas/resumen").json()["calculation_id"] == latest["calculation_id"]
    assert (
        request("GET", "/alertas/resumen", params={"calculation_id": str(uuid4())}).status_code
        == 404
    )
    assert (
        request("GET", "/alertas/resumen", params={"calculation_id": "bad-uuid"}).status_code == 422
    )
    with factory() as session:
        other = session.scalar(
            select(CalculationRun.id).where(CalculationRun.calculation_type == "preventive_status")
        )
    assert (
        request("GET", "/alertas/resumen", params={"calculation_id": str(other)}).status_code == 404
    )
