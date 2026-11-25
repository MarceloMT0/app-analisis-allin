"""Database adapters for the shared compatibility evaluator."""

from datetime import UTC, datetime
from uuid import UUID

from allin_core.compatibility import (
    ATTRIBUTES,
    normalized,
    oil_grade,
    resolve_variant,
    source_profile,
)
from allin_core.component_management import ComponentClassificationOverride as Classification
from allin_core.component_management import build_component_catalog
from sqlalchemy import func, or_, select

from allin_persistence import (
    AuditEvent,
    CompatibilityPolicy,
    CompatibilitySubject,
    ComponentClassificationOverride,
    ComponentVariant,
    ImportBatch,
    ImportedSourceRow,
    ImportedVehicle,
    TechnicalAlias,
    TechnicalValue,
    VariantKeywords,
    VehicleTechnicalCorrection,
)
from allin_persistence.code_activity import inactive_codes
from allin_persistence.component_catalog import observed_erp_codes, plan_source_rows


def json_safe(value):
    import json

    return json.loads(json.dumps(value, default=str, ensure_ascii=False))


def audit(session, actor_id, kind, identity, action, before, after):
    session.add(
        AuditEvent(
            actor_id=actor_id,
            entity_type=kind,
            entity_id=str(identity),
            action=action,
            previous_values=json_safe(before) if before else None,
            new_values=json_safe(after),
        )
    )


def enqueue(session, batch_id, actor_id, kind="compatibility", identity="current"):
    from allin_persistence.job_queue import enqueue_job

    if kind in {"technical_catalog", "vehicle_technical"}:
        from allin_persistence import ComponentWorkspaceSettings

        if any(
            row.frequency_exceptions for row in session.scalars(select(ComponentWorkspaceSettings))
        ):
            enqueue_job(
                session, batch_id, actor_id, "preventive_status", "technical_frequency", identity
            )
    return enqueue_job(
        session,
        batch_id,
        actor_id,
        "component_compatibility",
        kind,
        identity,
        pinned=kind in {"import_batch", "excel_import"},
    )


def catalog_maps(session):
    values = {
        str(row.id): {"id": str(row.id), "attribute": row.attribute, "label": row.label}
        for row in session.scalars(select(TechnicalValue))
    }
    aliases = {
        (row.attribute, row.label): str(row.value_id)
        for row in session.scalars(select(TechnicalAlias))
    }

    def resolve(identity, visited=()):
        if identity in visited:
            raise ValueError("Los alias técnicos forman un ciclo.")
        value = values[identity]
        target = aliases.get((value["attribute"], value["label"]))
        return resolve(target, (*visited, identity)) if target and target != identity else value

    lookup = {(row["attribute"], row["label"]): resolve(row["id"]) for row in values.values()}
    for (attribute, label), target in aliases.items():
        if target in values and values[target]["attribute"] == attribute:
            lookup[(attribute, label)] = resolve(target)
    return values, lookup


def source_rows(session, batch_id):
    raw = {
        normalized(row.get("PADRON")): row
        for row in session.scalars(
            select(ImportedSourceRow.payload).where(
                ImportedSourceRow.batch_id == batch_id, ImportedSourceRow.source_alias == "Flota"
            )
        )
    }
    # Small synthetic batches and older sources can lack optional Flota payloads.
    for row in session.scalars(select(ImportedVehicle).where(ImportedVehicle.batch_id == batch_id)):
        raw.setdefault(
            row.padron,
            {
                "PADRON": row.padron,
                "PLACA": row.plate,
                "FAMILIA_BUS": row.family,
                "COMBUSTIBLE": row.fuel,
                "MARCA_UNIDAD": row.brand,
            },
        )
    return raw


def ensure_values(session, rows):
    _, lookup = catalog_maps(session)
    for row in rows.values():
        for attribute, (_, column) in ATTRIBUTES.items():
            label = normalized(row.get(column))
            if label and (attribute, label) not in lookup:
                entry = TechnicalValue(attribute=attribute, label=label)
                session.add(entry)
                session.flush()
                lookup[(attribute, label)] = {"id": str(entry.id), "label": label}


