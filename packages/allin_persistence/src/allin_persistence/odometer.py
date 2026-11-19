"""Read the frozen calculation batch without materializing ORM objects."""

from collections import Counter

from allin_core import OdometerReading
from sqlalchemy import select

from allin_persistence.models import ImportedOdometerReading as Reading


def _rows(session, batch_id, padrones):
    return session.execute(
        select(Reading.padron, Reading.reading_date, Reading.distance_km, Reading.source_row_number)
        .where(Reading.batch_id == batch_id, Reading.padron.in_(padrones))
        .order_by(Reading.padron, Reading.reading_date, Reading.source_row_number)
        .execution_options(yield_per=5000)
    )


def read_odometer_batch(session, batch_id, padrones):
    readings = {padron: [] for padron in dict.fromkeys(padrones)}
    counts = Counter()
    if not readings:
        return readings, counts
    for padron, day, distance, row_number in _rows(session, batch_id, readings):
        readings[padron].append(OdometerReading(day, float(distance), row_number))
        counts[day] += 1
    return readings, counts
