"""Technical edits and explicit declarations; publications belong to the worker."""

from collections import OrderedDict
from copy import deepcopy
from datetime import UTC, datetime
from threading import Lock
from uuid import UUID

from allin_contracts.compatibility import (
    AliasWrite,
    BulkDeclarations,
    CatalogValueWrite,
    CompatibilityPanelRead,
    CompatibilityPolicyRead,
    CompatibilityPreviewRead,
    Declaration,
    KeywordSettingsRead,
    KeywordSuggestionsRead,
    KeywordWrite,
    TechnicalChanges,
    TechnicalProfileRead,
    TechnicalRestore,
    VariantWrite,
)
from allin_core.compatibility import ATTRIBUTES, STATES, evaluate, normalized
from allin_core.variant_keywords import normalize_patterns
from allin_persistence import (
    Actor,
    CalculationRun,
    CompatibilitySubject,
    ComponentVariant,
    DerivedCompatibility,
    DerivedTechnicalProfile,
    RecalculationJob,
    TechnicalAlias,
    TechnicalValue,
    VariantKeywords,
    VehicleTechnicalCorrection,
)
from allin_persistence.code_activity import inactive_codes
from allin_persistence.compatibility import (
    audit,
    catalog_maps,
    check_version,
    declarations,
    effective_catalog,
    enqueue,
    oil_proposals,
    profiles,
    save_policy,
    save_variant,
    validate_conditions,
    variant_read,
)
from allin_persistence.variant_keywords import suggestions
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, or_, select

from allin_api.routes.preventivos import DatabaseSession, _ensure_actor, _latest_batch

technical_router = APIRouter(prefix="/ficha", tags=["datos técnicos"])
router = APIRouter(prefix="/preventivos/componentes/compatibilidades", tags=["compatibilidad"])
_proposal_cache = OrderedDict()
_proposal_lock = Lock()


def _enqueue_preventive_projection(session, batch, actor, entity_type: str, entity_id) -> None:
    """Compatibility/profile edits also change the next published demand selection."""
    from allin_persistence.job_queue import enqueue_job

    enqueue_job(session, batch.id, actor.id, "preventive_status", entity_type, str(entity_id))


def _cached_oil_proposals(session, batch, catalog=None):
    from allin_persistence.performance_models import QueryPreparation
    from allin_persistence.revisions import revision_key
    from allin_persistence.telemetry import annotate

    from allin_api.routes.components import _cached_component_snapshot

    revisions = revision_key(session, ("catalog", "compatibility"))
    evidence = session.get(QueryPreparation, (batch.id, "erp"))
    key = (
        batch.id,
        revisions,
        (evidence.version, evidence.prepared_at) if evidence else None,
    )
    with _proposal_lock:
        if key in _proposal_cache:
            _proposal_cache.move_to_end(key)
            annotate(proposal_cache="hit")
            return deepcopy(_proposal_cache[key])
    if catalog is None:
        catalog = {item.code: item for item in _cached_component_snapshot(session, batch)[1]}
    result = oil_proposals(session, batch.id, catalog=catalog)
    if revision_key(session, ("catalog", "compatibility")) != revisions:
        raise HTTPException(409, "La configuración cambió. Actualiza las propuestas.")
    with _proposal_lock:
        _proposal_cache[key] = deepcopy(result)
        _proposal_cache.move_to_end(key)
        while len(_proposal_cache) > 16:
            _proposal_cache.popitem(last=False)
    annotate(proposal_cache="build")
    return result


def _error(exc):
    raise HTTPException(409 if "versión" in str(exc).lower() else 422, str(exc)) from exc


def _writer(session):
    actor = _ensure_actor(session)
    session.refresh(actor, with_for_update=True)
    return actor


