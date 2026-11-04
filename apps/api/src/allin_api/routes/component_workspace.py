"""Thin workspace reads and audited operations; business resolution lives in core."""

from datetime import UTC, datetime
from decimal import Decimal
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
from allin_api.routes.compatibility import _error, _publication, _writer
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


def _minimum_scope(session, batch, component, system):
    groups, items = _cached_component_snapshot(session, batch)
    group = next((g for g in groups if g.component == normalized(component)), None)
    if group is None:
        raise HTTPException(404, "Componente no encontrado.")
    system = normalized(system) or group.system
    if not system:
        raise HTTPException(422, "Selecciona el sistema del componente.")
    if system not in group.systems:
        raise HTTPException(409, "El sistema cambió. Actualiza el componente.")
    return {
        item.code: item
        for item in items
        if normalized(item.effective_component) == normalized(component)
        and normalized(item.effective_system) == system
    }


_minimum_import_cache = CompiledReadCache()


def _imported_minimum_map(session, batch_id):
    from allin_core.component_management import normalized_code
    from allin_core.minimum_change import imported_minimum_quantities

    from allin_api.routes.components import _rows

    def build():
        rows = _rows(session, batch_id, "Maestro")
        codes = {normalized_code(row.values.get("Codigo Producto")) for row in rows}
        return {
            code: tuple(values) for code, values in imported_minimum_quantities(rows, codes).items()
        }

    return _minimum_import_cache.get((session.get_bind(), batch_id), build)


def _minimum_read(session, batch, component, system):
    from allin_core.minimum_change import (
        resolve_minimum_level,
        resolve_minimum_quantity,
    )
    from allin_persistence import ComponentMinimumQuantity, DerivedAnalysisMovement
    from allin_persistence.minimum_change import ComponentMinimumSettings

    from allin_api.routes.preventivos import _latest_calculation_run

    codes = _minimum_scope(session, batch, component, system)
    system = normalized(system) or next((i.effective_system for i in codes.values()), "")
    source_minima = _imported_minimum_map(session, batch.id)
    imported = {code: source_minima.get(code, ()) for code in codes}
    subject = _subject(session, component, system)
    config = session.get(ComponentMinimumSettings, subject.id) if subject else None
    variants = (
        list(
            session.scalars(
                select(ComponentVariant)
                .where(ComponentVariant.subject_id == subject.id)
                .order_by(ComponentVariant.name, ComponentVariant.id)
            )
        )
        if subject
        else []
    )
    variant_ids = {v.id for v in variants}
    assignments = {
        p.code: str(p.variant_id)
        for p in session.scalars(
            select(CompatibilityPolicy).where(CompatibilityPolicy.code.in_(codes))
        )
        if subject and p.subject_id == subject.id and p.variant_id in variant_ids
    }
    general = (
        float(config.default_quantity) if config and config.default_quantity is not None else None
    )
    variant_values = config.variant_quantities if config else {}
    overrides = {
        r.code: r
        for r in session.scalars(
            select(ComponentMinimumQuantity).where(ComponentMinimumQuantity.code.in_(codes))
        )
    }
    units = {code: set() for code in codes}
    run = _latest_calculation_run(session, batch.id)
    if run and codes:
        for code, unit in session.execute(
            select(DerivedAnalysisMovement.code, DerivedAnalysisMovement.unit)
            .where(
                DerivedAnalysisMovement.calculation_run_id
                == product_run_id(session, run.id, "analysis"),
                DerivedAnalysisMovement.component == normalized(component),
                DerivedAnalysisMovement.code.in_(codes),
            )
            .distinct()
        ):
            if unit:
                units[code].add(unit)
    result = []
    for code, item in codes.items():
        if not units[code]:
            units[code].update(u.unit for u in item.plan_usages if u.unit)
        row = overrides.get(code)
        values = imported[code]
        active = row is not None and row.is_active
        variant_id = assignments.get(code)
        inherited, inherited_source = resolve_minimum_quantity(
            general, variant_values.get(variant_id), imported=values
        )
        quantity, source = resolve_minimum_quantity(
            general, variant_values.get(variant_id), float(row.quantity) if active else None, values
        )
        result.append(
            {
                "code": code,
                "description": item.erp_name,
                "quantity": quantity,
                "imported_quantities": values,
                "units": sorted(units[code]),
                "source": source,
                "version": row.version if row else None,
                "variant_id": variant_id,
                "is_active": item.is_active,
                "inherited_quantity": inherited,
                "inherited_source": inherited_source,
            }
        )

    def level(selected, own_value):
        quantity, source = resolve_minimum_level(
            general, own_value, (imported[code] for code in selected)
        )
        return {
            "quantity": quantity,
            "source": source,
            "own": own_value is not None,
            "units": sorted({u for code in selected for u in units[code]}),
        }

    general_read = {**level(codes, None), "own": general is not None}
    return {
        "batch_key": batch.batch_key,
        "items": sorted(result, key=lambda r: r["code"]),
        "general": general_read,
        "settings_version": config.version if config else None,
        "variants": [
            {
                "id": str(v.id),
                "name": v.name,
                "version": v.version,
                **level(
                    [c for c in codes if assignments.get(c) == str(v.id)],
                    variant_values.get(str(v.id)),
                ),
            }
            for v in variants
        ],
    }


