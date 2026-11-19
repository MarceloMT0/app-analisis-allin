"""Copy immutable source rows while assigning them to the new batch."""

from sqlalchemy import func, insert, literal, select

from allin_persistence.models import (
    ImportedMaintenance,
    ImportedOdometerReading,
    ImportedSourceRow,
    ImportedVehicle,
)

NORMALIZED = {
    "Flota": ImportedVehicle,
    "Kilometraje": ImportedOdometerReading,
    "HistoricoPreventivo": ImportedMaintenance,
}


def copy_source(session, base_id, batch_id, alias):
    raw = ImportedSourceRow.__table__
    source = (raw.c.batch_id == base_id, raw.c.source_alias == alias)
    count = session.scalar(select(func.count()).select_from(raw).where(*source))
    _copy(session, raw, batch_id, *source)
    if model := NORMALIZED.get(alias):
        _copy(session, model.__table__, batch_id, model.batch_id == base_id)
    return count


def _copy(session, table, batch_id, *filters):
    columns = [column for column in table.c if column.name not in {"id", "batch_id"}]
    session.execute(
        insert(table).from_select(
            [table.c.batch_id, *columns],
            select(literal(batch_id), *columns).where(*filters),
        )
    )
