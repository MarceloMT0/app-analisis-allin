"""Scoped compatibility reads preserve inherited and reassigned policy evidence."""

from uuid import UUID, uuid4

import pytest
from allin_persistence import (
    Actor,
    AuditEvent,
    CompatibilityPolicy,
    CompatibilitySubject,
    ComponentVariant,
    ComponentWorkspaceSettings,
    ImportBatch,
    TechnicalAlias,
    TechnicalValue,
)
from allin_persistence.compatibility import declarations, save_policy, save_variant
from allin_worker.compatibility import seed_oils
from sqlalchemy import event, select
from test_compatibility_api import PREFIX, request
from test_compatibility_api import db as db


def test_scoped_read_skips_unrelated_policies_but_keeps_inheritance_and_conflicts(db, monkeypatch):
    factory, url, batch = db
    seed_oils(url, apply=True)
    with factory() as session:
        oils = list(session.scalars(select(CompatibilityPolicy)))
        actor = oils[0].updated_by
        subject = session.get(CompatibilitySubject, oils[0].subject_id)
        rule = [[{"attribute": "padron", "values": ["1"]}]]
        variant = ComponentVariant(
            subject_id=subject.id, name="Variante QA", alternatives=rule, updated_by=actor
        )
        session.add(variant)
        session.flush()
        inherited = next(row for row in oils if row.code == "OIL10")
        inherited.variant_id, inherited.inherit_variant = variant.id, True
        session.add(
            ComponentWorkspaceSettings(
                subject_id=subject.id, default_alternatives=rule, updated_by=actor
            )
        )
        foreign = None
        for index in range(40):
            other = CompatibilitySubject(component=f"OTRO {index}", system="FRENOS")
            session.add(other)
            session.flush()
            if foreign is None:
                foreign = other
            session.add(
                CompatibilityPolicy(
                    subject_id=other.id,
                    code=f"UNRELATED-{index}",
                    alternatives=rule,
                    reason="QA",
                    updated_by=actor,
                )
            )
        # OIL15 now belongs to the oil catalog but retains its previous declaration.
        moved = next(row for row in oils if row.code == "OIL15")
        moved.subject_id = foreign.id
        moved.variant_id, moved.inherit_variant = None, False
        session.commit()
        full = declarations(session, batch)
        assert len(full) == 43  # 42 explicit policies plus inherited OTHER
        expected = {row["code"]: row for row in full if row["code"] in {"OIL10", "OIL15", "OTHER"}}

    from allin_persistence import compatibility

    # Catalog preparation has its own revision cache and resolves the whole catalog.
    # Measure the repeated scoped reader after that independent preparation.
    assert (
        request("GET", PREFIX + "/configuracion", params={"component": "ACEITE MOTOR"}).status_code
        == 200
    )
    original = compatibility.policy_read
    loaded = []

    def observed(row, *args, **kwargs):
        loaded.append(row.code)
        return original(row, *args, **kwargs)

    monkeypatch.setattr(compatibility, "policy_read", observed)
    response = request(
        "GET", PREFIX + "/configuracion", params={"component": "ACEITE MOTOR", "system": "MOTOR"}
    )
    assert response.status_code == 200, response.text
    policies = {row["code"]: row for row in response.json()["policies"]}
    assert set(policies) == set(expected)
    for code, policy in policies.items():
        for field in (
            "id",
            "subject_id",
            "alternatives",
            "exclusions",
            "version",
            "subject_version",
        ):
            assert policy[field] == expected[code][field]
    assert policies["OIL15"]["association_conflict"]
    assert policies["OIL10"]["inherit_variant"]
    assert policies["OTHER"]["inherited_component"]
    assert sorted(loaded) == ["OIL10", "OIL15"]
    assert len(response.json()["variants"]) == 1
    loaded.clear()
    empty = request("GET", PREFIX + "/configuracion", params={"component": "NO EXISTE"})
    assert empty.status_code == 200
    assert empty.json()["policies"] == []
    assert loaded == []


@pytest.mark.parametrize("grouped", [False, True])
def test_policy_writes_resolve_aliases_with_one_technical_catalog_read(db, grouped):
    factory, _, batch_id = db
    engine = factory.kw["bind"]
    with factory() as session:
        batch = session.get(ImportBatch, batch_id)
        actor = Actor(id=uuid4(), display_name="QA")
        canonical = TechnicalValue(attribute="engine_make", label="QA MOTOR")
        legacy = TechnicalValue(attribute="engine_make", label="QA LEGADO")
        excluded = TechnicalValue(attribute="engine_make", label="QA EXCLUIDO")
        session.add_all([actor, canonical, legacy, excluded])
        session.flush()
        session.add(
            TechnicalAlias(attribute="engine_make", label=legacy.label, value_id=canonical.id)
        )
        session.flush()
        alternatives = [[{"attribute": "engine_make", "values": [str(legacy.id)]}]]
        exclusions = [[{"attribute": "engine_make", "values": [str(excluded.id)]}]]
        body = {
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "alternatives": alternatives,
            "exclusions": exclusions,
        }
        reads = []

        def count_reads(conn, cursor, statement, parameters, context, executemany):
            if statement.startswith("SELECT") and "FROM technical_values" in statement:
                reads.append(statement)

        event.listen(engine, "before_cursor_execute", count_reads)
        try:
            if grouped:
                result = save_variant(
                    session,
                    batch,
                    actor,
                    {**body, "name": "QA", "assignments": [{"code": "OIL15"}, {"code": "OIL10"}]},
                )
            else:
                result = save_policy(session, batch, actor, {**body, "code": "OIL15"})
        finally:
            event.remove(engine, "before_cursor_execute", count_reads)

        assert result["alternatives"] == [
            [{"attribute": "engine_make", "values": [str(canonical.id)]}]
        ]
        assert result["exclusions"] == exclusions
        if grouped:
            assignments = session.scalars(select(CompatibilityPolicy)).all()
            assert {row.code for row in assignments} == {"OIL10", "OIL15"}
            assert all(
                row.variant_id == UUID(result["id"]) and row.inherit_variant for row in assignments
            )
        assert len(reads) == 1
        update = {
            **body,
            "exclusions": [],
            "expected_version": result["version"],
            "subject_expected_version": result["subject_version"],
        }
        if grouped:
            updated = save_variant(
                session, batch, actor, {**update, "name": "QA"}, UUID(result["id"])
            )
        else:
            updated = save_policy(session, batch, actor, {**update, "code": "OIL15"}, result["id"])
        assert updated["exclusions"] == []
        assert updated["subject_version"] == result["subject_version"] + 1
        audit = session.scalar(select(AuditEvent).where(AuditEvent.action == "exclusions_updated"))
        assert audit.previous_values["exclusions"] == exclusions
        assert audit.new_values["exclusions"] == []
        assert audit.new_values.get("component") == (None if grouped else "ACEITE MOTOR")
