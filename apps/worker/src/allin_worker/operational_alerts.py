"""Publish severe incidents from immutable prepared products, never from HTTP."""

from copy import deepcopy
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import partial
from uuid import UUID
from zoneinfo import ZoneInfo

from allin_contracts.alerts import OperationalAlertResult
from allin_contracts.liquid_consumption import WINDOW_VERSION
from allin_core.liquid_consumption import VOLUME_VERSION
from allin_core.operational_alerts import (
    VERSION,
    advance_timeline,
    component_overdue,
    group_observations,
    identity,
    incompatibility_observation,
    liquid_observation,
    mp_overdue,
    new_episode,
    repeated_observation,
)
from allin_core.preventive_status import build_preventive_plan, normalize_family
from allin_persistence import (
    AlertCase,
    CalculationRun,
    CompatibilitySubject,
    DerivedAlertOccurrence,
    DerivedAnalysisMovement,
    DerivedPreventiveStatus,
    DerivedRepeatedOutputCase,
    DerivedTechnicalProfile,
    ImportedSourceRow,
    TechnicalValue,
)
from allin_persistence.alert_models import AlertEvidence, AlertSimulation, AlertTechnicalSnapshot
from allin_persistence.compatibility import json_safe
from allin_persistence.job_queue import complete_job
from allin_persistence.liquid_models import LiquidOutputEvidence
from allin_persistence.liquid_windows import window_rows
from allin_persistence.operational_alerts import (
    COMPATIBILITY_DOMAINS,
    PREVENTIVE_DOMAINS,
    configuration,
    latest_run,
    source_revisions,
)
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CalculationProductReference,
    CompatibilityPolicySnapshot,
    ErpDescriptionSummary,
    PublishedQueryData,
)
from allin_persistence.products import product_run_id
from allin_persistence.published_queries import get_payload
from sqlalchemy import and_, or_, select


class AlertDependenciesPending(Exception):
    pass


def _technical_snapshot_query():
    return (
        select(AlertTechnicalSnapshot)
        .order_by(AlertTechnicalSnapshot.captured_at.desc(), AlertTechnicalSnapshot.id.desc())
        .limit(1)
    )


def _execution_signature(preventive_id, compatibility_id, revisions, general, config, day):
    return identity(
        VERSION,
        WINDOW_VERSION,
        VOLUME_VERSION,
        preventive_id,
        compatibility_id,
        revisions,
        config,
        general.activated_at,
        general.compatibility_from,
        general.repeated_from,
        day,
    )


def _reusable_publication(session, batch_id):
    previous = latest_run(session, "operational_alerts")
    if previous is None or previous.batch_id != batch_id:
        return None
    snapshot = session.get(CalculationInputSnapshot, previous.id)
    signature = snapshot.payload.get("execution_signature") if snapshot else None
    if not signature:
        return None
    if not _matching_alert_execution(session, batch_id, signature):
        return None
    ready = get_payload(session, previous.id, "operational-alerts-ready") or {}
    technical_id = session.scalar(
        _technical_snapshot_query().with_only_columns(AlertTechnicalSnapshot.id)
    )
    if technical_id and ready.get("technical_snapshot_id") == str(technical_id):
        return previous
    return None


def _matching_alert_execution(session, batch_id, signature):
    general, config = configuration(session)
    if not general or not general.activated_at:
        return False
    preventive = latest_run(session, "preventive_status", batch_id)
    compatibility = latest_run(session, "component_compatibility", batch_id)
    if not preventive or not compatibility:
        return False
    day = datetime.now(ZoneInfo("America/Lima")).date()
    return signature == _execution_signature(
        preventive.id, compatibility.id, source_revisions(session), general, config, day
    )


def row_dict(row):
    return {
        c.name: float(getattr(row, c.name))
        if isinstance(getattr(row, c.name), Decimal)
        else getattr(row, c.name)
        for c in row.__table__.columns
    }


