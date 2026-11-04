from datetime import date
from uuid import uuid4

from allin_imports import build_batch_manifest
from allin_persistence import Actor, Base, DerivedPreventiveStatus, build_session_factory
from allin_persistence.interventions import ComponentIntervention
from allin_worker.calculate_preventivos import calculate_preventivos
from allin_worker.import_batch import import_batch
from sqlalchemy import create_engine, select
from test_import_batch import _create_source_workbooks


def test_worker_publishes_and_cancels_intervention_preserving_previous_publications(tmp_path):
    source = tmp_path / "sources"
    source.mkdir()
    _create_source_workbooks(source)
    (source / "manifest.json").write_text(
        build_batch_manifest(source).model_dump_json(), encoding="utf-8"
    )
    url = "sqlite+pysqlite:///" + str(tmp_path / "worker.sqlite")
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    import_batch(source, url)
    first = calculate_preventivos(url)
    with factory() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        intervention = ComponentIntervention(
            request_id=uuid4(),
            request_signature="0" * 64,
            padron="500",
            component="COMPONENTE QA",
            system="SISTEMA QA",
            code="QA.N",
            condition="repair",
            performed_on=date(2026, 9, 3),
            odometer_km=1000,
            life_km=7500,
            base_frequency_km=15000,
            notes="Proveedor externo",
            updated_by=actor.id,
        )
        session.add(intervention)
        session.commit()
        identity = intervention.id
    second = calculate_preventivos(url)
    with factory() as session:
        published = session.scalar(
            select(DerivedPreventiveStatus).where(
                DerivedPreventiveStatus.calculation_run_id == second.calculation_run_id
            )
        )
        component = published.vehicle_component_sheet["components"][0]
        assert component["progress"]["frequency_km"] == 7500
        assert component["progress"]["evidence"]["kind"] == "manual_intervention"
        assert component["progress"]["distance_km"] == 0
        stored = session.get(ComponentIntervention, identity)
        stored.is_active = False
        stored.version += 1
        session.commit()
    third = calculate_preventivos(url)
    with factory() as session:
        rows = {r.calculation_run_id: r for r in session.scalars(select(DerivedPreventiveStatus))}
        assert (
            rows[first.calculation_run_id].vehicle_component_sheet["components"][0]["progress"][
                "evidence"
            ]["kind"]
            == "erp_evidence"
        )
        assert (
            rows[second.calculation_run_id].vehicle_component_sheet["components"][0]["progress"][
                "evidence"
            ]["kind"]
            == "manual_intervention"
        )
        assert (
            rows[third.calculation_run_id].vehicle_component_sheet["components"][0]["progress"][
                "evidence"
            ]["kind"]
            == "erp_evidence"
        )
    engine.dispose()
