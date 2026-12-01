from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict
from decimal import Decimal
from threading import Lock
from typing import Annotated, Literal
from uuid import UUID

from allin_contracts import (
    ComponentCatalogItemRead,
    ComponentCorrectionWrite,
    ComponentDetailRead,
    ComponentFrequencyRead,
    ComponentHistoryRead,
    ComponentPanelRead,
    ComponentUndoWrite,
    ControlledComponentCodeRead,
    ControlledComponentCorrectionWrite,
    ControlledComponentDetailRead,
    ControlledComponentFamilyFrequencyRead,
    ControlledComponentGroupRead,
    ControlledComponentPanelRead,
    ErpDescriptionEvidenceRead,
    FamilyPlanPanelRead,
    FamilyPlanSequenceStepRead,
    IndependentComponentPolicyRead,
    PlanCodeSubstitutionRead,
    PlanCodeSubstitutionWrite,
    PlanSequenceIntervalRestoreWrite,
    PlanSequenceIntervalWrite,
    RepeatedOutputQuotaPolicyRead,
)
from allin_contracts.components import (
    CodeVariantOptionRead,
    CodeVariantOptionsRead,
    ComponentCodeStateWrite,
    ControlledComponentDetachCodesWrite,
)
from allin_core import (
    ComponentCatalogItem,
    ComponentCodeFamilies,
    ComponentOverrideConflict,
    IndependentFrequencyRule,
    build_component_catalog,
    build_controlled_component_groups,
    build_family_plan_component_activities,
    build_family_plan_structures,
    normalize_independent_component_policy,
    summarize_erp_descriptions,
)
from allin_core import (
    ComponentClassificationOverride as CoreClassification,
)
from allin_core import ComponentFrequencyOverride as CoreFrequency
from allin_core import (
    IndependentComponentPolicy as CoreIndependentPolicy,
)
from allin_core import (
    PlanSequenceOverride as CoreSequenceOverride,
)
from allin_core.component_management import (
    apply_code_activity,
    has_catalog_observations,
    normalized_code,
    normalized_component,
    resolve_classification_system,
)
from allin_core.identifiers import normalize_maintenance_type
from allin_core.maintenance_package import PlanSourceRow
from allin_core.preventive_status import normalize_family
from allin_core.text_search import text_search
from allin_persistence import (
    Actor,
    AuditEvent,
    CompatibilityPolicy,
    CompatibilitySubject,
    ComponentClassificationOverride,
    ComponentCodeState,
    ComponentFrequencyOverride,
    ComponentVariant,
    ImportBatch,
    ImportedSourceRow,
    ImportedVehicle,
    IndependentComponentPolicy,
    PlanCodeSubstitution,
    PlanSequenceIntervalOverride,
    RepeatedOutputQuotaPolicy,
)
from allin_persistence.code_activity import activity_states, inactive_codes
from allin_persistence.component_catalog import (
    independent_policy_snapshot as _independent_policy_snapshot,
)
from allin_persistence.component_catalog import observed_erp_codes
from allin_persistence.component_catalog import plan_source_rows as _rows
from allin_persistence.publications import latest_batch
from allin_persistence.text_search import search_condition
from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from allin_api.database import get_session
from allin_api.routes.preventivos import _ensure_actor

router = APIRouter(prefix="/preventivos/componentes", tags=["componentes"])
DatabaseSession = Annotated[Session, Depends(get_session)]

STATUS_OPTIONS = [
    {"value": "pending", "label": "Pendiente"},
    {"value": "conflict", "label": "Conflicto"},
    {"value": "unclassified", "label": "Sin clasificar"},
    {"value": "corrected", "label": "Corregido"},
    {"value": "correct", "label": "Correcto"},
]

# The grouped catalog is expensive to rebuild and identical across searches. A new
# published batch or audit event changes this key, including changes made by the worker.
_group_list_lock = Lock()
_group_build_locks = {}
_group_list_cache: (
    tuple[
        tuple[UUID, int],
        tuple[ControlledComponentGroupRead, ...],
        tuple[ComponentCatalogItemRead, ...],
    ]
    | None
) = None


def _latest_batch(session: Session) -> ImportBatch:
    batch = latest_batch(session)
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Todavía no existe un lote de fuentes publicado.",
        )
    return batch


def _active_rules(
    session: Session,
) -> tuple[
    list[CoreClassification],
    list[CoreFrequency],
    dict[str, ComponentClassificationOverride],
]:
    classifications = list(
        session.scalars(
            select(ComponentClassificationOverride)
            .where(ComponentClassificationOverride.is_active.is_(True))
            .order_by(ComponentClassificationOverride.code)
        )
    )
    frequencies = list(
        session.scalars(
            select(ComponentFrequencyOverride)
            .where(ComponentFrequencyOverride.is_active.is_(True))
            .order_by(ComponentFrequencyOverride.component, ComponentFrequencyOverride.family)
        )
    )
    return (
        [
            CoreClassification(
                code=row.code,
                component=row.component,
                system=row.system,
                equivalent_codes=tuple(row.equivalent_codes),
                version=row.version,
            )
            for row in classifications
        ],
        [
            CoreFrequency(
                component=row.component,
                family=row.family,
                frequency_km=float(row.frequency_km),
                version=row.version,
            )
            for row in frequencies
        ],
        {target: row for row in classifications for target in (row.code, *row.equivalent_codes)},
    )


def _active_sequence_overrides(session: Session) -> tuple[CoreSequenceOverride, ...]:
    rows = session.scalars(
        select(PlanSequenceIntervalOverride)
        .where(PlanSequenceIntervalOverride.is_active.is_(True))
        .order_by(
            PlanSequenceIntervalOverride.family,
            PlanSequenceIntervalOverride.current_maintenance,
        )
    )
    return tuple(
        CoreSequenceOverride(
            family=row.family,
            current_maintenance=row.current_maintenance,
            next_maintenance=row.next_maintenance,
            interval_km=float(row.interval_km),
            version=row.version,
        )
        for row in rows
    )


def _catalog(session: Session, batch: ImportBatch):
    from allin_persistence.component_plan import effective_plan_rows
    from allin_persistence.revisions import revision_key

    from allin_api.component_configuration import DOMAINS, current_configurations

    revision = revision_key(session, DOMAINS)
    classifications, frequencies, records = _active_rules(session)
    try:
        master_rows = _rows(session, batch.id, "Maestro")
        plan_rows = effective_plan_rows(
            session, _rows(session, batch.id, "PlanComponentes"), master_rows, classifications
        )
        items = build_component_catalog(
            plan_rows,
            master_rows,
            classifications,
            frequencies,
            require_current_frequencies=True,
            observed_codes=observed_erp_codes(session, batch.id),
        )
    except ComponentOverrideConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    counts = {
        normalize_family(family): count
        for family, count in session.execute(
            select(ImportedVehicle.family, func.count())
            .where(ImportedVehicle.batch_id == batch.id)
            .group_by(ImportedVehicle.family)
        )
        if family
    }
    reviews = current_configurations(
        session, batch, {item.code: item for item in items}, expected_revision=revision
    )
    result = []
    for item in apply_code_activity(items, activity_states(session)):
        affected = sum(counts.get(normalize_family(family), 0) for family in item.families)
        result.append(
            ComponentCatalogItemRead(
                **{
                    **asdict(item),
                    **{
                        key: value
                        for key, value in reviews[item.code].items()
                        if key != "configuration"
                    },
                },
                affected_vehicle_count=affected,
            )
        )
    return result, records


def _detail(session: Session, batch: ImportBatch, code: str) -> ComponentDetailRead:
    from allin_persistence.revisions import revision_key

    from allin_api.component_configuration import DOMAINS, current_configurations

    revision = revision_key(session, DOMAINS)
    _, items = _cached_component_snapshot(session, batch)
    normalized = normalized_code(code)
    item = next((candidate for candidate in items if candidate.code == normalized), None)
    if item is None:
        raise HTTPException(status_code=404, detail="Código de componente no encontrado.")
    # Equivalents expose the owning declaration's provenance too. Preserve the
    # same last-code precedence as _active_rules without rebuilding the catalog.
    classification = next(
        (
            row
            for row in session.scalars(
                select(ComponentClassificationOverride)
                .where(ComponentClassificationOverride.is_active.is_(True))
                .order_by(ComponentClassificationOverride.code.desc())
            )
            if normalized in (row.code, *row.equivalent_codes)
        ),
        None,
    )
    frequencies = list(
        session.scalars(
            select(ComponentFrequencyOverride)
            .where(
                ComponentFrequencyOverride.is_active.is_(True),
                ComponentFrequencyOverride.component == item.effective_component,
            )
            .order_by(ComponentFrequencyOverride.family)
        )
    )
    erp_descriptions = _erp_descriptions_for_codes(session, batch, {normalized}).get(normalized, [])
    result = ComponentDetailRead(
        item=_catalog_item_read(item, erp_descriptions),
        classification_id=classification.id if classification else None,
        classification_reason=classification.reason if classification else None,
        frequency_overrides=[ComponentFrequencyRead.model_validate(row) for row in frequencies],
        erp_descriptions=erp_descriptions,
        current_configuration=current_configurations(
            session,
            batch,
            {candidate.code: candidate for candidate in items},
            expected_revision=revision,
        )[normalized]["configuration"],
    )
    if revision_key(session, DOMAINS) != revision:
        raise HTTPException(409, "La configuración cambió durante la lectura. Vuelve a consultar.")
    return result


