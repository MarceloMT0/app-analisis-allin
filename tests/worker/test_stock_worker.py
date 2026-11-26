from collections import Counter
from uuid import uuid4

import pytest
from allin_persistence import CalculationRun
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


@pytest.mark.parametrize("frozen", ["1", "namespace.ComponentCatalogItem()"])
def test_stock_rejects_invalid_legacy_catalog_representations(frozen):
    with pytest.raises(ValueError, match="Catálogo congelado"):
        stock.catalog_snapshot({"LEGACY": frozen})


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


@pytest.mark.parametrize(
    ("field", "value"),
    [("status", "failed"), ("published_at", None), ("calculation_type", "component_compatibility")],
)
def test_stock_rejects_invalid_pinned_demand_even_if_the_pair_was_already_published(
    db, field, value
):
    factory, _, batch = db
    published, snapshot_id, preventive_id = seed_stock(factory, batch, count=1)
    with factory.begin() as session:
        preventive = session.get(CalculationRun, preventive_id)
        setattr(preventive, field, value)
        session.flush()
        with pytest.raises(ValueError, match="Las fuentes fijadas"):
            stock.prepare_stock(session, snapshot_id, preventive_id)
        assert session.get(CalculationRun, published).status == "published"
        assert session.get(PublishedQueryData, (published, "stock-ready", "")) is not None


@pytest.mark.parametrize("missing", ["capture", "preventive"])
def test_stock_reports_unavailable_pinned_sources(db, missing):
    factory, _, batch = db
    _, snapshot_id, preventive_id = seed_stock(factory, batch, count=1)
    with factory() as session, pytest.raises(ValueError, match="Las fuentes fijadas"):
        stock.prepare_stock(
            session,
            uuid4() if missing == "capture" else snapshot_id,
            uuid4() if missing == "preventive" else preventive_id,
        )
