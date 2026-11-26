from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest
from allin_imports.prepared_rows import prepare_rows
from allin_persistence import (
    Actor,
    ComponentClassificationOverride,
    ComponentFrequencyOverride,
    ImportBatch,
    ImportedSourceRow,
)
from allin_persistence.technical_models import ComponentCodeState
from allin_worker import calculate_preventivos as worker
from test_preventive_inputs import _published_batch
from test_preventive_inputs import preventive_database as preventive_database


def test_planning_inputs_use_current_classification_and_resolve_ambiguous_frequencies(
    preventive_database,
):
    with preventive_database.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        batch = _published_batch(session, "qa-planning-catalog")
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Maestro",
                source_row_number=2,
                payload={
                    "Codigo Producto": "QA.N",
                    "Componente Controlado": "ORIGINAL",
                    "Sistema": "MOTOR",
                    "Activo en Ficha": "SI",
                },
            )
        )
        session.add(
            ComponentClassificationOverride(
                code="QA.N",
                component="FILTRO",
                system="MOTOR",
                equivalent_codes=[],
                reason="QA",
                is_active=True,
                created_by=actor.id,
                updated_by=actor.id,
            )
        )
        for number, family in enumerate(("QA ACTIVO", "QA INACTIVO")):
            session.add(
                ComponentFrequencyOverride(
                    component="FILTRO",
                    family=family,
                    frequency_km=22000,
                    reason="QA",
                    is_active=number == 0,
                    created_by=actor.id,
                    updated_by=actor.id,
                )
            )
            for row, frequency in enumerate((15000, 17000), start=2 + 2 * number):
                session.add(
                    ImportedSourceRow(
                        batch_id=batch,
                        source_alias="PlanComponentes",
                        source_row_number=row,
                        payload={
                            "FAMILIA": family,
                            "ACTIVO_PLAN": "SI",
                            "CODIGO_PRODUCTO": "QA.N",
                            "TIPOS_ACTIVIDAD": "CAMBIO",
                            "ACTIVIDADES": "CAMBIAR FILTRO",
                            "FRECUENCIA_KM": frequency,
                            "MP_APLICA": "MP1",
                        },
                    )
                )

        plan, master, _ = worker._component_planning_inputs(session, batch, [], {})
        assert master[0].values["Componente Controlado"] == "FILTRO"
        assert [(row.values["FAMILIA"], row.values["FRECUENCIA_KM"]) for row in plan] == [
            ("QA ACTIVO", 22000.0),
            ("QA ACTIVO", 22000.0),
            ("QA INACTIVO", None),
            ("QA INACTIVO", None),
        ]


def test_projection_input_marks_retired_codes_only_in_the_selection_catalog(preventive_database):
    with preventive_database.begin() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        batch = _published_batch(session, "qa-projection-active-catalog")
        for row, code in enumerate(("QA.N", "QB.N"), start=2):
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Maestro",
                    source_row_number=row,
                    payload={
                        "Codigo Producto": code,
                        "Componente Controlado": "FILTRO",
                        "Sistema": "MOTOR",
                        "Activo en Ficha": "SI",
                    },
                )
            )
        session.add(
            ComponentCodeState(
                code="QA.N",
                is_active=False,
                version=3,
                reason="QA",
                updated_by=actor.id,
            )
        )
        catalog, projection = worker._projection_catalog_inputs(session, batch)

    assert set(projection["catalog"]) == set(catalog) == {"QA.N", "QB.N"}
    assert catalog["QA.N"].is_active is True
    assert projection["catalog"]["QA.N"].is_active is False
    assert projection["catalog"]["QA.N"].activity_version == 0
    assert projection["catalog"]["QB.N"] == catalog["QB.N"]


def test_worker_resolves_a_staged_batch_by_id_but_keeps_failed_batches_unavailable(
    preventive_database,
):
    with preventive_database.begin() as session:
        published = _published_batch(session, "qa-published")
        staged = _published_batch(session, "qa-staged")
        failed = _published_batch(session, "qa-failed")
        session.get(ImportBatch, staged).status = "staged"
        session.get(ImportBatch, failed).status = "failed"
        assert worker._calculation_batch(session, None).id == published
        assert worker._calculation_batch(session, staged).id == staged
        for unavailable in (failed, uuid4()):
            with pytest.raises(ValueError, match="El lote solicitado"):
                worker._calculation_batch(session, unavailable)


def test_worker_uses_the_verified_sales_scope_index_for_its_batch(tmp_path):
    sha = "a" * 64
    values = {"Padron": "500", "Orden Mantenimiento": "OT-1", "Fecha Movimiento": date(2026, 9, 3)}
    rows = [SimpleNamespace(source_row_number=12, values=values)]
    spec = next(spec for spec in worker.PREVENTIVOS_SOURCE_SPECS if spec.alias == "Salidas")
    prepared = {}
    with prepare_rows(tmp_path, spec, sha, prepared, list(values), rows) as recorded:
        assert list(recorded) == rows
    batch = SimpleNamespace(
        manifest={"review_indexes": {"Salidas": [sha, prepared["Salidas"]["index"]]}},
        source_path=str(tmp_path),
    )
    scopes = worker._load_order_review_index(batch)
    assert list(scopes) == [("OT-1", "500")]
    assert scopes[("OT-1", "500")][1:] == [1, "2026-09-03", "2026-09-03"]

    batch.manifest["review_indexes"]["Salidas"][1] = "b" * 64
    assert worker._load_order_review_index(batch) == {}
