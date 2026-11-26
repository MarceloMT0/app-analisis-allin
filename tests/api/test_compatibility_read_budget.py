from datetime import UTC, datetime
from uuid import uuid4

import pytest
from allin_persistence import (
    Actor,
    CompatibilityPolicy,
    CompatibilitySubject,
    ComponentClassificationOverride,
    ComponentVariant,
    ComponentWorkspaceSettings,
    ImportBatch,
    ImportedSourceRow,
    ImportedVehicle,
    TechnicalAlias,
    TechnicalValue,
)
from allin_persistence.compatibility import (
    catalog_maps,
    declarations,
    effective_catalog,
    profiles,
    validate_conditions,
)
from sqlalchemy import event, select
from test_compatibility_api import db as db


@pytest.mark.parametrize(
    ("scope", "expected_reads"),
    [
        ({"subject_ids": (), "codes": ()}, 0),
        ({"codes": ("QA-UNKNOWN",)}, 1),
        ({}, 2),
    ],
)
def test_empty_declarations_stop_before_loading_unused_catalog_tables(db, scope, expected_reads):
    factory, _, batch_id = db
    engine = factory.kw["bind"]
    queries = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("SELECT"):
            queries.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        with factory() as session:
            assert declarations(session, batch_id, **scope) == []
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert len(queries) == expected_reads


def test_declarations_keep_own_rules_and_resolve_only_missing_rules_from_the_component(db):
    factory, _, _ = db
    own = [[{"attribute": "padron", "values": [" 2 "]}]]
    inherited = [[{"attribute": "padron", "values": [" 1 "]}]]
    selected = [[{"attribute": "padron", "values": ["3"]}]]
    with factory() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        subject = CompatibilitySubject(component="ACEITE MOTOR", system="MOTOR")
        session.add_all([actor, subject])
        session.flush()
        variant = ComponentVariant(
            subject_id=subject.id,
            name="Familia de aceite",
            alternatives=selected,
            updated_by=actor.id,
        )
        config = ComponentWorkspaceSettings(
            subject_id=subject.id, default_alternatives=inherited, updated_by=actor.id
        )
        session.add_all([variant, config])
        session.flush()
        defaults = declarations(session, subject_ids=(subject.id,))
        assert {row["code"] for row in defaults} == {"OIL15", "OIL10", "OTHER"}
        assert all(row["inherited_component"] for row in defaults)
        audit = {"subject_id": subject.id, "updated_by": actor.id, "reason": "QA"}
        session.add_all(
            [
                CompatibilityPolicy(code="OIL15", alternatives=own, **audit),
                CompatibilityPolicy(code="OIL10", alternatives=[], **audit),
                CompatibilityPolicy(
                    code="VARIANT",
                    alternatives=[],
                    variant_id=variant.id,
                    inherit_variant=True,
                    **audit,
                ),
            ]
        )
        session.flush()

        rows = {row["code"]: row for row in declarations(session, subject_ids=(subject.id,))}
        assert set(rows) == {"OIL15", "OIL10", "VARIANT", "OTHER"}
        assert rows["OIL15"]["alternatives"] == [[{"attribute": "padron", "values": ["2"]}]]
        assert "inherited_component" not in rows["OIL15"]
        assert rows["VARIANT"]["alternatives"] == selected
        assert "inherited_component" not in rows["VARIANT"]
        for code in ("OIL10", "OTHER"):
            assert rows[code]["alternatives"] == [[{"attribute": "padron", "values": ["1"]}]]
            assert rows[code]["inherited_component"] is True
            assert rows[code]["component_rule_version"] == config.version
        assert rows["OTHER"]["version"] == 0
        assert config.default_alternatives == inherited