def _erp_descriptions_for_codes(
    session: Session, batch: ImportBatch, codes: set[str]
) -> dict[str, list[ErpDescriptionEvidenceRead]]:
    if not codes:
        return {}
    from allin_persistence.erp_summary import evidence_for_codes

    summary = evidence_for_codes(session, batch.id, codes)
    if summary is not None:
        return {
            code: [ErpDescriptionEvidenceRead(**value) for value in values]
            for code, values in summary.items()
        }
    source_code = ImportedSourceRow.payload["Codigo Producto"].as_string()
    rows_by_code: dict[str, list[PlanSourceRow]] = defaultdict(list)
    for row_number, payload in session.execute(
        select(ImportedSourceRow.source_row_number, ImportedSourceRow.payload).where(
            ImportedSourceRow.batch_id == batch.id,
            ImportedSourceRow.source_alias == "Salidas",
            func.upper(func.trim(source_code)).in_(codes),
        )
    ):
        code = normalized_code(payload.get("Codigo Producto"))
        rows_by_code[code].append(PlanSourceRow(row_number, payload))
    return {
        code: [
            ErpDescriptionEvidenceRead(**asdict(evidence))
            for evidence in summarize_erp_descriptions(rows, code)
        ]
        for code, rows in rows_by_code.items()
    }


def _catalog_item_read(
    item: ComponentCatalogItem | ComponentCatalogItemRead,
    evidence: list[ErpDescriptionEvidenceRead] | None = None,
) -> ComponentCatalogItemRead:
    descriptions = evidence or []
    primary = descriptions[0] if descriptions else None
    values = item.model_dump() if isinstance(item, ComponentCatalogItemRead) else asdict(item)
    values.update(
        erp_description=primary.description if primary else None,
        erp_movement_count=primary.movement_count if primary else 0,
        erp_last_movement_date=primary.last_movement_date if primary else None,
        erp_description_variants=len(descriptions),
    )
    return ComponentCatalogItemRead(**values)


def _controlled_group_rows(
    session: Session, batch: ImportBatch
) -> tuple[list[ControlledComponentGroupRead], list[ComponentCatalogItemRead]]:
    items, _ = _catalog(session, batch)
    vehicle_counts = {
        normalize_family(family): count
        for family, count in session.execute(
            select(ImportedVehicle.family, func.count())
            .where(ImportedVehicle.batch_id == batch.id)
            .group_by(ImportedVehicle.family)
        )
        if family
    }
    groups = [
        ControlledComponentGroupRead(
            **asdict(group),
            affected_vehicle_count=sum(
                vehicle_counts.get(normalize_family(family), 0) for family in group.families
            ),
        )
        for group in build_controlled_component_groups(items)
    ]
    # An intentionally empty container remains usable after its last code is detached.
    from allin_core.component_management import classified_component
    from allin_persistence import CompatibilitySubject

    existing = {group.component for group in groups}
    for subject in session.scalars(select(CompatibilitySubject)):
        if classified_component(subject.component) and subject.component not in existing:
            groups.append(
                ControlledComponentGroupRead(
                    component=subject.component,
                    system=subject.system,
                    systems=[subject.system] if subject.system else [],
                    codes=[],
                    families=[],
                    issues=[],
                    affected_vehicle_count=0,
                )
            )
            existing.add(subject.component)
    return groups, items


def _cached_component_snapshot(
    session: Session, batch: ImportBatch
) -> tuple[tuple[ControlledComponentGroupRead, ...], tuple[ComponentCatalogItemRead, ...]]:
    from allin_persistence.revisions import revision_key
    from allin_persistence.telemetry import annotate, phase

    from allin_api.component_configuration import DOMAINS

    key = (batch.id, revision_key(session, DOMAINS), session.get_bind())
    annotate(revisions=dict(key[1]))
    global _group_list_cache
    with _group_list_lock:
        cached = _group_list_cache
        if cached is not None and cached[0] == key:
            annotate(catalog_cache="hit", batch=str(batch.id))
            return cached[1], cached[2]
    # One lock per key: unrelated revisions do not block each other.
    with _group_list_lock:
        build_lock = _group_build_locks.setdefault(key, Lock())
    with build_lock:
        with _group_list_lock:
            if _group_list_cache is not None and _group_list_cache[0] == key:
                return _group_list_cache[1], _group_list_cache[2]
        with phase("catalog"):
            groups, items = _controlled_group_rows(session, batch)
        if revision_key(session, DOMAINS) != key[1]:
            raise HTTPException(409, "El catálogo cambió durante la lectura. Vuelve a consultar.")
        snapshot = (key, tuple(groups), tuple(items))
        with _group_list_lock:
            _group_list_cache = snapshot
            for old in list(_group_build_locks):
                if old != key and not _group_build_locks[old].locked():
                    del _group_build_locks[old]
        annotate(catalog_cache="build", batch=str(batch.id))
        return snapshot[1], snapshot[2]


def _controlled_frequency_rows(session, selected, group, code_items):
    overrides = {
        normalize_family(row.family): row
        for row in session.scalars(
            select(ComponentFrequencyOverride).where(
                ComponentFrequencyOverride.is_active.is_(True),
                ComponentFrequencyOverride.component == selected,
            )
        )
    }
    frequencies: dict[str, set[float]] = defaultdict(set)
    for item in code_items:
        for usage in item.plan_usages:
            if usage.frequency_km is not None and "CAMBIO" in usage.activity_types:
                frequencies[normalize_family(usage.family)].add(usage.frequency_km)
    family_rows = []
    for family in sorted(set(group.families) | set(overrides)):
        values = frequencies.get(normalize_family(family), set())
        override = overrides.get(normalize_family(family))
        family_rows.append(
            ControlledComponentFamilyFrequencyRead(
                family=family,
                frequency_km=float(override.frequency_km) if override else None,
                conflicting=len(values) > 1,
                override_version=override.version if override else None,
            )
        )
    return family_rows


def _independent_policy_read(policy):
    if policy is None:
        return None
    return IndependentComponentPolicyRead(
        default_frequency_km=float(policy.default_frequency_km),
        vary_by_code=policy.vary_by_code,
        vary_by_family=policy.vary_by_family,
        restrict_codes_by_family=policy.restrict_codes_by_family,
        frequency_rules=policy.frequency_rules,
        code_families=policy.code_families,
        reason=policy.reason,
        version=policy.version,
    )


def _output_quota_read(row):
    quantity = float(row.quota_quantity) if row.quota_quantity is not None else None
    return RepeatedOutputQuotaPolicyRead(
        family=row.family,
        policy_type=row.policy_type,
        unit=row.unit,
        quota_quantity=quantity,
        window_km=float(row.window_km),
        tolerance_percent=float(row.tolerance_percent),
        minimum_samples=row.minimum_samples,
        effective_limit=quantity,
        reason=row.reason,
        version=row.version,
    )


def _controlled_detail(
    session: Session, batch: ImportBatch, component: str
) -> ControlledComponentDetailRead:
    selected = normalized_component(component)
    groups, items = _cached_component_snapshot(session, batch)
    group = next((value for value in groups if value.component == selected), None)
    if group is None:
        raise HTTPException(status_code=404, detail="Componente controlado no encontrado.")
    code_items = [item for item in items if item.effective_component == selected]
    available_families = sorted(
        {
            value
            for value in session.scalars(
                select(ImportedVehicle.family).where(ImportedVehicle.batch_id == batch.id)
            )
            if value
        }
    )
    evidence = _erp_descriptions_for_codes(session, batch, {item.code for item in code_items})
    frequencies = _controlled_frequency_rows(session, selected, group, code_items)
    policy = session.scalar(
        select(IndependentComponentPolicy).where(
            IndependentComponentPolicy.component == selected,
            IndependentComponentPolicy.is_active.is_(True),
        )
    )
    quota_policies = list(
        session.scalars(
            select(RepeatedOutputQuotaPolicy)
            .where(
                RepeatedOutputQuotaPolicy.component == selected,
                RepeatedOutputQuotaPolicy.is_active.is_(True),
            )
            .order_by(RepeatedOutputQuotaPolicy.family)
        )
    )
    return ControlledComponentDetailRead(
        group=group,
        codes=[
            ControlledComponentCodeRead(
                item=_catalog_item_read(item, evidence.get(item.code, [])),
                erp_descriptions=evidence.get(item.code, []),
            )
            for item in sorted(code_items, key=lambda value: value.code)
        ],
        frequencies=frequencies,
        classification_versions={item.code: item.classification_version for item in code_items},
        is_in_plan=bool(group.families),
        available_families=available_families,
        independent_policy=_independent_policy_read(policy),
        output_quota_policies=[_output_quota_read(row) for row in quota_policies],
    )


