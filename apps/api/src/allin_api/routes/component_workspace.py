"""Thin workspace reads and audited operations; business resolution lives in core."""

from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from allin_contracts.component_workspace import (
    FrequencyPreview,
    VariantDelete,
    WorkspaceChange,
    WorkspaceConsumption,
    WorkspaceMove,
)
from allin_contracts.minimum_change import MinimumChangeRead, MinimumChangeWrite
from allin_contracts.workspace_reads import WorkspaceConfigurationRead, WorkspaceInboxRead
from allin_core.compatibility import normalized
from allin_core.component_workspace import (
    resolve_frequency,
    resolve_vehicle_frequency,
    unified_suggestions,
    uniform_frequency,
    validate_frequency_exceptions,
)
from allin_core.text_search import text_search
from allin_core.variant_keywords import normalize_patterns
from allin_persistence import (
    CompatibilityPolicy,
    CompatibilitySubject,
    ComponentVariant,
    ComponentWorkspaceSettings,
    VariantKeywords,
)
from allin_persistence.compatibility import (
    audit,
    check_version,
    enqueue,
    profiles,
    save_policy,
    validate_conditions,
)
from allin_persistence.products import product_run_id
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from allin_api.compiled_read_cache import CompiledReadCache
from allin_api.routes.compatibility import (
    _enqueue_preventive_projection,
    _error,
    _publication,
    _writer,
)
from allin_api.routes.components import (
    DatabaseSession,
    _cached_component_snapshot,
    _controlled_detail,
    _deactivate_output_quota_record,
    _enqueue,
    _erp_descriptions_for_codes,
    _latest_batch,
    _set_output_quota_record,
)

router = APIRouter(prefix="/preventivos/componentes/mesa", tags=["componentes"])


def _catalog_codes_by_system(items, component_key):
    by_system = defaultdict(dict)
    for item in items:
        if normalized(item.effective_component) == component_key:
            by_system[normalized(item.effective_system)][item.code] = item
    return by_system


def _component_scope(session, batch, component, system):
    groups, items = _cached_component_snapshot(session, batch)
    component_key = normalized(component)
    group = next((g for g in groups if g.component == component_key), None)
    if group is None:
        raise HTTPException(404, "Componente no encontrado.")
    if system is None and len(group.systems) > 1:
        raise HTTPException(422, "Selecciona el sistema del componente.")
    system = normalized(system) if system is not None else group.system
    by_system = _catalog_codes_by_system(items, component_key)
    valid_systems = by_system.keys() if by_system else group.systems
    if system not in valid_systems:
        raise HTTPException(409, "El sistema cambió. Actualiza el componente.")
    return by_system.get(system, {})


_minimum_import_cache = CompiledReadCache()


def _imported_minimum_map(session, batch_id):
    from allin_core.component_management import apply_component_overrides
    from allin_core.minimum_change import imported_component_minimums
    from allin_persistence.revisions import revision_key

    from allin_api.routes.components import _active_rules, _rows

    def build():
        _, masters = apply_component_overrides(
            [], _rows(session, batch_id, "Maestro"), _active_rules(session)[0]
        )
        return imported_component_minimums(masters)

    return _minimum_import_cache.get(
        (session.get_bind(), batch_id, revision_key(session, ("classification",))), build
    )


def _minimum_scope_units(session, batch, component, system, codes):
    from allin_persistence import DerivedAnalysisMovement

    from allin_api.routes.preventivos import _latest_calculation_run

    units = {code: set() for code in codes}
    run = _latest_calculation_run(session, batch.id)
    if run and codes:
        for code, unit in session.execute(
            select(DerivedAnalysisMovement.code, DerivedAnalysisMovement.unit)
            .where(
                DerivedAnalysisMovement.calculation_run_id
                == product_run_id(session, run.id, "analysis"),
                DerivedAnalysisMovement.component == component,
                DerivedAnalysisMovement.system == system,
                DerivedAnalysisMovement.code.in_(codes),
            )
            .distinct()
        ):
            if unit:
                units[code].add(unit)
    for code, item in codes.items():
        if not units[code]:
            units[code].update(u.unit for u in item.plan_usages if u.unit)
    return sorted(set().union(*units.values()))


