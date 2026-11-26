from uuid import UUID

import pytest
from allin_contracts.compatibility import (
    BulkDeclarations,
    Declaration,
    KeywordWrite,
    TechnicalChanges,
    VariantWrite,
)
from allin_contracts.component_workspace import (
    FrequencyException,
    FrequencyPreview,
    WorkspaceChange,
)
from pydantic import ValidationError


def test_technical_changes_require_unique_attributes():
    change = {"attribute": "engine_make", "state": "unknown"}
    with pytest.raises(ValidationError, match="No repitas un atributo") as invalid:
        TechnicalChanges(changes=[change, change])
    assert invalid.value.errors()[0]["loc"] == ()

    assert (
        len(TechnicalChanges(changes=[change, {**change, "attribute": "engine_model"}]).changes)
        == 2
    )


def test_frequency_and_compatibility_require_unique_conditions_in_each_branch():
    condition = {"attribute": "engine_make", "values": ["FPT"]}
    with pytest.raises(ValidationError, match="una sola condición por característica") as invalid:
        FrequencyException(id=UUID(int=1), conditions=[condition, condition], frequency_km=1000)
    assert invalid.value.errors()[0]["loc"] == ()

    distinct = [condition, {**condition, "attribute": "engine_model", "values": ["N67"]}]
    assert (
        len(FrequencyException(id=UUID(int=1), conditions=distinct, frequency_km=1000).conditions)
        == 2
    )

    required = {"component": "Filtro", "system": "Motor", "code": "P.N"}
    with pytest.raises(ValidationError, match="una sola condición por atributo"):
        Declaration(**required, alternatives=[[condition, condition]])

    assert len(Declaration(**required, alternatives=[distinct, [condition]]).alternatives) == 2


def test_inheriting_a_variant_requires_its_identity_and_version():
    target = dict(component="Filtro", system="Motor", code="P.N", inherit_variant=True)
    variant = UUID(int=1)
    for fields in ({"variant_id": variant}, {"variant_expected_version": 2}):
        with pytest.raises(ValidationError, match="versión vigente"):
            Declaration(**target, **fields)
    declaration = Declaration(**target, variant_id=variant, variant_expected_version=2)
    assert declaration.variant_id == variant
    assert declaration.variant_expected_version == 2


def test_alternatives_and_keywords_accept_their_inclusive_limits():
    target = dict(component="Filtro", system="Motor", code="P.N")
    conditions = [dict(attribute=f"attr-{index}", values=["FPT"]) for index in range(16)]
    assert len(Declaration(**target, alternatives=[conditions[:15]]).alternatives[0]) == 15
    for branch in ([], conditions):
        with pytest.raises(ValidationError, match="entre una y quince"):
            Declaration(**target, exclusions=[branch])

    valid = " " + "a" * 200 + " "
    assert KeywordWrite(patterns=[valid]).patterns == [valid]
    for pattern in (" \t ", "a" * 201):
        with pytest.raises(ValidationError, match="entre 1 y 200"):
            KeywordWrite(patterns=[pattern])


def test_bulk_and_variant_writes_reject_repeated_codes_even_with_different_spelling():
    target = dict(component="Filtro", system="Motor")
    with pytest.raises(ValidationError, match="No repitas un código en la operación"):
        BulkDeclarations(declarations=[{**target, "code": code} for code in ("P.N", " p.n ")])
    with pytest.raises(ValidationError, match="No repitas un código en la variante"):
        VariantWrite(
            **target,
            name="QA",
            assignments=[{"code": code} for code in ("P.N", " p.n ")],
        )
    bulk = BulkDeclarations(declarations=[{**target, "code": code} for code in ("P.N", "Q.N")])
    assert [declaration.code for declaration in bulk.declarations] == ["P.N", "Q.N"]
    variant = VariantWrite(**target, name="QA", assignments=[{"code": "P.N"}, {"code": "Q.N"}])
    assert [assignment.code for assignment in variant.assignments] == ["P.N", "Q.N"]


@pytest.mark.parametrize("selection", [True, False, None])
def test_tracking_requires_an_explicit_choice_and_allows_the_empty_system(selection):
    payload = dict(action="tracking", component="Filtro", system="")
    assert WorkspaceChange(**payload, ficha_tracking=selection).ficha_tracking is selection

    with pytest.raises(ValidationError, match="restaurar"):
        WorkspaceChange(**payload)
    for fields in ({"scope": "code"}, {"code": "P.N"}, {"variant_id": UUID(int=1)}):
        with pytest.raises(ValidationError, match="por componente y sistema"):
            WorkspaceChange(**payload, ficha_tracking=selection, **fields)


def test_technical_frequency_write_and_preview_require_matching_scope_and_version():
    target = dict(component="Filtro", system="Motor")
    variant_id = UUID(int=1)
    assert FrequencyPreview(**target, scope="component", code="P.N").scope == "component"
    assert (
        FrequencyPreview(
            **target, code="P.N", variant_id=variant_id, variant_expected_version=2
        ).variant_id
        == variant_id
    )

    with pytest.raises(ValidationError, match="versión vigente"):
        FrequencyPreview(**target, code="P.N", variant_id=variant_id)
    with pytest.raises(ValidationError, match="frecuencia general o una variante"):
        WorkspaceChange(
            **target, action="frequency_exceptions", scope="component", variant_id=variant_id
        )


def test_workspace_rejects_duplicate_frequency_exception_ids():
    rule = dict(
        id=UUID(int=1),
        conditions=[dict(attribute="engine_make", values=["FPT"])],
        frequency_km=1000,
    )
    with pytest.raises(ValidationError, match="identificadores distintos"):
        WorkspaceChange(
            action="frequency_exceptions",
            component="Filtro",
            system="Motor",
            frequency_exceptions=[rule, rule],
        )
