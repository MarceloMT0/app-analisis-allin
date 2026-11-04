"""Expand immutable shared evidence for both legacy and compact publications."""

from sqlalchemy import select

from allin_persistence.performance_models import CompatibilityPolicySnapshot
from allin_persistence.technical_models import DerivedTechnicalProfile


def expanded_payloads(session, rows):
    rows = list(rows)
    identities = {r.policy_snapshot_id for r in rows if r.policy_snapshot_id}
    policies = (
        {
            r.id: r.payload
            for r in session.scalars(
                select(CompatibilityPolicySnapshot).where(
                    CompatibilityPolicySnapshot.id.in_(identities)
                )
            )
        }
        if identities
        else {}
    )
    profiles = {}
    runs = {r.calculation_run_id for r in rows if r.policy_snapshot_id}
    padrones = {r.padron for r in rows if r.policy_snapshot_id}
    if runs:
        profiles = {
            (r.calculation_run_id, r.padron): r.payload
            for r in session.scalars(
                select(DerivedTechnicalProfile).where(
                    DerivedTechnicalProfile.calculation_run_id.in_(runs),
                    DerivedTechnicalProfile.padron.in_(padrones),
                )
            )
        }
    result = []
    for row in rows:
        payload = dict(row.payload)
        if row.policy_snapshot_id:
            profile = profiles[(row.calculation_run_id, row.padron)]
            payload.update(
                declared_policy=policies[row.policy_snapshot_id],
                plate=profile["plate"],
                profile={
                    key: profile["fields"][key]
                    for key in ("engine_make", "gearbox_make", "gearbox_model", "chassis")
                },
            )
        result.append(payload)
    return result
