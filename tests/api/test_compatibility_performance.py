"""Scoped compatibility reads preserve inherited and reassigned policy evidence."""

from types import SimpleNamespace
from unittest.mock import patch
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
    ImportedSourceRow,
    TechnicalAlias,
    TechnicalValue,
)
from allin_persistence.compatibility import (
    assign_existing_code_variant,
    declarations,
    oil_proposals,
    save_policy,
    save_variant,
)
from allin_persistence.erp_summary import prepare_erp
from allin_worker.compatibility import seed_oils
from sqlalchemy import event, select
from test_compatibility_api import PREFIX, request
from test_compatibility_api import db as db


@pytest.mark.parametrize("prepared", [False, True])
def test_oil_review_only_reads_policies_for_matching_catalog_codes(db, prepared):
    factory, _, batch_id = db
    with factory() as session:
        _verify_oil_review_scope(session, batch_id, prepared, [2])


def _verify_oil_review_scope(session, batch_id, prepared, expected_reads):
    actor = Actor(id=uuid4(), display_name="QA")
    subject = CompatibilitySubject(component="ACEITE MOTOR", system="MOTOR")
    session.add_all([actor, subject])
    session.flush()
    labels = {"OIL10": "ACEITE 10W40", "OIL15": "ACEITE 15W40"}
    evidence = {
        "OIL10": {"descriptions": [labels["OIL10"]]},
        "OIL15": {},
        **{f"UNRELATED-{index}": {} for index in range(32)},
    }
    session.add_all(
        CompatibilityPolicy(
            code=code,
            subject_id=subject.id,
            updated_by=actor.id,
            evidence=details,
            is_active=False,
            reason="QA",
        )
        for code, details in evidence.items()
    )
    session.add_all(
        ImportedSourceRow(
            batch_id=batch_id,
            source_alias="Salidas",
            source_row_number=index,
            payload={"Codigo Producto": code, "Descripcion": label},
        )
        for index, (code, label) in enumerate(labels.items(), start=2)
    )
    if prepared:
        prepare_erp(session, batch_id)
    session.commit()

    oil = SimpleNamespace(effective_component="aceite motor", effective_system="motor", erp_name="")
    unknown = SimpleNamespace(
        effective_component="ACEITE MOTOR", effective_system="MOTOR", erp_name="ACEITE SIN GRADO"
    )
    other = SimpleNamespace(effective_component="ACEITE MOTOR", effective_system="CAJA")
    catalog = {"OIL10": oil, "OIL15": oil, "UNKNOWN": unknown, "UNRELATED-0": other}
    reads = []

    def count_policy_rows(method):
        def observe(statement, *args, **kwargs):
            result = method(statement, *args, **kwargs)
            if CompatibilityPolicy.__tablename__ in str(statement):
                rows = result.all()
                reads.append(len(rows))
                return iter(rows)
            return result

        return observe

    with (
        patch.object(session, "execute", count_policy_rows(session.execute)),
        patch.object(session, "scalars", count_policy_rows(session.scalars)),
    ):
        proposals = oil_proposals(session, batch_id, catalog)
        assert oil_proposals(session, batch_id, {"UNRELATED-0": other}) == []

    assert [(row["code"], row["grade"], row["descriptions"]) for row in proposals] == [
        ("OIL15", "15W40", [labels["OIL15"]]),
        ("UNKNOWN", None, ["ACEITE SIN GRADO"]),
    ]
    assert [row["existing_policy"] for row in proposals] == [True, False]
    assert [row["description_changed"] for row in proposals] == [True, False]
    assert reads == expected_reads


@pytest.mark.parametrize("code", ["OIL10", "OTHER"])
def test_assignment_locks_subject_variant_and_policy_once(db, code):
    factory, _, batch_id = db
    with factory() as session:
        _verify_assignment_locks(session, batch_id, code, ["subject", "variant", "policy"])