def _matching_catalog_erp_codes(session, batch, query):
    from allin_persistence.erp_summary import ready
    from allin_persistence.performance_models import ErpDescriptionSummary

    if ready(session, batch.id):
        return set(
            session.scalars(
                select(ErpDescriptionSummary.code)
                .where(
                    ErpDescriptionSummary.batch_id == batch.id,
                    search_condition(ErpDescriptionSummary.description, query),
                )
                .distinct()
            )
        )
    else:
        source_code = ImportedSourceRow.payload["Codigo Producto"].as_string()
        description = ImportedSourceRow.payload["Descripcion"].as_string()
        return set(
            session.scalars(
                select(func.upper(func.trim(source_code)))
                .where(
                    ImportedSourceRow.batch_id == batch.id,
                    ImportedSourceRow.source_alias == "Salidas",
                    search_condition(description, query),
                )
                .distinct()
            )
        )


def _selected_exact_values(values, normalize):
    return {normalize(value) for value in values} if values and any(values) else set()


def _family_matches(families, selected):
    return not selected or any(normalize_family(value) in selected for value in families)


def _catalog_exact_scope(items, components, systems, families, statuses):
    components = _selected_exact_values(components, normalized_component)
    systems = _selected_exact_values(systems, normalized_component)
    families = _selected_exact_values(families, normalize_family)
    statuses = set(statuses or ())
    return [
        item
        for item in items
        if (not components or item.effective_component in components)
        and (not systems or item.effective_system in systems)
        and _family_matches(item.families, families)
        and (not statuses or item.status in statuses)
    ]


def _catalog_text_matches(session, batch, items, query):
    matcher = text_search(query or "")
    if matcher.unrestricted:
        return items
    erp_codes = _matching_catalog_erp_codes(session, batch, query)
    matches = matcher.matches
    return [
        item
        for item in items
        if matches(item.code) or matches(item.erp_name) or item.code in erp_codes
    ]


_CATALOG_STATUS_PRIORITY = {
    "conflict": 0,
    "unclassified": 1,
    "pending": 2,
    "corrected": 3,
    "correct": 4,
}


def _catalog_sort(items, sort):
    if sort == "status":
        return sorted(items, key=lambda item: (_CATALOG_STATUS_PRIORITY[item.status], item.code))
    return sorted(items, key=lambda item: item.code, reverse=sort == "code_desc")


def _catalog_dimensions(items, groups):
    counts = Counter(item.status for item in items)
    return {
        "review_total": counts["pending"] + counts["conflict"] + counts["unclassified"],
        "unclassified_total": counts["unclassified"],
        "conflict_total": counts["conflict"],
        "corrected_total": counts["corrected"],
        "components": sorted(
            {item.effective_component for item in items if item.effective_component}
        ),
        "systems": sorted({item.effective_system for item in items if item.effective_system}),
        "families": sorted({family for item in items for family in item.families}),
        "component_systems": {
            group.component: list(group.systems) for group in groups if group.codes
        },
    }


@router.get("", response_model=ComponentPanelRead)
def list_components(
    session: DatabaseSession,
    activity: Literal["active", "inactive", "all"] = "active",
    observations_only: bool = False,
    query: Annotated[str | None, Query(max_length=120)] = None,
    component: Annotated[
        list[Annotated[str, Field(max_length=300)]] | None, Query(max_length=500)
    ] = None,
    system: Annotated[
        list[Annotated[str, Field(max_length=300)]] | None, Query(max_length=500)
    ] = None,
    family: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None, Query(max_length=500)
    ] = None,
    item_status: Annotated[
        list[Annotated[str, Field(pattern=r"^(correct|pending|conflict|unclassified|corrected)$")]]
        | None,
        Query(alias="status", max_length=5),
    ] = None,
    sort: Annotated[str, Query(pattern=r"^(code_asc|code_desc|status)$")] = "code_asc",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ComponentPanelRead:
    batch = _latest_batch(session)
    groups, all_items = _cached_component_snapshot(session, batch)
    if activity != "all":
        all_items = tuple(item for item in all_items if item.is_active == (activity == "active"))
        groups = build_controlled_component_groups(all_items)
    observed = [item for item in all_items if has_catalog_observations(item)]
    candidates = observed if observations_only else all_items
    visible = _catalog_text_matches(session, batch, candidates, query)
    filtered = _catalog_exact_scope(visible, component, system, family, item_status)
    ordered = _catalog_sort(filtered, sort)
    page = ordered[offset : offset + limit]
    evidence = _erp_descriptions_for_codes(session, batch, {item.code for item in page})
    return ComponentPanelRead(
        items=[_catalog_item_read(item, evidence.get(item.code, [])) for item in page],
        total=len(ordered),
        offset=offset,
        limit=limit,
        observation_total=len(observed),
        statuses=STATUS_OPTIONS,
        batch_key=batch.batch_key,
        **_catalog_dimensions(all_items, groups),
    )


@router.get("/historial", response_model=list[ComponentHistoryRead])
def component_history(
    session: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ComponentHistoryRead]:
    rows = session.execute(
        select(AuditEvent, Actor.display_name)
        .join(Actor, Actor.id == AuditEvent.actor_id)
        .where(
            AuditEvent.entity_type.in_(
                {
                    "component_classification",
                    "component_frequency",
                    "independent_component_policy",
                    "repeated_output_quota",
                    "vehicle_technical",
                    "compatibility",
                    "technical_catalog",
                    "component_code_state",
                    "variant_keywords",
                    "component_workspace",
                    "component_minimum_quantity",
                    "component_plan",
                }
            )
        )
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return [
        ComponentHistoryRead(
            id=event.id,
            entity_kind={
                "component_classification": "classification",
                "component_frequency": "frequency",
                "independent_component_policy": "independent_policy",
                "repeated_output_quota": "output_quota",
                "vehicle_technical": "vehicle_technical",
                "compatibility": "compatibility",
                "technical_catalog": "technical_catalog",
                "component_code_state": "code_state",
                "variant_keywords": "variant_keywords",
                "component_workspace": "component_workspace",
                "component_minimum_quantity": "minimum_quantity",
                "component_plan": "component_plan",
            }[event.entity_type],
            entity_id=event.entity_id,
            action=event.action,
            actor=actor,
            occurred_at=event.occurred_at,
            previous_values=event.previous_values,
            new_values=event.new_values,
        )
        for event, actor in rows
    ]


def _family_plan_maintenance_types(activities, structure):
    names = {mp for item in activities for mp in item.maintenance_types}
    if structure:
        names.update(
            mp
            for step in structure.sequence_steps
            for mp in (step.current_maintenance, step.next_maintenance)
        )
        names.update(item.special_maintenance for item in structure.special_maintenances)
    return sorted(names, key=lambda value: int(value.removeprefix("MP")))


def _family_plan_activity_payloads(session, activities):
    substitution_records = {
        row.primary_code: row for row in session.scalars(select(PlanCodeSubstitution))
    }
    activity_payloads = [asdict(item) for item in activities]
    inactive = inactive_codes(session)
    for activity in activity_payloads:
        for part in activity["parts"]:
            record = substitution_records.get(part["code"])
            if record:
                part["associated_codes"] = record.substitute_codes
                part["substitution_version"] = record.version
            part["is_active"] = part["code"] not in inactive
            part["inactive_associated_codes"] = [
                code for code in part["associated_codes"] if code in inactive
            ]
    return activity_payloads


def _family_plan_structure_payloads(structure):
    if structure is None:
        return [], []
    return (
        [asdict(item) for item in structure.sequence_steps],
        [asdict(item) for item in structure.special_maintenances],
    )


@router.get("/planes", response_model=FamilyPlanPanelRead)
def family_plan_components(
    session: DatabaseSession,
    family: Annotated[str | None, Query(max_length=200)] = None,
) -> FamilyPlanPanelRead:
    """Return the effective kilometre-frequency plan for one family."""

    batch = _latest_batch(session)
    _, items = _cached_component_snapshot(session, batch)
    structures = build_family_plan_structures(
        _rows(session, batch.id, "PlanSecuencia"),
        _rows(session, batch.id, "PlanEspeciales"),
        _active_sequence_overrides(session),
    )
    structure_by_family = {item.family: item for item in structures}
    sequence_intervals = {
        item.family: tuple(step.interval_km for step in item.sequence_steps) for item in structures
    }
    activities = build_family_plan_component_activities(items, sequence_intervals)
    activity_families = sorted({item.family for item in activities})
    families = sorted(set(activity_families) | {item.family for item in structures})
    if not families:
        return FamilyPlanPanelRead(
            family="",
            families=[],
            maintenance_types=[],
            vehicle_count=0,
            sequence_steps=[],
            special_maintenances=[],
            activities=[],
            batch_key=batch.batch_key,
        )
    selected = normalize_family(family) if family else (activity_families or families)[0]
    matching_family = next(
        (value for value in families if normalize_family(value) == selected),
        None,
    )
    if matching_family is None:
        raise HTTPException(status_code=404, detail="Familia del plan no encontrada.")
    selected_activities = [item for item in activities if item.family == matching_family]
    structure = structure_by_family.get(matching_family)
    maintenance_types = _family_plan_maintenance_types(selected_activities, structure)
    vehicle_count = session.scalar(
        select(func.count())
        .select_from(ImportedVehicle)
        .where(
            ImportedVehicle.batch_id == batch.id,
            func.upper(func.trim(ImportedVehicle.family)) == normalize_family(matching_family),
        )
    )
    activity_payloads = _family_plan_activity_payloads(session, selected_activities)
    sequence_steps, special_maintenances = _family_plan_structure_payloads(structure)
    return FamilyPlanPanelRead(
        family=matching_family,
        families=families,
        maintenance_types=maintenance_types,
        vehicle_count=vehicle_count or 0,
        sequence_steps=sequence_steps,
        special_maintenances=special_maintenances,
        activities=activity_payloads,
        batch_key=batch.batch_key,
    )


def _plan_substitute_codes(primary, values):
    substitutes = [normalized_code(code) for code in values]
    if any(not code or code == primary for code in substitutes) or len(set(substitutes)) != len(
        substitutes
    ):
        raise HTTPException(
            status_code=422,
            detail="Los sustitutos deben ser códigos distintos del principal y entre sí.",
        )
    return substitutes


def _write_plan_substitution(session, actor, record, primary, substitutes):
    previous = (
        {
            "primary_code": primary,
            "substitute_codes": record.substitute_codes,
            "version": record.version,
        }
        if record
        else None
    )
    if record is None:
        record = PlanCodeSubstitution(
            primary_code=primary,
            substitute_codes=sorted(substitutes),
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(record)
    else:
        record.substitute_codes = sorted(substitutes)
        record.version += 1
        record.updated_by = actor.id
    session.flush()
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="plan_code_substitution",
            entity_id=str(record.id),
            action="substitutes_saved",
            previous_values=previous,
            new_values={
                "primary_code": primary,
                "substitute_codes": record.substitute_codes,
                "version": record.version,
            },
        )
    )
    return record


