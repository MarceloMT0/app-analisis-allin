from collections import Counter

import pytest
from allin_persistence.performance_models import PublishedQueryData
from allin_worker import stock
from test_compatibility_api import db as db
from test_stock_view import seed_stock


def test_stock_accepts_the_legacy_frozen_catalog_representation():
    modern = {"effective_component": "FILTRO", "is_active": True}
    frozen = (
        "ComponentCatalogItem(effective_component='FILTRO', effective_system='MOTOR', "
        "status='correct', is_active=True, provenance='QA')"
    )
    assert stock.catalog_snapshot({"MODERN": modern, "LEGACY": frozen, "UNKNOWN": None}) == {
        "MODERN": modern,
        "LEGACY": {
            "effective_component": "FILTRO",
            "effective_system": "MOTOR",
            "status": "correct",
            "is_active": True,
        },
    }
    with pytest.raises(ValueError, match="Catálogo congelado"):
        stock.catalog_snapshot({"LEGACY": "OtherConstructor()"})


def test_stock_prepares_each_location_once_for_all_three_horizons(db, monkeypatch):
    factory, _, batch = db
    calls = Counter()
    location_matches = stock.location_matches

    def observe(row, warehouse, sector):
        calls[row["row_number"], warehouse, sector] += 1
        return location_matches(row, warehouse, sector)

    monkeypatch.setattr(stock, "location_matches", observe)
    published, _, _ = seed_stock(factory, batch, count=2)
    with factory() as session:
        facts = session.get(PublishedQueryData, (published, "stock-ready", ""))
        assert facts.payload["warehouses"] == ["A"]
        assert facts.payload["sectors"] == {"A": ["1"]}
    assert calls and set(calls.values()) == {1}
