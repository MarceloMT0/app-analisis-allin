import pytest
from allin_core.minimum_change import (
    MinimumChangeOverride,
    apply_minimum_change_overrides,
    resolve_minimum_level,
    resolve_minimum_quantity,
)
from test_component_progress import context, master, progress


def test_minimum_change_reuses_events_and_never_mutates_excel():
    original = [master(**{"Cantidad Minima Cambio": 2})]
    assert progress(context(masters=original))["evidence"] is None
    effective = apply_minimum_change_overrides(original, [MinimumChangeOverride("FILTER.N", 1)])
    assert progress(context(masters=effective))["evidence"] is not None
    assert original[0].values["Cantidad Minima Cambio"] == 2
    assert (
        progress(context(masters=apply_minimum_change_overrides(original, [])))["evidence"] is None
    )
    other = apply_minimum_change_overrides(original, [MinimumChangeOverride("OTHER.N", 1)])
    assert other == original


@pytest.mark.parametrize("quantity", [0, -1, float("inf"), float("nan")])
def test_invalid_minimum_change_cannot_reach_the_calculation(quantity):
    with pytest.raises(ValueError):
        apply_minimum_change_overrides([master()], [MinimumChangeOverride("FILTER.N", quantity)])


def test_minimum_hierarchy_and_imported_conflicts():
    assert resolve_minimum_quantity(2, 3, 4, [5]) == (4, "override")
    assert resolve_minimum_quantity(2, 3, imported=[5]) == (3, "variant")
    assert resolve_minimum_quantity(2, imported=[5]) == (2, "component")
    assert resolve_minimum_quantity(imported=[5]) == (5, "excel")
    assert resolve_minimum_quantity(imported=[2, 5]) == (None, "conflict")
    assert resolve_minimum_quantity(2, imported=[2, 5]) == (2, "component")
    assert resolve_minimum_quantity() == (1, "default")
    assert resolve_minimum_level(None, None, [[2], [2]]) == (2, "excel")
    assert resolve_minimum_level(None, None, [[2], [3]]) == (None, "conflict")
