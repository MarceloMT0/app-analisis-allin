"""Worker-only publication of immutable historical-demand query facts."""

from itertools import batched

from sqlalchemy import insert

from allin_persistence.bulk_publication import copy_table_rows
from allin_persistence.performance_models import PublishedQueryData


def _publication_rows(run_id, product):
    for i, row in enumerate(product["rows"]):
        yield dict(
            calculation_run_id=run_id, kind="historical-demand-row", identity=f"{i:09}", payload=row
        )
    yield dict(
        calculation_run_id=run_id,
        kind="historical-demand-ready",
        identity="",
        payload={k: v for k, v in product.items() if k not in ("rows", "events")},
    )
    # Evidence remains independently pageable; dashboard facts never download it.
    for i, row in enumerate(product["events"]):
        yield dict(
            calculation_run_id=run_id,
            kind="historical-demand-event",
            identity=f"{i:09}",
            payload=row,
        )


def prepare_historical_demand(session, run_id, product):
    rows = _publication_rows(run_id, product)
    if session.get_bind().dialect.name == "postgresql":
        copy_table_rows(
            session,
            PublishedQueryData.__table__,
            ("calculation_run_id", "kind", "identity", "payload"),
            rows,
        )
    else:
        for batch in batched(rows, 500):
            session.execute(insert(PublishedQueryData), list(batch))
