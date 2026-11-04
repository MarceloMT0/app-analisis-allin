from pathlib import Path

import test_import_batch as source_fixture
from allin_persistence import (
    Actor,
    Base,
    ComponentMinimumQuantity,
    DerivedPreventiveStatus,
    build_session_factory,
)
from allin_persistence.published_queries import get_payload, query_rows
from allin_worker.calculate_preventivos import calculate_preventivos
from allin_worker.import_batch import import_batch
from sqlalchemy import create_engine, select


def test_worker_publishes_minimum_change_override_and_preserves_old_results(
    tmp_path: Path, monkeypatch
):
    previous = source_fixture._sample_value

    def value(column):
        if column == "Cantidad Minima Cambio":
            return 2
        if column == "FAMILIA_BUS":
            return "FAMILIA QA"
        return previous(column)

    monkeypatch.setattr(source_fixture, "_sample_value", value)
    batch_dir = tmp_path / "20260903-120445"
    batch_dir.mkdir()
    source_fixture._create_source_workbooks(batch_dir)
    manifest = source_fixture.build_batch_manifest(batch_dir)
    (batch_dir / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    url = "sqlite+pysqlite:///" + str(tmp_path / "minimum.sqlite")
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    import_batch(batch_dir, url)
    before = calculate_preventivos(url)

    def evidence(run):
        with factory() as session:
            sheet = session.scalar(
                select(DerivedPreventiveStatus.vehicle_component_sheet).where(
                    DerivedPreventiveStatus.calculation_run_id == run.calculation_run_id
                )
            )
            return next(row for row in sheet["components"] if row["component"] == "COMPONENTE QA")[
                "progress"
            ]["evidence"]

    assert evidence(before) is None

    def small_outputs(run):
        with factory() as session:
            assert get_payload(session, run.calculation_run_id, "ficha-small-outputs-ready")
            return [
                row.payload
                for row in session.scalars(query_rows(run.calculation_run_id, "ficha-small-output"))
            ]

    rejected_before = small_outputs(before)
    assert rejected_before and all(r["minimum_quantity"] == 2 for r in rejected_before)
    with factory() as session:
        actor = session.scalar(select(Actor))
        session.add(ComponentMinimumQuantity(code="QA.N", quantity=1, updated_by=actor.id))
        session.commit()
    after = calculate_preventivos(url)
    assert evidence(after) is not None
    assert small_outputs(after) == []
    assert small_outputs(before) == rejected_before
    assert evidence(before) is None
    with factory() as session:
        row = session.get(ComponentMinimumQuantity, "QA.N")
        row.is_active = False
        row.version += 1
        session.commit()
    restored = calculate_preventivos(url)
    assert evidence(restored) is None
    assert small_outputs(restored) == rejected_before
    assert evidence(after) is not None
    # New parent settings are captured and feed the same evaluator as exact codes.
    from allin_persistence import CompatibilityPolicy, CompatibilitySubject, ComponentVariant
    from allin_persistence.minimum_change import ComponentMinimumSettings
    from allin_persistence.performance_models import CalculationInputSnapshot

    with factory() as session:
        actor = session.scalar(select(Actor))
        subject = CompatibilitySubject(component="COMPONENTE QA", system="SISTEMA QA")
        session.add(subject)
        session.flush()
        session.add(
            ComponentMinimumSettings(subject_id=subject.id, default_quantity=1, updated_by=actor.id)
        )
        session.commit()
        subject_id = subject.id
    general_run = calculate_preventivos(url)
    assert evidence(general_run) is not None
    with factory() as session:
        snapshot = session.get(CalculationInputSnapshot, general_run.calculation_run_id)
        assert snapshot.payload["operations"]["operation_component_minimum_settings"]
        actor = session.scalar(select(Actor))
        variant = ComponentVariant(subject_id=subject_id, name="QA", updated_by=actor.id)
        session.add(variant)
        session.flush()
        session.add(
            CompatibilityPolicy(
                subject_id=subject_id,
                variant_id=variant.id,
                code="QA.N",
                reason="QA",
                updated_by=actor.id,
            )
        )
        config = session.get(ComponentMinimumSettings, subject_id)
        config.variant_quantities = {str(variant.id): 2}
        config.version += 1
        session.commit()
    variant_run = calculate_preventivos(url)
    assert evidence(variant_run) is None
    assert evidence(general_run) is not None
    with factory() as session:
        row = session.get(ComponentMinimumQuantity, "QA.N")
        row.is_active, row.quantity = True, 0.5
        row.version += 1
        session.commit()
    code_run = calculate_preventivos(url)
    assert evidence(code_run) is not None
    engine.dispose()