@router.get("/cantidades-minimas", response_model=MinimumChangeRead)
def minimum_quantities(component: str, session: DatabaseSession, system: str = ""):
    return _minimum_read(session, _latest_batch(session), component, system)


@router.put("/cantidades-minimas", response_model=MinimumChangeRead)
def save_minimum_quantity(payload: MinimumChangeWrite, session: DatabaseSession):
    from allin_persistence import ComponentMinimumQuantity

    actor, batch = _writer(session), _latest_batch(session)
    if payload.expected_batch_key != batch.batch_key:
        raise HTTPException(409, "El lote cambió. Actualiza antes de guardar.")
    codes = _minimum_scope(session, batch, payload.component, payload.system)
    if payload.scope != "code":
        return _save_inherited_minimum(session, actor, batch, payload)
    code = normalized(payload.code)
    if code not in codes:
        raise HTTPException(409, "El código cambió de componente o sistema. Actualiza la vista.")
    row = session.scalar(
        select(ComponentMinimumQuantity)
        .where(ComponentMinimumQuantity.code == code)
        .with_for_update()
    )
    try:
        check_version(row, payload.expected_version)
    except ValueError as exc:
        _error(exc)
    before = (
        {"quantity": float(row.quantity), "active": row.is_active, "version": row.version}
        if row
        else None
    )
    if row is None and payload.quantity is None:
        return _minimum_read(session, batch, payload.component, payload.system)
    if row is None:
        row = ComponentMinimumQuantity(code=code, quantity=payload.quantity, updated_by=actor.id)
        session.add(row)
    else:
        row.version += 1
        if payload.quantity is not None:
            row.quantity = payload.quantity
    row.is_active = payload.quantity is not None
    row.reason, row.updated_by, row.updated_at = payload.reason, actor.id, datetime.now(UTC)
    session.flush()
    audit(
        session,
        actor.id,
        "component_minimum_quantity",
        code,
        "minimum_quantity_updated" if row.is_active else "minimum_quantity_restored",
        before,
        {
            "code": code,
            "component": payload.component,
            "system": payload.system,
            "quantity": float(row.quantity),
            "active": row.is_active,
            "version": row.version,
        },
    )
    _enqueue(session, batch, actor, code, "component_minimum_quantity")
    session.commit()
    return _minimum_read(session, batch, payload.component, payload.system)


