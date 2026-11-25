"""Independent, atomic publications of current technical compatibility."""

import hashlib
import logging
from datetime import UTC, datetime
from time import perf_counter
from uuid import UUID, uuid4

from allin_core.compatibility import VERSION, evaluate, normalized
from allin_persistence import (
    Actor,
    CalculationRun,
    CompatibilityPolicy,
    CompatibilitySubject,
    ComponentVariant,
    DerivedCompatibility,
    DerivedTechnicalProfile,
    ImportBatch,
    build_engine,
    build_session_factory,
)
from allin_persistence.compatibility import (
    catalog_maps,
    declarations,
    effective_catalog,
    enqueue,
    json_safe,
    oil_proposals,
    profiles,
    save_policy,
    save_variant,
)
from allin_persistence.job_queue import complete_job
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    CompatibilityPolicySnapshot,
)
from pydantic import BaseModel
from sqlalchemy import insert, select

from allin_worker.phase_cache import canonical, module_digest


class CompatibilityResult(BaseModel):
    calculation_run_id: UUID
    batch_id: UUID
    status: str
    vehicle_count: int
    result_count: int


def evaluation_policy(policy):
    return {key: policy.get(key) for key in ("active", "alternatives", "exclusions")}


def evaluation_metadata(policy):
    return {
        "policy_id": policy["id"],
        "subject_version": policy["subject_version"],
        "policy_version": policy.get("version"),
        "variant_id": policy.get("variant_id"),
        "variant_version": policy.get("variant_version"),
        "variant_name": policy.get("variant_name"),
        "inherit_variant": policy.get("inherit_variant", False),
    }


def prior_evaluations(session, batch_id, rules_hash, profile_signatures, policy_signatures):
    previous = session.execute(
        select(CalculationRun.id, CalculationInputSnapshot.payload)
        .join(CalculationInputSnapshot)
        .where(
            CalculationRun.batch_id == batch_id,
            CalculationRun.calculation_type == "component_compatibility",
            CalculationRun.status == "published",
            CalculationRun.published_at.is_not(None),
        )
        .order_by(CalculationRun.published_at.desc(), CalculationRun.id)
        .limit(1)
    ).first()
    if previous is None or previous.payload.get("evaluation_rules") != rules_hash:
        return {}
    same_profiles = [
        padron
        for padron, digest in profile_signatures.items()
        if previous.payload["profile_evaluation"].get(padron) == digest
    ]
    same_policies = [
        code
        for code, digest in policy_signatures.items()
        if previous.payload["policy_evaluation"].get(code) == digest
    ]
    return {
        (padron, code): payload
        for padron, code, payload in session.execute(
            select(
                DerivedCompatibility.padron, DerivedCompatibility.code, DerivedCompatibility.payload
            )
            .where(
                DerivedCompatibility.calculation_run_id == previous.id,
                DerivedCompatibility.padron.in_(same_profiles),
                DerivedCompatibility.code.in_(same_policies),
            )
            .execution_options(yield_per=5000)
        )
    }