def _publication(session, batch, calculation_type="component_compatibility"):
    run = session.scalar(
        select(CalculationRun)
        .where(
            CalculationRun.batch_id == batch.id,
            CalculationRun.calculation_type == calculation_type,
            CalculationRun.status == "published",
        )
        .order_by(CalculationRun.published_at.desc())
        .limit(1)
    )
    job_scope = (
        or_(
            RecalculationJob.batch_id == batch.id,
            RecalculationJob.effective_batch_id == batch.id,
            (RecalculationJob.target_mode == "live")
            & RecalculationJob.status.in_(["pending", "running"]),
        ),
        RecalculationJob.job_type == calculation_type,
    )
    counts = dict(
        session.execute(
            select(RecalculationJob.status, func.count())
            .where(*job_scope)
            .group_by(RecalculationJob.status)
        ).all()
    )
    latest_status = session.scalar(
        select(RecalculationJob.status)
        .where(*job_scope)
        .order_by(RecalculationJob.requested_at.desc())
        .limit(1)
    )
    state = (
        "calculating"
        if counts.get("running", 0)
        else "pending"
        if counts.get("pending", 0)
        else "failed"
        if latest_status == "failed"
        else "pending"
        if not run
        else "updated"
    )
    from allin_persistence.telemetry import publication

    publication(calculation_type, run.id if run else None)
    return run, {
        "status": state,
        "calculation_id": str(run.id) if run else None,
        "calculated_at": str(run.published_at) if run else None,
        "batch_key": batch.batch_key,
        "rules_version": run.rules_version if run else None,
    }


@technical_router.get("/catalogo-tecnico")
def technical_catalog(session: DatabaseSession):
    values, lookup = catalog_maps(session)
    aliases = [
        {
            "id": str(row.id),
            "attribute": row.attribute,
            "label": row.label,
            "value_id": str(row.value_id),
            "version": row.version,
        }
        for row in session.scalars(select(TechnicalAlias))
    ]
    return {
        "attributes": [{"key": key, "label": label} for key, (label, _) in ATTRIBUTES.items()],
        "values": sorted(
            (
                row
                for row in values.values()
                if lookup[(row["attribute"], row["label"])]["id"] == row["id"]
            ),
            key=lambda row: (row["attribute"], row["label"]),
        ),
        "aliases": aliases,
    }


@technical_router.post("/catalogo-tecnico", status_code=201)
def add_catalog_value(payload: CatalogValueWrite, session: DatabaseSession):
    actor = _writer(session)
    if payload.attribute not in ATTRIBUTES or not normalized(payload.label):
        raise HTTPException(422, "Atributo o valor inválido.")
    _, lookup = catalog_maps(session)
    existing = lookup.get((payload.attribute, normalized(payload.label)))
    if existing:
        return existing
    row = TechnicalValue(attribute=payload.attribute, label=normalized(payload.label))
    session.add(row)
    session.flush()
    result = {"id": str(row.id), "attribute": row.attribute, "label": row.label}
    audit(session, actor.id, "technical_catalog", row.id, "technical_value_created", None, result)
    session.commit()
    return result


@technical_router.post("/catalogo-tecnico/alias")
def set_alias(payload: AliasWrite, session: DatabaseSession):
    actor = _writer(session)
    target = session.get(TechnicalValue, payload.value_id)
    if not target or target.attribute != payload.attribute or not normalized(payload.label):
        raise HTTPException(422, "El alias y su destino deben pertenecer al mismo atributo.")
    alias = session.scalar(
        select(TechnicalAlias)
        .where(
            TechnicalAlias.attribute == payload.attribute,
            TechnicalAlias.label == normalized(payload.label),
        )
        .with_for_update()
    )
    try:
        check_version(alias, payload.expected_version)
    except ValueError as exc:
        _error(exc)
    before = {"value_id": str(alias.value_id), "version": alias.version} if alias else None
    if alias is None:
        alias = TechnicalAlias(
            attribute=payload.attribute, label=normalized(payload.label), value_id=payload.value_id
        )
        session.add(alias)
    else:
        alias.value_id = payload.value_id
        alias.version += 1
    session.flush()
    try:
        catalog_maps(session)
    except ValueError as exc:
        _error(exc)
    result = {
        "id": str(alias.id),
        "attribute": alias.attribute,
        "label": alias.label,
        "value_id": str(alias.value_id),
        "version": alias.version,
    }
    audit(session, actor.id, "technical_catalog", alias.id, "technical_alias_saved", before, result)
    batch = _latest_batch(session)
    enqueue(session, batch.id, actor.id, "technical_catalog", alias.id)
    _enqueue_preventive_projection(session, batch, actor, "technical_catalog", alias.id)
    session.commit()
    return result