def profiles(session, batch_id, *, initialize=False, maps=None):
    rows = source_rows(session, batch_id)
    if initialize:
        ensure_values(session, rows)
    values, lookup = catalog_maps(session) if initialize or maps is None else maps
    corrections = {}
    for row in session.scalars(select(VehicleTechnicalCorrection)):
        value = values.get(str(row.value_id))
        if value:
            value = lookup[(value["attribute"], value["label"])]
        corrections.setdefault(row.padron, {})[row.attribute] = {
            "id": str(row.id),
            "value_id": value["id"] if value else None,
            "label": value["label"] if value else None,
            "state": row.state,
            "version": row.version,
            "active": row.is_active,
            "reason": row.reason,
            "known_since": str(row.known_since),
            "updated_at": str(row.updated_at),
            "actor_id": str(row.updated_by),
        }
    return {
        padron: {
            "padron": padron,
            "plate": row.get("PLACA"),
            "fields": source_profile(row, lookup, corrections.get(padron, {})),
        }
        for padron, row in rows.items()
    }


def effective_catalog(session, batch_id):
    from allin_persistence.component_plan import effective_plan_rows

    rows = {
        alias: plan_source_rows(session, batch_id, alias)
        for alias in ("Maestro", "PlanComponentes")
    }
    corrections = [
        Classification(
            code=row.code,
            component=row.component,
            system=row.system,
            equivalent_codes=tuple(row.equivalent_codes),
            version=row.version,
        )
        for row in session.scalars(
            select(ComponentClassificationOverride).where(
                ComponentClassificationOverride.is_active.is_(True)
            )
        )
    ]
    return {
        item.code: item
        for item in build_component_catalog(
            effective_plan_rows(session, rows["PlanComponentes"], rows["Maestro"], corrections),
            rows["Maestro"],
            corrections,
            observed_codes=observed_erp_codes(session, batch_id),
        )
    }


def variant_read(variant, subject, keywords=None):
    return {
        "id": str(variant.id),
        "subject_id": str(subject.id),
        "component": subject.component,
        "system": subject.system,
        "name": variant.name,
        "alternatives": variant.alternatives,
        "exclusions": subject.exclusions,
        "active": variant.is_active,
        "version": variant.version,
        "subject_version": subject.version,
        "updated_at": str(variant.updated_at),
        "keywords": keywords.patterns if keywords else [],
        "keyword_version": keywords.version if keywords else None,
    }


def policy_read(policy, subject, variant=None):
    return resolve_variant(
        {
            "id": str(policy.id),
            "subject_id": str(subject.id),
            "code": policy.code,
            "variant_id": str(policy.variant_id) if policy.variant_id else None,
            "inherit_variant": policy.inherit_variant,
            "own_active": policy.is_active,
            "component": subject.component,
            "system": subject.system,
            "alternatives": policy.alternatives,
            "exclusions": subject.exclusions,
            "active": policy.is_active,
            "version": policy.version,
            "subject_version": subject.version,
            "reason": policy.reason,
            "evidence": policy.evidence,
            "updated_at": str(policy.updated_at),
        },
        variant_read(variant, subject) if variant else None,
    )


def _selected_policies(session, subject_ids, codes, scoped):
    query = select(CompatibilityPolicy).order_by(CompatibilityPolicy.code)
    if scoped:
        if not subject_ids and not codes:
            return []
        query = query.where(
            or_(
                CompatibilityPolicy.subject_id.in_(subject_ids),
                CompatibilityPolicy.code.in_(codes or ()),
            )
        )
    return list(session.scalars(query))


def _default_rule_settings(session, subject_ids):
    from allin_persistence import ComponentWorkspaceSettings

    query = select(ComponentWorkspaceSettings)
    if subject_ids is not None:
        query = query.where(ComponentWorkspaceSettings.subject_id.in_(subject_ids))
    return {row.subject_id: row for row in session.scalars(query) if row.default_alternatives}


