from uuid import UUID

import pytest
from allin_persistence import (
    Actor,
    CompatibilityPolicy,
    CompatibilitySubject,
    ComponentVariant,
    ImportedSourceRow,
    TechnicalValue,
)
from allin_worker import compatibility as worker
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_compatibility_api import db as db


def test_oil_seed_preview_is_read_only_and_apply_preserves_existing_rules(db, monkeypatch):
    factory, url, batch = db
    locked_actors = []
    refresh = Session.refresh

    def observe(session, instance, *args, **kwargs):
        if isinstance(instance, Actor):
            locked_actors.append((instance.id, kwargs.get("with_for_update")))
        return refresh(session, instance, *args, **kwargs)

    monkeypatch.setattr(Session, "refresh", observe)
    assert worker.organize_seeded_oils(url, apply=True) == {"proposals": [], "applied": []}
    assert not locked_actors
    with factory.begin() as session:
        oil15 = next(
            row
            for row in session.scalars(
                select(ImportedSourceRow).where(
                    ImportedSourceRow.batch_id == batch, ImportedSourceRow.source_alias == "Maestro"
                )
            )
            if row.payload["Codigo Producto"] == "OIL15"
        )
        oil15.payload = {**oil15.payload, "Descripcion ERP": "ACEITE MOTOR SAE 15 W-40"}
    preview = worker.seed_oils(url)
    assert not preview["applied"]
    assert {proposal["code"]: proposal["grade"] for proposal in preview["proposals"]} == {
        "OIL15": "15W40",
        "OIL10": "10W40",
        "OTHER": None,
    }
    with factory() as session:
        assert not list(session.scalars(select(Actor)))
        assert not list(session.scalars(select(CompatibilityPolicy)))

    first = worker.seed_oils(url, apply=True)
    assert set(first["applied"]) == {"OIL15", "OIL10"}
    assert worker.seed_oils(url, apply=True)["applied"] == []
    with factory.begin() as session:
        oil15 = next(
            row
            for row in session.scalars(
                select(ImportedSourceRow).where(
                    ImportedSourceRow.batch_id == batch, ImportedSourceRow.source_alias == "Maestro"
                )
            )
            if row.payload["Codigo Producto"] == "OIL15"
        )
        oil15.payload = {**oil15.payload, "Descripcion ERP": "ACEITE MOTOR 10W40"}
    after = worker.seed_oils(url, apply=True)
    changed = next(proposal for proposal in after["proposals"] if proposal["code"] == "OIL15")
    assert changed["existing_policy"] is True and changed["grade"] == "10W40"
    assert after["applied"] == []
    assert worker.organize_seeded_oils(url)["proposals"] == [
        {"name": "ACEITE 15W40", "codes": ["OIL15"]},
        {"name": "ACEITE 10W40", "codes": ["OIL10"]},
    ]
    assert len(locked_actors) == 3 and all(lock is True for _, lock in locked_actors)
    with factory() as session:
        policies = {row.code: row for row in session.scalars(select(CompatibilityPolicy))}
        assert set(policies) == {"OIL15", "OIL10"}
        assert all(policy.version == 1 for policy in policies.values())
        assert not list(session.scalars(select(ComponentVariant)))
        motors = {
            code: {
                session.get(TechnicalValue, UUID(value)).label
                for value in policy.alternatives[0][0]["values"]
            }
            for code, policy in policies.items()
        }
        assert motors == {"OIL15": {"FPT"}, "OIL10": {"CUMMINS", "WEICHAI", "MWM CONVERTIDO"}}