@technical_router.get("/padrones/{padron}/datos-tecnicos", response_model=TechnicalProfileRead)
def technical_profile(padron: str, session: DatabaseSession):
    batch = _latest_batch(session)
    fleet = profiles(session, batch.id)
    profile = fleet.get(normalized(padron))
    if not profile:
        raise HTTPException(404, "Padrón no encontrado.")
    run, publication = _publication(session, batch)
    published = session.get(DerivedTechnicalProfile, (run.id, normalized(padron))) if run else None
    actors = {str(row.id): row.display_name for row in session.scalars(select(Actor))}
    for field in profile["fields"].values():
        if field.get("correction"):
            field["correction"]["actor"] = actors.get(field["correction"]["actor_id"], "")
    return {
        **profile,
        "source_observed_at": str(batch.source_created_at),
        "publication": publication,
        "published_profile": published.payload if published else None,
    }


@technical_router.patch("/padrones/{padron}/datos-tecnicos", response_model=TechnicalProfileRead)
def correct_profile(padron: str, payload: TechnicalChanges, session: DatabaseSession):
    actor = _writer(session)
    batch = _latest_batch(session)
    if normalized(padron) not in profiles(session, batch.id):
        raise HTTPException(404, "Padrón no encontrado.")
    for change in payload.changes:
        if change.attribute not in ATTRIBUTES:
            raise HTTPException(422, "Atributo desconocido.")
        value = session.get(TechnicalValue, change.value_id) if change.value_id else None
        if change.value_id and (not value or value.attribute != change.attribute):
            raise HTTPException(422, "El valor no pertenece al atributo.")
        row = session.scalar(
            select(VehicleTechnicalCorrection)
            .where(
                VehicleTechnicalCorrection.padron == normalized(padron),
                VehicleTechnicalCorrection.attribute == change.attribute,
            )
            .with_for_update()
        )
        try:
            check_version(row, change.expected_version)
        except ValueError as exc:
            _error(exc)
        before = (
            {
                "value_id": str(row.value_id),
                "state": row.state,
                "version": row.version,
                "active": row.is_active,
            }
            if row
            else None
        )
        known_since = change.known_since or datetime.now(UTC)
        if known_since.tzinfo is None or known_since > datetime.now(UTC):
            raise HTTPException(422, "La fecha debe tener zona horaria y no ser futura.")
        if row is None:
            row = VehicleTechnicalCorrection(
                padron=normalized(padron),
                attribute=change.attribute,
                updated_by=actor.id,
                state=change.state,
                known_since=known_since,
                reason=change.reason,
            )
            session.add(row)
        else:
            row.version += 1
        row.value_id, row.state, row.is_active = change.value_id, change.state, True
        row.known_since, row.reason, row.updated_by = known_since, change.reason, actor.id
        row.updated_at = datetime.now(UTC)
        session.flush()
        audit(
            session,
            actor.id,
            "vehicle_technical",
            row.id,
            "technical_corrected",
            before,
            {
                **change.model_dump(mode="json"),
                "padron": row.padron,
                "version": row.version,
                "active": True,
                "known_since": str(row.known_since),
            },
        )
    enqueue(session, batch.id, actor.id, "vehicle_technical", normalized(padron))
    _enqueue_preventive_projection(session, batch, actor, "vehicle_technical", padron)
    session.commit()
    return technical_profile(padron, session)