def _add_liquid_search_terms(session, liquids):
    for offset in range(0, len(liquids), 100):
        chunk = liquids[offset : offset + 100]
        predicates = []
        destinations = {}
        for item in chunk:
            ref = item["evidence_reference"]
            key = UUID(ref["source_run_id"]), ref["liquid_id"], ref["padron"]
            destinations[key] = item
            predicates.append(
                and_(
                    LiquidOutputEvidence.calculation_run_id == key[0],
                    LiquidOutputEvidence.liquid_id == key[1],
                    LiquidOutputEvidence.padron == key[2],
                    LiquidOutputEvidence.day >= date.fromisoformat(ref["start"]),
                    LiquidOutputEvidence.day <= date.fromisoformat(ref["end"]),
                )
            )
        for source, liquid, padron, payload in session.execute(
            select(
                LiquidOutputEvidence.calculation_run_id,
                LiquidOutputEvidence.liquid_id,
                LiquidOutputEvidence.padron,
                LiquidOutputEvidence.payload,
            ).where(or_(*predicates))
        ):
            item = destinations[source, liquid, padron]
            item.setdefault("search_terms", []).extend(
                str(payload[k]) for k in ("description", "work_order") if payload.get(k)
            )
            if payload.get("code"):
                item["codes"].append(payload["code"])


def _erp_description_terms(session, batch_id, codes):
    descriptions = {}
    if codes:
        for code, description in session.execute(
            select(ErpDescriptionSummary.code, ErpDescriptionSummary.description).where(
                ErpDescriptionSummary.batch_id == batch_id,
                ErpDescriptionSummary.code.in_(codes),
            )
        ):
            descriptions.setdefault(code, []).append(description)
    return descriptions


def enrich_search(session, batch_id, observations):
    """Prepare searchable evidence once, using indexed published products only."""
    candidates = [o for o in observations if o and o["condition_state"] == "detected"]
    _add_liquid_search_terms(session, [o for o in candidates if o.get("evidence_reference")])
    codes = {code for item in candidates for code in item["codes"]}
    descriptions = _erp_description_terms(session, batch_id, codes)
    for item in candidates:
        item["codes"] = sorted(set(item["codes"]))
        item["search_terms"] = sorted(
            set(item.get("search_terms", []))
            | {text for code in item["codes"] for text in descriptions.get(code, [])}
        )


def _missing_alert_sources(session, preventive, compatibility, revisions):
    needed = []
    for kind, run, domains in (
        ("preventive_status", preventive, PREVENTIVE_DOMAINS),
        ("component_compatibility", compatibility, COMPATIBILITY_DOMAINS),
    ):
        snapshot = session.get(CalculationInputSnapshot, run.id) if run else None
        captured = dict(snapshot.payload.get("revisions", [])) if snapshot else {}
        if not run or any(
            captured.get(d, 0 if d == "classification" else None) != revisions[d] for d in domains
        ):
            needed.append(kind)
    return needed


def _defer_alerts(session, batch_id, actor_id, needed, enqueue_dependencies):
    if enqueue_dependencies:
        from allin_persistence.job_queue import enqueue_job

        for kind in needed:
            enqueue_job(
                session,
                batch_id,
                actor_id,
                kind,
                "alert_dependency",
                batch_id,
                pinned=True,
            )
        session.commit()
    raise AlertDependenciesPending("Esperando publicaciones vigentes: " + ", ".join(needed))


def _override_alert_thresholds(config, config_override):
    if config_override:
        if config_override.get("subject_id"):
            subject = config_override["subject_id"]
            if config_override.get("restore"):
                config["components"].pop(subject, None)
            else:
                config["components"][subject] = config_override["thresholds"]
        else:
            config["global"] = config_override["thresholds"]


def _preventive_vehicles(session, preventive_id):
    vehicles = [
        row_dict(r)
        for r in session.scalars(
            select(DerivedPreventiveStatus).where(
                DerivedPreventiveStatus.calculation_run_id == preventive_id
            )
        )
    ]
    sheets = {v["padron"]: v["vehicle_component_sheet"] or {} for v in vehicles}
    cutoff = max(
        (date.fromisoformat(s["cutoff_date"]) for s in sheets.values() if s.get("cutoff_date")),
        default=None,
    )
    if cutoff is None:
        raise ValueError("No hay corte publicado de Ficha para evaluar alertas.")
    return vehicles, sheets, cutoff


def _compatibility_evidence(session, compatibility_id):
    profiles = {
        r.padron: r.payload
        for r in session.scalars(
            select(DerivedTechnicalProfile).where(
                DerivedTechnicalProfile.calculation_run_id == compatibility_id
            )
        )
    }
    policies = [
        r.payload
        for r in session.scalars(
            select(CompatibilityPolicySnapshot).where(
                CompatibilityPolicySnapshot.calculation_run_id == compatibility_id
            )
        )
    ]
    labels = {str(v.id): v.label for v in session.scalars(select(TechnicalValue))}
    policies = [
        {
            **p,
            "value_labels": {
                value: labels.get(value, value)
                for branch in p.get("alternatives", []) + p.get("exclusions", [])
                for condition in branch
                for value in condition["values"]
            },
        }
        for p in policies
    ]
    return profiles, policies


