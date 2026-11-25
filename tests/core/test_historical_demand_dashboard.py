import pytest
from allin_contracts.dashboard import CATALOG
from allin_core.dashboard import MissingDashboardFacts
from allin_core.historical_demand_dashboard import describe_historical_demand


def test_backing_kilometres_count_each_bus_once_and_respect_backing_unit():
    card = CATALOG["doc_13_km"]
    cohort = {"kind": "support", "months": 12, "unit": "L", "state": "Respaldo suficiente"}
    outputs = [
        {**cohort, "support_id": "FILTER-L"},
        {**cohort, "support_id": "OIL-L"},
        {**cohort, "support_id": "PARTS", "months": 24, "unit": "UN"},
    ]
    exposures = [
        dict(kind="exposure", support_id=key, padron=padron, distance=km)
        for key, padron, km in (
            ("FILTER-L", "1", "100"),
            ("OIL-L", "1", "100"),
            ("OIL-L", "2", "50"),
            ("PARTS", "3", "400"),
        )
    ]

    shown = describe_historical_demand(card, outputs + exposures, {"unit": "L"})

    assert shown["value"] == 150
    assert shown["unit"] == "km válidos"
    assert shown["sample"] == 2
    with pytest.raises(MissingDashboardFacts, match="ventanas de 12 y 24 meses"):
        describe_historical_demand(card, outputs + exposures, {})