def _explicit_declarations(session, policies, subjects, settings):
    variant_ids = {row.variant_id for row in policies if row.variant_id}
    variants = {}
    if variant_ids:
        variants = {
            row.id: row
            for row in session.scalars(
                select(ComponentVariant).where(ComponentVariant.id.in_(variant_ids))
            )
        }
    result = []
    for row in policies:
        policy = policy_read(row, subjects[row.subject_id], variants.get(row.variant_id))
        config = settings.get(row.subject_id)
        if config is not None:
            policy["component_alternatives"] = config.default_alternatives
            if not policy.get("variant_id") and not policy["alternatives"]:
                policy["alternatives"] = config.default_alternatives
                policy["inherited_component"] = True
                policy["component_rule_version"] = config.version
        result.append(policy)
    return result


def _declaration_catalog(session, batch_id, catalog):
    if catalog is not None:
        return catalog
    if batch_id is None:
        batch_id = session.scalar(
            select(ImportBatch.id)
            .where(ImportBatch.status == "published")
            .order_by(ImportBatch.published_at.desc())
            .limit(1)
        )
    return effective_catalog(session, batch_id) if batch_id else {}


def _inherit_default_declarations(session, batch_id, catalog, result, subjects, settings):
    if not settings:
        return
    existing = {row["code"] for row in result}
    by_target = {(s.component, s.system): s for s in subjects.values() if s.id in settings}
    for code, item in _declaration_catalog(session, batch_id, catalog).items():
        subject = by_target.get(
            (normalized(item.effective_component), normalized(item.effective_system))
        )
        if code in existing or not subject:
            continue
        config = settings[subject.id]
        result.append(
            {
                "id": str(subject.id),
                "subject_id": str(subject.id),
                "code": code,
                "component": subject.component,
                "system": subject.system,
                "alternatives": config.default_alternatives,
                "exclusions": subject.exclusions,
                "active": True,
                "version": 0,
                "subject_version": subject.version,
                "reason": "Compatibilidad del componente",
                "evidence": {},
                "updated_at": str(config.updated_at),
                "inherited_component": True,
                "component_alternatives": config.default_alternatives,
                "component_rule_version": config.version,
            }
        )


def _validate_declarations(session, result, maps=None):
    if not result:
        return
    maps = maps if maps is not None else catalog_maps(session)
    for policy in result:
        # JSON columns must not be mutated while resolving aliases for a snapshot.
        policy["alternatives"] = json_safe(policy["alternatives"])
        policy["exclusions"] = json_safe(policy["exclusions"])
        validate_conditions(session, policy["alternatives"], maps)
        validate_conditions(session, policy["exclusions"], maps)


def declarations(session, batch_id=None, catalog=None, *, subject_ids=None, codes=None, maps=None):
    """Resolve declarations, optionally loading only a reader's relevant subjects/codes.

    Codes are ORed with subjects so a reassigned product retains its old declaration
    for review. Unscoped worker and operation calls keep the full contract.
    """
    scoped = subject_ids is not None or codes is not None
    requested = set(subject_ids or ())
    policies = _selected_policies(session, requested, codes, scoped)
    policy_subject_ids = {row.subject_id for row in policies}
    relevant = requested | policy_subject_ids
    if scoped and not relevant:
        return []
    settings = _default_rule_settings(session, relevant if scoped else None)
    if not policies and not settings:
        return []
    subjects = {
        row.id: row
        for row in session.scalars(
            select(CompatibilitySubject).where(
                CompatibilitySubject.id.in_(policy_subject_ids | settings.keys())
            )
        )
    }
    result = _explicit_declarations(session, policies, subjects, settings)
    _inherit_default_declarations(session, batch_id, catalog, result, subjects, settings)
    _validate_declarations(session, result, maps)
    return result