@technical_router.post(
    "/padrones/{padron}/datos-tecnicos/restaurar", response_model=TechnicalProfileRead
)
def restore_profile(padron: str, payload: TechnicalRestore, session: DatabaseSession):
    actor = _writer(session)
    batch = _latest_batch(session)
    row = session.scalar(
        select(VehicleTechnicalCorrection)
        .where(
            VehicleTechnicalCorrection.padron == normalized(padron),
            VehicleTechnicalCorrection.attribute == payload.attribute,
        )
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "No existe esa corrección.")
    try:
        check_version(row, payload.expected_version)
    except ValueError as exc:
        _error(exc)
    before = {"active": row.is_active, "version": row.version, "value_id": str(row.value_id)}
    row.is_active = False
    row.version += 1
    row.updated_by = actor.id
    row.reason = payload.reason
    audit(
        session,
        actor.id,
        "vehicle_technical",
        row.id,
        "technical_restored",
        before,
        {
            "padron": row.padron,
            "attribute": row.attribute,
            "active": False,
            "version": row.version,
            "reason": row.reason,
        },
    )
    enqueue(session, batch.id, actor.id, "vehicle_technical", row.id)
    _enqueue_preventive_projection(session, batch, actor, "vehicle_technical", row.id)
    session.commit()
    return technical_profile(padron, session)


