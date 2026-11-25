from uuid import UUID

import pytest
from allin_contracts.compatibility import Declaration, TechnicalChanges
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


@pytest.mark.parametrize("selection", [True, False, None])
def test_tracking_requires_an_explicit_choice_and_allows_the_empty_system(selection):
    payload = dict(action="tracking", component="Filtro", system="")
    assert WorkspaceChange(**payload, ficha_tracking=selection).ficha_tracking is selection

    with pytest.raises(ValidationError, match="restaurar"):
        WorkspaceChange(**payload)
    with pytest.raises(ValidationError, match="por componente y sistema"):
        WorkspaceChange(**payload, ficha_tracking=selection, scope="code")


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
