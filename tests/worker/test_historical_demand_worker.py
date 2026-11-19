import gzip
import json
from datetime import date, timedelta
from decimal import Decimal

import pytest
import test_import_batch as source_fixture
from allin_persistence import (
    Base,
    CalculationRun,
    ImportedOdometerReading,
    ImportedSourceRow,
    ImportedVehicle,
    build_session_factory,
)
from allin_persistence.performance_models import PhaseArtifact, PublishedQueryData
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
