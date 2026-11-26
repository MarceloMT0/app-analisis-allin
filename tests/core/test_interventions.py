from dataclasses import replace
from datetime import date
from uuid import uuid4

import pytest
from allin_core.component_code_usage import build_component_code_usages
from allin_core.component_progress import item_progress
from allin_core.component_workspace import resolve_vehicle_frequency
from allin_core.interventions import adapt_frequencies, odometer_reference, renewal_life
from test_component_progress import context, item


def test_odometer_reference_never_invents_missing_or_invalid_readings():
    day = date(2026, 10, 1)
    prior = date(2026, 9, 30)
    assert odometer_reference(0, day, day) == dict(odometer_km=0, reading_date=day, exact_date=True)
    assert odometer_reference(100_000_000, prior, day) == dict(
        odometer_km=100_000_000, reading_date=prior, exact_date=False
    )
    for total, reading in [
        (None, None),
        (-1, day),
        (100_000_001, day),
        (float("nan"), day),
        (1, date(2026, 10, 2)),
    ]:
        assert odometer_reference(total, reading, day) == dict(
            odometer_km=None, reading_date=None, exact_date=False
        )


def test_explicit_renewal_accepts_the_positive_fraction_and_inclusive_maximum():
    assert renewal_life(None, "repair", 0.5) == 0.5
    assert renewal_life(None, "new", 10_000_000) == 10_000_000
    for invalid in (0, -1, 10_000_001, float("inf")):
        with pytest.raises(ValueError, match="Indica una vida válida en km"):
            renewal_life(15000, "repair", invalid)


def test_historical_adaptation_keeps_different_and_unknown_code_values():
    general, exceptions = adapt_frequencies(
        {
            "A": {"X": 100, "Y": 100, "Z": 100},
            "B": {"X": 200, "Y": None, "Z": 100},
            "C": {"X": 200, "Y": 100},
        }
    )
    assert general == 100
    assert exceptions == {"B": {"X": 200, "Y": None}, "C": {"X": 200}}
    assert adapt_frequencies({"D": {"X": None}, "E": {}}) == (None, {"D": {"X": None}})
    assert adapt_frequencies({"F": {"X": 200, "Y": 100}}) == (100, {"F": {"X": 200}})


def intervention(**values):
    return {
        "id": str(uuid4()),
        "padron": "QA-1",
        "component": "FILTRO",
        "system": "MOTOR",
        "performed_on": "2026-09-02",
        "odometer_km": 1100,
        "life_km": 50,
        "condition": "repair",
        "code": "",
        "campaign_name": "Radiadores",
        "notes": "Trabajo externo",
        "updated_at": "2026-09-02",
        "base_frequency_km": 100,
        **values,
    }


def test_repair_renews_life_and_keeps_erp_source_and_history_intact():
    original = context()
    row = intervention()
    updated = replace(original, interventions=[row])
    progress = item_progress(item(), "QA", "QA-1", updated)["progress"]
    assert progress["distance_km"] == 50
    assert progress["frequency_km"] == 50
    assert progress["percent"] == 100
    assert progress["evidence"]["kind"] == "manual_intervention"
    assert progress["evidence"]["quantity"] is None
    assert progress["evidence"]["codes"] == ["FILTER.N"]
    assert original.latest == updated.latest
    assert original.historical_events == updated.historical_events
    assert build_component_code_usages(original, []) == build_component_code_usages(updated, [])


def test_new_external_closes_previous_code_and_later_erp_supersedes_intervention():
    row = intervention(condition="new", code="OTHER", life_km=100)
    updated = replace(context(), interventions=[row])
    usages = build_component_code_usages(updated, [])
    prior = next(r for r in usages if r["code"] == "FILTER.N")
    assert prior["status"] == "reemplazado"
    assert prior["end"]["kind"] == "manual_intervention"
    earlier = replace(context(), interventions=[{**row, "performed_on": "2026-08-31"}])
    assert (
        item_progress(item(), "QA", "QA-1", earlier)["progress"]["evidence"]["kind"]
        == "erp_evidence"
    )


def test_future_or_invalid_reading_does_not_publish_fabricated_distance():
    future = replace(context(), interventions=[intervention(performed_on="2026-12-01")])
    assert (
        item_progress(item(), "QA", "QA-1", future)["progress"]["evidence"]["kind"]
        == "erp_evidence"
    )
    invalid = replace(context(), interventions=[intervention(odometer_km=99999)])
    assert item_progress(item(), "QA", "QA-1", invalid)["progress"]["distance_km"] is None


def test_historical_adaptation_does_not_reactivate_retired_family_overrides():
    assert renewal_life(15000, "repair") == 7500
    assert renewal_life(15000, "new") == 15000
    assert renewal_life(15000, "repair", 9000) == 9000
    with pytest.raises(ValueError):
        renewal_life(None, "repair")
    families = {"A": {"X": 100, "Y": 100}, "B": {"X": 200, "Y": None}}
    general, exceptions = adapt_frequencies(families)
    settings = {"default_frequency_km": general, "family_frequencies": exceptions}
    assert general == 100
    for family, codes in families.items():
        for code, _km in codes.items():
            assert (
                resolve_vehicle_frequency(settings, code, None, {"family": {"value": family}})["km"]
                == general
            )