@pytest.mark.parametrize(
    "unsafe",
    [
        "other-actor-reason",
        "unrecognized-grade",
        "missing-catalog",
        "changed-scope",
        "different-rules",
    ],
)
def test_oil_organization_skips_nonseed_or_inconsistent_declarations(db, unsafe):
    factory, url, batch = db
    with factory.begin() as session:
        source_rows = list(
            session.scalars(
                select(ImportedSourceRow).where(
                    ImportedSourceRow.batch_id == batch, ImportedSourceRow.source_alias == "Maestro"
                )
            )
        )
        oil15 = next(row for row in source_rows if row.payload["Codigo Producto"] == "OIL15")
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Maestro",
                source_row_number=oil15.source_row_number + 10,
                payload={**oil15.payload, "Codigo Producto": "OIL15B"},
            )
        )
    assert set(worker.seed_oils(url, apply=True)["applied"]) == {"OIL15", "OIL15B", "OIL10"}
    with factory.begin() as session:
        policies = {row.code: row for row in session.scalars(select(CompatibilityPolicy))}
        candidate = policies["OIL15B"]
        if unsafe == "other-actor-reason":
            candidate.reason = "Otra declaración"
        elif unsafe == "unrecognized-grade":
            candidate.evidence = {**candidate.evidence, "grade": "20W50"}
        elif unsafe == "different-rules":
            candidate.alternatives = policies["OIL10"].alternatives
        else:
            catalog = next(
                row
                for row in session.scalars(
                    select(ImportedSourceRow).where(
                        ImportedSourceRow.batch_id == batch,
                        ImportedSourceRow.source_alias == "Maestro",
                    )
                )
                if row.payload["Codigo Producto"] == "OIL15B"
            )
            if unsafe == "missing-catalog":
                session.delete(catalog)
            else:
                catalog.payload = {**catalog.payload, "Componente Controlado": "FILTRO"}

    expected = [{"name": "ACEITE 10W40", "codes": ["OIL10"]}]
    if unsafe != "different-rules":
        expected.insert(0, {"name": "ACEITE 15W40", "codes": ["OIL15"]})
    report = worker.organize_seeded_oils(url, apply=True)
    assert report["proposals"] == expected
    assert report["applied"] == [code for proposal in expected for code in proposal["codes"]]
    with factory() as session:
        untouched = session.scalar(
            select(CompatibilityPolicy).where(CompatibilityPolicy.code == "OIL15B")
        )
        assert untouched.variant_id is None and untouched.version == 1


@pytest.mark.parametrize("edited", ["version", "inactive", "alternatives"])
def test_oil_organization_reuses_only_the_untouched_variant_in_the_exact_subject(db, edited):
    factory, url, _ = db
    worker.seed_oils(url, apply=True)
    with factory.begin() as session:
        policies = {row.code: row for row in session.scalars(select(CompatibilityPolicy))}
        oil15, oil10 = policies["OIL15"], policies["OIL10"]
        actor = session.scalars(select(Actor)).one()
        foreign = CompatibilitySubject(component="ACEITE MOTOR", system="OTRO")
        session.add(foreign)
        session.flush()
        prepared = ComponentVariant(
            subject_id=oil15.subject_id,
            name="ACEITE 15W40",
            alternatives=oil15.alternatives,
            updated_by=actor.id,
        )
        session.add_all(
            [
                prepared,
                ComponentVariant(
                    subject_id=oil10.subject_id,
                    name="ACEITE 10W40",
                    alternatives=oil15.alternatives
                    if edited == "alternatives"
                    else oil10.alternatives,
                    updated_by=actor.id,
                    is_active=edited != "inactive",
                    version=2 if edited == "version" else 1,
                ),
                ComponentVariant(
                    subject_id=foreign.id,
                    name="ACEITE 15W40",
                    alternatives=[],
                    updated_by=actor.id,
                ),
            ]
        )
        session.flush()
        expected_id = prepared.id

    assert worker.organize_seeded_oils(url, apply=True) == {
        "proposals": [{"name": "ACEITE 15W40", "codes": ["OIL15"]}],
        "applied": ["OIL15"],
    }
    with factory() as session:
        updated = {row.code: row for row in session.scalars(select(CompatibilityPolicy))}
        assert updated["OIL15"].variant_id == expected_id and updated["OIL15"].inherit_variant
        assert updated["OIL10"].variant_id is None and updated["OIL10"].version == 1