@router.post("/planes/sustitutos", response_model=PlanCodeSubstitutionRead)
def save_plan_code_substitutes(
    request: PlanCodeSubstitutionWrite,
    session: DatabaseSession,
) -> PlanCodeSubstitutionRead:
    batch = _latest_batch(session)
    items, _ = _catalog(session, batch)
    primary = normalized_code(request.primary_code)
    active_plan_codes = {item.code for item in items if item.plan_usages}
    if primary not in active_plan_codes:
        raise HTTPException(
            status_code=404, detail="El código principal no está en el plan activo."
        )
    substitutes = _plan_substitute_codes(primary, request.substitute_codes)
    actor = _ensure_actor(session)
    session.refresh(actor, with_for_update=True)
    record = session.scalar(
        select(PlanCodeSubstitution).where(PlanCodeSubstitution.primary_code == primary)
    )
    added = set(substitutes) - set(record.substitute_codes if record else [])
    if added & inactive_codes(session):
        raise HTTPException(
            422, "Un código inactivo no puede agregarse como sustituto. Reactívalo primero."
        )
    if (record.version if record else None) != request.expected_version:
        raise HTTPException(
            status_code=409, detail="Los sustitutos cambiaron. Vuelve a abrir el plan."
        )
    record = _write_plan_substitution(session, actor, record, primary, substitutes)
    session.commit()
    return PlanCodeSubstitutionRead(
        primary_code=primary,
        substitute_codes=record.substitute_codes,
        version=record.version,
    )


def _imported_sequence_step(
    session: Session,
    batch: ImportBatch,
    family: str,
    current_maintenance: str,
    next_maintenance: str,
):
    structures = build_family_plan_structures(
        _rows(session, batch.id, "PlanSecuencia"),
        _rows(session, batch.id, "PlanEspeciales"),
    )
    return next(
        (
            step
            for structure in structures
            if structure.family == family
            for step in structure.sequence_steps
            if step.current_maintenance == current_maintenance
            and step.next_maintenance == next_maintenance
        ),
        None,
    )


def _sequence_snapshot(row: PlanSequenceIntervalOverride) -> dict:
    return {
        "id": str(row.id),
        "family": row.family,
        "current_maintenance": row.current_maintenance,
        "next_maintenance": row.next_maintenance,
        "interval_km": float(row.interval_km),
        "reason": row.reason,
        "active": row.is_active,
        "version": row.version,
    }


def _sequence_change_context(session, request, *, active_only=False):
    batch = _latest_batch(session)
    family = normalize_family(request.family)
    current = normalize_maintenance_type(request.current_maintenance)
    next_maintenance = normalize_maintenance_type(request.next_maintenance)
    imported = _imported_sequence_step(session, batch, family, current, next_maintenance)
    if imported is None:
        raise HTTPException(status_code=404, detail="El tramo ya no existe en el plan importado.")
    statement = select(PlanSequenceIntervalOverride).where(
        PlanSequenceIntervalOverride.family == family,
        PlanSequenceIntervalOverride.current_maintenance == current,
    )
    if active_only:
        statement = statement.where(PlanSequenceIntervalOverride.is_active.is_(True))
    return batch, family, current, next_maintenance, imported, session.scalar(statement)


def _validate_sequence_version(record, expected_version):
    active = record is not None and record.is_active
    if active and expected_version != record.version:
        raise HTTPException(
            status_code=409,
            detail="El kilometraje cambió mientras lo editabas. Vuelve a abrirlo.",
        )
    if not active and expected_version is not None:
        raise HTTPException(status_code=409, detail="El kilometraje ya fue restaurado.")


def _audit_sequence_change(session, batch, actor, record, action, previous, recalculate):
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="plan_sequence_interval",
            entity_id=str(record.id),
            action=action,
            previous_values=previous,
            new_values=_sequence_snapshot(record),
        )
    )
    if recalculate:
        _enqueue(session, batch, actor, str(record.id), "plan_sequence_interval")
    session.commit()