def calculate_compatibility(database_url, batch_id, *, force_full=False, job_id=None):
    engine = build_engine(database_url)
    factory = build_session_factory(engine)
    with factory() as session:
        run = CalculationRun(
            batch_id=batch_id,
            calculation_type="component_compatibility",
            status="calculating",
            rules_version=VERSION,
            operations_cutoff_at=datetime.now(UTC),
        )
        session.add(run)
        session.commit()
        run_id = run.id
    try:
        inputs_started = perf_counter()
        # Freeze configuration and declarations in a consistent transaction, then
        # compute without holding a transaction open while iterating over vehicles.
        with factory() as session:
            if engine.dialect.name == "postgresql":
                session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            fleet = profiles(session, batch_id, initialize=True)
            catalog = effective_catalog(session, batch_id)
            rules = declarations(session, batch_id, catalog=catalog)
            from allin_persistence.revisions import revision_key

            alert_revisions = revision_key(
                session, ("catalog", "classification", "compatibility", "technical")
            )
            conflicts = {
                policy["code"]: (
                    "El código cambió de clasificación; revisa su asociación."
                    if (
                        (item := catalog.get(policy["code"])) is None
                        or (normalized(item.effective_component), normalized(item.effective_system))
                        != (policy["component"], policy["system"])
                    )
                    else ""
                )
                for policy in rules
            }
            rules_hash = module_digest("allin_core.compatibility")
            profile_signatures = {
                padron: hashlib.sha256(canonical(profile["fields"])).hexdigest()
                for padron, profile in fleet.items()
            }
            policy_signatures = {
                policy["code"]: hashlib.sha256(
                    canonical((evaluation_policy(policy), conflicts[policy["code"]]))
                ).hexdigest()
                for policy in rules
            }
            prior = (
                {}
                if force_full
                else prior_evaluations(
                    session, batch_id, rules_hash, profile_signatures, policy_signatures
                )
            )
            session.commit()
        manifest = {
            "revisions": alert_revisions,
            "evaluation_rules": rules_hash,
            "profile_evaluation": profile_signatures,
            "policy_evaluation": policy_signatures,
            "batch_id": str(batch_id),
            "rules_version": VERSION,
            "profiles_signature": hashlib.sha256(canonical(fleet)).hexdigest(),
            "policies_signature": hashlib.sha256(canonical(rules)).hexdigest(),
            "catalog_signature": hashlib.sha256(canonical(catalog)).hexdigest(),
            "profiles_source": "derived_technical_profiles",
            "policies_source": "compatibility_policy_snapshots",
        }
        inputs_ms = (perf_counter() - inputs_started) * 1000
        evaluation_started = perf_counter()
        policy_ids = {p["code"]: uuid4() for p in rules}
        policy_rows = [
            {
                "id": policy_ids[p["code"]],
                "calculation_run_id": run_id,
                "code": p["code"],
                "payload": json_safe(p),
            }
            for p in rules
        ]
        profile_rows = []
        result_rows = []
        for padron, profile in fleet.items():
            profile_rows.append(
                {
                    "calculation_run_id": run_id,
                    "batch_id": batch_id,
                    "padron": padron,
                    "payload": json_safe(profile),
                }
            )
            for policy in rules:
                result = prior.get((padron, policy["code"]))
                if result is None:
                    result = evaluate(
                        profile["fields"], policy, policy["exclusions"], conflicts[policy["code"]]
                    )
                payload = {**result, **evaluation_metadata(policy)}
                result_rows.append(
                    {
                        "calculation_run_id": run_id,
                        "batch_id": batch_id,
                        "padron": padron,
                        "code": policy["code"],
                        "subject_id": UUID(policy["subject_id"]),
                        "policy_snapshot_id": policy_ids[policy["code"]],
                        "component": policy["component"],
                        "system": policy["system"],
                        "state": result["state"],
                        "payload": json_safe(payload),
                    }
                )
        evaluation_ms = (perf_counter() - evaluation_started) * 1000
        insert_started = perf_counter()
        with factory() as session:
            session.add(
                CalculationInputSnapshot(
                    calculation_run_id=run_id,
                    signature=hashlib.sha256(canonical(manifest)).hexdigest(),
                    payload=manifest,
                )
            )
            for model, rows in (
                (CompatibilityPolicySnapshot, policy_rows),
                (DerivedTechnicalProfile, profile_rows),
                (DerivedCompatibility, result_rows),
            ):
                for start in range(0, len(rows), 500):
                    session.execute(insert(model), rows[start : start + 500])
            run = session.get(CalculationRun, run_id)
            run.status = "published"
            run.row_count = len(result_rows)
            run.published_at = datetime.now(UTC)
            from allin_persistence.operational_alerts import enqueue_alerts

            enqueue_alerts(session, batch_id, None, "publication", run_id, pinned=True)
            complete_job(session, job_id, run_id)
            session.commit()
        logging.getLogger("allin.worker.performance").info(
            "run=%s type=component_compatibility inputs_ms=%.2f "
            "evaluation_ms=%.2f insert_publish_ms=%.2f reused_pairs=%s evaluated_pairs=%s",
            run_id,
            inputs_ms,
            evaluation_ms,
            (perf_counter() - insert_started) * 1000,
            len(prior),
            len(result_rows) - len(prior),
        )
        return CompatibilityResult(
            calculation_run_id=run_id,
            batch_id=batch_id,
            status="published",
            vehicle_count=len(fleet),
            result_count=len(result_rows),
        )
    except Exception:
        with factory() as session:
            run = session.get(CalculationRun, run_id)
            if run.status == "calculating":
                run.status = "failed"
                run.failed_at = datetime.now(UTC)
                run.error_message = (
                    "No se publicó compatibilidad. Se conserva el último cálculo válido."
                )
                session.commit()
        raise
    finally:
        engine.dispose()