def _special_maintenance_intervals(session, batch_id):
    special = build_preventive_plan(
        [],
        list(
            session.scalars(
                select(ImportedSourceRow.payload).where(
                    ImportedSourceRow.batch_id == batch_id,
                    ImportedSourceRow.source_alias == "PlanEspeciales",
                )
            )
        ),
    )
    intervals = {}
    for (family, _), rules in special.specials.items():
        for rule in rules:
            intervals.setdefault(
                (family, rule.special_maintenance), rule.repetition_km or rule.milestone_km
            )
    return intervals


def _overdue_alerts(vehicles, operative, sheets, subjects, config, cutoff, intervals):
    observations = []
    for vehicle in vehicles:
        if vehicle["padron"] not in operative:
            continue
        for item in sheets[vehicle["padron"]].get("components", []):
            subject = subjects.get((item["component"], item["system"]))
            if subject:
                observations.append(component_overdue(vehicle, item, subject, config, cutoff))
        interval = intervals.get(
            (normalize_family(vehicle["family"]), vehicle["next_maintenance_type"])
        )
        observations.append(mp_overdue(vehicle, config, cutoff, interval))
    return observations


def _repeated_alerts(session, source, operative, subjects, config, cutoff, start):
    observations = []
    for row in session.scalars(
        select(DerivedRepeatedOutputCase).where(
            DerivedRepeatedOutputCase.calculation_run_id == source,
            DerivedRepeatedOutputCase.end_date >= start,
            DerivedRepeatedOutputCase.end_date <= cutoff,
            DerivedRepeatedOutputCase.case_type.in_(["REPEATED", "QUOTA_EXCEEDED"]),
        )
    ):
        if row.padron in operative and (subject := subjects.get((row.component, row.system))):
            observations.append(repeated_observation(row_dict(row), subject, config))
    return observations


def _liquid_alerts(session, source, operative, subjects, config, cutoff):
    observations = []
    metadata = get_payload(session, source, "liquid-consumption-ready")
    if not metadata:
        raise ValueError("Faltan hechos diarios publicados para Consumo de líquidos.")
    liquid_end = (
        min(cutoff, date.fromisoformat(metadata["coverage_end"]))
        if metadata.get("coverage_end")
        else None
    )
    if liquid_end:
        for liquid in metadata["liquids"]:
            subject = subjects.get((liquid["component"], liquid["system"]))
            if not subject:
                continue
            for row in window_rows(session, source, metadata, liquid, "GLN", liquid_end):
                if row["padron"] in operative:
                    observation = liquid_observation(row, liquid, subject, config, liquid_end)
                    observation["evidence_reference"] = {
                        "source_run_id": str(source),
                        "liquid_id": liquid["id"],
                        "padron": row["padron"],
                        "start": str(row.get("window_start") or liquid_end),
                        "end": str(liquid_end),
                    }
                    observations.append(observation)
    return observations, liquid_end


def _incompatibility_alerts(session, source, operative, subjects, config, cutoff, start, timeline):
    observations = []
    # Net published analysis already incorporates ERP cancellation reconciliation.
    if start <= cutoff:
        for row in session.scalars(
            select(DerivedAnalysisMovement).where(
                DerivedAnalysisMovement.calculation_run_id == source,
                DerivedAnalysisMovement.movement_date >= start,
                DerivedAnalysisMovement.movement_date <= cutoff,
                DerivedAnalysisMovement.quantity > 0,
            )
        ):
            if row.padron in operative and (subject := subjects.get((row.component, row.system))):
                observations.append(
                    incompatibility_observation(row_dict(row), timeline, subject, config)
                )
    return observations