@router.post("/planes/secuencia/intervalo", response_model=FamilyPlanSequenceStepRead)
def save_plan_sequence_interval(
    request: PlanSequenceIntervalWrite,
    session: DatabaseSession,
) -> FamilyPlanSequenceStepRead:
    batch, family, current, next_maintenance, imported, record = _sequence_change_context(
        session, request
    )
    _validate_sequence_version(record, request.expected_version)
    if request.interval_km == imported.imported_interval_km:
        raise HTTPException(
            status_code=422,
            detail="Ese es el valor original. Usa ‘Restaurar valor original’ si corresponde.",
        )
    actor = _ensure_actor(session)
    previous = _sequence_snapshot(record) if record else None
    if record is None:
        record = PlanSequenceIntervalOverride(
            family=family,
            current_maintenance=current,
            next_maintenance=next_maintenance,
            interval_km=Decimal(str(request.interval_km)),
            reason=request.reason,
            is_active=True,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(record)
        session.flush()
        action = "sequence_interval_created"
    else:
        record.interval_km = Decimal(str(request.interval_km))
        record.next_maintenance = next_maintenance
        record.reason = request.reason
        record.is_active = True
        record.version += 1
        record.updated_by = actor.id
        session.flush()
        action = "sequence_interval_updated"
    _audit_sequence_change(session, batch, actor, record, action, previous, request.recalculate)
    return FamilyPlanSequenceStepRead(
        current_maintenance=current,
        next_maintenance=next_maintenance,
        interval_km=float(record.interval_km),
        imported_interval_km=imported.imported_interval_km,
        override_version=record.version,
    )


@router.post("/planes/secuencia/intervalo/restaurar", response_model=FamilyPlanSequenceStepRead)
def restore_plan_sequence_interval(
    request: PlanSequenceIntervalRestoreWrite,
    session: DatabaseSession,
) -> FamilyPlanSequenceStepRead:
    batch, _, current, next_maintenance, imported, record = _sequence_change_context(
        session, request, active_only=True
    )
    if record is None:
        raise HTTPException(status_code=404, detail="El valor ya usa el plan original.")
    if record.version != request.expected_version:
        raise HTTPException(status_code=409, detail="El kilometraje cambió. Vuelve a abrirlo.")
    actor = _ensure_actor(session)
    previous = _sequence_snapshot(record)
    record.is_active = False
    record.reason = request.reason
    record.version += 1
    record.updated_by = actor.id
    session.flush()
    _audit_sequence_change(
        session, batch, actor, record, "sequence_interval_restored", previous, request.recalculate
    )
    return FamilyPlanSequenceStepRead(
        current_maintenance=current,
        next_maintenance=next_maintenance,
        interval_km=imported.imported_interval_km,
        imported_interval_km=imported.imported_interval_km,
        override_version=None,
    )


def _controlled_group_filter(groups, query, system, family):
    matcher = text_search(query or "")
    systems = _selected_exact_values(system, normalized_component)
    families = _selected_exact_values(family, normalize_family)
    candidates = (
        group
        for group in groups
        if (not systems or systems.intersection(group.systems))
        and _family_matches(group.families, families)
    )
    if matcher.unrestricted:
        return list(candidates)
    matches = matcher.matches
    return [
        group
        for group in candidates
        if matches(group.component) or any(matches(code) for code in group.codes)
    ]


def _controlled_group_order(groups, sort):
    if sort == "codes_desc":
        return sorted(groups, key=lambda group: (-len(group.codes), group.component))
    return sorted(groups, key=lambda group: group.component, reverse=sort == "component_desc")


@router.get("/agrupados", response_model=ControlledComponentPanelRead)
def list_controlled_components(
    session: DatabaseSession,
    query: Annotated[str | None, Query(max_length=120)] = None,
    system: Annotated[
        list[Annotated[str, Field(max_length=300)]] | None, Query(max_length=500)
    ] = None,
    family: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None, Query(max_length=500)
    ] = None,
    sort: Annotated[
        str, Query(pattern=r"^(component_asc|component_desc|codes_desc)$")
    ] = "component_asc",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ControlledComponentPanelRead:
    batch = _latest_batch(session)
    groups, _ = _cached_component_snapshot(session, batch)
    filtered = _controlled_group_order(
        _controlled_group_filter(groups, query, system, family), sort
    )
    return ControlledComponentPanelRead(
        items=filtered[offset : offset + limit],
        total=len(filtered),
        offset=offset,
        limit=limit,
        systems=sorted({value for group in groups for value in group.systems}),
        families=sorted({value for group in groups for value in group.families}),
        batch_key=batch.batch_key,
    )


@router.get("/agrupados/detalle", response_model=ControlledComponentDetailRead)
def get_controlled_component(
    session: DatabaseSession,
    component: Annotated[str, Query(min_length=1, max_length=300)],
) -> ControlledComponentDetailRead:
    return _controlled_detail(session, _latest_batch(session), component)


@router.get("/{code}", response_model=ComponentDetailRead)
def get_component(code: str, session: DatabaseSession) -> ComponentDetailRead:
    return _detail(session, _latest_batch(session), code)


def _classification_snapshot(row: ComponentClassificationOverride) -> dict:
    return {
        "id": str(row.id),
        "code": row.code,
        "component": row.component,
        "system": row.system,
        "equivalent_codes": list(row.equivalent_codes),
        "reason": row.reason,
        "active": row.is_active,
        "version": row.version,
    }


def _frequency_snapshot(row: ComponentFrequencyOverride) -> dict:
    return {
        "id": str(row.id),
        "component": row.component,
        "family": row.family,
        "frequency_km": float(row.frequency_km),
        "reason": row.reason,
        "active": row.is_active,
        "version": row.version,
    }


def _output_quota_snapshot(row: RepeatedOutputQuotaPolicy) -> dict:
    return {
        "id": str(row.id),
        "component": row.component,
        "family": row.family,
        "policy_type": row.policy_type,
        "unit": row.unit,
        "quota_quantity": (float(row.quota_quantity) if row.quota_quantity is not None else None),
        "window_km": float(row.window_km),
        "tolerance_percent": float(row.tolerance_percent),
        "minimum_samples": row.minimum_samples,
        "reason": row.reason,
        "active": row.is_active,
        "version": row.version,
    }


def _validate_output_quota_version(record, expected_version):
    if record is not None and record.is_active:
        if record.version != expected_version:
            raise HTTPException(409, "La regla cambió. Vuelve a abrir el componente.")
    elif expected_version is not None:
        raise HTTPException(409, "La regla fue eliminada. Vuelve a abrir el componente.")


def _same_output_quota(record, values):
    return (
        record is not None
        and record.is_active
        and all(
            getattr(record, key) == value
            for key, value in values.items()
            if key not in {"reason", "updated_by"}
        )
    )


def _set_output_quota_record(
    session: Session,
    actor: Actor,
    *,
    current_component: str,
    component: str,
    family: str,
    policy_type: str,
    unit: str,
    quota_quantity: float | None,
    window_km: float,
    tolerance_percent: float,
    minimum_samples: int,
    reason: str,
    expected_version: int | None,
) -> RepeatedOutputQuotaPolicy:
    record = session.scalar(
        select(RepeatedOutputQuotaPolicy).where(
            RepeatedOutputQuotaPolicy.component == current_component,
            RepeatedOutputQuotaPolicy.family == family,
        )
    )
    _validate_output_quota_version(record, expected_version)
    values = {
        "component": component,
        "family": family,
        "policy_type": policy_type,
        "unit": normalized_component(unit),
        "quota_quantity": (Decimal(str(quota_quantity)) if quota_quantity is not None else None),
        "window_km": Decimal(str(window_km)),
        "tolerance_percent": Decimal(str(tolerance_percent)),
        "minimum_samples": minimum_samples,
        "reason": reason,
        "is_active": True,
        "updated_by": actor.id,
    }
    return _write_output_quota_record(session, actor, record, values)


def _write_output_quota_record(session, actor, record, values) -> RepeatedOutputQuotaPolicy:
    if _same_output_quota(record, values):
        return record
    previous = _output_quota_snapshot(record) if record else None
    if record is None:
        record = RepeatedOutputQuotaPolicy(created_by=actor.id, **values)
        session.add(record)
        action = "output_quota_created"
    else:
        for key, value in values.items():
            setattr(record, key, value)
        record.version += 1
        action = "output_quota_updated"
    session.flush()
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="repeated_output_quota",
            entity_id=str(record.id),
            action=action,
            previous_values=previous,
            new_values=_output_quota_snapshot(record),
        )
    )
    return record


def _deactivate_output_quota_record(
    session: Session, actor: Actor, record: RepeatedOutputQuotaPolicy, reason: str
) -> None:
    previous = _output_quota_snapshot(record)
    record.is_active = False
    record.reason = reason
    record.version += 1
    record.updated_by = actor.id
    session.flush()
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="repeated_output_quota",
            entity_id=str(record.id),
            action="output_quota_removed",
            previous_values=previous,
            new_values=_output_quota_snapshot(record),
        )
    )


def _set_classification_record(
    session: Session,
    actor: Actor,
    *,
    code: str,
    component: str,
    system: str,
    equivalent_codes: list[str],
    reason: str,
) -> ComponentClassificationOverride:
    record = session.scalar(
        select(ComponentClassificationOverride).where(ComponentClassificationOverride.code == code)
    )
    return _write_classification_record(
        session, actor, record, code, component, system, equivalent_codes, reason
    )


def _write_classification_record(
    session, actor, record, code, component, system, equivalent_codes, reason
):
    previous = _classification_snapshot(record) if record else None
    if record is None:
        record = ComponentClassificationOverride(
            code=code,
            component=component,
            system=system,
            equivalent_codes=equivalent_codes,
            reason=reason,
            is_active=True,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(record)
        session.flush()
        action = "classification_created"
    else:
        record.component = component
        record.system = system
        record.equivalent_codes = equivalent_codes
        record.reason = reason
        record.is_active = True
        record.version += 1
        record.updated_by = actor.id
        session.flush()
        action = "classification_updated"
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="component_classification",
            entity_id=str(record.id),
            action=action,
            previous_values=previous,
            new_values=_classification_snapshot(record),
        )
    )
    return record


_UNVERSIONED_FREQUENCY = object()


def _set_frequency_record(
    session: Session,
    actor: Actor,
    *,
    component: str,
    family: str,
    frequency_km: float,
    reason: str,
    expected_version=_UNVERSIONED_FREQUENCY,
) -> ComponentFrequencyOverride:
    record = session.scalar(
        select(ComponentFrequencyOverride).where(
            ComponentFrequencyOverride.component == component,
            ComponentFrequencyOverride.family == family,
        )
    )
    if expected_version is not _UNVERSIONED_FREQUENCY:
        _validate_code_frequency_version(record, expected_version)
    previous = _frequency_snapshot(record) if record else None
    if record is None:
        record = ComponentFrequencyOverride(
            component=component,
            family=family,
            frequency_km=Decimal(str(frequency_km)),
            reason=reason,
            is_active=True,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(record)
        session.flush()
        action = "frequency_created"
    else:
        record.frequency_km = Decimal(str(frequency_km))
        record.reason = reason
        record.is_active = True
        record.version += 1
        record.updated_by = actor.id
        session.flush()
        action = "frequency_updated"
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="component_frequency",
            entity_id=str(record.id),
            action=action,
            previous_values=previous,
            new_values=_frequency_snapshot(record),
        )
    )
    return record


def _validate_code_frequency_version(record, expected_version):
    if record and record.is_active and expected_version != record.version:
        raise HTTPException(
            status_code=409,
            detail="La frecuencia cambió mientras la estabas revisando. Vuelve a abrirla.",
        )


def _deactivate_frequency_record(
    session: Session, actor: Actor, record: ComponentFrequencyOverride, reason: str
) -> None:
    previous = _frequency_snapshot(record)
    record.is_active = False
    record.reason = reason
    record.version += 1
    record.updated_by = actor.id
    session.flush()
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="component_frequency",
            entity_id=str(record.id),
            action="frequency_reassigned",
            previous_values=previous,
            new_values=_frequency_snapshot(record),
        )
    )


def _set_independent_policy_record(
    session: Session,
    actor: Actor,
    *,
    current_component: str,
    policy: CoreIndependentPolicy,
    reason: str,
    expected_version: int | None,
) -> IndependentComponentPolicy:
    record = session.scalar(
        select(IndependentComponentPolicy).where(
            IndependentComponentPolicy.component == current_component
        )
    )
    if record and record.is_active and expected_version != record.version:
        raise HTTPException(
            status_code=409,
            detail="El control independiente cambió. Vuelve a abrir el componente.",
        )
    previous = _independent_policy_snapshot(record) if record else None
    values = {
        "component": policy.component,
        "default_frequency_km": Decimal(str(policy.default_frequency_km)),
        "vary_by_code": policy.vary_by_code,
        "vary_by_family": policy.vary_by_family,
        "restrict_codes_by_family": policy.restrict_codes_by_family,
        "frequency_rules": [asdict(value) for value in policy.frequency_rules],
        "code_families": [asdict(value) for value in policy.code_families],
        "reason": reason,
        "is_active": True,
        "updated_by": actor.id,
    }
    if record is None:
        record = IndependentComponentPolicy(created_by=actor.id, **values)
        session.add(record)
        session.flush()
        action = "independent_policy_created"
    else:
        for key, value in values.items():
            setattr(record, key, value)
        record.version += 1
        session.flush()
        action = "independent_policy_updated"
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="independent_component_policy",
            entity_id=str(record.id),
            action=action,
            previous_values=previous,
            new_values=_independent_policy_snapshot(record),
        )
    )
    return record


