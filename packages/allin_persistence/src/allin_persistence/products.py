"""Resolve explicit immutable product origins; legacy runs resolve to themselves."""

from sqlalchemy import func, select

from allin_persistence.models import CalculationRun
from allin_persistence.performance_models import CalculationProductReference, PublishedQueryData
from allin_persistence.publications import latest_run_statement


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


def previous_preventive_marker(session, product, kind):
    latest = (
        latest_run_statement("preventive_status")
        .with_only_columns(CalculationRun.id)
        .scalar_subquery()
    )
    marker = session.execute(
        select(PublishedQueryData.calculation_run_id, PublishedQueryData.payload).where(
            PublishedQueryData.calculation_run_id == product_run_expression(latest, product),
            PublishedQueryData.kind == kind,
            PublishedQueryData.identity == "",
        )
    ).one_or_none()
    return (marker.calculation_run_id, marker.payload) if marker else (None, {})
