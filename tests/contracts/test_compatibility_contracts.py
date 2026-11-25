from uuid import UUID

import pytest
from allin_contracts.compatibility import Declaration, TechnicalChanges
from allin_contracts.component_workspace import FrequencyException
from pydantic import ValidationError


def test_technical_changes_require_unique_attributes():
    change = {"attribute": "engine_make", "state": "unknown"}
    with pytest.raises(ValidationError, match="No repitas un atributo"):
        TechnicalChanges(changes=[change, change])

    assert (
        len(TechnicalChanges(changes=[change, {**change, "attribute": "engine_model"}]).changes)
        == 2
    )


def test_frequency_and_compatibility_require_unique_conditions_in_each_branch():
    condition = {"attribute": "engine_make", "values": ["FPT"]}
    with pytest.raises(ValidationError, match="una sola condición por característica"):
        FrequencyException(id=UUID(int=1), conditions=[condition, condition], frequency_km=1000)

    distinct = [condition, {**condition, "attribute": "engine_model", "values": ["N67"]}]
    assert (
        len(FrequencyException(id=UUID(int=1), conditions=distinct, frequency_km=1000).conditions)
        == 2
    )

    required = {"component": "Filtro", "system": "Motor", "code": "P.N"}
    with pytest.raises(ValidationError, match="una sola condición por atributo"):
        Declaration(**required, alternatives=[[condition, condition]])

    assert len(Declaration(**required, alternatives=[distinct, [condition]]).alternatives) == 2