def _enqueue(
    session: Session,
    batch: ImportBatch,
    actor: Actor,
    entity_id: str,
    entity_type: str = "component_correction",
) -> None:
    if entity_type not in {
        "component_frequency",
        "component_consumption",
        "component_minimum_quantity",
        "plan_sequence_interval",
        "component_tracking",
        "component_plan",
    }:
        _enqueue_compatibility(session, batch, actor, entity_type, entity_id)
    from allin_persistence.job_queue import enqueue_job

    enqueue_job(session, batch.id, actor.id, "preventive_status", entity_type, entity_id)


def _enqueue_projection(
    session, batch: ImportBatch, actor: Actor, entity_type: str, entity_id: str
):
    from allin_persistence.job_queue import enqueue_job

    enqueue_job(session, batch.id, actor.id, "preventive_status", entity_type, entity_id)


def _enqueue_compatibility(session, batch, actor, entity_type, entity_id):
    if session.scalar(select(CompatibilitySubject.id).limit(1)):
        from allin_persistence.compatibility import enqueue

        enqueue(session, batch.id, actor.id, entity_type, entity_id)


def _editable_group(session, batch, old_component, new_component):
    groups, items = _controlled_group_rows(session, batch)
    current_group = next((group for group in groups if group.component == old_component), None)
    if current_group is None:
        raise HTTPException(status_code=404, detail="Componente controlado no encontrado.")
    if new_component != old_component and any(group.component == new_component for group in groups):
        raise HTTPException(
            status_code=409,
            detail="Ya existe otro componente con ese nombre. Ábrelo para agregarle códigos.",
        )
    return current_group, items


def _check_group_membership(current, expected_codes):
    if current != {normalized_code(code) for code in expected_codes}:
        raise HTTPException(
            status_code=409,
            detail="Los códigos del componente cambiaron. Vuelve a abrirlo antes de guardar.",
        )


def _checked_component_codes(session, request, current_group, items):
    desired_codes = [normalized_code(value) for value in request.codes]
    if any(not value for value in desired_codes) or len(set(desired_codes)) != len(desired_codes):
        raise HTTPException(status_code=422, detail="Los códigos deben ser únicos y válidos.")
    desired = set(desired_codes)
    current = set(current_group.codes)
    added = desired - current
    if added and added.intersection(inactive_codes(session)):
        raise HTTPException(422, "Un código inactivo no puede agregarse. Reactívalo primero.")
    _check_group_membership(current, request.expected_codes)
    items_by_code = {item.code: item for item in items}
    unknown = sorted(desired - set(items_by_code))
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"El código {unknown[0]} no existe en el catálogo cargado.",
        )
    return current, desired, items_by_code


def _independent_control(session, batch, request, new_component, desired, items_by_code):
    raw_policy = request.independent_policy
    if raw_policy is None:
        return None
    if any(normalize_family(family) for code in desired for family in items_by_code[code].families):
        raise HTTPException(
            status_code=422,
            detail=(
                "El control independiente solo está disponible para componentes "
                "que no pertenecen a un plan activo."
            ),
        )
    available_families = {
        family
        for family in session.scalars(
            select(ImportedVehicle.family).where(ImportedVehicle.batch_id == batch.id)
        )
        if family
    }
    try:
        return normalize_independent_component_policy(
            CoreIndependentPolicy(
                component=new_component,
                default_frequency_km=raw_policy.default_frequency_km,
                vary_by_code=raw_policy.vary_by_code,
                vary_by_family=raw_policy.vary_by_family,
                restrict_codes_by_family=raw_policy.restrict_codes_by_family,
                frequency_rules=tuple(
                    IndependentFrequencyRule(
                        code=value.code,
                        family=value.family,
                        frequency_km=value.frequency_km,
                    )
                    for value in raw_policy.frequency_rules
                ),
                code_families=tuple(
                    ComponentCodeFamilies(
                        code=value.code,
                        families=tuple(value.families),
                    )
                    for value in raw_policy.code_families
                ),
                version=raw_policy.expected_version,
            ),
            codes=desired,
            families=available_families,
        )
    except ComponentOverrideConflict as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _check_classification_versions(versions, current, desired, items_by_code):
    expected_versions = {normalized_code(code): version for code, version in versions.items()}
    if any(
        items_by_code[code].classification_version != expected_versions.get(code)
        for code in current | (desired & expected_versions.keys())
    ):
        raise HTTPException(
            status_code=409,
            detail="Una clasificación cambió. Vuelve a abrir el componente antes de guardar.",
        )


def _checked_suggested_codes(
    request, current, desired, items_by_code, old_component, new_component
):
    _check_classification_versions(request.classification_versions, current, desired, items_by_code)
    required = {normalized_code(code) for code in request.require_unclassified_codes}
    if not required.issubset(desired) or any(
        items_by_code[code].effective_component for code in required
    ):
        raise HTTPException(
            409, "El código ya fue clasificado. Actualiza las sugerencias antes de asociarlo."
        )
    if required and (
        new_component != old_component or desired - current != required or current - desired
    ):
        raise HTTPException(422, "Asociar sugerencias solo permite añadir los códigos revisados.")
    return required


def _frequency_changes(request, current_group):
    frequency_changes = {normalize_family(value.family): value for value in request.frequencies}
    if len(frequency_changes) != len(request.frequencies):
        raise HTTPException(status_code=422, detail="Cada familia debe aparecer una sola vez.")
    allowed_families = {normalize_family(value) for value in current_group.families}
    if set(frequency_changes) - allowed_families:
        raise HTTPException(
            status_code=422,
            detail="La frecuencia indicada no pertenece a una familia de este componente.",
        )
    return frequency_changes


def _quota_changes(session, batch, request):
    quota_changes = {
        normalize_family(value.family): value for value in request.output_quota_policies
    }
    if len(quota_changes) != len(request.output_quota_policies):
        raise HTTPException(
            status_code=422, detail="Cada familia puede tener un solo cupo para este componente."
        )
    if not quota_changes:
        return quota_changes
    available_families = {
        normalize_family(value)
        for value in session.scalars(
            select(ImportedVehicle.family).where(ImportedVehicle.batch_id == batch.id)
        )
        if value
    }
    if set(quota_changes) - available_families:
        raise HTTPException(
            status_code=422, detail="Uno de los cupos usa una familia que no existe en la flota."
        )
    return quota_changes


def _reassign_equivalent_codes(session, actor, record, items_by_code, modifications, reason):
    targets = {record.code, *record.equivalent_codes}
    assignments: dict[tuple[str, str], set[str]] = defaultdict(set)
    for code in targets:
        item = items_by_code.get(code)
        fallback = (
            (item.effective_component, item.effective_system)
            if item
            else (record.component, record.system)
        )
        assignments[modifications.get(code, fallback)].add(code)
    primary_assignment = next(
        assignment for assignment, codes in assignments.items() if record.code in codes
    )
    primary_codes = assignments.pop(primary_assignment)
    _set_classification_record(
        session,
        actor,
        code=record.code,
        component=primary_assignment[0],
        system=primary_assignment[1],
        equivalent_codes=sorted(primary_codes - {record.code}),
        reason=reason,
    )
    for assignment, codes in assignments.items():
        root = sorted(codes)[0]
        _set_classification_record(
            session,
            actor,
            code=root,
            component=assignment[0],
            system=assignment[1],
            equivalent_codes=sorted(codes - {root}),
            reason=reason,
        )
    return targets & modifications.keys()


def _reclassify_group_codes(
    session, actor, reason, current, desired, required, items_by_code, new_component, new_system
):
    modifications = {code: (new_component, new_system) for code in (required or desired)} | {
        code: ("", "") for code in current - desired
    }
    # Focused forms must not turn unchanged source classifications into corrections.
    modifications = {
        code: assignment
        for code, assignment in modifications.items()
        if assignment
        != (items_by_code[code].effective_component, items_by_code[code].effective_system)
    }
    _apply_group_classifications(session, actor, modifications, items_by_code, reason)


def _apply_group_classifications(session, actor, modifications, items_by_code, reason):
    _, _, active_records = _active_rules(session)
    touched_records = {
        record.id: record
        for code in modifications
        if (record := active_records.get(code)) is not None
    }
    covered: set[str] = set()
    for record in touched_records.values():
        covered.update(
            _reassign_equivalent_codes(session, actor, record, items_by_code, modifications, reason)
        )
    for code, assignment in modifications.items():
        if code in covered:
            continue
        _set_classification_record(
            session,
            actor,
            code=code,
            component=assignment[0],
            system=assignment[1],
            equivalent_codes=[],
            reason=reason,
        )