def _save_inherited_minimum(session, actor, batch, payload):
    from allin_persistence.minimum_change import ComponentMinimumSettings

    subject = _subject(session, payload.component, payload.system, True)
    config = session.scalar(
        select(ComponentMinimumSettings)
        .where(ComponentMinimumSettings.subject_id == subject.id)
        .with_for_update()
    )
    try:
        check_version(config, payload.expected_version)
        variant = None
        if payload.scope == "variant":
            variant = session.scalar(
                select(ComponentVariant)
                .where(
                    ComponentVariant.id == payload.variant_id,
                    ComponentVariant.subject_id == subject.id,
                )
                .with_for_update()
            )
            if not variant:
                raise HTTPException(
                    409, "La variante ya no pertenece al componente. Actualiza la vista."
                )
            check_version(variant, payload.variant_expected_version)
    except ValueError as exc:
        _error(exc)
    before = (
        {
            "default_quantity": float(config.default_quantity)
            if config.default_quantity is not None
            else None,
            "variant_quantities": config.variant_quantities,
            "version": config.version,
        }
        if config
        else None
    )
    if config is None and payload.quantity is None:
        return _minimum_read(session, batch, payload.component, payload.system)
    if config is None:
        config = ComponentMinimumSettings(subject_id=subject.id, updated_by=actor.id)
        session.add(config)
    else:
        config.version += 1
    if payload.scope == "component":
        config.default_quantity = payload.quantity
    else:
        values = dict(config.variant_quantities or {})
        if payload.quantity is None:
            values.pop(str(variant.id), None)
        else:
            values[str(variant.id)] = float(payload.quantity)
        config.variant_quantities = values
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
            "scope": payload.scope,
            "variant_id": str(variant.id) if variant else None,
            "quantity": float(payload.quantity) if payload.quantity is not None else None,
            "version": config.version,
            "reason": payload.reason,
        },
    )
    _enqueue(session, batch, actor, str(subject.id), "component_minimum_quantity")
    session.commit()
    return _minimum_read(session, batch, payload.component, payload.system)