def capture(session, batch_id, config_override=None, *, enqueue_dependencies=True):
    general, config = configuration(session)
    if not general or not general.activated_at:
        raise ValueError("Alertas todavía no está activado.")
    preventive = latest_run(session, "preventive_status", batch_id)
    compatibility = latest_run(session, "component_compatibility", batch_id)
    revisions = source_revisions(session)
    needed = _missing_alert_sources(session, preventive, compatibility, revisions)
    if needed:
        _defer_alerts(session, batch_id, general.updated_by, needed, enqueue_dependencies)
    _override_alert_thresholds(config, config_override)
    vehicles, sheets, cutoff = _preventive_vehicles(session, preventive.id)
    subjects = {
        (s.component, s.system): str(s.id) for s in session.scalars(select(CompatibilitySubject))
    }
    profiles, policies = _compatibility_evidence(session, compatibility.id)
    previous_snapshot = session.scalar(_technical_snapshot_query())
    day = datetime.now(ZoneInfo("America/Lima")).date()
    timeline = advance_timeline(
        previous_snapshot.payload if previous_snapshot else None,
        profiles,
        policies,
        general.compatibility_from,
        cutoff,
        day,
    )
    sources = {
        name: product_run_id(session, preventive.id, name)
        for name in ("analysis", "repeated", "liquid_consumption")
    }
    operative = {
        v["padron"] for v in vehicles if v["operational_status"].strip().upper() == "OPERATIVO"
    }
    observations = _overdue_alerts(
        vehicles,
        operative,
        sheets,
        subjects,
        config,
        cutoff,
        _special_maintenance_intervals(session, batch_id),
    )
    observations.extend(
        _repeated_alerts(
            session, sources["repeated"], operative, subjects, config, cutoff, general.repeated_from
        )
    )
    liquid_observations, liquid_end = _liquid_alerts(
        session, sources["liquid_consumption"], operative, subjects, config, cutoff
    )
    observations.extend(liquid_observations)
    observations.extend(
        _incompatibility_alerts(
            session,
            sources["analysis"],
            operative,
            subjects,
            config,
            cutoff,
            general.compatibility_from,
            timeline,
        )
    )
    manifest = {
        "batch_id": str(batch_id),
        "preventive_run_id": str(preventive.id),
        "compatibility_run_id": str(compatibility.id),
        "products": {k: str(v) for k, v in sources.items()},
        "revisions": revisions,
        "settings": config,
        "cutoff": str(cutoff),
        "liquid_coverage_end": str(liquid_end) if liquid_end else None,
        "liquid_window_version": WINDOW_VERSION,
        "rules_version": VERSION,
        "execution_signature": _execution_signature(
            preventive.id, compatibility.id, revisions, general, config, day
        ),
    }
    observations = group_observations(observations)
    enrich_search(session, batch_id, list(observations.values()))
    return observations, manifest, timeline


def _previous_alert_episodes(session):
    previous = latest_run(session, "operational_alerts")
    previous_rows = (
        list(
            session.execute(
                select(AlertCase, DerivedAlertOccurrence)
                .join(DerivedAlertOccurrence, DerivedAlertOccurrence.alert_case_id == AlertCase.id)
                .where(
                    DerivedAlertOccurrence.calculation_run_id == previous.id,
                    AlertCase.kind.is_not(None),
                )
            )
        )
        if previous
        else []
    )
    latest = {}
    for case, occurrence in sorted(previous_rows, key=lambda pair: pair[0].episode or 0):
        latest[case.logical_key] = (case, occurrence)
    return previous, previous_rows, latest


def _write_alert_occurrence(
    session, run_id, technical_id, products, case, candidate, inherited=None
):
    evidence = candidate.pop("evidence", [])
    payload = json_safe(
        {
            **candidate,
            "technical_snapshot_id": str(technical_id),
            "sources": products,
        }
    )
    if inherited and not evidence:
        payload["evidence_occurrence_id"] = inherited.payload.get(
            "evidence_occurrence_id", str(inherited.id)
        )
    occurrence = DerivedAlertOccurrence(
        calculation_run_id=run_id,
        alert_case_id=case.id,
        title=candidate["title"],
        detail=candidate.get("component"),
        severity="critical",
        condition_state=candidate["condition_state"],
        family=candidate["family"],
        event_date=date.fromisoformat(candidate["event_date"]),
        magnitude=candidate["magnitude"],
        search_text=" ".join(
            [
                case.padron,
                candidate["component"],
                candidate["system"],
                *candidate.get("codes", []),
                *candidate.get("search_terms", []),
                *(str(e.get("work_order", "")) for e in evidence),
                *(str(e.get("description", "")) for e in evidence),
                *(str(d) for e in evidence for d in e.get("descriptions", [])),
            ]
        ).upper(),
        payload=payload,
    )
    session.add(occurrence)
    session.flush()
    for n, item in enumerate(evidence):
        session.add(AlertEvidence(occurrence_id=occurrence.id, ordinal=n, payload=json_safe(item)))


