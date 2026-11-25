"""Read and edit the effective activities of a component for one family and MP."""

from dataclasses import dataclass
from datetime import UTC, datetime

from allin_contracts.component_plan import (
    MAX_PLAN_ITEMS,
    ComponentPlanActivityRead,
    ComponentPlanItemRead,
    ComponentPlanRead,
    ComponentPlanWrite,
)
from allin_core.component_plan import ComponentPlanSetting as CorePlanSetting
from allin_core.component_plan import (
    available_plan_slots,
    family_plan_slots,
    manual_plan_rows,
    plan_activity_key,
    source_activity_key,
)
from allin_core.identifiers import normalize_identifier
from allin_core.maintenance_package import PlanSourceRow, build_package_catalog
from allin_core.preventive_status import is_active, normalize_family
from allin_persistence.compatibility import audit, check_version
from allin_persistence.component_plan import ComponentPlanSetting
from fastapi import APIRouter, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from allin_api.routes.compatibility import _error, _writer
from allin_api.routes.component_workspace import _component_scope, _subject
from allin_api.routes.components import DatabaseSession, _enqueue, _latest_batch, _rows

router = APIRouter(prefix="/preventivos/componentes/mesa", tags=["componentes"])


@dataclass(slots=True)
class _PlanScope:
    codes: dict
    families: dict[str, list[str]]
    family: str
    mp: str
    imported: dict[str, list[PlanSourceRow]]
    settings: dict[str, ComponentPlanSetting]
    activities: dict[tuple, ComponentPlanActivityRead]

    def rows(self, mp):
        setting = self.settings.get(mp)
        manual = (
            manual_plan_rows(
                CorePlanSetting(setting.id, "", "", self.family, mp, setting.mode, setting.items),
                self.codes,
            )
            if setting and setting.items
            else []
        )
        keys = {source_activity_key(row.values) for row in manual}
        return [
            row for row in self.imported.get(mp, ()) if source_activity_key(row.values) not in keys
        ] + manual


def _plan_scope(session, batch, codes, family, maintenance_type, subject):
    plan = _rows(session, batch.id, "PlanComponentes")
    families = available_plan_slots(
        plan,
        _rows(session, batch.id, "PlanSecuencia"),
        _rows(session, batch.id, "PlanEspeciales"),
    )
    if family:
        family = normalize_family(family)
    else:
        assigned_families = {
            normalize_family(value) for item in codes.values() for value in item.families
        }
        family = next((value for value in families if value in assigned_families), "") or next(
            iter(families), ""
        )
    options = families.get(family, [])
    mp = maintenance_type.strip().upper()
    if (family and family not in families) or (mp and mp not in options):
        raise HTTPException(422, "Selecciona una familia y un MP definidos en el plan.")
    activities = {}

    def add_activity(activity, activity_type):
        activity_type = normalize_identifier(activity_type)
        key = plan_activity_key("", activity, activity_type)[1:]
        if key[0] and key[1] and key[1] != ("SIN TIPO",):
            activities.setdefault(
                key, ComponentPlanActivityRead(activity=activity, activity_type=activity_type)
            )

    for source in plan:
        row = source.values
        if normalize_family(row.get("FAMILIA")) == family and is_active(row.get("ACTIVO_PLAN")):
            add_activity(normalize_identifier(row.get("ACTIVIDADES")), row.get("TIPOS_ACTIVIDAD"))
    settings = {}
    conditions = [ComponentPlanSetting.mode.in_(("manual", "excluded"))]
    if subject:
        conditions.append(ComponentPlanSetting.subject_id == subject.id)
    for setting in session.scalars(
        select(ComponentPlanSetting).where(ComponentPlanSetting.family == family, or_(*conditions))
    ):
        if subject and setting.subject_id == subject.id:
            settings[setting.maintenance_type] = setting
        for item in setting.items:
            add_activity(item["activity"], item["activity_type"])
    scope = _PlanScope(
        codes, families, family, mp, family_plan_slots(plan, codes, family), settings, activities
    )
    if not mp and options:
        scope.mp = next((option for option in options if scope.rows(option)), options[0])
    return scope


def _plan_read(batch, scope):
    family, mp = scope.family, scope.mp
    setting = scope.settings.get(mp)
    entries = build_package_catalog(scope.rows(mp), []).get((family, mp), ())
    excluded = bool(setting and setting.mode == "excluded")
    return ComponentPlanRead(
        batch_key=batch.batch_key,
        families=scope.families,
        family=family,
        maintenance_type=mp,
        included=bool(entries) and not excluded,
        excluded=excluded,
        items=[
            ComponentPlanItemRead(
                source_row=item.source_row,
                code=item.code,
                activity=item.activity,
                activity_types=item.activity_types,
                quantity=item.quantity,
                unit=item.unit,
                source="manual" if item.source_row < 0 else "imported",
            )
            for item in entries
        ],
        version=setting.version if setting else None,
        mp_versions={
            mp: scope.settings[mp].version if mp in scope.settings else None
            for mp in scope.families.get(family, ())
        },
        activities=[scope.activities[key] for key in sorted(scope.activities)],
    )