def _update_existing_group_frequencies(
    session, actor, old_component, new_component, frequency_changes, old_frequencies, reason
):
    renamed = new_component != old_component
    for family, record in old_frequencies.items():
        change = frequency_changes.get(family)
        if change is None and not renamed:
            continue
        _set_frequency_record(
            session,
            actor,
            component=new_component,
            family=family,
            frequency_km=float(change.frequency_km if change else record.frequency_km),
            reason=reason,
        )
        if renamed:
            _deactivate_frequency_record(session, actor, record, reason)


def _apply_group_frequencies(
    session, actor, request, old_component, new_component, frequency_changes
):
    old_frequencies = {
        normalize_family(record.family): record
        for record in session.scalars(
            select(ComponentFrequencyOverride).where(
                ComponentFrequencyOverride.is_active.is_(True),
                ComponentFrequencyOverride.component == old_component,
            )
        )
    }
    for family, change in frequency_changes.items():
        existing = old_frequencies.get(family)
        if existing and change.expected_version != existing.version:
            raise HTTPException(
                status_code=409,
                detail="Una frecuencia cambió. Vuelve a abrir el componente antes de guardar.",
            )
    _update_existing_group_frequencies(
        session,
        actor,
        old_component,
        new_component,
        frequency_changes,
        old_frequencies,
        request.reason,
    )
    for family, change in frequency_changes.items():
        if family in old_frequencies:
            continue
        _set_frequency_record(
            session,
            actor,
            component=new_component,
            family=family,
            frequency_km=change.frequency_km,
            reason=request.reason,
        )


def _checked_group_quotas(session, component, expected_versions):
    old_quotas = {
        normalize_family(row.family): row
        for row in session.scalars(
            select(RepeatedOutputQuotaPolicy)
            .where(
                RepeatedOutputQuotaPolicy.component == component,
                RepeatedOutputQuotaPolicy.is_active.is_(True),
            )
            .order_by(RepeatedOutputQuotaPolicy.family)
            .with_for_update()
        )
    }
    if expected_versions is not None and {
        family: row.version for family, row in old_quotas.items()
    } != {normalize_family(family): version for family, version in expected_versions.items()}:
        raise HTTPException(
            status_code=409, detail="Una regla de consumo cambió. Actualiza antes de guardar."
        )
    return old_quotas


def _apply_group_quotas(session, actor, request, old_component, new_component, quota_changes):
    expected_versions = request.expected_output_quota_versions
    if "output_quota_policies" not in request.model_fields_set:
        _preserve_group_quotas(session, actor, old_component, new_component, expected_versions)
        return
    old_quotas = _checked_group_quotas(session, old_component, expected_versions)
    for family, change in quota_changes.items():
        current_quota = old_quotas.get(family)
        if current_quota and current_quota.version != change.expected_version:
            raise HTTPException(
                status_code=409, detail="Una regla cambió. Vuelve a abrir el componente."
            )
        _set_output_quota_record(
            session,
            actor,
            current_component=old_component,
            component=new_component,
            family=family,
            policy_type=change.policy_type,
            unit=change.unit,
            quota_quantity=change.quota_quantity,
            window_km=change.window_km,
            tolerance_percent=change.tolerance_percent,
            minimum_samples=change.minimum_samples,
            reason=request.reason,
            expected_version=change.expected_version,
        )
    for family, record in old_quotas.items():
        if family not in quota_changes:
            _deactivate_output_quota_record(session, actor, record, request.reason)


def _preserve_group_quotas(session, actor, old_component, new_component, expected_versions):
    renamed = old_component != new_component
    if not renamed and expected_versions is None:
        return
    old_quotas = _checked_group_quotas(session, old_component, expected_versions)
    if not renamed or not old_quotas:
        return
    if session.scalar(
        select(RepeatedOutputQuotaPolicy.id)
        .where(
            RepeatedOutputQuotaPolicy.component == new_component,
            RepeatedOutputQuotaPolicy.family.in_(old_quotas),
        )
        .limit(1)
    ):
        raise HTTPException(
            409, "El nombre de destino ya tiene una política de consumo para la familia."
        )
    for record in old_quotas.values():
        _write_output_quota_record(
            session, actor, record, {"component": new_component, "updated_by": actor.id}
        )


def _sync_compatibility_subject(
    session, actor, old_component, new_component, new_system, required, desired
):
    session.flush()
    for subject in session.scalars(
        select(CompatibilitySubject)
        .where(CompatibilitySubject.component == old_component)
        .with_for_update()
    ):
        if not required and (subject.component != new_component or subject.system != new_system):
            previous_subject = {
                "component": subject.component,
                "system": subject.system,
                "version": subject.version,
            }
            subject.component, subject.system = new_component, new_system
            subject.version += 1
            from allin_persistence.compatibility import audit

            audit(
                session,
                actor.id,
                "compatibility",
                subject.id,
                "compatibility_renamed",
                previous_subject,
                {"component": new_component, "system": new_system, "version": subject.version},
            )
    if not desired:
        _ensure_empty_component_subject(session, new_component, new_system)


def _ensure_empty_component_subject(session, component, system) -> UUID:
    subject_id = session.scalar(
        select(CompatibilitySubject.id).where(
            CompatibilitySubject.component == component,
            CompatibilitySubject.system == system,
        )
    )
    if subject_id is not None:
        return subject_id
    subject = CompatibilitySubject(component=component, system=system, exclusions=[])
    session.add(subject)
    session.flush()
    return subject.id


def _apply_group_variants(session, batch, actor, request, desired, new_component, new_system):
    if request.variant_assignments:
        from allin_persistence.compatibility import save_policy

        assignments = [normalized_code(value.code) for value in request.variant_assignments]
        if len(set(assignments)) != len(assignments) or not set(assignments).issubset(desired):
            raise HTTPException(
                422, "Las variantes deben corresponder a códigos únicos del componente."
            )
        try:
            for value in request.variant_assignments:
                from allin_persistence import CompatibilityPolicy

                previous_policy = session.scalar(
                    select(CompatibilityPolicy).where(
                        CompatibilityPolicy.code == normalized_code(value.code)
                    )
                )
                own = (
                    previous_policy.alternatives
                    if previous_policy and not previous_policy.inherit_variant
                    else []
                )
                save_policy(
                    session,
                    batch,
                    actor,
                    {
                        **value.model_dump(mode="json"),
                        "component": new_component,
                        "system": new_system,
                        "alternatives": own,
                        "inherit_variant": not bool(own),
                        "reason": request.reason,
                    },
                )
        except ValueError as exc:
            raise HTTPException(409 if "versión" in str(exc).lower() else 422, str(exc)) from exc


def _lock_catalog_classifications(session: Session) -> None:
    if session.get_bind().dialect.name == "postgresql":
        session.execute(
            select(func.pg_advisory_xact_lock(func.hashtext("catalog_classifications")))
        )


@router.post("/agrupados/correccion", response_model=ControlledComponentDetailRead)
def save_controlled_component(
    request: ControlledComponentCorrectionWrite,
    session: DatabaseSession,
) -> ControlledComponentDetailRead:
    _lock_catalog_classifications(session)
    batch = _latest_batch(session)
    if request.expected_batch_key is not None and request.expected_batch_key != batch.batch_key:
        raise HTTPException(
            409, "Las fuentes cambiaron. Actualiza las sugerencias antes de asociar."
        )
    actor = _ensure_actor(session)
    session.refresh(actor, with_for_update=True)
    old_component = normalized_component(request.current_component)
    new_component = normalized_component(request.component)
    new_system = normalized_component(request.system)
    current_group, items = _editable_group(session, batch, old_component, new_component)
    current, desired, items_by_code = _checked_component_codes(
        session, request, current_group, items
    )
    normalized_independent_policy = _independent_control(
        session, batch, request, new_component, desired, items_by_code
    )
    required = _checked_suggested_codes(
        request, current, desired, items_by_code, old_component, new_component
    )
    frequency_changes = _frequency_changes(request, current_group)
    quota_changes = _quota_changes(session, batch, request)
    _reclassify_group_codes(
        session,
        actor,
        request.reason,
        current,
        desired,
        required,
        items_by_code,
        new_component,
        new_system,
    )
    _apply_group_frequencies(
        session, actor, request, old_component, new_component, frequency_changes
    )
    if normalized_independent_policy and request.independent_policy:
        _set_independent_policy_record(
            session,
            actor,
            current_component=old_component,
            policy=normalized_independent_policy,
            reason=request.reason,
            expected_version=request.independent_policy.expected_version,
        )

    _apply_group_quotas(session, actor, request, old_component, new_component, quota_changes)
    _sync_compatibility_subject(
        session, actor, old_component, new_component, new_system, required, desired
    )
    _catalog(session, batch)
    _apply_group_variants(session, batch, actor, request, desired, new_component, new_system)
    if request.recalculate:
        _enqueue(session, batch, actor, f"controlled:{new_component}")
    else:
        _enqueue_compatibility(
            session, batch, actor, "component_correction", f"controlled:{new_component}"
        )
        _enqueue_projection(
            session, batch, actor, "component_correction", f"controlled:{new_component}"
        )
    session.commit()
    return _controlled_detail(session, batch, new_component)


