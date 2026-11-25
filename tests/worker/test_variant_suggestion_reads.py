from datetime import UTC, datetime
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
    ImportBatch,
    ImportedSourceRow,
    VariantKeywords,
)
from allin_persistence.erp_summary import VERSION
from allin_persistence.performance_models import ErpCodeSummary, QueryPreparation
from allin_persistence.variant_keywords import suggestions
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


@pytest.mark.parametrize("prepared", [False, True])
def test_suggestions_read_enrichment_only_for_visible_matches(prepared):
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            _verify_suggestion_read_budget(session, prepared, {"policies": [1], "variants": [2]})
    finally:
        engine.dispose()


def _verify_suggestion_read_budget(session, prepared, budget, empty_budget=None):
    now = datetime.now(UTC)
    actor = Actor(id=uuid4(), display_name="QA")
    batch = ImportBatch(
        batch_key="QA",
        source_path="synthetic",
        status="published",
        source_created_at=now,
        published_at=now,
        manifest={},
    )
    subject = CompatibilitySubject(component="FILTRO", system="MOTOR")
    session.add_all([actor, batch, subject])
    session.flush()
    variants = [
        ComponentVariant(subject_id=subject.id, name=name, updated_by=actor.id)
        for name in ("Uno", "Dos", "Ajena")
    ]
    session.add_all(variants)
    session.flush()
    first, second, other = [str(variant.id) for variant in variants]
    session.add_all(
        VariantKeywords(
            variant_id=variant.id,
            patterns=["filtro" if index < 2 else "correa"],
            updated_by=actor.id,
        )
        for index, variant in enumerate(variants)
    )
    codes = ["FILTRO.N", *(f"OTRO.{i}" for i in range(8))]
    for index, code in enumerate(codes):
        session.add(
            CompatibilityPolicy(
                code=code,
                subject_id=subject.id,
                updated_by=actor.id,
                version=2,
                reason="QA",
            )
        )
        label = "  FILTRO QA  " if index == 0 else "JUNTA QA"
        if prepared:
            session.add(
                ErpCodeSummary(batch_id=batch.id, code=code, movement_count=1, descriptions=[label])
            )
        else:
            session.add(
                ImportedSourceRow(
                    batch_id=batch.id,
                    source_alias="Salidas",
                    source_row_number=index + 2,
                    payload={"Codigo Producto": code, "Descripcion": label},
                )
            )
    if prepared:
        session.add(
            QueryPreparation(batch_id=batch.id, kind="erp", version=VERSION, row_count=len(codes))
        )
    batch_id = batch.id
    session.commit()
    candidate = SimpleNamespace(
        status="unclassified", effective_component="", classification_version=3, erp_name=""
    )
    catalog = dict.fromkeys(codes, candidate)
    reads = {"policies": [], "variants": []}

    def track(method):
        def counting(statement, *args, **kwargs):
            result = method(statement, *args, **kwargs)
            for key, model in (("policies", CompatibilityPolicy), ("variants", ComponentVariant)):
                if model.__tablename__ in str(statement):
                    rows = result.all()
                    reads[key].append(len(rows))
                    return iter(rows)
            return result

        return counting

    with (
        patch.object(session, "execute", track(session.execute)),
        patch.object(session, "scalars", track(session.scalars)),
    ):
        result = suggestions(session, batch_id, {"preview": ["filtro"]}, catalog)
        assert result[first] == [
            {
                "code": "FILTRO.N",
                "classification_version": 3,
                "policy_version": 2,
                "description": "FILTRO QA",
                "matches": [
                    {"pattern": "filtro", "description": "FILTRO QA", "source": "Salidas ERP"}
                ],
                "also_variants": [{"id": second, "name": "Dos"}],
            }
        ]
        assert result[other] == []
        assert reads == budget
        for counts in reads.values():
            counts.clear()
        empty = suggestions(
            session, batch_id, dict.fromkeys((first, second, other), ["sin coincidencias"]), catalog
        )
        assert empty == {first: [], second: [], other: []}
        assert reads == (
            empty_budget if empty_budget is not None else {"policies": [], "variants": []}
        )