def _assignment_fixture(session, batch_id, code):
    batch = session.get(ImportBatch, batch_id)
    actor = Actor(id=uuid4(), display_name="QA")
    subject = CompatibilitySubject(component="ACEITE MOTOR", system="MOTOR")
    session.add_all([actor, subject])
    session.flush()
    own = [[{"attribute": "padron", "values": ["1"]}]]
    variant = ComponentVariant(subject_id=subject.id, name="Variante QA", updated_by=actor.id)
    session.add(variant)
    session.flush()
    existing = code == "OIL10"
    if existing:
        session.add(
            CompatibilityPolicy(
                code=code,
                subject_id=subject.id,
                updated_by=actor.id,
                alternatives=own,
                is_active=False,
                reason="QA",
            )
        )
    data = {
        "component": subject.component,
        "system": subject.system,
        "code": code,
        "variant_id": variant.id,
        "variant_expected_version": 1,
        "expected_version": 1 if existing else None,
    }
    return batch, actor, data, own


def _verify_assignment_locks(session, batch_id, code, expected_locks):
    batch, actor, data, own = _assignment_fixture(session, batch_id, code)
    session.commit()
    tables = {
        CompatibilitySubject.__tablename__: "subject",
        ComponentVariant.__tablename__: "variant",
        CompatibilityPolicy.__tablename__: "policy",
    }
    locks = []

    def observe(state):
        statement = str(state.statement)
        if "FOR UPDATE" in statement:
            locks.extend(kind for table, kind in tables.items() if f"FROM {table}" in statement)

    event.listen(session, "do_orm_execute", observe)
    try:
        saved = assign_existing_code_variant(session, batch, actor, data)
        session.commit()
    finally:
        event.remove(session, "do_orm_execute", observe)

    existing = data["expected_version"] is not None
    assert saved["variant_id"] == str(data["variant_id"])
    assert saved["inherit_variant"] is not existing
    assert saved["active"] is not existing
    assert saved["alternatives"] == (own if existing else [])
    assert saved["version"] == (2 if existing else 1)
    recorded = session.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_id == saved["id"], AuditEvent.action == "compatibility_saved"
        )
    )
    assert recorded.new_values["variant_id"] == saved["variant_id"]
    if existing:
        assert recorded.previous_values["version"] == 1
        assert recorded.previous_values["variant_id"] is None
        assert recorded.previous_values["alternatives"] == own
    else:
        assert recorded.previous_values is None
    assert locks == expected_locks


@pytest.mark.parametrize("updated", [CompatibilityPolicy, ComponentVariant])
def test_assignment_checks_the_locked_version_when_the_session_loaded_an_older_row(db, updated):
    factory, _, batch_id = db
    with factory() as session:
        batch, actor, data, _ = _assignment_fixture(session, batch_id, "OIL10")
        session.commit()
        cached = session.scalar(select(updated))
        with factory() as writer:
            row = writer.get(updated, cached.id)
            row.version += 1
            writer.commit()
        assert cached.version == 1
        with pytest.raises(ValueError, match="versión cambió"):
            assign_existing_code_variant(session, batch, actor, data)
        session.rollback()

    with factory() as session:
        assert session.scalar(select(CompatibilityPolicy)).variant_id is None
        assert (
            session.scalar(select(AuditEvent).where(AuditEvent.action == "compatibility_saved"))
            is None
        )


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


