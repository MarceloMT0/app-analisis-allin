"""Pinned, paginated reads of prepared severe incidents and audited attention."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from allin_contracts.alerts import (
    AlertAttentionWrite,
    AlertEvidenceRead,
    AlertKind,
    AlertSettingsWrite,
    AlertSimulationWrite,
    SevereAlertDetailRead,
    SevereAlertPanelRead,
)
from allin_core.operational_alerts import KINDS
from allin_core.text_search import text_search
from allin_persistence import (
    Actor,
    AlertAction,
    AlertCase,
    AuditEvent,
    CompatibilitySubject,
    DerivedAlertOccurrence,
    RecalculationJob,
)
from allin_persistence.alert_models import AlertEvidence, AlertSimulation, OperationalAlertSettings
from allin_persistence.job_queue import enqueue_job
from allin_persistence.liquid_models import LiquidOutputEvidence
from allin_persistence.operational_alerts import (
    configuration,
    enqueue_alerts,
    latest_run,
    source_revisions,
)
from allin_persistence.publications import published_run
from allin_persistence.published_queries import get_payload
from allin_persistence.text_search import (
    search_array_condition,
    search_condition,
    search_fields_condition,
)
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError

from allin_api.routes.components import _ensure_actor, _latest_batch
from allin_api.routes.preventivos import DatabaseSession

router = APIRouter(prefix="/alertas", tags=["alertas"])


def publication(session, calculation_id):
    run = published_run(session, calculation_id, "operational_alerts")
    if run is None:
        raise HTTPException(404, "Publicación de Alertas no encontrada.")
    return run


def base_query(calculation_id):
    ranked = select(
        AlertAction.alert_case_id,
        AlertAction.status,
        func.row_number()
        .over(
            partition_by=AlertAction.alert_case_id,
            order_by=(AlertAction.occurred_at.desc(), AlertAction.id.desc()),
        )
        .label("rank"),
    ).subquery()
    status = func.coalesce(ranked.c.status, "pending")
    query = (
        select(AlertCase, DerivedAlertOccurrence, status.label("attention"))
        .join(DerivedAlertOccurrence, DerivedAlertOccurrence.alert_case_id == AlertCase.id)
        .outerjoin(ranked, (ranked.c.alert_case_id == AlertCase.id) & (ranked.c.rank == 1))
        .where(
            DerivedAlertOccurrence.calculation_run_id == calculation_id, AlertCase.kind.is_not(None)
        )
    )
    return query, status


def filtered(query, status, view, kind, subject_id, search, target, session=None):
    if view == "active":
        query = query.where(
            DerivedAlertOccurrence.condition_state == "detected",
            status.in_(["pending", "reviewed", "in_progress"]),
        )
    elif view == "attended":
        query = query.where(status.in_(["resolved", "dismissed"]))
    if kind:
        query = query.where(AlertCase.kind == kind)
    if subject_id:
        query = query.where(AlertCase.subject_id == subject_id)
    if search and not text_search(search).unrestricted:
        if text_search(search).wildcard:
            fields = [
                AlertCase.padron,
                DerivedAlertOccurrence.payload["component"].as_string(),
                DerivedAlertOccurrence.payload["system"].as_string(),
            ]
            condition = search_fields_condition(fields, search) | search_condition(
                DerivedAlertOccurrence.search_text, search
            )
            condition = condition | search_array_condition(
                DerivedAlertOccurrence.payload["codes"], search, session
            )
            evidence = search_fields_condition(
                (
                    AlertEvidence.payload["work_order"].as_string(),
                    AlertEvidence.payload["description"].as_string(),
                ),
                search,
            )
            evidence = evidence | search_array_condition(
                AlertEvidence.payload["descriptions"], search, session
            )
            condition = (
                condition
                | select(1)
                .where(AlertEvidence.occurrence_id == DerivedAlertOccurrence.id, evidence)
                .exists()
            )
        else:
            condition = search_condition(DerivedAlertOccurrence.search_text, search)
        query = query.where(condition)
    if target:
        query = query.where(
            DerivedAlertOccurrence.payload["metrics"]["target"].as_string() == target
        )
    return query


def item_read(row):
    case, occurrence, attention = row
    payload = occurrence.payload
    return {
        "id": case.id,
        "version": case.version,
        "episode": case.episode,
        "kind": case.kind,
        "padron": case.padron,
        "subject_id": case.subject_id,
        "component": payload["component"],
        "system": payload["system"],
        "family": occurrence.family,
        "codes": payload.get("codes", []),
        "title": occurrence.title,
        "event_date": occurrence.event_date,
        "metrics": payload.get("metrics", {}),
        "condition_state": occurrence.condition_state,
        "status": attention,
        "persists": attention in {"resolved", "dismissed"}
        and occurrence.condition_state == "detected",
    }


@router.get("/resumen")
def summary(session: DatabaseSession, calculation_id: UUID | None = None):
    run = publication(session, calculation_id) if calculation_id else None
    if run:
        from allin_persistence import ImportBatch

        batch = session.get(ImportBatch, run.batch_id)
    else:
        batch = _latest_batch(session)
        run = latest_run(session, "operational_alerts", batch.id)
    general, _ = configuration(session)
    jobs = list(
        session.scalars(
            select(RecalculationJob.status).where(
                RecalculationJob.batch_id == batch.id,
                RecalculationJob.job_type == "operational_alerts",
                RecalculationJob.status.in_(["pending", "running"]),
            )
        )
    )
    progress = "Calculando" if "running" in jobs else "Actualización pendiente" if jobs else None
    if not run:
        return {
            "available": False,
            "calculation_id": None,
            "batch_key": batch.batch_key,
            "status": progress
            or ("Pendiente de cálculo" if general else "Pendiente de activación"),
        }
    query, status = base_query(run.id)
    active = filtered(query, status, "active", None, None, None, None).subquery()
    counts = {k: 0 for k in KINDS}
    counts.update(
        dict(session.execute(select(active.c.kind, func.count()).group_by(active.c.kind)).all())
    )
    metadata = get_payload(session, run.id, "operational-alerts-ready")
    return {
        "available": True,
        "calculation_id": run.id,
        "batch_key": batch.batch_key,
        "cutoff": metadata["cutoff"],
        "published_at": run.published_at,
        "status": progress,
        "counts": counts,
        "total": sum(counts.values()),
        "mp_total": session.scalar(
            select(func.count())
            .select_from(active)
            .where(active.c.payload["metrics"]["target"].as_string() == "mp")
        ),
        "indeterminate": metadata["indeterminate"],
        "pending_update": metadata["revisions"] != source_revisions(session),
        "compatibility_from": general.compatibility_from,
        "repeated_from": general.repeated_from,
        "components": [
            {"id": s.id, "component": s.component, "system": s.system}
            for s in session.scalars(
                select(CompatibilitySubject)
                .where(
                    CompatibilitySubject.id.in_(
                        select(AlertCase.subject_id).where(
                            AlertCase.id.in_(
                                select(DerivedAlertOccurrence.alert_case_id).where(
                                    DerivedAlertOccurrence.calculation_run_id == run.id
                                )
                            )
                        )
                    )
                )
                .order_by(CompatibilitySubject.component, CompatibilitySubject.system)
            )
        ],
    }


@router.get("", response_model=SevereAlertPanelRead)
def listing(
    session: DatabaseSession,
    calculation_id: UUID,
    view: Literal["active", "attended", "history"] = "active",
    kind: AlertKind | None = None,
    attention: Literal["pending", "reviewed", "in_progress", "resolved", "dismissed"] | None = None,
    subject_id: UUID | None = None,
    query: Annotated[str | None, Query(max_length=150)] = None,
    target: Literal["mp", "component"] | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    publication(session, calculation_id)
    rows, status = base_query(calculation_id)
    rows = filtered(rows, status, view, kind, subject_id, query, target, session)
    if attention:
        rows = rows.where(status == attention)
    total = session.scalar(select(func.count()).select_from(rows.subquery()))
    order = case({k: n for n, k in enumerate(KINDS)}, value=AlertCase.kind, else_=4)
    selected = session.execute(
        rows.order_by(
            order,
            DerivedAlertOccurrence.magnitude.desc(),
            DerivedAlertOccurrence.event_date.desc(),
            AlertCase.padron,
            AlertCase.id,
        )
        .offset(offset)
        .limit(limit)
    )
    return {
        "calculation_id": calculation_id,
        "items": [item_read(row) for row in selected],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@router.get("/configuracion")
def settings_read(session: DatabaseSession):
    general, config = configuration(session)
    rows = {r.scope: r for r in session.scalars(select(OperationalAlertSettings))}
    return {
        "version": general.version if general else None,
        "thresholds": config["global"],
        "compatibility_from": general.compatibility_from if general else None,
        "components": [
            {
                "id": s.id,
                "component": s.component,
                "system": s.system,
                "version": rows[str(s.id)].version if str(s.id) in rows else None,
                "own": str(s.id) in config["components"],
                "thresholds": config["components"].get(str(s.id), config["global"]),
            }
            for s in session.scalars(
                select(CompatibilitySubject).order_by(
                    CompatibilitySubject.component, CompatibilitySubject.system
                )
            )
        ],
    }


@router.post("/configuracion/simular", status_code=202)
def simulate(body: AlertSimulationWrite, session: DatabaseSession):
    actor = _ensure_actor(session)
    batch = _latest_batch(session)
    run = latest_run(session, "preventive_status", batch.id)
    general, _ = configuration(session)
    if not run or not general:
        raise HTTPException(503, "Activa Alertas y prepara sus publicaciones antes de simular.")
    scope = str(body.subject_id) if body.subject_id else "global"
    row = session.get(OperationalAlertSettings, scope)
    if (row.version if row else None) != body.expected_version:
        raise HTTPException(409, "La configuración cambió. Vuelve a consultar.")
    if body.subject_id and not session.get(CompatibilitySubject, body.subject_id):
        raise HTTPException(404, "Componente no encontrado.")
    simulation = AlertSimulation(
        actor_id=actor.id,
        source_run_id=run.id,
        request=body.model_dump(mode="json"),
        revisions=source_revisions(session),
    )
    session.add(simulation)
    session.flush()
    enqueue_job(
        session,
        batch.id,
        actor.id,
        f"alert_sim:{simulation.id}",
        "alert_simulation",
        simulation.id,
        pinned=True,
    )
    session.commit()
    return {"id": simulation.id, "status": simulation.status}


@router.get("/configuracion/simular/{simulation_id}")
def simulation_read(simulation_id: UUID, session: DatabaseSession):
    row = session.get(AlertSimulation, simulation_id)
    if not row:
        raise HTTPException(404, "Previsualización no encontrada.")
    return {"id": row.id, "status": row.status, "result": row.result, "error": row.error}


def _current_settings_simulation(session, actor, body):
    simulation = session.get(AlertSimulation, body.simulation_id)
    source = latest_run(session, "preventive_status", _latest_batch(session).id)
    if (
        not simulation
        or simulation.status != "completed"
        or simulation.actor_id != actor.id
        or simulation.revisions != source_revisions(session)
        or not source
        or simulation.source_run_id != source.id
    ):
        raise HTTPException(409, "La previsualización ya no está vigente. Vuelve a previsualizar.")
    return simulation


def _validate_simulation_scope(simulation, subject_id, expected_version):
    if (
        simulation.request.get("subject_id") != (str(subject_id) if subject_id else None)
        or simulation.request.get("expected_version") != expected_version
    ):
        raise HTTPException(409, "La previsualización corresponde a otra configuración.")


def _confirmed_settings(session, actor, body, subject_id):
    expected = body.thresholds.model_dump(mode="json") if body.thresholds else None
    simulation = _current_settings_simulation(session, actor, body)
    _validate_simulation_scope(simulation, subject_id, body.expected_version)
    if expected is None:
        if not subject_id or not simulation.request.get("restore"):
            raise HTTPException(422, "Solo un componente puede restaurar el valor general.")
    elif expected != simulation.request.get("thresholds") or simulation.request.get("restore"):
        raise HTTPException(409, "El borrador cambió después de previsualizar.")
    return expected


def save_settings(session, body, subject_id=None):
    actor = _ensure_actor(session)
    scope = str(subject_id) if subject_id else "global"
    row = session.scalar(
        select(OperationalAlertSettings)
        .where(OperationalAlertSettings.scope == scope)
        .with_for_update()
    )
    if (row.version if row else None) != body.expected_version:
        raise HTTPException(409, "La configuración cambió. Se conserva tu borrador.")
    expected = _confirmed_settings(session, actor, body, subject_id)
    before = row.thresholds if row else None
    if row is None:
        row = OperationalAlertSettings(
            scope=scope, subject_id=subject_id, updated_by=actor.id, thresholds={}
        )
        session.add(row)
    else:
        row.version += 1
    row.thresholds = expected or {}
    row.updated_by = actor.id
    row.updated_at = datetime.now(UTC)
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="alert_settings",
            entity_id=scope,
            action="settings_changed",
            previous_values={"thresholds": before},
            new_values={"thresholds": row.thresholds, "reason": body.reason},
        )
    )
    try:
        session.flush()
        enqueue_alerts(session, _latest_batch(session).id, actor.id, "alert_settings", scope)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            409, "Otra persona actualizó la configuración. Se conserva tu borrador."
        ) from None
    return settings_read(session)


@router.put("/configuracion")
def settings_write(body: AlertSettingsWrite, session: DatabaseSession):
    return save_settings(session, body)


@router.put("/configuracion/componentes/{subject_id}")
def component_settings_write(subject_id: UUID, body: AlertSettingsWrite, session: DatabaseSession):
    if not session.get(CompatibilitySubject, subject_id):
        raise HTTPException(404, "Componente no encontrado.")
    return save_settings(session, body, subject_id)


def find_case(session, alert_id, calculation_id):
    publication(session, calculation_id)
    query, status = base_query(calculation_id)
    row = session.execute(query.where(AlertCase.id == alert_id)).first()
    if not row:
        raise HTTPException(404, "Caso no encontrado en esa publicación.")
    return row


@router.get("/{alert_id}", response_model=SevereAlertDetailRead)
def detail(alert_id: UUID, calculation_id: UUID, session: DatabaseSession):
    row = find_case(session, alert_id, calculation_id)
    history = session.execute(
        select(AlertAction, Actor.display_name)
        .join(Actor, Actor.id == AlertAction.actor_id)
        .where(AlertAction.alert_case_id == alert_id)
        .order_by(AlertAction.occurred_at.desc(), AlertAction.id.desc())
    )
    return {
        **item_read(row),
        "calculation_id": calculation_id,
        "sources": row[1].payload.get("sources"),
        "history": [
            {
                "id": a.id,
                "status": a.status,
                "comment": a.comment,
                "actor": name,
                "occurred_at": a.occurred_at,
            }
            for a, name in history
        ],
    }


@router.get("/{alert_id}/evidencia", response_model=AlertEvidenceRead)
def evidence(
    alert_id: UUID,
    calculation_id: UUID,
    session: DatabaseSession,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    _, occurrence, _ = find_case(session, alert_id, calculation_id)
    reference = occurrence.payload.get("evidence_reference")
    if reference:
        filters = [
            LiquidOutputEvidence.calculation_run_id == UUID(reference["source_run_id"]),
            LiquidOutputEvidence.liquid_id == reference["liquid_id"],
            LiquidOutputEvidence.padron == reference["padron"],
            LiquidOutputEvidence.day.between(
                date.fromisoformat(reference["start"]), date.fromisoformat(reference["end"])
            ),
        ]
        total = session.scalar(
            select(func.count()).select_from(LiquidOutputEvidence).where(*filters)
        )
        items = [
            {"date": r.day, "quantity": r.quantity, "unit": r.unit, **r.payload}
            for r in session.scalars(
                select(LiquidOutputEvidence)
                .where(*filters)
                .order_by(LiquidOutputEvidence.day.desc(), LiquidOutputEvidence.source_row)
                .offset(offset)
                .limit(limit)
            )
        ]
    else:
        source = UUID(occurrence.payload.get("evidence_occurrence_id", str(occurrence.id)))
        total = session.scalar(
            select(func.count())
            .select_from(AlertEvidence)
            .where(AlertEvidence.occurrence_id == source)
        )
        items = [
            r.payload
            for r in session.scalars(
                select(AlertEvidence)
                .where(AlertEvidence.occurrence_id == source)
                .order_by(AlertEvidence.ordinal)
                .offset(offset)
                .limit(limit)
            )
        ]
    return {"items": items, "total": total, "offset": offset, "limit": limit}


@router.post("/{alert_id}/acciones", response_model=SevereAlertDetailRead)
def attention(alert_id: UUID, body: AlertAttentionWrite, session: DatabaseSession):
    run = latest_run(session, "operational_alerts", _latest_batch(session).id)
    if not run or run.id != body.calculation_id:
        raise HTTPException(409, "Hay una publicación nueva. Actualiza el caso antes de guardar.")
    row = session.scalar(
        select(AlertCase)
        .where(AlertCase.id == alert_id, AlertCase.kind.is_not(None))
        .with_for_update()
    )
    if not row:
        raise HTTPException(404, "Alerta no encontrada.")
    if row.version != body.expected_version:
        raise HTTPException(409, "Otra persona actualizó el caso. Se conserva tu comentario.")
    find_case(session, alert_id, run.id)
    actor = _ensure_actor(session)
    row.version += 1
    session.add(
        AlertAction(
            alert_case_id=alert_id,
            status=body.status,
            comment=body.comment,
            dismissal_reason=body.comment if body.status == "dismissed" else None,
            actor_id=actor.id,
        )
    )
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="alert",
            entity_id=str(alert_id),
            action="status_changed",
            previous_values={"version": body.expected_version},
            new_values={"status": body.status, "comment": body.comment, "version": row.version},
        )
    )
    session.commit()
    return detail(alert_id, run.id, session)
