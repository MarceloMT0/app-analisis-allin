import pytest
from allin_core.minimum_change import (
    MINIMUM_FIELD,
    apply_component_minimums,
    imported_component_minimums,
    resolve_component_minimum,
)
from test_component_progress import context, master, progress, sale


def test_minimum_is_shared_by_codes_in_only_the_exact_component_and_system():
    original = [
        master(**{"Cantidad Minima Cambio": 2}),
        master(3, **{"Codigo Producto": "SECOND.N", "Cantidad Minima Cambio": 1}),
        master(4, **{"Codigo Producto": "OTHER.N", "Sistema": "", "Cantidad Minima Cambio": 4}),
    ]
    inherited = apply_component_minimums(original, {})
    assert [r.values["Cantidad Minima Cambio"] for r in inherited] == [2, 2, 4]
    effective = apply_component_minimums(original, {("FILTRO", "MOTOR"): 1})
    assert [r.values["Cantidad Minima Cambio"] for r in effective] == [1, 1, 4]
    assert [r.values["Cantidad Minima Cambio"] for r in original] == [2, 1, 4]
    movement = sale(**{"Codigo Producto": "SECOND.N"})
    assert progress(context(masters=inherited, sales=[movement]))["evidence"] is None
    assert progress(context(masters=effective, sales=[movement]))["evidence"] is not None


@pytest.mark.parametrize("quantity", [0, -1, float("inf"), float("nan")])
def test_invalid_configured_minimum_cannot_reach_the_calculation(quantity):
    with pytest.raises(ValueError):
        apply_component_minimums([master()], {("FILTRO", "MOTOR"): quantity})


def test_default_and_imported_minimum():
    assert resolve_component_minimum(None, []) == (1, "default")
    assert resolve_component_minimum(None, [1, 2]) == (2, "excel")
    assert resolve_component_minimum(0.5, [1, 2]) == (0.5, "component")


def test_imported_minimum_requires_positive_finite_values_for_a_classified_component():
    small = master(2, **{MINIMUM_FIELD: "0,5"})
    zero = master(3, **{MINIMUM_FIELD: 0})
    invalid = master(4, **{MINIMUM_FIELD: float("inf")})
    unclassified = master(5, **{"Componente Controlado": "", MINIMUM_FIELD: 9})
    rows = [small, zero, invalid, unclassified]

    assert imported_component_minimums(rows) == {("FILTRO", "MOTOR"): (0.5,)}
    effective = apply_component_minimums(rows, {})
    assert [row.values[MINIMUM_FIELD] for row in effective] == [0.5, 0.5, 0.5, 9]
    assert effective[-1] is unclassified
