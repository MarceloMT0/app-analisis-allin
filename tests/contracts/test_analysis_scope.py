import pytest
from allin_contracts.analysis import AnalysisComponentScope
from pydantic import ValidationError


@pytest.mark.parametrize("scope", [("FILTRO", ""), ("A" * 300, "B" * 300)])
def test_scope_accepts_a_blank_system_and_the_exact_size_limit(scope):
    assert AnalysisComponentScope.model_validate(scope).root == scope


@pytest.mark.parametrize("scope", [("  ", "MOTOR"), ("A" * 301, ""), ("FILTRO", "B" * 301)])
def test_scope_rejects_a_blank_component_and_oversized_names(scope):
    with pytest.raises(ValidationError, match="Invalid component/system identity"):
        AnalysisComponentScope.model_validate(scope)