def _undetected_alert(case, old, liquid_end, cutoff):
    candidate = deepcopy(old.payload)
    candidate["condition_state"] = (
        "indeterminate" if case.kind == "liquid" and not liquid_end else "not_detected"
    )
    if candidate["condition_state"] == "not_detected":
        candidate.update(last_known_condition="not_detected", sources_cutoff=cutoff)
    return candidate


def _continuing_alert(case, old, candidate, previous_day, cutoff):
    candidate = deepcopy(candidate)
    if candidate["condition_state"] == "indeterminate":
        candidate["anchor"] = old.payload.get("anchor", "")
        candidate["last_known_condition"] = old.payload.get(
            "last_known_condition", old.condition_state
        )
    else:
        candidate["last_known_condition"] = candidate["condition_state"]
    if new_episode(
        case.kind,
        {**old.payload, "condition_state": old.condition_state},
        candidate,
        old.payload.get("sources_cutoff") or previous_day,
        cutoff,
    ):
        return None
    candidate["sources_cutoff"] = cutoff
    return candidate


def _publish_previous_alerts(add, previous, previous_rows, latest, observations, manifest):
    handled = set()
    for case, old in previous_rows:
        candidate = (
            observations.get(case.logical_key)
            if latest[case.logical_key][0].id == case.id
            else None
        )
        if candidate is None:
            add(
                case,
                _undetected_alert(
                    case, old, manifest.get("liquid_coverage_end"), manifest["cutoff"]
                ),
                old,
            )
            continue
        current = _continuing_alert(
            case, old, candidate, previous.published_at.date(), manifest["cutoff"]
        )
        if current is None:
            historical = deepcopy(old.payload)
            historical["condition_state"] = "not_detected"
            add(case, historical, old)
        else:
            add(case, current)
            handled.add(case.logical_key)
    return handled


def _publish_new_alerts(session, add, latest, observations, handled, cutoff):
    created = 0
    for key, candidate in observations.items():
        if key in handled or candidate["condition_state"] != "detected":
            continue
        episode = (latest[key][0].episode + 1) if key in latest else 1
        case = AlertCase(
            padron=candidate["padron"],
            alert_code="SEVERE_" + candidate["kind"].upper(),
            kind=candidate["kind"],
            subject_id=UUID(candidate["subject_id"]) if candidate["subject_id"] else None,
            logical_key=key,
            episode=episode,
            source_key=f"severe:{key}:{episode}",
        )
        session.add(case)
        session.flush()
        candidate = deepcopy(candidate)
        candidate["sources_cutoff"] = cutoff
        add(case, candidate)
        created += 1
    return created


def _store_alert_sources(session, run_id, manifest, technical_id, observations):
    session.add(
        CalculationInputSnapshot(
            calculation_run_id=run_id, signature=identity(manifest), payload=json_safe(manifest)
        )
    )
    for product, source in manifest["products"].items():
        session.add(
            CalculationProductReference(
                calculation_run_id=run_id,
                product=product,
                source_run_id=UUID(source),
                signature=identity(source),
            )
        )
    session.add(
        PublishedQueryData(
            calculation_run_id=run_id,
            kind="operational-alerts-ready",
            identity="",
            payload={
                "cutoff": manifest["cutoff"],
                "revisions": manifest["revisions"],
                "sources": manifest["products"],
                "technical_snapshot_id": str(technical_id),
                "evaluated": len(observations),
                "indeterminate": sum(
                    o["condition_state"] == "indeterminate" for o in observations.values()
                ),
            },
        )
    )


def publish(session, run, observations, manifest, timeline):
    previous, previous_rows, latest = _previous_alert_episodes(session)
    cutoff = manifest["cutoff"]
    now = datetime.now(UTC)
    technical = AlertTechnicalSnapshot(
        batch_id=run.batch_id,
        source_run_id=UUID(manifest["compatibility_run_id"]),
        observed_through=date.fromisoformat(cutoff),
        captured_at=now,
        payload=json_safe(timeline),
    )
    session.add(technical)
    session.flush()

    add = partial(_write_alert_occurrence, session, run.id, technical.id, manifest["products"])
    handled = _publish_previous_alerts(add, previous, previous_rows, latest, observations, manifest)
    created = _publish_new_alerts(session, add, latest, observations, handled, cutoff)
    _store_alert_sources(session, run.id, manifest, technical.id, observations)
    run.status = "published"
    run.published_at = now
    run.row_count = len(previous_rows) + created


def _set_alert_isolation(session, engine):
    if engine.dialect.name == "postgresql":
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})


