from copy import deepcopy

from allin_core.component_tracking import historical_master_rows, tracked_scopes


def test_explicit_tracking_wins_per_exact_scope_without_changing_historical_rows():
    rows = [
        {
            "Codigo Producto": "A.N",
            "Componente Controlado": "FILTRO",
            "Sistema": "MOTOR",
            "Activo en Ficha": "SI",
        },
        {
            "Codigo Producto": "B.N",
            "Componente Controlado": "FILTRO",
            "Sistema": "",
            "Activo en Ficha": "NO",
        },
        {
            "Codigo Producto": "C.N",
            "Componente Controlado": "OTRO",
            "Sistema": "MOTOR",
            "Activo en Ficha": "NO",
        },
    ]
    original = deepcopy(rows)
    assert tracked_scopes(rows) == {("FILTRO", "MOTOR")}
    assert tracked_scopes(rows, {("FILTRO", "MOTOR"): False, ("FILTRO", ""): True}) == {
        ("FILTRO", "")
    }
    assert tracked_scopes(rows, {("OTRO", "MOTOR"): True}) == {
        ("FILTRO", "MOTOR"),
        ("OTRO", "MOTOR"),
    }
    assert len(historical_master_rows(rows)) == 3
    assert rows == original


def test_tracking_requires_a_component_and_allows_an_empty_system():
    classified = {"Componente Controlado": "Filtro", "Sistema": "", "Activo en Ficha": "SI"}
    unclassified = {"Componente Controlado": "", "Sistema": "MOTOR", "Activo en Ficha": "SI"}

    assert tracked_scopes([classified, unclassified]) == {("FILTRO", "")}
    assert historical_master_rows([classified, unclassified]) == [classified]