@router.get("/plan", response_model=ComponentPlanRead)
def read_component_plan(
    component: str,
    system: str,
    session: DatabaseSession,
    family: str = "",
    maintenance_type: str = "",
):
    batch = _latest_batch(session)
    codes = _component_scope(session, batch, component, system)
    return _plan_read(
        batch,
        _plan_scope(
            session,
            batch,
            codes,
            family,
            maintenance_type,
            _subject(session, component, system),
        ),
    )


@router.put("/plan", response_model=ComponentPlanRead)
def save_component_plan(payload: ComponentPlanWrite, session: DatabaseSession):
    actor, batch = _writer(session), _latest_batch(session)
    if payload.expected_batch_key != batch.batch_key:
        raise HTTPException(409, "El lote cambió. Actualiza antes de guardar.")
    codes = _component_scope(session, batch, payload.component, payload.system)
    try:
        subject = _subject(session, payload.component, payload.system, create=True)
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) != "23505":
            raise
        raise HTTPException(409, "El componente cambió. Actualiza antes de guardar.") from exc
    scope = _plan_scope(
        session,
        batch,
        codes,
        payload.family,
        payload.maintenance_type,
        subject,
    )
    versions = {scope.mp: payload.expected_version, **payload.additional_mp_versions}
    if scope.mp in payload.additional_mp_versions or any(
        mp not in scope.families[scope.family] for mp in versions
    ):
        raise HTTPException(422, "Selecciona los MP definidos para esta familia.")
    try:
        if (payload.items and not payload.included) or (
            payload.additional_mp_versions and not payload.items
        ):
            raise ValueError("Indica las actividades que quieres agregar a los MP seleccionados.")
        additions = _plan_additions(payload.items, scope)
        changes = []
        for mp, expected in versions.items():
            setting = scope.settings.get(mp)
            check_version(setting, expected)
            rows = scope.rows(mp)
            included = bool(rows) and (not setting or setting.mode != "excluded")
            if payload.included == included and not additions:
                continue
            if payload.included and not rows and not additions:
                raise ValueError("Agrega una actividad para incluir el componente en este MP.")
            items = setting.items if setting else []
            if additions:
                keys = {source_activity_key(row.values) for row in rows}
                if keys.intersection(additions):
                    raise ValueError(f"Una de las actividades ya está asociada al código en {mp}.")
                if len(items) + len(additions) > MAX_PLAN_ITEMS:
                    raise ValueError(
                        f"Se permiten hasta {MAX_PLAN_ITEMS} actividades creadas en Allin por MP."
                    )
                items = [*items, *additions.values()]
            changes.append((mp, setting, items))
        if not changes:
            return _plan_read(batch, scope)
        for mp, setting, items in changes:
            before = (
                {"mode": setting.mode, "items": setting.items, "version": setting.version}
                if setting
                else None
            )
            if setting is None:
                setting = ComponentPlanSetting(
                    subject_id=subject.id, family=scope.family, maintenance_type=mp
                )
                session.add(setting)
                scope.settings[mp] = setting
            else:
                setting.version += 1
            setting.mode = ("manual" if items else "inherited") if payload.included else "excluded"
            setting.items = items
            setting.updated_by, setting.updated_at = actor.id, datetime.now(UTC)
            session.flush()
            audit(
                session,
                actor.id,
                "component_plan",
                setting.id,
                "activity_added" if additions else "included" if payload.included else "excluded",
                before,
                {
                    "component": subject.component,
                    "system": subject.system,
                    "family": scope.family,
                    "maintenance_type": mp,
                    "mode": setting.mode,
                    "items": items,
                    "version": setting.version,
                },
            )
        for (_, activity, types), item in additions.items():
            scope.activities.setdefault(
                (activity, types),
                ComponentPlanActivityRead(
                    activity=item["activity"], activity_type=item["activity_type"]
                ),
            )
        _enqueue(session, batch, actor, str(scope.settings[changes[0][0]].id), "component_plan")
        session.commit()
        return _plan_read(batch, scope)
    except ValueError as exc:
        _error(exc)


def _plan_additions(items, scope):
    additions = {}
    for item in items:
        key = plan_activity_key(item.code, item.activity, item.activity_type)
        code, _, activity_types = key
        if code not in scope.codes:
            raise ValueError("Selecciona un código del componente y sistema.")
        if item.activity_source == "existing":
            existing = scope.activities.get(key[1:])
            if not existing:
                raise ValueError("La actividad ya no está disponible. Actualiza el plan.")
            activity, activity_type = existing.activity, existing.activity_type
        else:
            if (
                len(activity_types) != 1
                or "|" in item.activity_type
                or activity_types == ("SIN TIPO",)
            ):
                raise ValueError("Indica un tipo de actividad por entrada.")
            activity, activity_type = item.activity, activity_types[0]
        if "CAMBIO" in activity_types and item.quantity is None:
            raise ValueError("Indica la cantidad de repuestos para el cambio.")
        if key in additions:
            raise ValueError("La misma actividad y código aparecen más de una vez.")
        additions[key] = {
            "code": code,
            "activity": activity,
            "activity_type": activity_type,
            "quantity": item.quantity,
            "unit": item.unit,
        }
    return additions
