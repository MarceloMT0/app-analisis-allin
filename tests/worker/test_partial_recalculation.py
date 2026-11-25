import hashlib
import json
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from allin_imports import build_batch_manifest
from allin_persistence import (
    Actor,
    Base,
    CompatibilitySubject,
    ComponentWorkspaceSettings,
    DerivedAlertOccurrence,
    DerivedAnalysisMovement,
    DerivedHistoricalLifeInterval,
    DerivedHistoricalLifeSnapshot,
    DerivedPreventiveStatus,
    DerivedProjectionSnapshot,
    DerivedRepeatedOutputCase,
    ImportedOdometerReading,
    ImportedSourceRow,
)
from allin_persistence.job_queue import enqueue_job
from allin_persistence.liquid_models import (
    LiquidDailyDistance,
    LiquidDailyQuantity,
    LiquidOutputEvidence,
)
from allin_persistence.minimum_change import ComponentMinimumSettings
from allin_persistence.models import DerivedAnalysisSite, DerivedSiteMembership
from allin_persistence.performance_models import PublishedQueryData
from allin_persistence.products import product_run_id
from allin_persistence.published_queries import projection_query_origin, query_product
from allin_worker.calculate_preventivos import calculate_preventivos, run_next_job
from allin_worker.import_batch import import_batch
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from test_import_batch import _create_source_workbooks


def digest(value):
    return hashlib.sha256(json.dumps(value, default=str, sort_keys=True).encode()).hexdigest()


def publication_contents(session, run_id):
    """Compare the effective publication, translating generated row IDs to their contents."""
    result = {}
    row_keys = {}
    for name, product, model in (
        ("Ficha and MP", "state", DerivedPreventiveStatus),
        ("Salidas", "analysis", DerivedAnalysisMovement),
        ("Intervalos", "historical", DerivedHistoricalLifeInterval),
        ("Resumen histórico", "historical", DerivedHistoricalLifeSnapshot),
        ("Repeticiones", "repeated", DerivedRepeatedOutputCase),
        ("Proyección", "projection", DerivedProjectionSnapshot),
        ("Distancia líquidos", "liquid_consumption", LiquidDailyDistance),
        ("Cantidad líquidos", "liquid_consumption", LiquidDailyQuantity),
        ("Salidas líquidos", "liquid_consumption", LiquidOutputEvidence),
        ("Alertas MP", "state", DerivedAlertOccurrence),
    ):
        origin = product_run_id(session, run_id, product)
        columns = [
            c for c in model.__table__.columns if c.name not in {"calculation_run_id", "created_at"}
        ]
        keys = []
        identities = {}
        for row in session.execute(select(*columns).where(model.calculation_run_id == origin)):
            payload = dict(row._mapping)
            generated_id = payload.pop("id", None)
            key = digest(payload)
            keys.append(key)
            if generated_id is not None:
                identities[str(generated_id)] = key
        row_keys[name] = identities
        result[name] = sorted(keys)
    analysis = product_run_id(session, run_id, "analysis")
    result["Salidas por sede"] = sorted(
        digest((row_keys["Salidas"][str(row.movement_id)], *row[1:]))
        for row in session.execute(
            select(
                DerivedAnalysisSite.movement_id,
                DerivedAnalysisSite.site,
                DerivedAnalysisSite.quantity,
                DerivedAnalysisSite.movement_count,
                DerivedAnalysisSite.estimated_cost,
                DerivedAnalysisSite.source_rows,
            ).where(DerivedAnalysisSite.calculation_run_id == analysis)
        )
    )
    by_domain = {"historical": row_keys["Intervalos"], "repeated": row_keys["Repeticiones"]}
    site_origins = {
        domain: product_run_id(session, run_id, f"{domain}_sites") for domain in by_domain
    }
    result["Participación por sede"] = sorted(
        digest((domain, by_domain[domain][identity], site))
        for expected, origin in site_origins.items()
        for domain, identity, site in session.execute(
            select(
                DerivedSiteMembership.domain,
                DerivedSiteMembership.identity,
                DerivedSiteMembership.site,
            ).where(
                DerivedSiteMembership.calculation_run_id == origin,
                DerivedSiteMembership.domain == expected,
            )
        )
    )
    prepared = defaultdict(list)
    prepared_products = {
        "projection-": projection_query_origin(session, run_id),
        "liquid-": product_run_id(session, run_id, "liquid_consumption"),
        "historical-demand-": product_run_id(session, run_id, "historical_demand"),
    }
    query_origins = {
        product: product_run_id(session, run_id, product)
        for product in ("analysis_queries", "ficha_queries", "code_usage", "insufficient_outputs")
    }
    for origin in {
        run_id,
        *prepared_products.values(),
        *query_origins.values(),
        *site_origins.values(),
    }:
        for kind, identity, payload in session.execute(
            select(
                PublishedQueryData.kind, PublishedQueryData.identity, PublishedQueryData.payload
            ).where(PublishedQueryData.calculation_run_id == origin)
        ):
            reader_origin = next(
                (source for prefix, source in prepared_products.items() if kind.startswith(prefix)),
                query_origins.get(query_product(kind), run_id),
            )
            if kind == "site-evidence":
                domain, generated_id = identity.split("|", 1)
                reader_origin = site_origins[domain]
                if origin == reader_origin:
                    identity = (domain, by_domain[domain][generated_id])
            if (
                kind in {"stock-input-product", "analysis-movement-blocks", "repeated-blocks"}
                or origin != reader_origin
            ):
                continue
            prepared[kind].append(digest((identity, payload)))
    return {key: (len(rows), digest(sorted(rows))) for key, rows in (result | prepared).items()}