def _compatibility_read(
    session: DatabaseSession,
    component: str = "",
    system: str = "",
    code: str = "",
    padron: str = "",
    state: str = "",
    engine: str = "",
    gearbox: str = "",
    chassis: str = "",
    offset: int = Query(default=0, ge=0),
    limit: int = 25,
    section: str = "all",
):
    batch = _latest_batch(session)
    run, publication = _publication(session, batch)
    from allin_api.routes.components import _cached_component_snapshot

    catalog = {item.code: item for item in _cached_component_snapshot(session, batch)[1]}
    subjects = {
        (row.component, row.system): row for row in session.scalars(select(CompatibilitySubject))
    }
    policies = []
    component_key, system_key = normalized(component), normalized(system)
    declaration_scope = {
        key: row
        for key, row in subjects.items()
        if (not component or key[0] == component_key) and (not system or key[1] == system_key)
    }
    declaration_catalog = {
        code: item
        for code, item in catalog.items()
        if (not component or normalized(item.effective_component) == component_key)
        and (not system or normalized(item.effective_system) == system_key)
    }
    current_codes = set(declaration_catalog) if component else set()
    for policy in declarations(
        session,
        batch.id,
        catalog=declaration_catalog,
        subject_ids={row.id for row in declaration_scope.values()} if component or system else None,
        codes=set(declaration_catalog) if component or system else None,
    ):
        item = catalog.get(policy["code"])
        target = (
            (normalized(item.effective_component), normalized(item.effective_system))
            if item
            else ("", "")
        )
        association_conflict = target != (policy["component"], policy["system"])
        subject = subjects.get(target)
        policy.update(
            {
                "association_conflict": association_conflict,
                "target_subject_version": subject.version if subject else None,
                "target_exclusions": subject.exclusions if subject else [],
            }
        )
        if (
            not component or policy["component"] == component_key or policy["code"] in current_codes
        ) and (not system or policy["system"] == system_key or policy["code"] in current_codes):
            policies.append(policy)
    from allin_persistence.compatibility_snapshots import expanded_payloads

    items, total, counts = [], 0, {}
    if run and section != "configuration":
        query = select(DerivedCompatibility).where(
            DerivedCompatibility.calculation_run_id == run.id
        )
        if component:
            query = query.where(
                or_(
                    DerivedCompatibility.component == normalized(component),
                    DerivedCompatibility.code.in_(current_codes),
                )
            )
        if code:
            query = query.where(DerivedCompatibility.code == normalized(code))
        if system:
            query = query.where(
                or_(
                    DerivedCompatibility.system == normalized(system),
                    DerivedCompatibility.code.in_(current_codes),
                )
            )
        if padron:
            query = query.where(DerivedCompatibility.padron == normalized(padron))
        for key, value in (
            ("engine_make", engine),
            ("gearbox_make", gearbox),
            ("chassis", chassis),
        ):
            if value:
                query = query.where(
                    select(DerivedTechnicalProfile.padron)
                    .where(
                        DerivedTechnicalProfile.calculation_run_id == run.id,
                        DerivedTechnicalProfile.padron == DerivedCompatibility.padron,
                        DerivedTechnicalProfile.payload["fields"][key]["value_id"].as_string()
                        == value,
                    )
                    .exists()
                )
        scope = query.subquery()
        counts = dict(
            session.execute(select(scope.c.state, func.count()).group_by(scope.c.state)).all()
        )
        if state:
            query = query.where(DerivedCompatibility.state == state)
        total = session.scalar(select(func.count()).select_from(query.subquery()))
        rows = list(
            session.scalars(
                query.order_by(DerivedCompatibility.padron, DerivedCompatibility.code)
                .offset(offset)
                .limit(limit)
            )
        )
        items = [
            {
                "padron": row.padron,
                "code": row.code,
                "component": row.component,
                "system": row.system,
                **payload,
            }
            for row, payload in zip(rows, expanded_payloads(session, rows), strict=True)
        ]
        # Explicit queries for codes without declarations still explain "Sin regla".
        if code and not total and not any(p["code"] == normalized(code) for p in policies):
            candidate = catalog.get(normalized(code))
            if (
                candidate
                and (
                    not component
                    or normalized(candidate.effective_component) == normalized(component)
                )
                and (not system or normalized(candidate.effective_system) == normalized(system))
            ):
                source_query = select(DerivedTechnicalProfile).where(
                    DerivedTechnicalProfile.calculation_run_id == run.id
                )
                if padron:
                    source_query = source_query.where(
                        DerivedTechnicalProfile.padron == normalized(padron)
                    )
                subject_result = session.scalar(
                    select(DerivedCompatibility)
                    .where(
                        DerivedCompatibility.calculation_run_id == run.id,
                        DerivedCompatibility.component == normalized(candidate.effective_component),
                        DerivedCompatibility.system == normalized(candidate.effective_system),
                    )
                    .limit(1)
                )
                exclusions = (
                    expanded_payloads(session, [subject_result])[0]["declared_policy"]["exclusions"]
                    if subject_result
                    else []
                )
                undefined = []
                for profile in session.scalars(
                    source_query.order_by(DerivedTechnicalProfile.padron)
                ):
                    fields = profile.payload["fields"]
                    if any(
                        value and fields[key].get("value_id") != value
                        for key, value in (
                            ("engine_make", engine),
                            ("gearbox_make", gearbox),
                            ("chassis", chassis),
                        )
                    ):
                        continue
                    result = evaluate(fields, None, exclusions)
                    counts[result["state"]] = counts.get(result["state"], 0) + 1
                    if not state or state == result["state"]:
                        undefined.append(
                            {
                                "padron": profile.padron,
                                "code": normalized(code),
                                "component": candidate.effective_component,
                                "system": candidate.effective_system,
                                **result,
                            }
                        )
                total, items = len(undefined), undefined[offset : offset + limit]
    inactive = inactive_codes(session)
    candidates = [
        {"code": item.code, "description": item.erp_name}
        for item in catalog.values()
        if component
        and normalized(item.effective_component) == component_key
        and item.code not in inactive
        and (not system or normalized(item.effective_system) == system_key)
    ]
    proposals = (
        _cached_oil_proposals(session, batch, catalog=catalog)
        if section == "all" and normalized(component) == "ACEITE MOTOR"
        else []
    )
    keywords = {row.variant_id: row for row in session.scalars(select(VariantKeywords))}
    matches = (
        suggestions(session, batch.id, catalog=catalog) if component and section == "all" else {}
    )
    return {
        "publication": publication,
        "policies": policies,
        "variants": [
            {
                **variant_read(
                    row, session.get(CompatibilitySubject, row.subject_id), keywords.get(row.id)
                ),
                "suggestion_count": len(matches.get(str(row.id), [])),
            }
            for row in session.scalars(select(ComponentVariant).order_by(ComponentVariant.name))
            if (
                not component
                or session.get(CompatibilitySubject, row.subject_id).component
                == normalized(component)
            )
            and (
                not system
                or session.get(CompatibilitySubject, row.subject_id).system == normalized(system)
            )
        ],
        "items": items,
        "total": total,
        "counts": counts,
        "states": STATES,
        "candidates": candidates,
        "proposals": proposals,
        "offset": offset,
        "limit": limit,
    }


