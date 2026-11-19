from pathlib import Path

from allin_imports import build_batch_manifest
from allin_persistence import (
    Actor,
    Base,
    CompatibilitySubject,
    ComponentWorkspaceSettings,
    DerivedPreventiveStatus,
)
from allin_persistence.performance_models import CalculationInputSnapshot
from allin_persistence.products import product_run_id
from allin_worker.calculate_preventivos import calculate_preventivos
from allin_worker.import_batch import import_batch
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from test_import_batch import _create_source_workbooks


def test_tracking_is_frozen_and_only_changes_the_published_sheet(tmp_path: Path):
    source = tmp_path / "20260903-120445"
    source.mkdir()
    _create_source_workbooks(source)
    manifest = build_batch_manifest(source)
    (source / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    url = f"sqlite+pysqlite:///{(tmp_path / 'tracking.db').as_posix()}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    batch = import_batch(source, url)
    with Session(engine) as session:
        session.add(
            CompatibilitySubject(component="COMPONENTE QA", system="SISTEMA QA", exclusions=[])
        )
        session.commit()
    first = calculate_preventivos(url, batch.batch_id)
    with Session(engine) as session:
        original = session.scalar(
            select(DerivedPreventiveStatus).where(
                DerivedPreventiveStatus.calculation_run_id == first.calculation_run_id
            )
        )
        assert original.vehicle_component_sheet["components"]
        original_sheet = original.vehicle_component_sheet
        original_package = original.next_maintenance_package
        actor = session.scalar(select(Actor.id))
        subject = session.scalar(
            select(CompatibilitySubject).where(
                CompatibilitySubject.component == "COMPONENTE QA",
                CompatibilitySubject.system == "SISTEMA QA",
            )
        )
        assert subject
        settings = session.get(ComponentWorkspaceSettings, subject.id)
        if settings is None:
            settings = ComponentWorkspaceSettings(subject_id=subject.id, updated_by=actor)
            session.add(settings)
        settings.ficha_tracking = False
        session.commit()
        subject_id = subject.id
    second = calculate_preventivos(url, batch.batch_id)
    with Session(engine) as session:
        changed = session.scalar(
            select(DerivedPreventiveStatus).where(
                DerivedPreventiveStatus.calculation_run_id == second.calculation_run_id
            )
        )
        assert changed.vehicle_component_sheet["components"] == []
        assert changed.vehicle_component_sheet["state_counts"] == {}
        assert changed.next_maintenance_package == original_package
        for product in (
            "analysis",
            "repeated",
            "projection",
            "historical_demand",
            "liquid_consumption",
        ):
            assert product_run_id(session, second.calculation_run_id, product) == product_run_id(
                session, first.calculation_run_id, product
            ), product
        frozen = session.get(CalculationInputSnapshot, second.calculation_run_id).payload
        assert any(
            r.get("ficha_tracking") is False
            for r in frozen["operations"]["operation_component_workspace"]
        )
        settings = session.get(ComponentWorkspaceSettings, subject_id)
        settings.ficha_tracking = True
        settings.version += 1
        session.commit()
    third = calculate_preventivos(url, batch.batch_id)
    with Session(engine) as session:
        restored = session.scalar(
            select(DerivedPreventiveStatus).where(
                DerivedPreventiveStatus.calculation_run_id == third.calculation_run_id
            )
        )
        assert restored.vehicle_component_sheet == original_sheet
        previous = session.scalar(
            select(DerivedPreventiveStatus).where(
                DerivedPreventiveStatus.calculation_run_id == second.calculation_run_id
            )
        )
        assert previous.vehicle_component_sheet["components"] == []
    engine.dispose()