def validate_conditions(session, branches, maps=None):
    values, lookup = maps if maps is not None else catalog_maps(session)
    for branch in branches:
        for condition in branch:
            attr = condition["attribute"]
            if attr == "padron":
                if any(not normalized(value) for value in condition["values"]):
                    raise ValueError("El padrón no puede estar vacío.")
                condition["values"] = [normalized(value) for value in condition["values"]]
            elif attr not in ATTRIBUTES or any(
                key not in values or values[key]["attribute"] != attr for key in condition["values"]
            ):
                raise ValueError("La condición contiene un atributo o valor de catálogo inválido.")
            else:
                condition["values"] = list(
                    dict.fromkeys(
                        lookup[(values[key]["attribute"], values[key]["label"])]["id"]
                        for key in condition["values"]
                    )
                )


def check_version(row, expected):
    if (row.version if row else None) != expected:
        raise ValueError("La versión cambió. Actualiza el formulario antes de guardar.")


def _require_policy_scope(session, batch, data, catalog):
    code = normalized(data["code"])
    item = (catalog if catalog is not None else effective_catalog(session, batch.id)).get(code)
    component, system = normalized(data["component"]), normalized(data["system"])
    if not component or not system:
        raise ValueError("Selecciona un componente y sistema clasificados.")
    if not item or (normalized(item.effective_component), normalized(item.effective_system)) != (
        component,
        system,
    ):
        raise ValueError("El código no pertenece al componente y sistema seleccionados.")
    return code, component, system


def _validate_compatibility_conditions(session, alternatives, exclusions):
    if not alternatives and not exclusions:
        return
    maps = catalog_maps(session)
    validate_conditions(session, alternatives, maps)
    if exclusions is not None:
        validate_conditions(session, exclusions, maps)


def _locked_subject(session, component, system):
    return session.scalar(
        select(CompatibilitySubject)
        .where(CompatibilitySubject.component == component, CompatibilitySubject.system == system)
        .with_for_update()
    )


def _save_subject_exclusions(
    session, actor_id, subject, exclusions, expected_version, *, audit_component=False
):
    if exclusions is None or exclusions == subject.exclusions:
        return
    check_version(subject, expected_version)
    before = {"exclusions": subject.exclusions, "version": subject.version}
    subject.exclusions = exclusions
    subject.version += 1
    after = {"exclusions": exclusions, "version": subject.version}
    if audit_component:
        after["component"] = subject.component
    audit(session, actor_id, "compatibility", subject.id, "exclusions_updated", before, after)


def _policy_subject(session, actor_id, subject, component, system, data):
    exclusions = data.get("exclusions")
    expected_version = data.get("subject_expected_version")
    if subject is None:
        if expected_version is not None:
            raise ValueError("La versión del componente cambió.")
        subject = CompatibilitySubject(
            component=component, system=system, exclusions=exclusions or []
        )
        session.add(subject)
        session.flush()
    else:
        _save_subject_exclusions(
            session,
            actor_id,
            subject,
            exclusions,
            expected_version,
            audit_component=True,
        )
    return subject


def _policy_variant(session, subject, data):
    identity = data.get("variant_id")
    if not identity:
        if data.get("inherit_variant"):
            raise ValueError("Selecciona una variante para usar su compatibilidad.")
        return None
    variant = session.get(ComponentVariant, UUID(str(identity)))
    if variant is None:
        raise ValueError("La variante no existe.")
    if variant.subject_id != subject.id:
        raise ValueError("La variante pertenece a otro componente o sistema.")
    if data.get("inherit_variant"):
        check_version(variant, data.get("variant_expected_version"))
    return variant


def _previous_policy(session, policy):
    if policy is None:
        return None
    return policy_read(
        policy,
        session.get(CompatibilitySubject, policy.subject_id),
        session.get(ComponentVariant, policy.variant_id) if policy.variant_id else None,
    )


def _persist_policy(session, actor, data, code, subject, policy, variant):
    before = _previous_policy(session, policy)
    if policy is None:
        policy = CompatibilityPolicy(
            code=code, subject_id=subject.id, updated_by=actor.id, reason=data.get("reason", "")
        )
        session.add(policy)
    else:
        policy.version += 1
    policy.subject_id = subject.id
    policy.variant_id = variant.id if variant else None
    policy.inherit_variant = data.get("inherit_variant", False)
    # Preserve the previous own declaration while inheriting. It remains audited.
    if not policy.inherit_variant:
        policy.alternatives = data["alternatives"]
    policy.is_active = data.get("active", True)
    policy.reason = data.get("reason", "")
    policy.updated_by = actor.id
    policy.updated_at = datetime.now(UTC)
    if data.get("evidence") is not None:
        policy.evidence = data["evidence"]
    session.flush()
    after = policy_read(policy, subject, variant)
    audit(session, actor.id, "compatibility", policy.id, "compatibility_saved", before, after)
    return after


