from collections import Counter
from dataclasses import replace
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import pytest
from allin_core.maintenance_package import PlanSourceRow
from allin_core.preventive_status import OdometerReading
from allin_core.projection import select_compatible_replacement
from allin_core.source_fingerprints import VERSION, SourceScopes
from allin_persistence import Base, CompatibilitySubject
from allin_worker import replacement_choices
from allin_worker.preventive_inputs import (
    freeze_operational_inputs,
    frozen_subject_values,
    selected_cutoff,
    source_fingerprints,
)
from allin_worker.replacement_choices import ReplacementChoices
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from test_analysis_artifacts import _movement
from test_phase_cache import _new_cache
from test_phase_cache import db as db


def test_frozen_operations_include_primary_key_order_and_exclude_non_operation_tables():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            session.add_all(
                CompatibilitySubject(id=UUID(int=identity), component=component, system="MOTOR")
                for identity, component in ((9, "QA B"), (2, "QA A"))
            )
            session.commit()
            run = SimpleNamespace(batch_id=UUID(int=1))
            cutoff, frozen = freeze_operational_inputs(session, run, postgres=False)
            assert run.operations_cutoff_at == cutoff
            assert frozen["operations_cutoff_at"] == cutoff.isoformat()
            assert frozen["batch_id"] == str(run.batch_id)
            assert dict(frozen["revisions"])["compatibility"] > 0
            operations = frozen["operations"]
            assert operations
            assert all(name.startswith("operation_") for name in operations)
            assert "operation_domain_revisions" not in operations
            assert [row["component"] for row in operations["operation_compatibility_subjects"]] == [
                "QA A",
                "QA B",
            ]
    finally:
        engine.dispose()


def test_subject_values_preserve_explicit_zero_and_ignore_unknown_or_missing_subject_values():
    known, unknown = UUID(int=1), UUID(int=2)
    subject = ("FILTRO", "MOTOR")
    rows = [
        {"subject_id": known, "default_quantity": 0},
        {"subject_id": known, "default_quantity": None},
        {"subject_id": unknown, "default_quantity": 4},
    ]
    assert frozen_subject_values(rows, {str(known): subject}, "default_quantity") == {subject: 0}


def _raw_inputs():
    cutoff = date(2026, 9, 3)
    sales = [
        PlanSourceRow(2, {"Fecha Movimiento": cutoff.isoformat(), "Cantidad": 1, "Sede": "LIMA"}),
        PlanSourceRow(3, {"Fecha Movimiento": "invalid date", "Cantidad": 4}),
    ]
    readings = {"500": [OdometerReading(cutoff, 81, 2)]}
    evidence = SourceScopes("Salidas")
    for row in sales:
        evidence.add(row.row_number, row.values)
    return sales, (readings, {cutoff: 1}), evidence.manifest()["erp"]


@pytest.mark.parametrize(
    ("dialect", "compatible_erp", "staged", "sales_reads"),
    [
        ("sqlite", False, False, 1),
        ("sqlite", True, True, 0),
        ("postgresql", False, True, 1),
    ],
)
def test_prepared_source_versions_drive_exact_loader_budget_and_staging(
    dialect, compatible_erp, staged, sales_reads
):
    sales, readings, erp = _raw_inputs()
    previous = {
        "calculation_sources": {"version": "old"},
        "erp_sources": {**erp, "source_version": VERSION if compatible_erp else "old"},
        "other": "untouched",
    }
    batch = SimpleNamespace(manifest=previous)
    read_sales, read_km = Mock(return_value=sales), Mock(return_value=readings)
    bind = SimpleNamespace(dialect=SimpleNamespace(name=dialect))
    phases = SimpleNamespace(
        force=False, metrics={}, session=SimpleNamespace(get_bind=lambda: bind)
    )

    result = source_fingerprints(phases, batch, read_sales, read_km)
    assert read_sales.call_count == sales_reads
    read_km.assert_called_once()
    assert result[1:3] == (erp["digest"], erp["operational_digest"])
    assert result[3] == result[4] == {date(2026, 9, 3): 1}
    if staged:
        assert batch.manifest["calculation_sources"]["version"] == VERSION
        assert batch.manifest["other"] == "untouched"
        staged_manifest = batch.manifest
        read_sales.reset_mock()
        read_km.reset_mock()
        assert source_fingerprints(phases, batch, read_sales, read_km) == result
        assert batch.manifest is staged_manifest
        read_sales.assert_not_called()
        read_km.assert_not_called()
    else:
        assert batch.manifest == previous


def test_selected_cutoff_requires_a_common_reliable_date_and_keeps_an_earlier_request():
    earlier, common, later = (date(2026, 9, day) for day in (1, 2, 3))
    sales, km = {common: 20, later: 20}, {common: 28, later: 19}
    cutoff, evidence = selected_cutoff(earlier, sales, km)
    assert (cutoff, evidence["latest_reliable_source_date"]) == (earlier, common.isoformat())
    assert (evidence["outputs_on_source_date"], evidence["odometer_readings_on_source_date"]) == (
        20,
        28,
    )
    with pytest.raises(ValueError, match="No hay una fecha común"):
        selected_cutoff(later, sales, {earlier: 40, later: 19})


