from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from allin_persistence import (
    Actor,
    Base,
    CompatibilityPolicy,
    CompatibilitySubject,
    ComponentVariant,
    ComponentWorkspaceSettings,
    component_workspace,
)
from allin_persistence.component_workspace import operational_frequencies, workspace_consumption
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session


@pytest.mark.parametrize("variant_km, expected_reads", [(None, 1), (19000, 2)])
def test_frequency_resolution_reads_only_workspace_and_needed_variants(variant_km, expected_reads):
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            _verify_frequency_read_budget(session, variant_km, expected_reads)
    finally:
        engine.dispose()


def _verify_frequency_read_budget(session, variant_km, expected_reads):
    actor = Actor(id=uuid4(), display_name="QA")
    subject = CompatibilitySubject(component="FILTRO", system="MOTOR")
    unrelated = CompatibilitySubject(component="FILTRO", system="COMBUSTIBLE")
    liquid = CompatibilitySubject(component="ACEITE", system="MOTOR")
    session.add_all([actor, subject, unrelated, liquid])
    session.flush()
    variant = ComponentVariant(subject_id=subject.id, name="QA", updated_by=actor.id)
    other = ComponentVariant(subject_id=unrelated.id, name="QA", updated_by=actor.id)
    session.add_all([variant, other])
    session.flush()
    updated = datetime(2026, 9, 3, tzinfo=UTC)
    session.add_all(
        [
            ComponentWorkspaceSettings(
                subject_id=subject.id,
                updated_by=actor.id,
                updated_at=updated,
                default_frequency_km=22000,
                variant_frequencies={str(variant.id): variant_km} if variant_km else {},
                code_frequencies={"QA.E": 12000},
            ),
            ComponentWorkspaceSettings(
                subject_id=unrelated.id,
                updated_by=actor.id,
                updated_at=updated,
                code_frequencies={"QA.OTRA": 16000},
            ),
            ComponentWorkspaceSettings(
                subject_id=liquid.id,
                updated_by=actor.id,
                updated_at=updated,
                consumption_policy={"policy_type": "liquid", "unit": "GLN"},
            ),
            CompatibilityPolicy(
                code="QA.N",
                subject_id=subject.id,
                variant_id=variant.id,
                updated_by=actor.id,
                reason="Asignación del componente",
            ),
            CompatibilityPolicy(
                code="QA.C",
                subject_id=unrelated.id,
                variant_id=other.id,
                updated_by=actor.id,
                reason="Clasificación anterior",
            ),
        ]
    )
    session.commit()
    scope = SimpleNamespace(effective_component=subject.component, effective_system=subject.system)
    catalog = dict.fromkeys(("QA.N", "QA.C", "QA.E"), scope)
    catalog["QA.OTRA"] = SimpleNamespace(
        effective_component=unrelated.component, effective_system=unrelated.system
    )
    expected = {
        "QA.N": (
            (variant_km, "Frecuencia de la variante")
            if variant_km
            else (22000, "Frecuencia del componente")
        ),
        "QA.C": (22000, "Frecuencia del componente"),
        "QA.E": (12000, "Frecuencia del código"),
        "QA.OTRA": (16000, "Frecuencia del código"),
    }
    statements = []

    def track(conn, cursor, sql, params, context, many):
        if sql.startswith("SELECT"):
            statements.append(sql)

    connection = session.get_bind()
    event.listen(connection, "before_cursor_execute", track)
    try:
        with patch.object(
            component_workspace,
            "resolve_vehicle_frequency",
            wraps=component_workspace.resolve_vehicle_frequency,
        ) as vehicle_resolution:
            result = operational_frequencies(
                session,
                None,
                cutoff=updated,
                catalog=catalog,
                technical_profiles={"100": {"fields": {}}},
            )
            assert result == expected
            vehicle_resolution.assert_not_called()
        assert len(statements) == expected_reads
        statements.clear()
        assert (
            operational_frequencies(
                session,
                None,
                cutoff=updated - timedelta(days=1),
                catalog=catalog,
                technical_profiles={},
            )
            == {}
        )
        assert len(statements) == 1
    finally:
        event.remove(connection, "before_cursor_execute", track)
    assert workspace_consumption(session, updated - timedelta(seconds=1)) == {}
    assert workspace_consumption(session, updated) == {
        "ACEITE": {"policy_type": "liquid", "unit": "GLN", "version": 1}
    }