@pytest.mark.parametrize(
    ("attribute", "values", "error"),
    [
        ("padron", [" "], "padrón no puede estar vacío"),
        ("engine_make", ["UNKNOWN"], "atributo o valor de catálogo inválido"),
        ("engine_make", ["FUEL"], "atributo o valor de catálogo inválido"),
    ],
)
def test_conditions_reject_empty_padrones_and_unrelated_catalog_values(attribute, values, error):
    value = {"attribute": "fuel", "label": "GNV", "id": "FUEL"}
    maps = {"FUEL": value}, {("fuel", "GNV"): value}
    with pytest.raises(ValueError, match=error):
        validate_conditions(None, [[{"attribute": attribute, "values": values}]], maps)


def test_technical_profiles_pin_fleet_rows_and_initialize_catalog_only_when_requested(db):
    factory, _, batch = db
    with factory() as session:
        old = ImportBatch(
            batch_key="old-catalog",
            source_path="synthetic",
            status="published",
            source_created_at=datetime.now(UTC),
            manifest={},
        )
        session.add(old)
        session.flush()
        session.add_all(
            [
                ImportedSourceRow(
                    batch_id=old.id,
                    source_alias="Flota",
                    source_row_number=2,
                    payload={"PADRON": "1", "MOTOR": "ANTERIOR"},
                ),
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Salidas",
                    source_row_number=2,
                    payload={"PADRON": "1", "MOTOR": "OTRA FUENTE"},
                ),
                ImportedVehicle(
                    batch_id=old.id, source_row_number=90, padron="QA-OLD", family="ANTERIOR"
                ),
                ImportedVehicle(
                    batch_id=batch, source_row_number=90, padron="QA-BASIC", family="FAMILIA B"
                ),
            ]
        )
        session.flush()
        fleet = profiles(session, batch)
        assert "QA-BASIC" in fleet and "QA-OLD" not in fleet
        assert fleet["1"]["fields"]["engine_make"]["value"] == "FPT"
        assert fleet["1"]["fields"]["engine_make"]["value_id"] is None
        assert session.scalars(select(TechnicalValue)).all() == []

        active = profiles(session, batch, initialize=True)
        identities = {row.id for row in session.scalars(select(TechnicalValue))}
        assert active["1"]["fields"]["engine_make"]["value_id"] is not None
        assert profiles(session, batch, initialize=True) == active
        assert {row.id for row in session.scalars(select(TechnicalValue))} == identities


def test_catalog_aliases_apply_only_to_their_own_attribute(db):
    factory, _, _ = db
    with factory() as session:
        engine = TechnicalValue(attribute="engine_make", label="CANÓNICO")
        middle = TechnicalValue(attribute="engine_make", label="INTERMEDIO")
        session.add_all([engine, middle])
        session.flush()
        session.add_all(
            [
                TechnicalAlias(attribute="engine_make", label="ALIAS QA", value_id=middle.id),
                TechnicalAlias(attribute="engine_make", label="INTERMEDIO", value_id=engine.id),
                TechnicalAlias(attribute="fuel", label="OTRO ATRIBUTO", value_id=engine.id),
            ]
        )
        _, lookup = catalog_maps(session)
        assert lookup["engine_make", "ALIAS QA"]["id"] == str(engine.id)
        assert ("fuel", "OTRO ATRIBUTO") not in lookup


def test_effective_catalog_applies_active_classifications_only(db):
    factory, _, batch = db
    with factory() as session:
        actor = Actor(id=uuid4(), display_name="QA")
        session.add(actor)
        session.flush()
        session.add_all(
            ComponentClassificationOverride(
                code=code,
                component="FILTRO",
                system="FRENOS",
                is_active=active,
                reason="QA",
                created_by=actor.id,
                updated_by=actor.id,
            )
            for code, active in [("OIL15", True), ("OIL10", False)]
        )
        catalog = effective_catalog(session, batch)
        assert catalog["OIL15"].effective_component == "FILTRO"
        assert catalog["OIL15"].effective_system == "FRENOS"
        assert catalog["OIL10"].effective_component == "ACEITE MOTOR"
        assert catalog["OIL10"].effective_system == "MOTOR"
