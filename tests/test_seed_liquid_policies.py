from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from allin_persistence import CalculationRun, DerivedAnalysisMovement, RecalculationJob
from allin_persistence.performance_models import CalculationProductReference, RecalculationTrigger
from sqlalchemy import select
from test_compatibility_api import db as db


def test_seed_reuses_published_movements_after_partial_calculation_and_alerts(db, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import seed_liquid_analysis_policies as seed

    factory, url, batch_id = db
    settings = SimpleNamespace(
        database_url=url, allin_local_user_id=uuid4(), allin_local_user_name="QA"
    )
    monkeypatch.setattr(seed, "get_settings", lambda: settings)
    now = datetime.now(UTC)
    with factory.begin() as session:
        original, partial, alerts = [
            CalculationRun(
                batch_id=batch_id,
                calculation_type=kind,
                status="published",
                rules_version="qa",
                operations_cutoff_at=now,
                published_at=now + timedelta(seconds=index),
            )
            for index, kind in enumerate(
                ["preventive_status", "preventive_status", "operational_alerts"]
            )
        ]
        session.add_all([original, partial, alerts])
        session.flush()
        session.add(
            CalculationProductReference(
                calculation_run_id=partial.id,
                product="analysis",
                source_run_id=original.id,
                signature="qa",
            )
        )
        session.add(
            DerivedAnalysisMovement(
                calculation_run_id=original.id,
                batch_id=batch_id,
                movement_date=now.date(),
                movement_month=now.strftime("%Y-%m"),
                work_order="QA",
                padron="100",
                family="BUS",
                code="L",
                description="Aceite",
                quantity=1,
                unit="LTR",
                movement_count=1,
                component="ACEITE MOTOR",
                system="MOTOR",
                currency="PEN",
            )
        )

    assert seed.run(apply=False)["proposals"] == 1
    assert seed.run(apply=True)["created"] == 1
    assert seed.run(apply=True)["created"] == 0
    with factory() as session:
        job = session.scalars(
            select(RecalculationJob).where(RecalculationJob.job_type == "preventive_status")
        ).one()
        trigger = session.scalars(
            select(RecalculationTrigger).where(RecalculationTrigger.job_id == job.id)
        ).one()
        assert trigger.entity_type == "liquid_policy_seed"
