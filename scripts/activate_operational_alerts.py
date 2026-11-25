"""Idempotent local activation, separate from migrations and private data seeds."""

import argparse
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from allin_contracts.alerts import AlertThresholds
from allin_core.operational_alerts import advance_timeline
from allin_persistence import Actor, CompatibilitySubject, DerivedPreventiveStatus
from allin_persistence.alert_models import AlertTechnicalSnapshot, OperationalAlertSettings
from allin_persistence.compatibility import (
    catalog_maps,
    declarations,
    effective_catalog,
    json_safe,
    profiles,
)
from allin_persistence.operational_alerts import enqueue_alerts, latest_run
from allin_persistence.publications import latest_batch
from sqlalchemy import select


def _activation_inputs(session, batch_id):
    base = latest_run(session, "preventive_status", batch_id)
    technical = latest_run(session, "component_compatibility", batch_id)
    if not base or not technical:
        raise ValueError("Prepara Preventivos y compatibilidad antes de activar Alertas.")
    cutoff_dates = session.scalars(
        select(DerivedPreventiveStatus.vehicle_component_sheet["cutoff_date"].as_string()).where(
            DerivedPreventiveStatus.calculation_run_id == base.id
        )
    )
    cutoff = max((date.fromisoformat(value) for value in cutoff_dates if value), default=None)
    if cutoff is None:
        raise ValueError("Falta el corte de Ficha.")
    return technical.id, cutoff


def _ensure_activation_catalog(session, actor_id, catalog):
    if session.get(Actor, actor_id) is None:
        session.add(Actor(id=actor_id, display_name="Administrador local"))
        session.flush()
    existing = {(s.component, s.system) for s in session.scalars(select(CompatibilitySubject))}
    for item in catalog.values():
        pair = item.effective_component, item.effective_system
        if pair[0] and pair not in existing:
            session.add(CompatibilitySubject(component=pair[0], system=pair[1], exclusions=[]))
            existing.add(pair)


def activate(session, actor_id, *, now=None):
    now = now or datetime.now(UTC)
    batch = latest_batch(session)
    if not batch:
        raise ValueError("Se necesita un lote publicado antes de activar Alertas.")
    current = session.get(OperationalAlertSettings, "global")
    if current:
        return current
    technical_id, cutoff = _activation_inputs(session, batch.id)
    catalog = effective_catalog(session, batch.id)
    _ensure_activation_catalog(session, actor_id, catalog)
    today = now.astimezone(ZoneInfo("America/Lima")).date()
    start = today + timedelta(days=1)
    current = OperationalAlertSettings(
        scope="global",
        thresholds=AlertThresholds().model_dump(),
        activated_at=now,
        compatibility_from=start,
        repeated_from=cutoff - timedelta(days=29),
        updated_by=actor_id,
    )
    session.add(current)
    session.flush()
    maps = catalog_maps(session)
    timeline = advance_timeline(
        None,
        profiles(session, batch.id, maps=maps),
        declarations(session, batch.id, catalog=catalog, maps=maps),
        start,
        cutoff,
        today,
    )
    session.add(
        AlertTechnicalSnapshot(
            batch_id=batch.id,
            source_run_id=technical_id,
            observed_through=cutoff,
            captured_at=now,
            payload=json_safe(timeline),
        )
    )
    enqueue_alerts(session, batch.id, actor_id, "activation", batch.id, pinned=True)
    return current


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    from allin_api.database import get_session_factory

    with get_session_factory()() as session:
        url = session.bind.url
        if (
            url.host not in {"127.0.0.1", "localhost"}
            or url.port != 5434
            or url.database != "allin_analisis"
        ):
            raise ValueError("Esta activación está limitada a la copia local 5434/allin_analisis.")
        from allin_api.config import get_settings

        current = activate(session, get_settings().allin_local_user_id)
        print(
            f"Incompatibilidades desde: {current.compatibility_from}; "
            f"salidas desde: {current.repeated_from}"
        )
        if args.apply:
            session.commit()
            print("Activación guardada; publicación solicitada al worker.")
        else:
            session.rollback()
            print("Revisión terminada sin guardar. Usa --apply para activar.")


if __name__ == "__main__":
    main()
