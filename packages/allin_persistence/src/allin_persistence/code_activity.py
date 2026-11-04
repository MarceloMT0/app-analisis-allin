"""Batch-independent lifecycle state for exact ERP codes."""

from sqlalchemy import select

from allin_persistence import ComponentCodeState


def activity_states(session):
    return {
        row.code: (row.is_active, row.version)
        for row in session.scalars(select(ComponentCodeState))
    }


def inactive_codes(session):
    return set(
        session.scalars(
            select(ComponentCodeState.code).where(ComponentCodeState.is_active.is_(False))
        )
    )