def _minimum_read(session, batch, component, system):
    from allin_core.minimum_change import resolve_component_minimum
    from allin_persistence.minimum_change import ComponentMinimumSettings

    codes = _component_scope(session, batch, component, system)
    component = normalized(component)
    system = (
        normalized(system)
        if system is not None
        else next((item.effective_system for item in codes.values()), "")
    )
    imported = _imported_minimum_map(session, batch.id).get((component, system), ())
    subject = _subject(session, component, system)
    config = session.get(ComponentMinimumSettings, subject.id) if subject else None
    configured = config.default_quantity if config else None
    quantity, source = resolve_component_minimum(configured, imported)
    return {
        "batch_key": batch.batch_key,
        "code_count": len(codes),
        "general": {
            "quantity": quantity,
            "source": source,
            "own": configured is not None,
            "units": _minimum_scope_units(session, batch, component, system, codes),
        },
        "imported_quantities": imported,
        "settings_version": config.version if config else None,
    }


@router.get("/cantidades-minimas", response_model=MinimumChangeRead)
def minimum_quantities(component: str, session: DatabaseSession, system: str | None = None):
    return _minimum_read(session, _latest_batch(session), component, system)


def _check_minimum_version(config, expected_version):
    try:
        check_version(config, expected_version)
    except ValueError as exc:
        _error(exc)


def _save_minimum_configuration(session, config, subject, actor, payload, previous):
    from allin_persistence.minimum_change import ComponentMinimumSettings

    before = (
        {"quantity": float(previous) if previous is not None else None, "version": config.version}
        if config
        else None
    )
    if config is None:
        config = ComponentMinimumSettings(subject_id=subject.id, updated_by=actor.id)
        session.add(config)
    else:
        config.version += 1
    config.default_quantity = payload.quantity
    config.updated_by, config.updated_at = actor.id, datetime.now(UTC)
    session.flush()
    audit(
        session,
        actor.id,
        "component_minimum_quantity",
        subject.id,
        "minimum_quantity_updated" if payload.quantity is not None else "minimum_quantity_restored",
        before,
        {
            "component": subject.component,
            "system": subject.system,
            "scope": "component",
            "quantity": float(payload.quantity) if payload.quantity is not None else None,
            "version": config.version,
            "reason": payload.reason,
        },
    )


@router.put("/cantidades-minimas", response_model=MinimumChangeRead)
def save_minimum_quantity(payload: MinimumChangeWrite, session: DatabaseSession):
    from allin_persistence.minimum_change import ComponentMinimumSettings

    actor, batch = _writer(session), _latest_batch(session)
    if payload.expected_batch_key != batch.batch_key:
        raise HTTPException(409, "El lote cambió. Actualiza antes de guardar.")
    _component_scope(session, batch, payload.component, payload.system)
    if payload.quantity is None and _subject(session, payload.component, payload.system) is None:
        _check_minimum_version(None, payload.expected_version)
        return _minimum_read(session, batch, payload.component, payload.system)

    subject = _subject(session, payload.component, payload.system, True)
    config = session.get(ComponentMinimumSettings, subject.id)
    _check_minimum_version(config, payload.expected_version)
    previous = config.default_quantity if config else None
    if previous == payload.quantity:
        return _minimum_read(session, batch, payload.component, payload.system)
    _save_minimum_configuration(session, config, subject, actor, payload, previous)
    _enqueue(session, batch, actor, str(subject.id), "component_minimum_quantity")
    session.commit()
    return _minimum_read(session, batch, payload.component, payload.system)