def _reuse_alert_result(session, batch_id, job_id):
    previous = _reusable_publication(session, batch_id)
    if previous is None:
        return None
    if job_id is not None:
        complete_job(session, job_id, previous.id)
        session.commit()
    return OperationalAlertResult(
        calculation_run_id=previous.id,
        batch_id=batch_id,
        status="reused",
        row_count=previous.row_count,
    )


def _prepare_alert_subjects(session, batch_id):
    # Newly imported/classified components also need a persistent identity.
    # This is worker preparation, never a side effect of an HTTP read.
    base = latest_run(session, "preventive_status", batch_id)
    existing = {(s.component, s.system) for s in session.scalars(select(CompatibilitySubject))}
    if base:
        for sheet in session.scalars(
            select(DerivedPreventiveStatus.vehicle_component_sheet).where(
                DerivedPreventiveStatus.calculation_run_id == base.id
            )
        ):
            for item in (sheet or {}).get("components", []):
                pair = item["component"], item["system"]
                if pair not in existing:
                    session.add(
                        CompatibilitySubject(component=pair[0], system=pair[1], exclusions=[])
                    )
                    existing.add(pair)


def _start_alert_run(session, batch_id):
    _prepare_alert_subjects(session, batch_id)
    session.commit()
    run = CalculationRun(
        batch_id=batch_id,
        calculation_type="operational_alerts",
        status="calculating",
        rules_version=VERSION,
        operations_cutoff_at=datetime.now(UTC),
    )
    session.add(run)
    session.commit()
    return run.id


def calculate_alerts(database_url, batch_id, *, reuse=False, job_id=None):
    from allin_worker.calculate_preventivos import worker_resources

    engine, factory = worker_resources(database_url)
    if reuse:
        with factory() as session:
            _set_alert_isolation(session, engine)
            previous = _reuse_alert_result(session, batch_id, job_id)
            if previous is not None:
                return previous
    with factory() as session:
        run_id = _start_alert_run(session, batch_id)
    try:
        with factory() as session:
            _set_alert_isolation(session, engine)
            observations, manifest, timeline = capture(session, batch_id)
            run = session.get(CalculationRun, run_id)
            publish(session, run, observations, manifest, timeline)
            complete_job(session, job_id, run_id)
            session.commit()
        return OperationalAlertResult(
            calculation_run_id=run_id,
            batch_id=batch_id,
            status="published",
            row_count=run.row_count,
        )
    except Exception:
        with factory() as session:
            run = session.get(CalculationRun, run_id)
            if run.status == "calculating":
                run.status = "failed"
                session.commit()
        raise


def _compare_alert_simulation(session, simulation, source):
    if source_revisions(session) != simulation.revisions:
        raise ValueError("La configuración cambió. Vuelve a previsualizar.")
    observations, manifest, _ = capture(session, source.batch_id, simulation.request)
    if manifest["preventive_run_id"] != str(source.id):
        raise ValueError("La publicación cambió. Vuelve a previsualizar.")
    counts = {
        kind: sum(
            o["kind"] == kind and o["condition_state"] == "detected" for o in observations.values()
        )
        for kind in ("incompatibility", "liquid", "repeated", "overdue")
    }
    baseline, _, _ = capture(session, source.batch_id)
    before = {key for key, o in baseline.items() if o["condition_state"] == "detected"}
    after = {key for key, o in observations.items() if o["condition_state"] == "detected"}
    return {
        "counts": counts,
        "total": sum(counts.values()),
        "added": len(after - before),
        "removed": len(before - after),
        "unchanged": len(before & after),
        "cutoff": manifest["cutoff"],
    }


def calculate_simulation(database_url, simulation_id, *, job_id=None):
    from allin_worker.calculate_preventivos import worker_resources

    engine, factory = worker_resources(database_url)
    with factory() as session:
        _set_alert_isolation(session, engine)
        simulation = session.get(AlertSimulation, simulation_id)
        try:
            source = session.get(CalculationRun, simulation.source_run_id)
            simulation.result = _compare_alert_simulation(session, simulation, source)
            simulation.status = "completed"
        except AlertDependenciesPending:
            raise
        except Exception as exc:
            simulation.status = "failed"
            simulation.error = str(exc)
        complete_job(session, job_id, simulation.source_run_id)
        session.commit()
    return OperationalAlertResult(
        calculation_run_id=simulation.source_run_id,
        batch_id=source.batch_id,
        status=simulation.status,
    )