def _save(payload, session, identity=None):
    actor = _writer(session)
    batch = _latest_batch(session)
    try:
        result = save_policy(session, batch, actor, payload.model_dump(mode="json"), identity)
    except ValueError as exc:
        _error(exc)
    enqueue(session, batch.id, actor.id, "compatibility", result["id"])
    _enqueue_preventive_projection(session, batch, actor, "compatibility", result["id"])
    session.commit()
    return result


@router.get("", response_model=CompatibilityPanelRead)
def compatibility_panel(
    session: DatabaseSession,
    component: str = "",
    system: str = "",
    code: str = "",
    padron: str = "",
    state: str = "",
    engine: str = "",
    gearbox: str = "",
    chassis: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    return _compatibility_read(
        session, component, system, code, padron, state, engine, gearbox, chassis, offset, limit
    )


@router.get("/configuracion", response_model=CompatibilityPanelRead)
def compatibility_configuration(session: DatabaseSession, component: str = "", system: str = ""):
    return _compatibility_read(session, component, system, offset=0, section="configuration")


@router.get("/resultados", response_model=CompatibilityPanelRead)
def compatibility_results(
    session: DatabaseSession,
    component: str = "",
    system: str = "",
    code: str = "",
    padron: str = "",
    state: str = "",
    engine: str = "",
    gearbox: str = "",
    chassis: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    return _compatibility_read(
        session,
        component,
        system,
        code,
        padron,
        state,
        engine,
        gearbox,
        chassis,
        offset,
        limit,
        "results",
    )


@router.get("/propuestas")
def compatibility_proposals(session: DatabaseSession):
    batch = _latest_batch(session)
    return {"batch_key": batch.batch_key, "items": _cached_oil_proposals(session, batch)}


def _save_variant(payload, session, identity=None):
    actor = _writer(session)
    batch = _latest_batch(session)
    try:
        result = save_variant(session, batch, actor, payload.model_dump(mode="json"), identity)
    except ValueError as exc:
        _error(exc)
    enqueue(session, batch.id, actor.id, "compatibility", result["id"])
    _enqueue_preventive_projection(session, batch, actor, "compatibility", result["id"])
    session.commit()
    return result


@router.post("/variantes", status_code=201)
def create_variant(payload: VariantWrite, session: DatabaseSession):
    return _save_variant(payload, session)


def _keyword_scope(session, identity):
    variant = session.get(ComponentVariant, identity)
    if not variant:
        raise HTTPException(404, "Variante no encontrada.")
    return variant, session.get(VariantKeywords, identity)


@router.put("/variantes/{identity}/palabras-clave", response_model=KeywordSettingsRead)
def save_keywords(identity: UUID, payload: KeywordWrite, session: DatabaseSession):
    actor = _writer(session)
    variant, row = _keyword_scope(session, identity)
    try:
        check_version(row, payload.expected_version)
        patterns = normalize_patterns(payload.patterns)
    except ValueError as exc:
        _error(exc)
    if patterns != (row.patterns if row else []):
        before = {"patterns": row.patterns, "version": row.version} if row else None
        if row is None:
            row = VariantKeywords(variant_id=identity, patterns=patterns, updated_by=actor.id)
            session.add(row)
        else:
            row.patterns, row.updated_by = patterns, actor.id
            row.version += 1
        session.flush()
        subject = session.get(CompatibilitySubject, variant.subject_id)
        audit(
            session,
            actor.id,
            "variant_keywords",
            identity,
            "variant_keywords_saved",
            before,
            {
                "patterns": patterns,
                "version": row.version,
                "variant": variant.name,
                "component": subject.component,
            },
        )
    session.commit()
    return {
        "variant_id": identity,
        "patterns": row.patterns if row else [],
        "version": row.version if row else None,
    }


def _suggestions(identity, session, patterns, offset, limit):
    variant, row = _keyword_scope(session, identity)
    batch = _latest_batch(session)
    patterns = patterns if patterns is not None else row.patterns if row else []
    items = suggestions(session, batch.id, {str(identity): patterns}).get(str(identity), [])
    return {
        "variant_id": identity,
        "variant_version": variant.version,
        "keyword_version": row.version if row else None,
        "patterns": patterns,
        "items": items[offset : offset + limit],
        "total": len(items),
        "offset": offset,
        "limit": limit,
        "batch_key": batch.batch_key,
    }


@router.get("/variantes/{identity}/sugerencias", response_model=KeywordSuggestionsRead)
def saved_suggestions(
    identity: UUID,
    session: DatabaseSession,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=100),
):
    return _suggestions(identity, session, None, offset, limit)


@router.post("/variantes/{identity}/sugerencias", response_model=KeywordSuggestionsRead)
def preview_suggestions(
    identity: UUID,
    payload: KeywordWrite,
    session: DatabaseSession,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=100),
):
    return _suggestions(identity, session, payload.patterns, offset, limit)