@router.get("/salidas")
def recent_outputs(
    component: str,
    session: DatabaseSession,
    calculation_id: UUID | None = None,
    site: Annotated[list[str] | None, Query()] = None,
):
    from allin_persistence.sites import movement_model, output_sites

    from allin_api.published_context import preventive_publication
    from allin_api.routes.preventivos import _latest_calculation_run

    if calculation_id is not None:
        batch, run = preventive_publication(session, calculation_id)
    else:
        batch = _latest_batch(session)
        run = _latest_calculation_run(session, batch.id)
    if run is None:
        raise HTTPException(503, "No hay cálculo publicado.")
    DerivedAnalysisMovement = movement_model(session, run.id, site)
    rows = session.scalars(
        select(DerivedAnalysisMovement)
        .where(
            DerivedAnalysisMovement.calculation_run_id
            == product_run_id(session, run.id, "analysis"),
            DerivedAnalysisMovement.component == normalized(component),
        )
        .order_by(DerivedAnalysisMovement.movement_date.desc(), DerivedAnalysisMovement.id.desc())
        .limit(15)
    )
    rows = list(rows)
    sites = output_sites(session, [r.id for r in rows])
    return {
        "items": [
            {
                "sites": sites[row.id],
                "date": row.movement_date,
                "code": row.code,
                "padron": row.padron,
                "quantity": float(row.quantity),
                "unit": row.unit,
                "work_order": row.work_order,
            }
            for row in rows
        ],
        "batch_key": batch.batch_key,
        "calculation_id": str(run.id),
    }


def settings_read(row):
    frequency = getattr(row, "default_frequency_km", None)
    return {
        "ficha_tracking": getattr(row, "ficha_tracking", None),
        "version": getattr(row, "version", None),
        "keywords": getattr(row, "keywords", []),
        "dismissed_codes": getattr(row, "dismissed_codes", []),
        "default_alternatives": getattr(row, "default_alternatives", []),
        "consumption_policy": getattr(row, "consumption_policy", None),
        "default_frequency_km": float(frequency) if frequency is not None else None,
        "variant_frequencies": getattr(row, "variant_frequencies", {}),
        "code_frequencies": getattr(row, "code_frequencies", {}),
        "frequency_exceptions": getattr(row, "frequency_exceptions", {}),
        "family_frequencies": {},
    }


def _subject(session, component, system, create=False):
    row = session.scalar(
        select(CompatibilitySubject)
        .where(
            CompatibilitySubject.component == normalized(component),
            CompatibilitySubject.system == normalized(system),
        )
        .with_for_update()
        if create
        else select(CompatibilitySubject).where(
            CompatibilitySubject.component == normalized(component),
            CompatibilitySubject.system == normalized(system),
        )
    )
    if row is None and create:
        row = CompatibilitySubject(
            component=normalized(component), system=normalized(system), exclusions=[]
        )
        session.add(row)
        session.flush()
    return row


def _configuration(session, subject, actor, expected, initial=None):
    row = session.get(ComponentWorkspaceSettings, subject.id)
    check_version(row, expected)
    if row is None:
        row = ComponentWorkspaceSettings(
            subject_id=subject.id, updated_by=actor.id, **(initial or {})
        )
        session.add(row)
        session.flush()
    return row


_tracking_import_cache = CompiledReadCache(capacity=2)


def _imported_tracking_scopes(session, batch):
    from allin_core.component_management import apply_component_overrides
    from allin_core.component_tracking import tracked_scopes
    from allin_persistence.revisions import revision_key

    from allin_api.routes.components import _active_rules, _rows

    def build():
        classifications, _, _ = _active_rules(session)
        _, masters = apply_component_overrides(
            [], _rows(session, batch.id, "Maestro"), classifications
        )
        return frozenset(tracked_scopes(row.values for row in masters))

    return _tracking_import_cache.get(
        (session.get_bind(), batch.id, revision_key(session, ("classification",))), build
    )


def _suggestion_candidates(session, batch, catalog, query):
    candidates = [
        item for item in catalog if item.status == "unclassified" and not item.effective_component
    ]
    if not candidates:
        return []
    evidence = _erp_descriptions_for_codes(session, batch, {item.code for item in candidates})
    policies = dict(
        session.execute(select(CompatibilityPolicy.code, CompatibilityPolicy.version)).all()
    )
    thin = []
    matcher = text_search(query)
    for item in candidates:
        descriptions = [
            {"description": value.description, "source": "Salidas ERP"}
            for value in evidence.get(item.code, [])
        ]
        if item.erp_name:
            descriptions.append({"description": item.erp_name, "source": "Maestro/Plan"})
        if not matcher.matches_fields(
            [item.code, *(d["description"] for d in descriptions)], joined=True
        ):
            continue
        thin.append(
            {
                "code": item.code,
                "description": descriptions[0]["description"] if descriptions else item.code,
                "descriptions": descriptions,
                "classification_version": item.classification_version,
                "policy_version": policies.get(item.code),
                "is_active": item.is_active,
                "activity_version": item.activity_version,
            }
        )
    return thin