def _replacement_inputs():
    local = replace(_movement(), padron="100", code="LOCAL.N")
    fleet = replace(local, padron="300", code="FLEET.N", work_order="OT-FLEET")
    catalog = {
        row.code: SimpleNamespace(effective_component="FILTRO", effective_system="MOTOR")
        for row in (local, fleet)
    }
    declaration = {
        "component": "FILTRO",
        "system": "MOTOR",
        "active": True,
        "alternatives": [[{"attribute": "fuel", "values": ["F1", "F2"]}]],
        "exclusions": [],
    }
    policies = {
        local.code: {**declaration, "exclusions": [[{"attribute": "ban", "values": ["YES"]}]]},
        fleet.code: declaration,
    }
    return (
        {("100", "FILTRO", "MOTOR"): [local]},
        {("FILTRO", "MOTOR"): [fleet, local]},
        catalog,
        policies,
    )


def _profile(*, fuel="F1", ban="NO", memo="qa"):
    return {
        "fields": {
            "fuel": {"state": "known", "value_id": fuel},
            "ban": {"state": "known", "value_id": ban},
            "irrelevant": {"state": "known", "value_id": memo},
        }
    }


def _selected(stage, inputs, profiles):
    by_vehicle, by_fleet, catalog, policies = inputs
    return {
        padron: select_compatible_replacement(
            padron,
            "FILTRO",
            "MOTOR",
            by_vehicle,
            by_fleet,
            profiles,
            catalog,
            policies,
            {},
            resolve_candidate=stage.get,
        )
        for padron in ("100", "200")
    }


def test_replacement_choices_share_fleet_evidence_and_refresh_only_relevant_destination_values(
    db, monkeypatch
):
    factory, batch_id = db
    inputs = _replacement_inputs()
    raw = replacement_choices.canonical
    fingerprints = Counter()

    def measure(value):
        if isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], list):
            fingerprints["fleet" if len(value[1]) == 2 else "local"] += 1
        return raw(value)

    monkeypatch.setattr(replacement_choices, "canonical", measure)
    before = {"100": _profile(), "200": _profile()}
    updated = {"100": _profile(ban="YES"), "200": _profile(memo="updated")}
    with factory.begin() as session:
        previous_date = None
        for profiles, mode, counts, expected in (
            (before, "calculated", (0, 2), (("LOCAL.N", "padron"), ("FLEET.N", "flota"))),
            (updated, "partial", (1, 1), (("FLEET.N", "flota"), ("FLEET.N", "flota"))),
            (updated, "reused", (2, 0), (("FLEET.N", "flota"), ("FLEET.N", "flota"))),
        ):
            phases = _new_cache(session, batch_id)
            try:
                if previous_date is not None:
                    phases.run.published_at = previous_date + timedelta(seconds=1)
                previous_date = phases.run.published_at
                choices = ReplacementChoices(phases)
                results = _selected(choices, inputs, profiles)
                assert _selected(choices, inputs, profiles) == results
                assert (
                    tuple((movement.code, origin) for movement, origin in results.values())
                    == expected
                )
                choices.save()
                metrics = phases.metrics["replacement_choices"]
                assert metrics["status"] == mode
                assert (metrics["conserved"], metrics["rebuilt"]) == counts
            finally:
                phases.close()
    assert fingerprints == {"fleet": 3, "local": 6}


def test_replacement_publishes_changed_inputs_even_if_the_selected_code_is_the_same(db):
    factory, batch_id = db
    inputs = _replacement_inputs()
    with factory.begin() as session:
        previous_date = None
        signatures = []
        for fuel in ("F1", "F2", "F2"):
            phases = _new_cache(session, batch_id)
            try:
                if previous_date is not None:
                    phases.run.published_at = previous_date + timedelta(seconds=1)
                previous_date = phases.run.published_at
                choices = ReplacementChoices(phases)
                result = _selected(choices, inputs, {"100": _profile(fuel=fuel), "200": _profile()})
                assert result["100"][0].code == "LOCAL.N"
                choices.save()
                signatures.append(phases.metrics["replacement_choices"]["signature"])
            finally:
                phases.close()
        assert signatures[0] != signatures[1] == signatures[2]
        assert choices.shared == 2


def test_forced_replacement_selects_current_evidence_without_persisting_a_reuse_marker(db):
    factory, batch_id = db
    with factory.begin() as session:
        phases = _new_cache(session, batch_id, force=True)
        try:
            choices = ReplacementChoices(phases)
            selected = _selected(
                choices, _replacement_inputs(), {"100": _profile(), "200": _profile()}
            )
            assert selected["100"][0].code == "LOCAL.N"
            choices.save()
            assert "replacement_choices" not in phases.metrics
        finally:
            phases.close()