@router.get("/salidas")
def recent_outputs(component: str, session: DatabaseSession):
    from allin_persistence import DerivedAnalysisMovement

    from allin_api.routes.preventivos import _latest_calculation_run

    batch = _latest_batch(session)
    run = _latest_calculation_run(session, batch.id)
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
    return {
        "items": [
            {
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
    return {
        "version": row.version if row else None,
        "keywords": row.keywords if row else [],
        "dismissed_codes": row.dismissed_codes if row else [],
        "default_alternatives": row.default_alternatives if row else [],
        "consumption_policy": row.consumption_policy if row else None,
        "default_frequency_km": float(row.default_frequency_km)
        if row and row.default_frequency_km is not None
        else None,
        "variant_frequencies": row.variant_frequencies if row else {},
        "code_frequencies": row.code_frequencies if row else {},
        "frequency_exceptions": row.frequency_exceptions if row else {},
        "family_frequencies": row.family_frequencies if row else {},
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


def _configuration(session, subject, actor, expected):
    row = session.get(ComponentWorkspaceSettings, subject.id)
    check_version(row, expected)
    if row is None:
        row = ComponentWorkspaceSettings(subject_id=subject.id, updated_by=actor.id)
        session.add(row)
        session.flush()
    return row


def _workspace_read(
    component: str,
    session: DatabaseSession,
    system: str = "",
    query: str = "",
    view: str = "suggested",
    offset: int = Query(default=0, ge=0),
    limit: int = 25,
    section: str = "all",
):
    batch = _latest_batch(session)
    groups, _ = _cached_component_snapshot(session, batch)
    group = next((g for g in groups if g.component == normalized(component)), None)
    if group is None:
        raise HTTPException(404, "Componente controlado no encontrado.")
    detail = _controlled_detail(session, batch, component) if section != "inbox" else None
    system = system or group.system or (group.systems[0] if len(group.systems) == 1 else "")
    subject = _subject(session, component, system)
    row = session.get(ComponentWorkspaceSettings, subject.id) if subject else None
    settings = settings_read(row)
    variants = (
        list(
            session.scalars(
                select(ComponentVariant).where(ComponentVariant.subject_id == subject.id)
            )
        )
        if subject
        else []
    )
    patterns = {"component": settings["keywords"]}
    patterns.update(
        {
            str(v.id): (
                session.get(VariantKeywords, v.id).patterns
                if session.get(VariantKeywords, v.id)
                else []
            )
            for v in variants
        }
    )
    items, counts = [], {"all": 0, "suggested": 0, "discarded": 0}
    if section != "configuration":
        _, catalog = _cached_component_snapshot(session, batch)
        candidates = [
            item
            for item in catalog
            if item.status == "unclassified" and not item.effective_component
        ]
        evidence = _erp_descriptions_for_codes(session, batch, {item.code for item in candidates})
        policies = {p.code: p.version for p in session.scalars(select(CompatibilityPolicy))}
        thin = []
        term = query.strip().casefold()
        for item in candidates:
            descriptions = [
                {"description": value.description, "source": "Salidas ERP"}
                for value in evidence.get(item.code, [])
            ]
            if item.erp_name:
                descriptions.append({"description": item.erp_name, "source": "Maestro/Plan"})
            if (
                term
                and term
                not in (
                    item.code + " " + " ".join(d["description"] for d in descriptions)
                ).casefold()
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
    legacy = uniform_frequency(
        [f.frequency_km if not f.conflicting else None for f in detail.frequencies]
    )
    if not detail.is_in_plan and detail.independent_policy:
        legacy = detail.independent_policy.default_frequency_km
    legacy_codes = {}
    for code in detail.codes:
        values = [u.frequency_km for u in code.item.plan_usages if "CAMBIO" in u.activity_types]
        fallback = uniform_frequency(values) if detail.is_in_plan else legacy
        if (
            detail.independent_policy
            and detail.independent_policy.vary_by_code
            and not detail.independent_policy.vary_by_family
        ):
            fallback = next(
                (
                    r.frequency_km
                    for r in detail.independent_policy.frequency_rules
                    if r.code == code.item.code
                ),
                fallback,
            )
        legacy_codes[code.item.code] = fallback
    frequency_results = {}
    assignments = {p.code: p for p in session.scalars(select(CompatibilityPolicy))}

    def frequency_result(key, code="", variant_id=None, fallback=legacy):
        value, origin = resolve_frequency(settings, code, variant_id, fallback)
        parent = (
            {**settings, "code_frequencies": {}}
            if code
            else {**settings, "variant_frequencies": {}}
        )
        inherited, inherited_origin = resolve_frequency(
            parent, "", variant_id if code else None, fallback
        )
        frequency_results[key] = {
            "km": value,
            "origin": origin,
            "inherited_km": inherited,
            "inherited_origin": inherited_origin,
        }

    frequency_result("component")
    for variant in variants:
        frequency_result(str(variant.id), variant_id=str(variant.id))
    for item in detail.codes:
        policy = assignments.get(item.item.code)
        variant_id = (
            str(policy.variant_id)
            if policy and subject and policy.subject_id == subject.id and policy.variant_id
            else None
        )
        frequency_result(item.item.code, item.item.code, variant_id, legacy_codes[item.item.code])
    return {
        "settings": settings,
        "frequency_results": frequency_results,
        "legacy_frequency_km": legacy,
        "legacy_code_frequencies": legacy_codes,
        "items": items[offset : offset + limit],
        "total": len(items),
        "counts": counts,
        "offset": offset,
        "limit": limit,
        "batch_key": batch.batch_key,
        "subject_id": str(subject.id) if subject else None,
        "publication": _publication(session, batch, "preventive_status")[1],
    }


@router.get("")
def workspace(
    component: str,
    session: DatabaseSession,
    system: str = "",
    query: str = "",
    view: str = "suggested",
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    return _workspace_read(component, session, system, query, view, offset, limit)


@router.get("/configuracion", response_model=WorkspaceConfigurationRead)
def workspace_configuration(component: str, session: DatabaseSession, system: str = ""):
    return _workspace_read(component, session, system, offset=0, section="configuration")


@router.get("/bandeja", response_model=WorkspaceInboxRead)
def workspace_inbox(
    component: str,
    session: DatabaseSession,
    system: str = "",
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
    validate_frequency_exceptions(rules, variant.alternatives)
    return rules


@router.post("/frecuencias/simular")
def preview_frequency(payload: FrequencyPreview, session: DatabaseSession):
    batch = _latest_batch(session)
    subject = _subject(session, payload.component, payload.system)
    variant = session.get(ComponentVariant, payload.variant_id)
    if not subject or not variant or variant.subject_id != subject.id or not variant.is_active:
        raise HTTPException(409, "La variante cambió. Actualiza el componente.")
    try:
        check_version(variant, payload.variant_expected_version)
        config = session.get(ComponentWorkspaceSettings, subject.id)
        check_version(config, payload.expected_version)
        policy = session.scalar(
            select(CompatibilityPolicy).where(CompatibilityPolicy.code == normalized(payload.code))
        )
        catalog = _minimum_scope(session, batch, payload.component, payload.system)
        if (
            not policy
            or policy.subject_id != subject.id
            or policy.variant_id != variant.id
            or normalized(payload.code) not in catalog
        ):
            raise ValueError("El código ya no pertenece a la variante.")
        workspace = _workspace_read(
            payload.component, session, payload.system, offset=0, limit=25, section="configuration"
        )
        settings = workspace["settings"]
        fallback = workspace["legacy_code_frequencies"].get(
            normalized(payload.code), workspace["legacy_frequency_km"]
        )
        settings["frequency_exceptions"] = {
            str(variant.id): _validated_exceptions(session, payload, variant)
        }
        rows = []
        for padron, profile in sorted(profiles(session, batch.id).items()):
            result = resolve_vehicle_frequency(
                settings, normalized(payload.code), variant.id, profile["fields"], fallback
            )
            rows.append({"padron": padron, **result})
        return {
            "items": rows[payload.offset : payload.offset + payload.limit],
            "total": len(rows),
            "offset": payload.offset,
            "limit": payload.limit,
            "batch_key": batch.batch_key,
            "version": settings["version"],
        }
    except ValueError as exc:
        _error(exc)


@router.patch("/configuracion")
def configure(payload: WorkspaceChange, session: DatabaseSession):
    actor, batch = _writer(session), _latest_batch(session)
    detail = _controlled_detail(session, batch, payload.component)
    if payload.system not in detail.group.systems:
        raise HTTPException(422, "Selecciona un sistema del componente.")
    try:
        subject = _subject(session, payload.component, payload.system, True)
        row = _configuration(session, subject, actor, payload.expected_version)
        before = settings_read(row) if payload.expected_version is not None else None
        if payload.action == "keywords":
            row.keywords = normalize_patterns(payload.patterns)
        elif payload.action == "dismiss":
            code = normalized(payload.code)
            codes = set(row.dismissed_codes)
            codes.add(code) if payload.dismissed else codes.discard(code)
            row.dismissed_codes = sorted(codes)
        elif payload.action == "compatibility":
            alternatives = [[c.model_dump() for c in branch] for branch in payload.alternatives]
            validate_conditions(session, alternatives)
            row.default_alternatives = alternatives
            subject.version += 1
            enqueue(session, batch.id, actor.id, "component_workspace", subject.id)
        elif payload.action == "frequency_exceptions":
            variant = session.get(ComponentVariant, payload.variant_id)
            if not variant or variant.subject_id != subject.id or not variant.is_active:
                raise ValueError("La variante no pertenece al componente.")
            check_version(variant, payload.variant_expected_version)
            rules = _validated_exceptions(session, payload, variant)
            values = dict(row.frequency_exceptions)
            if rules:
                values[str(variant.id)] = rules
            else:
                values.pop(str(variant.id), None)
            row.frequency_exceptions = values
            _enqueue(session, batch, actor, str(subject.id), "component_frequency")
        elif payload.action == "family_frequency":
            from allin_core.preventive_status import normalize_family

            families = {family: dict(values) for family, values in row.family_frequencies.items()}
            family = normalize_family(payload.family)
            codes = list(dict.fromkeys(payload.codes or [payload.code]))
            if family not in families or any(code not in families[family] for code in codes):
                raise ValueError("La excepción ya no existe. Actualiza la vista.")
            for code in codes:
                if payload.inherit:
                    families[family].pop(code)
                else:
                    families[family][code] = payload.frequency_km
            if not families[family]:
                families.pop(family)
            row.family_frequencies = families
            _enqueue(session, batch, actor, str(subject.id), "component_frequency")
        elif payload.action == "frequency":
            value = payload.frequency_km
            if payload.scope == "component":
                row.default_frequency_km = Decimal(str(value)) if value is not None else None
            elif payload.scope == "variant":
                variant = session.get(ComponentVariant, payload.variant_id)
                if not variant or variant.subject_id != subject.id:
                    raise ValueError("La variante no pertenece al componente.")
                check_version(variant, payload.variant_expected_version)
                rules = dict(row.variant_frequencies)
                if value is None:
                    rules.pop(str(variant.id), None)
                else:
                    rules[str(variant.id)] = value
                row.variant_frequencies = rules
            else:
                code = normalized(payload.code)
                if code not in detail.group.codes:
                    raise ValueError("El código no pertenece al componente.")
                rules = dict(row.code_frequencies)
                if value is None:
                    rules.pop(code, None)
                else:
                    rules[code] = value
                row.code_frequencies = rules
            _enqueue(session, batch, actor, str(subject.id), "component_frequency")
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
        session.commit()
        return result
    except ValueError as exc:
        _error(exc)


@router.post("/mover")
def move(payload: WorkspaceMove, session: DatabaseSession):
    actor, batch = _writer(session), _latest_batch(session)
    policy = session.scalar(
        select(CompatibilityPolicy).where(CompatibilityPolicy.code == normalized(payload.code))
    )
    variant = session.get(ComponentVariant, payload.variant_id) if payload.variant_id else None
    if payload.variant_id and variant is None:
        raise HTTPException(404, "La variante no existe. Actualiza el componente.")
    # Moving a reference never overwrites a genuine code-specific declaration.
    own = policy.alternatives if policy and not policy.inherit_variant else []
    try:
        value = save_policy(
            session,
            batch,
            actor,
            {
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
            },
        )
    except ValueError as exc:
        _error(exc)
    enqueue(session, batch.id, actor.id, "compatibility", value["id"])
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
    from allin_persistence.minimum_change import ComponentMinimumSettings

    minimums = session.scalar(
        select(ComponentMinimumSettings)
        .where(ComponentMinimumSettings.subject_id == subject.id)
        .with_for_update()
    )
    if minimums and str(identity) in minimums.variant_quantities:
        values = dict(minimums.variant_quantities)
        removed_minimum = values.pop(str(identity))
        before["minimum_quantity"] = removed_minimum
        minimums.variant_quantities = values
        minimums.version += 1
        minimums.updated_by, minimums.updated_at = actor.id, datetime.now(UTC)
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


@router.put("/consumo")
def consumption(payload: WorkspaceConsumption, session: DatabaseSession):
    actor, batch = _writer(session), _latest_batch(session)
    detail = _controlled_detail(session, batch, payload.component)
    if {p.family: p.version for p in detail.output_quota_policies} != payload.expected_versions:
        raise HTTPException(409, "El control cambió. Vuelve a abrir Consumo antes de guardar.")
    system = detail.group.system or (
        detail.group.systems[0] if len(detail.group.systems) == 1 else ""
    )
    if not system:
        raise HTTPException(422, "Define el sistema del componente antes de guardar.")
    from allin_persistence import RepeatedOutputQuotaPolicy

    if payload.policy_type == "pieces":
        for row in session.scalars(
            select(RepeatedOutputQuotaPolicy).where(
                RepeatedOutputQuotaPolicy.component == detail.group.component,
                RepeatedOutputQuotaPolicy.is_active.is_(True),
            )
        ):
            _deactivate_output_quota_record(session, actor, row, "Usar criterio estándar de piezas")
    else:
        if not payload.unit.strip() or (
            payload.policy_type == "installed_units" and payload.quota_quantity is None
        ):
            raise HTTPException(422, "Completa la unidad y la cantidad instalada.")
        if not detail.available_families:
            raise HTTPException(422, "No hay familias de flota disponibles para el control.")
        for family in detail.available_families:
            _set_output_quota_record(
                session,
                actor,
                current_component=detail.group.component,
                component=detail.group.component,
                family=family,
                policy_type=payload.policy_type,
                unit=payload.unit,
                quota_quantity=payload.quota_quantity
                if payload.policy_type == "installed_units"
                else None,
                window_km=payload.window_km,
                tolerance_percent=payload.tolerance_percent
                if payload.policy_type == "liquid"
                else 0,
                minimum_samples=payload.minimum_samples,
                reason="Control del componente",
                expected_version=payload.expected_versions.get(family),
            )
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
    _enqueue(session, batch, actor, detail.group.component, "component_consumption")
    session.commit()
    return _controlled_detail(session, batch, detail.group.component)