def _inbox_suggestions(session, batch, catalog, settings, variants, query, view):
    thin = _suggestion_candidates(session, batch, catalog, query)
    patterns = {"component": settings["keywords"]}
    if thin and variants:
        keywords = dict(
            session.execute(
                select(VariantKeywords.variant_id, VariantKeywords.patterns).where(
                    VariantKeywords.variant_id.in_([variant.id for variant in variants])
                )
            ).all()
        )
        patterns.update({str(v.id): keywords.get(v.id, []) for v in variants})
    items = unified_suggestions(thin, patterns, settings["dismissed_codes"])
    counts = {
        "all": len(items),
        "suggested": sum(bool(i["destinations"]) and not i["dismissed"] for i in items),
        "discarded": sum(i["dismissed"] for i in items),
    }
    if view == "suggested":
        items = [i for i in items if i["destinations"] and not i["dismissed"]]
    elif view == "discarded":
        items = [i for i in items if i["dismissed"]]
    return items, counts


def _legacy_component_frequency(detail):
    if not detail.is_in_plan and detail.independent_policy:
        return detail.independent_policy.default_frequency_km
    return uniform_frequency(
        [row.frequency_km if not row.conflicting else None for row in detail.frequencies]
    )


def _legacy_code_frequency_rules(policy):
    code_rules = {}
    if policy and policy.vary_by_code and not policy.vary_by_family:
        for rule in policy.frequency_rules:
            code_rules.setdefault(rule.code, rule.frequency_km)
    return code_rules


def _legacy_frequencies(detail):
    legacy = _legacy_component_frequency(detail)
    code_rules = _legacy_code_frequency_rules(detail.independent_policy)
    legacy_codes = {}
    for code in detail.codes:
        fallback = legacy
        if detail.is_in_plan:
            values = [u.frequency_km for u in code.item.plan_usages if "CAMBIO" in u.activity_types]
            fallback = uniform_frequency(values)
        legacy_codes[code.item.code] = code_rules.get(code.item.code, fallback)
    return legacy, legacy_codes


def _frequency_result(settings, fallback, code="", variant_id=None):
    value, origin = resolve_frequency(settings, code, variant_id, fallback)
    parent = (
        {**settings, "code_frequencies": {}} if code else {**settings, "variant_frequencies": {}}
    )
    inherited, inherited_origin = resolve_frequency(
        parent, "", variant_id if code else None, fallback
    )
    return {
        "km": value,
        "origin": origin,
        "inherited_km": inherited,
        "inherited_origin": inherited_origin,
    }


def _frequency_results(session, subject, settings, variants, legacy, legacy_codes):
    results = {"component": _frequency_result(settings, legacy)}
    for variant in variants:
        key = str(variant.id)
        results[key] = _frequency_result(settings, legacy, variant_id=key)
    assignments = {}
    if subject:
        pairs = session.execute(
            select(CompatibilityPolicy.code, CompatibilityPolicy.variant_id).where(
                CompatibilityPolicy.subject_id == subject.id,
                CompatibilityPolicy.variant_id.is_not(None),
            )
        )
        assignments = {code: str(variant_id) for code, variant_id in pairs}
    for code, fallback in legacy_codes.items():
        results[code] = _frequency_result(settings, fallback, code, assignments.get(code))
    return results


def _default_workspace_system(group):
    return group.system or (group.systems[0] if len(group.systems) == 1 else "")


def _workspace_variants(session, subject):
    if subject is None:
        return []
    return list(
        session.scalars(select(ComponentVariant).where(ComponentVariant.subject_id == subject.id))
    )


def _workspace_tracking(row, imported):
    configured = row.ficha_tracking if row else None
    return {
        "enabled": configured if configured is not None else imported,
        "imported_enabled": imported,
        "source": "configuration" if configured is not None else "imported",
    }