@router.post("/agrupados/desasociar-codigos")
def detach_controlled_component_codes(
    request: ControlledComponentDetachCodesWrite,
    session: DatabaseSession,
) -> dict[str, int]:
    _lock_catalog_classifications(session)
    actor = _ensure_actor(session)
    session.refresh(actor, with_for_update=True)
    batch = _latest_batch(session)
    if batch.batch_key != request.expected_batch_key:
        raise HTTPException(409, "Las fuentes cambiaron. Vuelve a abrir el componente.")
    component = normalized_component(request.component)
    system = normalized_component(request.system)
    group, items = _editable_group(session, batch, component, component)
    if group.system != system or len(group.systems) > 1:
        raise HTTPException(409, "El sistema del componente cambió. Vuelve a abrirlo.")
    current = set(group.codes)
    _check_group_membership(current, request.expected_codes)
    items_by_code = {item.code: item for item in items}
    _check_classification_versions(request.classification_versions, current, set(), items_by_code)
    _apply_group_classifications(
        session,
        actor,
        dict.fromkeys(sorted(current), ("", "")),
        items_by_code,
        "Desasociar todos los códigos",
    )
    subject_id = _ensure_empty_component_subject(session, component, system)
    _enqueue(session, batch, actor, f"controlled:{subject_id}")
    session.commit()
    return {"detached": len(current)}


@router.patch("/{code}/estado", response_model=ComponentDetailRead)
def set_code_state(code: str, request: ComponentCodeStateWrite, session: DatabaseSession):
    batch = _latest_batch(session)
    normalized = normalized_code(code)
    _detail(session, batch, normalized)
    actor = _ensure_actor(session)
    session.refresh(actor, with_for_update=True)
    row = session.scalar(
        select(ComponentCodeState).where(ComponentCodeState.code == normalized).with_for_update()
    )
    if (row.version if row else None) != request.expected_version:
        raise HTTPException(409, "El estado del código cambió. Vuelve a abrirlo antes de guardar.")
    if (row.is_active if row else True) == request.active:
        return _detail(session, batch, normalized)
    previous = {
        "code": normalized,
        "active": row.is_active if row else True,
        "version": row.version if row else None,
    }
    if row is None:
        row = ComponentCodeState(
            code=normalized,
            is_active=request.active,
            reason=request.reason.strip(),
            updated_by=actor.id,
        )
        session.add(row)
    else:
        row.is_active = request.active
        row.version += 1
        row.reason = request.reason.strip()
        row.updated_by = actor.id
    session.flush()
    from allin_persistence.compatibility import audit

    audit(
        session,
        actor.id,
        "component_code_state",
        normalized,
        "code_reactivated" if request.active else "code_deactivated",
        previous,
        {"code": normalized, "active": row.is_active, "version": row.version, "reason": row.reason},
    )
    _enqueue_projection(session, batch, actor, "component_code_state", normalized)
    session.commit()
    return _detail(session, batch, normalized)


@router.get("/{code}/clasificacion-variantes", response_model=CodeVariantOptionsRead)
def code_classification_variants(
    code: str, component: str, session: DatabaseSession, system: str = ""
) -> CodeVariantOptionsRead:
    variants = list(
        session.scalars(
            select(ComponentVariant)
            .join(CompatibilitySubject)
            .where(
                CompatibilitySubject.component == normalized_component(component),
                CompatibilitySubject.system == normalized_component(system),
                ComponentVariant.is_active.is_(True),
            )
            .order_by(ComponentVariant.name, ComponentVariant.id)
        )
    )
    policy = session.scalar(
        select(CompatibilityPolicy).where(CompatibilityPolicy.code == normalized_code(code))
    )
    return CodeVariantOptionsRead(
        variants=[CodeVariantOptionRead(id=v.id, name=v.name, version=v.version) for v in variants],
        current_variant_id=(
            policy.variant_id
            if policy and any(v.id == policy.variant_id for v in variants)
            else None
        ),
        policy_version=policy.version if policy else None,
    )


def _classification_for_code(session, normalized):
    _, _, classification_records = _active_rules(session)
    record = classification_records.get(normalized)
    if record is None:
        record = session.scalar(
            select(ComponentClassificationOverride).where(
                ComponentClassificationOverride.code == normalized
            )
        )
    return record


def _classification_equivalents(normalized, record, values):
    equivalents = {
        code for value in values if (code := normalized_code(value)) and code != normalized
    }
    if record and record.code != normalized:
        equivalents.add(normalized)
        equivalents.discard(record.code)
    return sorted(equivalents)


def _correct_code_classification(session, actor, normalized, component, system, request):
    record = _classification_for_code(session, normalized)
    if record and record.is_active and request.expected_version != record.version:
        raise HTTPException(
            status_code=409,
            detail="La clasificación cambió mientras la estabas revisando. Vuelve a abrirla.",
        )
    equivalents = _classification_equivalents(normalized, record, request.equivalent_codes)
    return _write_classification_record(
        session, actor, record, normalized, component, system, equivalents, request.reason
    )


def _correct_code_variant(session, batch, actor, request, component, system, normalized):
    if request.variant_assignment is not None:
        from allin_persistence.compatibility import assign_existing_code_variant

        try:
            assign_existing_code_variant(
                session,
                batch,
                actor,
                {
                    **request.variant_assignment.model_dump(mode="json"),
                    "component": component,
                    "system": system,
                    "code": normalized,
                    "reason": request.reason or "Asignar variante desde Código ERP",
                },
            )
        except ValueError as exc:
            raise HTTPException(409 if "versión" in str(exc).lower() else 422, str(exc)) from exc


def _enqueue_code_correction(session, batch, actor, record, recalculate, *, projection=True):
    identity = str(record.id)
    if recalculate:
        _enqueue(session, batch, actor, identity)
    else:
        _enqueue_compatibility(session, batch, actor, "component_correction", identity)
        if projection:
            _enqueue_projection(session, batch, actor, "component_correction", identity)


@router.post("/{code}/correccion", response_model=ComponentDetailRead)
def save_component_correction(
    code: str,
    request: ComponentCorrectionWrite,
    session: DatabaseSession,
) -> ComponentDetailRead:
    _lock_catalog_classifications(session)
    batch = _latest_batch(session)
    normalized = normalized_code(code)
    # Refuse accidental creation for a mistyped URL; equivalent codes may still be new.
    _detail(session, batch, normalized)
    component = normalized_component(request.component)
    _, catalog_items = _cached_component_snapshot(session, batch)
    try:
        system = resolve_classification_system(component, request.system, catalog_items)
    except ComponentOverrideConflict as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    actor = _ensure_actor(session)
    record = _correct_code_classification(session, actor, normalized, component, system, request)
    frequency = request.frequency
    if frequency:
        _set_frequency_record(
            session,
            actor,
            component=component,
            family=normalize_family(frequency.family),
            frequency_km=frequency.frequency_km,
            reason=frequency.reason,
            expected_version=frequency.expected_version,
        )
    # Validate the complete effective rules before committing the operational layer.
    session.flush()
    _catalog(session, batch)
    _correct_code_variant(session, batch, actor, request, component, system, normalized)
    _enqueue_code_correction(session, batch, actor, record, request.recalculate)
    session.commit()
    return _detail(session, batch, normalized)


def _restore_frequency_value(session, record):
    previous_frequency = None
    for event in session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.entity_type == "component_frequency",
            AuditEvent.entity_id == str(record.id),
        )
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
    ):
        candidate = event.previous_values or {}
        if candidate.get("active") and candidate.get("frequency_km"):
            previous_frequency = candidate
            break
    if previous_frequency is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "La frecuencia inicial no puede eliminarse. "
                "Edita el valor vigente si necesitas corregirla."
            ),
        )
    record.frequency_km = Decimal(str(previous_frequency["frequency_km"]))
    record.is_active = True


@router.post("/correcciones/{kind}/{correction_id}/deshacer")
def undo_component_correction(
    kind: Annotated[str, Path(pattern=r"^(classification|frequency)$")],
    correction_id: UUID,
    request: ComponentUndoWrite,
    session: DatabaseSession,
) -> dict[str, bool]:
    classification = kind == "classification"
    if classification:
        _lock_catalog_classifications(session)
    batch = _latest_batch(session)
    actor = _ensure_actor(session)
    model, serialize = (
        (ComponentClassificationOverride, _classification_snapshot)
        if classification
        else (ComponentFrequencyOverride, _frequency_snapshot)
    )
    record = session.get(model, correction_id)
    if record is None or not record.is_active:
        raise HTTPException(status_code=404, detail="La corrección ya no está activa.")
    if record.version != request.expected_version:
        raise HTTPException(status_code=409, detail="La corrección cambió. Actualiza el historial.")
    snapshot = serialize(record)
    if classification:
        record.is_active = False
    else:
        _restore_frequency_value(session, record)
    record.reason = request.reason
    record.version += 1
    record.updated_by = actor.id
    session.flush()
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type=f"component_{kind}",
            entity_id=str(record.id),
            action=f"{kind}_reverted",
            previous_values=snapshot,
            new_values=serialize(record),
        )
    )
    _enqueue_code_correction(
        session, batch, actor, record, request.recalculate, projection=classification
    )
    session.commit()
    return {"ok": True}
