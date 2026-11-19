"""Resolve explicit immutable product origins; legacy runs resolve to themselves."""

from sqlalchemy import func, select

from allin_persistence.performance_models import CalculationProductReference


def product_run_id(session, run_id, product):
    row = session.get(CalculationProductReference, (run_id, product))
    return row.source_run_id if row else run_id


def product_run_expression(run_id, product, *, fallback=None):
    source = (
        select(CalculationProductReference.source_run_id)
        .where(
            CalculationProductReference.calculation_run_id == run_id,
            CalculationProductReference.product == product,
        )
        .scalar_subquery()
    )
    return func.coalesce(source, run_id if fallback is None else fallback)
