from dataclasses import replace
from datetime import date
from types import SimpleNamespace

import pytest
from allin_core.analysis import AnalysisMovement
from allin_worker.analysis_artifacts import AnalysisArtifacts


def test_analysis_blocks_preserve_exact_order_and_rebuild_a_missing_vehicle(monkeypatch):
    sample = AnalysisMovement(
        movement_date=date(2026, 11, 18),
        movement_month="2026-11",
        work_order="OT-1",
        padron="A",
        family="FAMILIA",
        code="QA.N",
        description="Filtro",
        quantity=2.5,
        unit="UN",
        condition="NUEVO",
        movement_count=2,
        component="FILTRO",
        system="MOTOR",
        frequency_km=10000.0,
        reference_price=3.0,
        currency="PEN",
        estimated_cost=7.5,
        odometer_km=4500.125,
        site_slices=(
            {
                "site": "LIMA",
                "quantity": "2.5",
                "movement_count": 2,
                "estimated_cost": "7.50",
                "source_rows": [{"row": 99, "site_raw": "Lima"}],
            },
        ),
    )
    second = replace(sample, padron="B", work_order="OT-2")
    third = replace(sample, work_order="OT-3")
    value = [second, sample, third], {"A": "a", "B": "b", "VACIO": "c"}
    blobs = {}
    saved = []

    def write(_session, _run, _phase, _stage, payloads, repair):
        blobs.update(payloads)
        saved.append((set(payloads), repair.copy()))

    monkeypatch.setattr(
        "allin_worker.analysis_artifacts.read_phase_blocks",
        lambda _session, _phase, keys: {key: blobs[key] for key in keys if key in blobs},
    )
    monkeypatch.setattr("allin_worker.analysis_artifacts.write_phase_blocks", write)
    archive = AnalysisArtifacts(SimpleNamespace(session=None, run=SimpleNamespace(id=None)))
    manifest = archive.store(value)
    assert archive.restore(value) == value
    assert archive.restore(manifest) == value

    lost = manifest["blocks"]["B"]
    blobs.pop(lost)
    with pytest.raises(ValueError, match="recuperar"):
        archive.restore(manifest)
    kept, failed = archive.retain(manifest, {"A", "B", "VACIO"})
    assert kept == [sample, third]
    assert failed == {"B"}

    rebuilt = archive.store(value)
    assert rebuilt == manifest
    assert saved[-1] == ({lost}, {lost})
    assert archive.restore(rebuilt) == value
