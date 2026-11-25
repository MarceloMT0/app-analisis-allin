from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from allin_persistence import (
    Actor,
    Base,
    CompatibilityPolicy,
    CompatibilitySubject,
    ComponentVariant,
    ComponentWorkspaceSettings,
)
from allin_persistence.component_workspace import operational_frequencies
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
    session.add_all([actor, subject, unrelated])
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
    expected = {
        "QA.N": (
            (variant_km, "Frecuencia de la variante")
            if variant_km
            else (22000, "Frecuencia del componente")
        ),
        "QA.C": (22000, "Frecuencia del componente"),
        "QA.E": (12000, "Frecuencia del código"),
    }
    statements = []

    def track(conn, cursor, sql, params, context, many):
        if sql.startswith("SELECT"):
            statements.append(sql)

    connection = session.get_bind()
    event.listen(connection, "before_cursor_execute", track)
    try:
        assert (
            operational_frequencies(
                session,
                None,
                cutoff=updated + timedelta(days=1),
                catalog=catalog,
                technical_profiles={},
            )
            == expected
        )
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
