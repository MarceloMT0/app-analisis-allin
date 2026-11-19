"""Scoped compatibility reads preserve inherited and reassigned policy evidence."""

from allin_persistence import (
    CompatibilityPolicy,
    CompatibilitySubject,
    ComponentVariant,
    ComponentWorkspaceSettings,
)
from allin_persistence.compatibility import declarations
from allin_worker.compatibility import seed_oils
from sqlalchemy import select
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