def _workspace_configuration_response(
    session, batch, component, component_key, system, subject, row, settings, variants, base
):
    detail = _controlled_detail(session, batch, component)
    legacy, legacy_codes = _legacy_frequencies(detail)
    imported_tracking = (component_key, system) in _imported_tracking_scopes(session, batch)
    return {
        "settings": settings,
        "tracking": _workspace_tracking(row, imported_tracking),
        "frequency_results": _frequency_results(
            session, subject, settings, variants, legacy, legacy_codes
        ),
        "legacy_frequency_km": legacy,
        "legacy_code_frequencies": legacy_codes,
        **base,
        "publication": _publication(session, batch, "preventive_status")[1],
    }


def _workspace_read(
    component: str,
    session: DatabaseSession,
    system: str | None = None,
    query: str = "",
    view: str = "suggested",
    offset: int = 0,
    limit: int = 25,
    section: str = "all",
):
    batch = _latest_batch(session)
    groups, catalog = _cached_component_snapshot(session, batch)
    component_key = normalized(component)
    group = next((g for g in groups if g.component == component_key), None)
    if group is None:
        raise HTTPException(404, "Componente controlado no encontrado.")
    system = normalized(system) if system is not None else _default_workspace_system(group)
    subject = _subject(session, component, system)
    row = session.get(ComponentWorkspaceSettings, subject.id) if subject else None
    settings = settings_read(row)
    variants = _workspace_variants(session, subject)
    items, counts = [], {"all": 0, "suggested": 0, "discarded": 0}
    if section != "configuration":
        items, counts = _inbox_suggestions(session, batch, catalog, settings, variants, query, view)
    base = {
        "items": items[offset : offset + limit],
        "total": len(items),
        "counts": counts,
        "offset": offset,
        "limit": limit,
        "batch_key": batch.batch_key,
        "subject_id": str(subject.id) if subject else None,
    }
    if section == "inbox":
        return base
    return _workspace_configuration_response(
        session, batch, component, component_key, system, subject, row, settings, variants, base
    )


