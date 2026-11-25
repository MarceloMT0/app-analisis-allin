import gzip
import json
from datetime import date, timedelta
from decimal import Decimal

import pytest
import test_import_batch as source_fixture
from allin_persistence import (
    Actor,
    Base,
    CalculationRun,
    CompatibilitySubject,
    DerivedHistoricalLifeSnapshot,
    DerivedPreventiveStatus,
    ImportedOdometerReading,
    ImportedSourceRow,
    ImportedVehicle,
    build_session_factory,
)
from allin_persistence.component_plan import ComponentPlanSetting
from allin_persistence.performance_models import (
    CalculationInputSnapshot,
    PhaseArtifact,
    PublishedQueryData,
)
from allin_persistence.products import product_run_id
from allin_worker.calculate_preventivos import calculate_preventivos
from allin_worker.import_batch import import_batch
from sqlalchemy import create_engine, select


@pytest.fixture
def history_database(tmp_path):
    batch = tmp_path / "sources"
    batch.mkdir()
    source_fixture._create_source_workbooks(batch)
    manifest = source_fixture.build_batch_manifest(batch)
    (batch / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    url = "sqlite+pysqlite:///" + str(tmp_path / "history.sqlite")
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    import_batch(batch, url)
    yield url, factory
    engine.dispose()


def test_worker_atomically_publishes_reuses_and_keeps_previous_product_on_failure(
    history_database, monkeypatch
):
    url, factory = history_database
    a = calculate_preventivos(url).calculation_run_id
    b = calculate_preventivos(url).calculation_run_id
    with factory() as session:
        assert session.get(PublishedQueryData, (a, "historical-demand-ready", ""))
        artifact = session.scalars(
            select(PhaseArtifact).where(PhaseArtifact.phase == "historical_demand")
        ).one()
        assert json.loads(gzip.decompress(artifact.payload)) is None
        assert product_run_id(session, b, "historical_demand") == a
        assert product_run_id(session, b, "projection") == a

    def broken(*args, **kwargs):
        raise RuntimeError("isolated demand failure")

    monkeypatch.setattr("allin_core.historical_demand.build_historical_demand", broken)
    with pytest.raises(RuntimeError, match="isolated demand failure"):
        calculate_preventivos(url, force_full=True)
    with factory() as session:
        published = set(
            session.scalars(select(CalculationRun.id).where(CalculationRun.status == "published"))
        )
        assert published == {a, b}
        assert session.get(PublishedQueryData, (a, "historical-demand-ready", ""))
        failed = session.scalar(select(CalculationRun.id).where(CalculationRun.status == "failed"))
        assert (
            failed
            and session.get(PublishedQueryData, (failed, "historical-demand-ready", "")) is None
        )


def test_changed_planned_quantity_updates_published_demand(history_database):
    url, factory = history_database
    with factory.begin() as session:
        vehicle = session.scalars(select(ImportedVehicle)).one()
        vehicle.family = "FAMILIA QA"
        sources = {
            row.source_alias: row
            for row in session.scalars(
                select(ImportedSourceRow).where(
                    ImportedSourceRow.source_alias.in_(("PlanSecuencia", "PlanComponentes"))
                )
            )
        }
        sequence = sources["PlanSecuencia"]
        sequence.payload = dict(
            sequence.payload,
            MP_ACTUAL="MP1",
            MP_SIGUIENTE_BASE="MP2",
            INTERVALO_KM=200,
            ACTIVO="SI",
        )
        plan = sources["PlanComponentes"]
        plan.payload = dict(plan.payload, MP_APLICA="MP2", CANTIDAD=2, UNIDAD="UN")
        plan_id = plan.id
        for offset in range(1, 62):
            session.add(
                ImportedOdometerReading(
                    batch_id=vehicle.batch_id,
                    padron=vehicle.padron,
                    source_row_number=100 + offset,
                    reading_date=date(2026, 9, 3) - timedelta(days=offset),
                    distance_km=100,
                )
            )

    first = calculate_preventivos(url).calculation_run_id
    with factory.begin() as session:
        plan = session.get(ImportedSourceRow, plan_id)
        plan.payload = dict(plan.payload, CANTIDAD=7)
    partial = calculate_preventivos(url).calculation_run_id
    full = calculate_preventivos(url, force_full=True).calculation_run_id
    with factory() as session:

        def rows(run_id):
            assert product_run_id(session, run_id, "historical_demand") == run_id
            return session.scalars(
                select(PublishedQueryData.payload)
                .where(
                    PublishedQueryData.calculation_run_id == run_id,
                    PublishedQueryData.kind == "historical-demand-row",
                )
                .order_by(PublishedQueryData.identity)
            ).all()

        before, after = rows(first), rows(partial)
        assert after == rows(full)
        for items, expected in ((before, 2), (after, 7)):
            needs = [item for item in items if item["kind"] == "need" and item["preventive_needs"]]
            assert needs and all(Decimal(n["preventive_quantity"]) == expected for n in needs)


def test_plan_edit_recalculates_the_next_mp_and_preserves_its_imported_rows(history_database):
    url, factory = history_database
    with factory.begin() as session:
        vehicle = session.scalars(select(ImportedVehicle)).one()
        vehicle.family = "FAMILIA QA"
        sources = {
            row.source_alias: row
            for row in session.scalars(
                select(ImportedSourceRow).where(
                    ImportedSourceRow.source_alias.in_(("PlanSecuencia", "PlanComponentes"))
                )
            )
        }
        sequence = sources["PlanSecuencia"]
        sequence.payload = dict(
            sequence.payload,
            MP_ACTUAL="MP1",
            MP_SIGUIENTE_BASE="MP2",
            INTERVALO_KM=200,
            ACTIVO="SI",
        )
        plan = sources["PlanComponentes"]
        plan.payload = dict(plan.payload, MP_APLICA="MP1 | MP2", CANTIDAD=2, UNIDAD="UN")
        plan_id = plan.id

    initial = calculate_preventivos(url).calculation_run_id
    with factory.begin() as session:
        subject = CompatibilitySubject(
            component="COMPONENTE QA", system="SISTEMA QA", exclusions=[]
        )
        session.add(subject)
        session.flush()
        setting = ComponentPlanSetting(
            subject_id=subject.id,
            family="FAMILIA QA",
            maintenance_type="MP2",
            mode="excluded",
            updated_by=session.scalar(select(Actor.id)),
            items=[],
        )
        session.add(setting)

    removed = calculate_preventivos(url).calculation_run_id
    with factory.begin() as session:
        setting = session.scalar(select(ComponentPlanSetting))
        setting.mode = "manual"
        setting.version += 1
        setting.items = [
            {
                "code": "QA.N",
                "activity": "Verificar junta",
                "activity_type": "INSPECCIÓN",
                "quantity": None,
                "unit": "",
            }
        ]
    restored = calculate_preventivos(url).calculation_run_id
    full = calculate_preventivos(url, force_full=True).calculation_run_id

    with factory() as session:

        def pack(run_id):
            return session.scalar(
                select(DerivedPreventiveStatus).where(
                    DerivedPreventiveStatus.calculation_run_id == run_id
                )
            ).next_maintenance_package

        assert pack(initial)["changes"][0]["quantity"] == 2
        assert pack(removed)["changes"] == []
        assert pack(restored) == pack(full)
        assert pack(restored)["changes"] == pack(initial)["changes"]
        assert pack(restored)["tasks"][0]["activity"] == "Verificar junta"
        assert pack(restored)["tasks"][0]["source_row"] < 0
        frozen = session.get(CalculationInputSnapshot, restored).payload
        assert frozen["operations"]["operation_component_plan_settings"][0]["mode"] == "manual"
        assert session.get(ImportedSourceRow, plan_id).payload["MP_APLICA"] == "MP1 | MP2"


def test_worker_rebuilds_history_after_a_legacy_publication_marker(history_database):
    url, factory = history_database
    original = calculate_preventivos(url).calculation_run_id
    with factory.begin() as session:
        artifact = session.scalars(
            select(PhaseArtifact).where(
                PhaseArtifact.phase == "historical", PhaseArtifact.source_run_id == original
            )
        ).one()
        artifact.signature = "0" * 64
        artifact.payload = gzip.compress(b"null", mtime=0)

    rebuilt = calculate_preventivos(url).calculation_run_id
    with factory() as session:
        assert product_run_id(session, rebuilt, "historical") == rebuilt
        model = DerivedHistoricalLifeSnapshot
        snapshots = [
            session.scalars(
                select(model.payload)
                .where(model.calculation_run_id == run)
                .order_by(model.component, model.system)
            ).all()
            for run in (original, rebuilt)
        ]
        assert snapshots[0] and snapshots[0] == snapshots[1]
        assert session.scalar(
            select(PhaseArtifact.signature).where(
                PhaseArtifact.phase == "historical", PhaseArtifact.source_run_id == rebuilt
            )
        )