@router.put("/variantes/{identity}")
def update_variant(identity: UUID, payload: VariantWrite, session: DatabaseSession):
    return _save_variant(payload, session, identity)


@router.post("", status_code=201, response_model=CompatibilityPolicyRead)
def create_declaration(payload: Declaration, session: DatabaseSession):
    if payload.expected_version is not None:
        raise HTTPException(422, "Para editar una declaración utiliza PUT con su identificador.")
    return _save(payload, session)


@router.post("/lote")
def save_declarations(payload: BulkDeclarations, session: DatabaseSession):
    actor = _writer(session)
    batch = _latest_batch(session)
    catalog = effective_catalog(session, batch.id)
    try:
        result = [
            save_policy(session, batch, actor, item.model_dump(mode="json"), catalog=catalog)
            for item in payload.declarations
        ]
    except ValueError as exc:
        _error(exc)
    enqueue(session, batch.id, actor.id, "compatibility", "bulk")
    _enqueue_preventive_projection(session, batch, actor, "compatibility", "bulk")
    session.commit()
    return {"policies": result}


@router.put("/{identity}", response_model=CompatibilityPolicyRead)
def update_declaration(identity: UUID, payload: Declaration, session: DatabaseSession):
    return _save(payload, session, identity)


@router.post("/simular", response_model=CompatibilityPreviewRead)
def preview(
    payload: Declaration,
    session: DatabaseSession,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=100),
):
    batch = _latest_batch(session)
    from allin_api.routes.components import _cached_component_snapshot

    catalog = {item.code: item for item in _cached_component_snapshot(session, batch)[1]}
    item = catalog.get(normalized(payload.code))
    if not item or (normalized(item.effective_component), normalized(item.effective_system)) != (
        normalized(payload.component),
        normalized(payload.system),
    ):
        raise HTTPException(422, "El código no pertenece al componente seleccionado.")
    rule = payload.model_dump(mode="json")
    subject = session.scalar(
        select(CompatibilitySubject).where(
            CompatibilitySubject.component == normalized(payload.component),
            CompatibilitySubject.system == normalized(payload.system),
        )
    )
    exclusions = (
        rule["exclusions"]
        if rule["exclusions"] is not None
        else subject.exclusions
        if subject
        else []
    )
    try:
        if payload.inherit_variant:
            variant = session.get(ComponentVariant, payload.variant_id)
            if not variant or not subject or variant.subject_id != subject.id:
                raise ValueError("La variante no pertenece al componente seleccionado.")
            check_version(variant, payload.variant_expected_version)
            rule["alternatives"] = variant.alternatives
            rule["active"] = payload.active and variant.is_active
        elif payload.inherit_component and subject and not rule["alternatives"] and rule["active"]:
            from allin_persistence import ComponentWorkspaceSettings

            config = session.get(ComponentWorkspaceSettings, subject.id)
            if config:
                rule["alternatives"] = config.default_alternatives
        validate_conditions(session, rule["alternatives"])
        validate_conditions(session, exclusions)
    except ValueError as exc:
        _error(exc)
    items, counts = [], {}
    for padron, profile in sorted(profiles(session, batch.id).items()):
        result = evaluate(profile["fields"], rule, exclusions)
        counts[result["state"]] = counts.get(result["state"], 0) + 1
        items.append({"padron": padron, "plate": profile["plate"], "code": payload.code, **result})
    return {
        "items": items[offset : offset + limit],
        "total": len(items),
        "counts": counts,
        "states": STATES,
        "batch_key": batch.batch_key,
        "preview": True,
    }
