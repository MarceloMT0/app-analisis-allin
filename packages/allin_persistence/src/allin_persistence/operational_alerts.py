"""Operational configuration and source dependencies shared by API and worker."""

from datetime import UTC, datetime

from allin_contracts.alerts import AlertThresholds
from sqlalchemy import select

from allin_persistence.alert_models import OperationalAlertSettings
from allin_persistence.publications import latest_run as latest_run
from allin_persistence.revisions import revision_key

PREVENTIVE_DOMAINS = (
    "classification",
    "frequency",
    "technical",
    "plan",
    "maintenance",
    "consumption",
    "minimum_quantity",
)
COMPATIBILITY_DOMAINS = ("classification", "compatibility", "technical")
ALERT_DOMAINS = (*PREVENTIVE_DOMAINS, "compatibility", "alert_policy")


def configuration(session):
    rows = list(session.scalars(select(OperationalAlertSettings)))
    general = next((r for r in rows if r.scope == "global"), None)
    return general, {
        "global": general.thresholds if general else AlertThresholds().model_dump(),
        "components": {
            str(r.subject_id): r.thresholds for r in rows if r.subject_id and r.thresholds
        },
    }


def enqueue_alerts(session, batch_id, actor_id, kind, entity, *, pinned=False):
    general = session.get(OperationalAlertSettings, "global")
    if not general or not general.activated_at:
        return None
    from allin_persistence.job_queue import enqueue_job

    return enqueue_job(
        session,
        batch_id,
        actor_id or general.updated_by,
        "operational_alerts",
        kind,
        entity,
        pinned=pinned,
    )


def source_revisions(session):
    return dict(revision_key(session, ALERT_DOMAINS))


def utc_now():
    return datetime.now(UTC)