@router.get("")
def workspace(
    component: str,
    session: DatabaseSession,
    system: str | None = None,
    query: str = "",
    view: str = "suggested",
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    return _workspace_read(component, session, system, query, view, offset, limit)


@router.get("/configuracion", response_model=WorkspaceConfigurationRead)
def workspace_configuration(component: str, session: DatabaseSession, system: str | None = None):
    return _workspace_read(component, session, system, offset=0, section="configuration")


@router.get("/bandeja", response_model=WorkspaceInboxRead)
def workspace_inbox(
    component: str,
    session: DatabaseSession,
    system: str | None = None,
    query: str = "",
    view: str = Query("suggested", pattern="^(suggested|all|discarded)$"),
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    return _workspace_read(component, session, system, query, view, offset, limit, "inbox")


def _validated_exceptions(session, payload, variant):
    rules = [r.model_dump(mode="json") for r in payload.frequency_exceptions]
    for rule in rules:
        validate_conditions(session, [rule["conditions"]])
    validate_frequency_exceptions(rules, variant.alternatives if variant else ())
    return rules


def _exception_variant(session, subject, payload, *, unavailable_status=422):
    if payload.scope == "component":
        return None
    variant = session.get(ComponentVariant, payload.variant_id)
    if not subject or not variant or variant.subject_id != subject.id or not variant.is_active:
        raise HTTPException(unavailable_status, "La variante cambió. Actualiza el componente.")
    check_version(variant, payload.variant_expected_version)
    return variant


def _preview_frequency_scope(session, batch, payload, subject):
    variant = _exception_variant(session, subject, payload, unavailable_status=409)
    config = session.get(ComponentWorkspaceSettings, subject.id) if subject else None
    check_version(config, payload.expected_version)
    code = normalized(payload.code)
    policy = session.scalar(select(CompatibilityPolicy).where(CompatibilityPolicy.code == code))
    catalog = _component_scope(session, batch, payload.component, payload.system)
    if code not in catalog:
        raise ValueError("El código ya no pertenece al componente.")
    assigned = policy.variant_id if policy and subject and policy.subject_id == subject.id else None
    if variant and assigned != variant.id:
        raise ValueError("El código ya no pertenece a la variante.")
    return variant, code, assigned


@router.post("/frecuencias/simular")
def preview_frequency(payload: FrequencyPreview, session: DatabaseSession):
    batch = _latest_batch(session)
    subject = _subject(session, payload.component, payload.system)
    try:
        variant, code, assigned = _preview_frequency_scope(session, batch, payload, subject)
        workspace = _workspace_read(
            payload.component, session, payload.system, offset=0, limit=25, section="configuration"
        )
        settings = workspace["settings"]
        fallback = workspace["legacy_code_frequencies"].get(code, workspace["legacy_frequency_km"])
        scope = str(variant.id) if variant else "component"
        settings["frequency_exceptions"] = {
            **settings["frequency_exceptions"],
            scope: _validated_exceptions(session, payload, variant),
        }
        vehicles = sorted(profiles(session, batch.id).items())
        rows = []
        for padron, profile in vehicles[payload.offset : payload.offset + payload.limit]:
            result = resolve_vehicle_frequency(
                settings, code, assigned, profile["fields"], fallback
            )
            rows.append({"padron": padron, **result})
        return {
            "items": rows,
            "total": len(vehicles),
            "offset": payload.offset,
            "limit": payload.limit,
            "batch_key": batch.batch_key,
            "version": settings["version"],
        }
    except ValueError as exc:
        _error(exc)


def _scoped_values(current, key, value):
    values = dict(current)
    if value is None:
        values.pop(key, None)
    else:
        values[key] = value
    return values


def _set_workspace_frequency(session, row, subject, detail, payload):
    value = payload.frequency_km
    if payload.scope == "component":
        row.default_frequency_km = Decimal(str(value)) if value is not None else None
    elif payload.scope == "variant":
        variant = session.get(ComponentVariant, payload.variant_id)
        if not variant or variant.subject_id != subject.id:
            raise ValueError("La variante no pertenece al componente.")
        check_version(variant, payload.variant_expected_version)
        row.variant_frequencies = _scoped_values(row.variant_frequencies, str(variant.id), value)
    else:
        code = normalized(payload.code)
        if code not in detail.group.codes:
            raise ValueError("El código no pertenece al componente.")
        row.code_frequencies = _scoped_values(row.code_frequencies, code, value)


def _update_default_compatibility(session, batch, actor, subject, row, payload):
    alternatives = [[c.model_dump() for c in branch] for branch in payload.alternatives]
    validate_conditions(session, alternatives)
    row.default_alternatives = alternatives
    subject.version += 1
    enqueue(session, batch.id, actor.id, "component_workspace", subject.id)
    _enqueue_preventive_projection(session, batch, actor, "component_workspace", subject.id)


def _update_workspace_frequency(session, batch, actor, subject, detail, row, payload):
    if payload.action == "frequency":
        _set_workspace_frequency(session, row, subject, detail, payload)
    else:
        variant = _exception_variant(session, subject, payload)
        rules = _validated_exceptions(session, payload, variant)
        scope = str(variant.id) if variant else "component"
        row.frequency_exceptions = _scoped_values(row.frequency_exceptions, scope, rules or None)
    _enqueue(session, batch, actor, str(subject.id), "component_frequency")


def _apply_workspace_change(session, batch, actor, subject, detail, row, payload):
    if payload.action == "tracking":
        row.ficha_tracking = payload.ficha_tracking
        _enqueue(session, batch, actor, str(subject.id), "component_tracking")
    elif payload.action == "keywords":
        row.keywords = normalize_patterns(payload.patterns)
    elif payload.action == "dismiss":
        code = normalized(payload.code)
        codes = set(row.dismissed_codes)
        codes.add(code) if payload.dismissed else codes.discard(code)
        row.dismissed_codes = sorted(codes)
    elif payload.action == "compatibility":
        _update_default_compatibility(session, batch, actor, subject, row, payload)
    elif payload.action in {"frequency", "frequency_exceptions"}:
        _update_workspace_frequency(session, batch, actor, subject, detail, row, payload)


def _validate_workspace_system(detail, system):
    valid_systems = {normalized(code.item.effective_system) for code in detail.codes}
    if not detail.codes:
        valid_systems = set(detail.group.systems)
    if normalized(system) not in valid_systems:
        raise HTTPException(422, "Selecciona un sistema del componente.")


def _tracking_unchanged(config, payload):
    check_version(config, payload.expected_version)
    current = config.ficha_tracking if config else None
    return current == payload.ficha_tracking


def _audit_workspace_configuration(session, actor, subject, row, payload, before):
    if payload.expected_version is not None:
        row.version += 1
    row.updated_by, row.updated_at = actor.id, datetime.now(UTC)
    session.flush()
    result = settings_read(row)
    audit(
        session,
        actor.id,
        "component_workspace",
        subject.id,
        "workspace_" + payload.action,
        before,
        {**result, "component": subject.component, "system": subject.system},
    )
    return result


@router.patch("/configuracion")
def configure(payload: WorkspaceChange, session: DatabaseSession):
    actor, batch = _writer(session), _latest_batch(session)
    detail = _controlled_detail(session, batch, payload.component)
    _validate_workspace_system(detail, payload.system)
    tracking = payload.action == "tracking"
    try:
        if tracking and payload.ficha_tracking is None:
            subject = _subject(session, payload.component, payload.system)
            if subject is None:
                check_version(None, payload.expected_version)
                return settings_read(None)
        subject = _subject(session, payload.component, payload.system, True)
        if tracking:
            current = session.get(ComponentWorkspaceSettings, subject.id)
            if _tracking_unchanged(current, payload):
                return settings_read(current)
        initial = {"ficha_tracking": payload.ficha_tracking} if tracking else None
        row = _configuration(session, subject, actor, payload.expected_version, initial)
        before = settings_read(row) if payload.expected_version is not None else None
        _apply_workspace_change(session, batch, actor, subject, detail, row, payload)
        result = _audit_workspace_configuration(session, actor, subject, row, payload, before)
        session.commit()
        return result
    except ValueError as exc:
        _error(exc)


def _moved_policy_values(payload, policy, variant):
    # Moving a reference never overwrites a genuine code-specific declaration.
    own = policy.alternatives if policy and not policy.inherit_variant else []
    return {
        "component": payload.component,
        "system": payload.system,
        "code": payload.code,
        "expected_version": payload.expected_version,
        "variant_id": str(variant.id) if variant else None,
        "variant_expected_version": payload.variant_expected_version,
        "inherit_variant": bool(variant and not own),
        "alternatives": own,
        "active": policy.is_active if policy else True,
        "reason": "Mover código desde Componentes",
    }


@router.post("/mover")
def move(payload: WorkspaceMove, session: DatabaseSession):
    actor, batch = _writer(session), _latest_batch(session)
    policy = session.scalar(
        select(CompatibilityPolicy).where(CompatibilityPolicy.code == normalized(payload.code))
    )
    variant = session.get(ComponentVariant, payload.variant_id) if payload.variant_id else None
    if payload.variant_id and variant is None:
        raise HTTPException(404, "La variante no existe. Actualiza el componente.")
    try:
        value = save_policy(
            session,
            batch,
            actor,
            _moved_policy_values(payload, policy, variant),
        )
    except ValueError as exc:
        _error(exc)
    enqueue(session, batch.id, actor.id, "compatibility", value["id"])
    _enqueue_preventive_projection(session, batch, actor, "compatibility", value["id"])
    session.commit()
    return value


@router.post("/variantes/{identity}/eliminar")
def remove_variant(identity: UUID, payload: VariantDelete, session: DatabaseSession):
    actor, batch = _writer(session), _latest_batch(session)
    variant = session.get(ComponentVariant, identity)
    if not variant:
        raise HTTPException(404, "Variante no encontrada.")
    policies = list(
        session.scalars(
            select(CompatibilityPolicy)
            .where(CompatibilityPolicy.variant_id == identity)
            .with_for_update()
        )
    )
    try:
        check_version(variant, payload.expected_version)
        if {p.code: p.version for p in policies} != payload.policy_versions:
            raise ValueError("La versión de los códigos cambió. Actualiza antes de eliminar.")
    except ValueError as exc:
        _error(exc)
    subject = session.get(CompatibilitySubject, variant.subject_id)
    before = {
        "name": variant.name,
        "component": subject.component,
        "codes": [p.code for p in policies],
    }
    for p in policies:
        previous = {
            "variant_id": str(p.variant_id),
            "alternatives": p.alternatives,
            "inherit_variant": p.inherit_variant,
        }
        if p.inherit_variant:
            p.alternatives = []
        p.variant_id, p.inherit_variant = None, False
        p.version += 1
        p.updated_by = actor.id
        p.updated_at = datetime.now(UTC)
        audit(
            session,
            actor.id,
            "compatibility",
            p.id,
            "variant_detached",
            previous,
            {
                "code": p.code,
                "component": subject.component,
                "variant_id": None,
                "alternatives": p.alternatives,
            },
        )
    keyword = session.get(VariantKeywords, identity)
    if keyword:
        session.delete(keyword)
    config = session.get(ComponentWorkspaceSettings, subject.id)
    if config:
        before["frequency_exceptions"] = config.frequency_exceptions.get(str(identity), [])
        rules = dict(config.variant_frequencies)
        rules.pop(str(identity), None)
        config.variant_frequencies = rules
        exceptions = dict(config.frequency_exceptions)
        exceptions.pop(str(identity), None)
        config.frequency_exceptions = exceptions
        config.version += 1
        config.updated_by = actor.id
    session.flush()
    session.delete(variant)
    audit(
        session,
        actor.id,
        "compatibility",
        identity,
        "variant_deleted",
        before,
        {"component": subject.component, "codes": before["codes"], "variant_id": None},
    )
    _enqueue(session, batch, actor, str(identity), "component_workspace")
    session.commit()
    return {"removed": str(identity), "codes": before["codes"]}


def _apply_consumption_rules(session, actor, detail, payload):
    from allin_persistence import RepeatedOutputQuotaPolicy

    if payload.policy_type == "pieces":
        for row in session.scalars(
            select(RepeatedOutputQuotaPolicy).where(
                RepeatedOutputQuotaPolicy.component == detail.group.component,
                RepeatedOutputQuotaPolicy.is_active.is_(True),
            )
        ):
            _deactivate_output_quota_record(session, actor, row, "Usar criterio estándar de piezas")
        return
    values = _consumption_quota_values(payload)
    if not detail.available_families:
        raise HTTPException(422, "No hay familias de flota disponibles para el control.")
    for family in detail.available_families:
        _set_output_quota_record(
            session,
            actor,
            current_component=detail.group.component,
            component=detail.group.component,
            family=family,
            reason="Control del componente",
            expected_version=payload.expected_versions.get(family),
            **values,
        )


def _consumption_quota_values(payload):
    installed = payload.policy_type == "installed_units"
    if not payload.unit.strip() or (installed and payload.quota_quantity is None):
        raise HTTPException(422, "Completa la unidad y la cantidad instalada.")
    return {
        "policy_type": payload.policy_type,
        "unit": payload.unit,
        "quota_quantity": payload.quota_quantity if installed else None,
        "window_km": payload.window_km,
        "tolerance_percent": payload.tolerance_percent if payload.policy_type == "liquid" else 0,
        "minimum_samples": payload.minimum_samples,
    }


def _record_consumption_settings(session, actor, detail, payload, system):
    subject = _subject(session, payload.component, system, True)
    config = session.get(ComponentWorkspaceSettings, subject.id)
    previous = settings_read(config) if config else None
    if config is None:
        config = ComponentWorkspaceSettings(subject_id=subject.id, updated_by=actor.id)
        session.add(config)
    else:
        config.version += 1
    config.consumption_policy = payload.model_dump(exclude={"expected_versions", "component"})
    config.updated_by, config.updated_at = actor.id, datetime.now(UTC)
    session.flush()
    audit(
        session,
        actor.id,
        "component_workspace",
        subject.id,
        "workspace_consumption",
        previous,
        {**settings_read(config), "component": detail.group.component},
    )


@router.put("/consumo")
def consumption(payload: WorkspaceConsumption, session: DatabaseSession):
    actor, batch = _writer(session), _latest_batch(session)
    detail = _controlled_detail(session, batch, payload.component)
    if {p.family: p.version for p in detail.output_quota_policies} != payload.expected_versions:
        raise HTTPException(409, "El control cambió. Vuelve a abrir Consumo antes de guardar.")
    system = _default_workspace_system(detail.group)
    if not system:
        raise HTTPException(422, "Define el sistema del componente antes de guardar.")
    _apply_consumption_rules(session, actor, detail, payload)
    _record_consumption_settings(session, actor, detail, payload, system)
    _enqueue(session, batch, actor, detail.group.component, "component_consumption")
    session.commit()
    return _controlled_detail(session, batch, detail.group.component)