def test_individual_edits_match_complete_worker_publications(tmp_path, monkeypatch):
    source = tmp_path / "sources"
    source.mkdir()
    _create_source_workbooks(source)
    manifest = build_batch_manifest(source)
    (source / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    url = f"sqlite+pysqlite:///{(tmp_path / 'partial.db').as_posix()}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    batch = import_batch(source, url).batch_id
    with Session(engine) as session:
        subject = CompatibilitySubject(
            component="COMPONENTE QA", system="SISTEMA QA", exclusions=[]
        )
        session.add(subject)
        # Two historical boundaries survive; a higher minimum removes the middle one.
        row = session.scalar(
            select(ImportedSourceRow)
            .where(ImportedSourceRow.source_alias == "Salidas")
            .order_by(ImportedSourceRow.source_row_number)
        )
        row.payload = {**row.payload, "Sede": "BERLIN", "Unidad": "UN", "Cantidad": 2}
        for index, (site, quantity) in enumerate((("COGORNO", 2), ("MANCHAY", 1)), start=1):
            day = date(2026, 9, index)
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Salidas",
                    source_row_number=100 + index,
                    payload={
                        **row.payload,
                        "Fecha Movimiento": day.isoformat(),
                        "Orden Mantenimiento": f"OT-{index}",
                        "Sede": site,
                        "Cantidad": quantity,
                    },
                )
            )
            session.add(
                ImportedOdometerReading(
                    batch_id=batch,
                    padron="500",
                    reading_date=day,
                    source_row_number=100 + index,
                    distance_km=100 * index,
                )
            )
        session.commit()
        subject_id = subject.id
        actor_id = session.scalar(select(Actor.id))
        session.add(
            ComponentWorkspaceSettings(
                subject_id=subject_id,
                updated_by=actor_id,
                default_alternatives=[[{"attribute": "padron", "values": ["500"]}]],
            )
        )
        session.commit()
    baseline = calculate_preventivos(url, batch).calculation_run_id
    from allin_worker.compatibility import calculate_compatibility

    def configure(tracking, minimum, kind=None):
        with Session(engine) as session:
            settings = session.get(ComponentWorkspaceSettings, subject_id)
            if settings.ficha_tracking != tracking:
                settings.ficha_tracking = tracking
                settings.version += 1
            session.merge(
                ComponentMinimumSettings(
                    subject_id=subject_id,
                    updated_by=actor_id,
                    default_quantity=minimum,
                )
            )
            if kind:
                job = enqueue_job(session, batch, actor_id, "preventive_status", kind, subject_id)
                job.not_before = datetime.now(UTC)
                job.requested_at = job.not_before - timedelta(minutes=1)
            session.commit()

    configure(False, None, "component_tracking")
    partial_tracking = run_next_job(url).calculation_run_id
    configure(None, Decimal("0.5"), "component_minimum_quantity")
    same_history = run_next_job(url).calculation_run_id
    configure(None, Decimal("2"), "component_minimum_quantity")
    partial_minimum = run_next_job(url).calculation_run_id

    with Session(engine) as session:
        assert publication_contents(session, baseline)["Intervalos"][0] == 2

    for partial, tracking, minimum in (
        (partial_tracking, False, None),
        (same_history, None, Decimal("0.5")),
        (partial_minimum, None, Decimal("2")),
    ):
        configure(tracking, minimum)
        full = calculate_preventivos(url, batch, force_full=True).calculation_run_id
        with Session(engine) as session:
            contents = publication_contents(session, partial)
            assert (
                session.get(PublishedQueryData, (partial, "stock-coverage-inputs", "")).payload
                == session.get(PublishedQueryData, (full, "stock-coverage-inputs", "")).payload
            )
            assert contents == publication_contents(session, full)
            for product in ("analysis", "repeated", "liquid_consumption"):
                assert product_run_id(session, partial, product) == baseline
                assert product_run_id(session, full, product) == full
            sheet = session.scalar(
                select(DerivedPreventiveStatus.vehicle_component_sheet).where(
                    DerivedPreventiveStatus.calculation_run_id == partial
                )
            )
            if tracking is False:
                assert sheet["components"] == []
                for product in ("historical", "projection", "historical_demand", "code_usage"):
                    assert product_run_id(session, partial, product) == baseline
            elif partial == same_history:
                assert product_run_id(session, partial, "historical") == baseline
            else:
                assert product_run_id(session, partial, "historical") == partial
                assert contents["Intervalos"][0] == 1
                interval_evidence = session.scalars(
                    select(PublishedQueryData.payload).where(
                        PublishedQueryData.calculation_run_id == partial,
                        PublishedQueryData.kind == "site-evidence",
                        PublishedQueryData.identity.startswith("historical|"),
                    )
                ).one()
                assert interval_evidence == {
                    "sites": ["BERLIN", "COGORNO"],
                    "start_sites": ["COGORNO"],
                    "end_sites": ["BERLIN"],
                }
                assert (
                    session.scalar(
                        select(PublishedQueryData.payload).where(
                            PublishedQueryData.calculation_run_id == partial,
                            PublishedQueryData.kind == "ficha-small-output",
                        )
                    )["minimum_quantity"]
                    == 2
                )
    for field, updated in (
        ("default_frequency_km", 22000),
        ("default_alternatives", [[{"attribute": "padron", "values": ["501"]}]]),
    ):
        with Session(engine) as session:
            settings = session.get(ComponentWorkspaceSettings, subject_id)
            setattr(settings, field, updated)
            settings.version += 1
            session.commit()
        partial = calculate_preventivos(url, batch).calculation_run_id
        full = calculate_preventivos(url, batch, force_full=True).calculation_run_id
        matrix = calculate_compatibility(url, batch).calculation_run_id
        full_matrix = calculate_compatibility(url, batch, force_full=True).calculation_run_id
        with Session(engine) as session:
            from allin_persistence import DerivedCompatibility

            assert publication_contents(session, partial) == publication_contents(session, full)
            assert list(
                session.execute(
                    select(
                        DerivedCompatibility.code,
                        DerivedCompatibility.padron,
                        DerivedCompatibility.state,
                        DerivedCompatibility.payload,
                    )
                    .where(DerivedCompatibility.calculation_run_id == matrix)
                    .order_by(DerivedCompatibility.code, DerivedCompatibility.padron)
                )
            ) == list(
                session.execute(
                    select(
                        DerivedCompatibility.code,
                        DerivedCompatibility.padron,
                        DerivedCompatibility.state,
                        DerivedCompatibility.payload,
                    )
                    .where(DerivedCompatibility.calculation_run_id == full_matrix)
                    .order_by(DerivedCompatibility.code, DerivedCompatibility.padron)
                )
            )
            frequency = session.scalar(
                select(DerivedAnalysisMovement.frequency_km).where(
                    DerivedAnalysisMovement.calculation_run_id
                    == product_run_id(session, partial, "analysis"),
                    DerivedAnalysisMovement.padron == "500",
                    DerivedAnalysisMovement.code == "QA.N",
                )
            )
            assert frequency == 22000
    from allin_contracts.alerts import AlertThresholds
    from allin_core import liquid_consumption
    from allin_persistence.alert_models import OperationalAlertSettings
    from allin_persistence.performance_models import CalculationInputSnapshot
    from allin_worker.operational_alerts import calculate_alerts

    with Session(engine) as session:
        ws = session.get(ComponentWorkspaceSettings, subject_id)
        ws.consumption_policy = {
            "policy_type": "liquid",
            "unit": "L",
            "quota_quantity": None,
            "window_km": 15000,
        }
        rows = session.scalars(
            select(ImportedSourceRow)
            .where(
                ImportedSourceRow.source_alias == "Salidas",
                ImportedSourceRow.payload["Codigo Producto"].as_string() == "QA.N",
            )
            .order_by(ImportedSourceRow.source_row_number)
        ).all()
        for index, row in enumerate(rows):
            row.payload = {**row.payload, "Unidad": "L" if index == 0 else ""}
        session.add(
            OperationalAlertSettings(
                scope="global",
                thresholds=AlertThresholds().model_dump(),
                activated_at=datetime.now(UTC),
                compatibility_from=date(2100, 1, 1),
                repeated_from=date(2026, 1, 1),
                updated_by=actor_id,
            )
        )
        session.commit()
    calculate_compatibility(url, batch)
    warmed = calculate_preventivos(url, batch).calculation_run_id
    with monkeypatch.context() as patch:
        patch.setattr(liquid_consumption, "VERSION", liquid_consumption.VERSION + "-test")
        patch.setattr(liquid_consumption, "_unique_mode", lambda _: "")
        liquid_change = calculate_preventivos(url, batch).calculation_run_id
        alert_run = calculate_alerts(url, batch).calculation_run_id

    with Session(engine) as session:
        for product in ("analysis", "repeated", "historical", "projection", "historical_demand"):
            assert product_run_id(session, liquid_change, product) == product_run_id(
                session,
                warmed,
                product,
            )
        assert product_run_id(session, liquid_change, "liquid_consumption") == liquid_change
        assert any(
            item.get("assumed_unit")
            for item in session.scalars(
                select(LiquidOutputEvidence.payload).where(
                    LiquidOutputEvidence.calculation_run_id == warmed
                )
            )
        )
        assert not any(
            item.get("assumed_unit")
            for item in session.scalars(
                select(LiquidOutputEvidence.payload).where(
                    LiquidOutputEvidence.calculation_run_id == liquid_change
                )
            )
        )
        inputs = session.get(CalculationInputSnapshot, alert_run).payload
        assert inputs["products"]["liquid_consumption"] == str(liquid_change)
        marker = "stock-coverage-inputs"
        assert (
            session.get(PublishedQueryData, (liquid_change, marker, "")).payload
            == session.get(PublishedQueryData, (warmed, marker, "")).payload
        )
    engine.dispose()