def _locked_policy(session, code):
    return session.scalar(
        select(CompatibilityPolicy)
        .where(CompatibilityPolicy.code == code)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def save_policy(session, batch, actor, data, policy_id=None, catalog=None):
    """Called inside one transaction/actor lock, including bulk seeds."""
    code, component, system = _require_policy_scope(session, batch, data, catalog)
    _validate_compatibility_conditions(session, data["alternatives"], data.get("exclusions"))
    subject = _locked_subject(session, component, system)
    subject = _policy_subject(session, actor.id, subject, component, system, data)
    policy = _locked_policy(session, code)
    if policy_id and (not policy or policy.id != UUID(str(policy_id))):
        raise ValueError("La política no corresponde al código seleccionado.")
    check_version(policy, data.get("expected_version"))
    variant = _policy_variant(session, subject, data)
    return _persist_policy(session, actor, data, code, subject, policy, variant)


def _locked_assignment_variant(session, subject, data):
    identity = data.get("variant_id")
    if not identity:
        return None
    variant = session.scalar(
        select(ComponentVariant)
        .where(ComponentVariant.id == UUID(str(identity)))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not variant or not variant.is_active or variant.subject_id != subject.id:
        raise ValueError("La variante ya no está disponible para este componente y sistema.")
    check_version(variant, data.get("variant_expected_version"))
    return variant


def assign_existing_code_variant(session, batch, actor, data):
    """Move a classified code using the existing policy contract in the caller transaction."""
    subject = _locked_subject(session, normalized(data["component"]), normalized(data["system"]))
    if not subject:
        raise ValueError("El componente o sistema de la variante cambió. Actualiza el formulario.")
    variant = _locked_assignment_variant(session, subject, data)
    policy = _locked_policy(session, normalized(data["code"]))
    own = policy.alternatives if policy and not policy.inherit_variant else []
    assignment = {
        **data,
        "alternatives": own,
        "inherit_variant": bool(variant and not own),
        "active": policy.is_active if policy else True,
    }
    code, component, system = _require_policy_scope(session, batch, assignment, None)
    _validate_compatibility_conditions(session, own, assignment.get("exclusions"))
    subject = _policy_subject(session, actor.id, subject, component, system, assignment)
    check_version(policy, assignment.get("expected_version"))
    return _persist_policy(session, actor, assignment, code, subject, policy, variant)


def _require_variant_scope(session, batch, data, assignments):
    component, system = normalized(data["component"]), normalized(data["system"])
    catalog = effective_catalog(session, batch.id)
    if {normalized(a["code"]) for a in assignments} & inactive_codes(session):
        raise ValueError(
            "Un código inactivo no puede asignarse a una variante. Reactívalo primero."
        )
    if not any(
        (normalized(item.effective_component), normalized(item.effective_system))
        == (component, system)
        for item in catalog.values()
    ):
        raise ValueError("Selecciona un componente y sistema clasificados.")
    return component, system, catalog


def _resolve_variant(session, subject, data, identity):
    variant = None
    if identity:
        variant = session.get(ComponentVariant, identity)
        if variant is None or variant.subject_id != subject.id:
            raise ValueError("La variante no pertenece al componente.")
    check_version(variant, data.get("expected_version"))
    name = normalized(data["name"])
    if not name:
        raise ValueError("Escribe un nombre para la variante.")
    duplicate = session.scalar(
        select(ComponentVariant).where(
            ComponentVariant.subject_id == subject.id, ComponentVariant.name == name
        )
    )
    if duplicate and (not variant or duplicate.id != variant.id):
        raise ValueError("Ya existe una variante con ese nombre.")
    return variant, name


def save_variant(session, batch, actor, data, identity=None):
    assignments = data.get("assignments", [])
    component, system, catalog = _require_variant_scope(session, batch, data, assignments)
    exclusions = data.get("exclusions")
    _validate_compatibility_conditions(session, data["alternatives"], exclusions)
    subject = _locked_subject(session, component, system)
    if subject is None:
        check_version(None, data.get("subject_expected_version"))
        subject = CompatibilitySubject(
            component=component, system=system, exclusions=exclusions or []
        )
        session.add(subject)
        session.flush()
    variant, name = _resolve_variant(session, subject, data, identity)
    before = (
        variant_read(variant, subject, session.get(VariantKeywords, variant.id))
        if variant
        else None
    )
    _save_subject_exclusions(
        session, actor.id, subject, exclusions, data.get("subject_expected_version")
    )
    if variant is None:
        variant = ComponentVariant(subject_id=subject.id, updated_by=actor.id)
        session.add(variant)
    else:
        variant.version += 1
    variant.name, variant.alternatives = name, data["alternatives"]
    variant.is_active, variant.updated_by = data.get("active", True), actor.id
    variant.updated_at = datetime.now(UTC)
    session.flush()
    result = variant_read(variant, subject, session.get(VariantKeywords, variant.id))
    audit(
        session,
        actor.id,
        "compatibility",
        variant.id,
        "variant_saved",
        before,
        {**result, "reason": data.get("reason", "")},
    )
    for assignment in assignments:
        save_policy(
            session,
            batch,
            actor,
            {
                "component": component,
                "system": system,
                "code": assignment["code"],
                "alternatives": [],
                "expected_version": assignment.get("expected_version"),
                "variant_id": str(variant.id),
                "inherit_variant": True,
                "variant_expected_version": variant.version,
                "reason": data.get("reason", ""),
            },
            catalog=catalog,
        )
    return result


def _oil_descriptions(session, batch_id, codes):
    from allin_persistence.erp_summary import raw_descriptions

    prepared = raw_descriptions(session, batch_id, codes)
    if prepared is not None:
        return prepared
    code_column = func.upper(func.trim(ImportedSourceRow.payload["Codigo Producto"].as_string()))
    description = ImportedSourceRow.payload["Descripcion"].as_string()
    descriptions = {}
    for code, label in session.execute(
        select(code_column, description)
        .where(
            ImportedSourceRow.batch_id == batch_id,
            ImportedSourceRow.source_alias == "Salidas",
            code_column.in_(codes),
        )
        .distinct()
    ):
        if label:
            descriptions.setdefault(code, []).append(label)
    return descriptions


def _oil_proposal(code, labels, evidence):
    changed = evidence is not None and evidence.get("descriptions") != labels
    if evidence is not None and not changed:
        return None
    grade = oil_grade(labels)
    return {
        "code": code,
        "grade": grade,
        "descriptions": labels,
        "existing_policy": evidence is not None,
        "description_changed": changed,
        "reason": "Revisar viscosidad"
        if grade is None
        else "Propuesta pendiente; no modifica la declaración vigente",
    }


def oil_proposals(session, batch_id, catalog=None):
    """Review only: future description changes never overwrite approved rules."""
    catalog = effective_catalog(session, batch_id) if catalog is None else catalog
    oils = {
        code: item
        for code, item in catalog.items()
        if normalized(item.effective_component) == "ACEITE MOTOR"
        and normalized(item.effective_system) == "MOTOR"
    }
    if not oils:
        return []
    descriptions = _oil_descriptions(session, batch_id, oils)
    policies = {
        code: evidence
        for code, evidence in session.execute(
            select(CompatibilityPolicy.code, CompatibilityPolicy.evidence).where(
                CompatibilityPolicy.code.in_(oils)
            )
        )
    }
    proposals = []
    for code, item in oils.items():
        labels = sorted(set(descriptions.get(code) or [item.erp_name]))
        proposal = _oil_proposal(code, labels, policies.get(code))
        if proposal is not None:
            proposals.append(proposal)
    return proposals