def seed_oils(database_url, *, apply=False):
    engine = build_engine(database_url)
    try:
        with build_session_factory(engine)() as session:
            batch = session.scalar(
                select(ImportBatch)
                .where(ImportBatch.status == "published")
                .order_by(ImportBatch.published_at.desc())
                .limit(1)
            )
            if batch is None:
                raise ValueError("Primero importa las bases de Flota y Maestro.")
            proposals = oil_proposals(session, batch.id)
            report = {"batch_id": str(batch.id), "proposals": proposals, "applied": []}
            if not apply:
                return report
            actor_id = UUID("00000000-0000-0000-0000-000000000001")
            actor = session.get(Actor, actor_id)
            if actor is None:
                actor = Actor(id=actor_id, display_name="Administrador local")
                session.add(actor)
                session.flush()
            session.refresh(actor, with_for_update=True)
            profiles(session, batch.id, initialize=True)
            values, _ = catalog_maps(session)
            by_label = {(row["attribute"], row["label"]): row["id"] for row in values.values()}
            for proposal in proposals:
                if proposal["existing_policy"] or not proposal["grade"]:
                    continue
                motors = (
                    ["FPT"]
                    if proposal["grade"] == "15W40"
                    else ["CUMMINS", "WEICHAI", "MWM CONVERTIDO"]
                )
                allowed = [
                    by_label[("engine_make", motor)]
                    for motor in motors
                    if ("engine_make", motor) in by_label
                ]
                if not allowed:
                    continue
                save_policy(
                    session,
                    batch,
                    actor,
                    {
                        "component": "ACEITE MOTOR",
                        "system": "MOTOR",
                        "code": proposal["code"],
                        "alternatives": [[{"attribute": "engine_make", "values": allowed}]],
                        "exclusions": [],
                        "reason": "Compatibilidad inicial declarada por el usuario: "
                        + proposal["grade"],
                        "evidence": {
                            "grade": proposal["grade"],
                            "descriptions": proposal["descriptions"],
                        },
                    },
                )
                report["applied"].append(proposal["code"])
            if report["applied"]:
                enqueue(session, batch.id, actor.id, "compatibility_seed", batch.id)
            session.commit()
            return report
    finally:
        engine.dispose()


def organize_seeded_oils(database_url, *, apply=False):
    """Group only untouched, explicitly approved oil declarations, preserving their use."""
    engine = build_engine(database_url)
    try:
        with build_session_factory(engine)() as session:
            batch = session.scalar(
                select(ImportBatch)
                .where(ImportBatch.status == "published")
                .order_by(ImportBatch.published_at.desc())
                .limit(1)
            )
            if batch is None:
                raise ValueError("Primero importa las bases.")
            actor = session.get(Actor, UUID("00000000-0000-0000-0000-000000000001"))
            if actor is None:
                return {"proposals": [], "applied": []}
            if apply:
                session.refresh(actor, with_for_update=True)
            catalog = effective_catalog(session, batch.id)
            subject = session.scalar(
                select(CompatibilitySubject).where(
                    CompatibilitySubject.component == "ACEITE MOTOR",
                    CompatibilitySubject.system == "MOTOR",
                )
            )
            if subject is None:
                return {"proposals": [], "applied": []}
            policies = list(
                session.scalars(
                    select(CompatibilityPolicy).where(
                        CompatibilityPolicy.subject_id == subject.id,
                        CompatibilityPolicy.version == 1,
                        CompatibilityPolicy.variant_id.is_(None),
                        CompatibilityPolicy.is_active.is_(True),
                    )
                )
            )
            report = {"proposals": [], "applied": []}
            for grade in ("15W40", "10W40"):
                members = [
                    p
                    for p in policies
                    if p.evidence.get("grade") == grade
                    and p.reason.startswith("Compatibilidad inicial declarada por el usuario:")
                    and p.code in catalog
                    and (
                        normalized(catalog[p.code].effective_component),
                        normalized(catalog[p.code].effective_system),
                    )
                    == ("ACEITE MOTOR", "MOTOR")
                ]
                if not members or any(p.alternatives != members[0].alternatives for p in members):
                    continue
                name = "ACEITE " + grade
                variant = session.scalar(
                    select(ComponentVariant).where(
                        ComponentVariant.subject_id == subject.id, ComponentVariant.name == name
                    )
                )
                if variant and (
                    variant.version != 1
                    or not variant.is_active
                    or variant.alternatives != members[0].alternatives
                ):
                    continue
                report["proposals"].append({"name": name, "codes": sorted(p.code for p in members)})
                if apply:
                    save_variant(
                        session,
                        batch,
                        actor,
                        {
                            "component": subject.component,
                            "system": subject.system,
                            "name": name,
                            "alternatives": members[0].alternatives,
                            "expected_version": variant.version if variant else None,
                            "reason": "Organizar declaraciones iniciales "
                            "sin cambiar su compatibilidad.",
                            "assignments": [
                                {"code": p.code, "expected_version": p.version} for p in members
                            ],
                        },
                        variant.id if variant else None,
                    )
                    report["applied"].extend(p.code for p in members)
            if report["applied"]:
                enqueue(session, batch.id, actor.id, "compatibility", "oil_variants")
            if apply:
                session.commit()
            return report
    finally:
        engine.dispose()