def test_policy_write_preserves_exact_assignment_and_shared_exclusions(db):
    factory, _, batch_id = db
    with factory() as session:
        batch = session.get(ImportBatch, batch_id)
        actor = Actor(id=uuid4(), display_name="QA")
        exclusions = [[{"attribute": "padron", "values": ["1"]}]]
        exact = CompatibilitySubject(
            component="ACEITE MOTOR", system="MOTOR", exclusions=exclusions
        )
        same_component = CompatibilitySubject(component="ACEITE MOTOR", system="FRENOS")
        same_system = CompatibilitySubject(component="FILTRO", system="MOTOR")
        session.add_all([actor, exact, same_component, same_system])
        session.flush()
        catalog = {
            "OIL15": SimpleNamespace(effective_component="ACEITE MOTOR", effective_system="MOTOR")
        }
        body = {
            "code": "OIL15",
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "alternatives": [[{"attribute": "padron", "values": ["2"]}]],
        }
        for overrides, error in [
            ({"code": "MISSING"}, "no pertenece al componente y sistema"),
            ({"system": "FRENOS"}, "no pertenece al componente y sistema"),
            ({"component": ""}, "componente y sistema clasificados"),
            ({"system": ""}, "componente y sistema clasificados"),
        ]:
            with pytest.raises(ValueError, match=error):
                save_policy(session, batch, actor, dict(body, **overrides), catalog=catalog)
        invalid = [[{"attribute": "padron", "values": [" "]}]]
        for overrides in ({"alternatives": invalid}, {"alternatives": [], "exclusions": invalid}):
            with pytest.raises(ValueError, match="padrón no puede estar vacío"):
                save_policy(session, batch, actor, dict(body, **overrides), catalog=catalog)
        with pytest.raises(ValueError, match="política no corresponde"):
            save_policy(session, batch, actor, body, uuid4(), catalog)
        with pytest.raises(ValueError, match="Selecciona una variante"):
            save_policy(session, batch, actor, dict(body, inherit_variant=True), catalog=catalog)

        result = save_policy(session, batch, actor, body, catalog=catalog)
        assert result["subject_id"] == str(exact.id)
        assert result["exclusions"] == exclusions
        assert result["alternatives"] == body["alternatives"]
        assert result["active"] is True and result["inherit_variant"] is False
        assert result["version"] == 1
        with pytest.raises(ValueError, match="política no corresponde"):
            save_policy(session, batch, actor, dict(body, expected_version=1), uuid4(), catalog)

        updated = save_policy(
            session,
            batch,
            actor,
            dict(body, expected_version=1, exclusions=exclusions, alternatives=[], active=False),
            result["id"],
            catalog,
        )
        assert updated["version"] == 2 and updated["active"] is False
        assert updated["subject_version"] == result["subject_version"]
        assert updated["exclusions"] == exclusions
        assert updated["alternatives"] == []
        assert session.scalars(select(CompatibilityPolicy)).one().code == "OIL15"


def test_variant_names_are_unique_within_their_subject_and_edits_keep_identity(db):
    factory, _, batch_id = db
    with factory() as session:
        batch = session.get(ImportBatch, batch_id)
        actor = Actor(id=uuid4(), display_name="QA")
        foreign_subject = CompatibilitySubject(component="FILTRO", system="MOTOR")
        session.add_all([actor, foreign_subject])
        session.flush()
        foreign = ComponentVariant(
            subject_id=foreign_subject.id, updated_by=actor.id, name="QA VARIANTE"
        )
        session.add(foreign)
        session.flush()
        body = {
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "name": "QA Variante",
            "alternatives": [[{"attribute": "padron", "values": ["1"]}]],
        }
        with pytest.raises(ValueError, match="componente o sistema de la variante cambió"):
            assign_existing_code_variant(
                session, batch, actor, dict(body, code="OTHER", system="CAJA")
            )
        saved = save_variant(session, batch, actor, dict(body, assignments=[{"code": "OTHER"}]))
        identity = UUID(saved["id"])
        assert saved["name"] == "QA VARIANTE"
        assert saved["active"] is True
        edited = save_variant(
            session, batch, actor, dict(body, expected_version=saved["version"]), identity
        )
        assert edited["id"] == saved["id"] and edited["version"] == saved["version"] + 1
        with pytest.raises(ValueError, match="Ya existe una variante"):
            save_variant(session, batch, actor, dict(body, name="  qa variante "))
        with pytest.raises(ValueError, match="Escribe un nombre"):
            save_variant(session, batch, actor, dict(body, name=" "))
        for unrelated in (foreign.id, uuid4()):
            with pytest.raises(ValueError, match="no pertenece al componente"):
                save_variant(session, batch, actor, body, unrelated)

        assigned = session.scalars(select(CompatibilityPolicy)).one()
        assert assigned.code == "OTHER"
        assert assigned.variant_id == identity and assigned.inherit_variant
        assert len(session.scalars(select(ComponentVariant)).all()) == 2
