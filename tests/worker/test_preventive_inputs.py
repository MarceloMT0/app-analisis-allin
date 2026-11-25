from datetime import date
from types import SimpleNamespace

import pytest
from allin_core import OdometerReading
from allin_core.maintenance_package import PlanSourceRow
from allin_core.source_fingerprints import VERSION
from allin_worker.preventive_inputs import source_fingerprints


@pytest.mark.parametrize("changed", [None, "sales", "odometer"])
def test_source_fingerprints_prepare_first_and_verify_full_sources_independently(changed):
    day = date(2026, 9, 3)
    counts = {day: 20}

    def read_sales(quantity=1):
        return [PlanSourceRow(2, {"Fecha Movimiento": day.isoformat(), "Cantidad": quantity})]

    def read_odometer(distance=1000):
        return {"500": [OdometerReading(day, distance, 2)]}, counts

    batch = SimpleNamespace(manifest={})
    full = SimpleNamespace(force=True, metrics={})
    expected = source_fingerprints(full, batch, read_sales, read_odometer)
    km, sales, operational_sales, sales_dates, km_dates = expected
    batch.manifest = {
        "calculation_sources": {
            "version": VERSION,
            "erp_digest": sales,
            "erp_operational_digest": operational_sales,
            "km_padrones": km,
            "salidas_dates": {day.isoformat(): sales_dates[day]},
            "km_dates": {day.isoformat(): km_dates[day]},
        }
    }

    def unexpected_read():
        pytest.fail("A current manifest should be checked before loading the sources")

    partial = SimpleNamespace(force=False, metrics={})
    assert source_fingerprints(partial, batch, unexpected_read, unexpected_read) == expected

    source_fingerprints(
        full,
        batch,
        lambda: read_sales(quantity=2 if changed == "sales" else 1),
        lambda: read_odometer(distance=2000 if changed == "odometer" else 1000),
    )
    assert full.metrics["verify_source_content"]["matches_import"] is (changed is None)
