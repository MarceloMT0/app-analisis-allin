import pytest
from allin_core.preventive_filters import (
    SORT_LABELS,
    SORT_PRIORITY,
    STATE_FILTER_LABELS,
    PreventiveFilterState,
    available_next_mps,
    filter_state,
    matching_display_states,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Vencido MP1", "vencido"),
        ("Vencido MP12", "vencido"),
        ("Corresponde MP2", "vencido"),
        ("Proximo MP4", "proximo"),
        (" Próximo   MP3 ", "proximo"),
        ("Al dia", "al_dia"),
        ("Al día", "al_dia"),
        ("Sin plan de mantenimiento", "sin_plan"),
        ("Revisar", "revisar"),
        ("Sin registro", "sin_registro"),
        ("Inoperativo", None),
        (None, None),
        ("", None),
        ("Otra regla futura", None),
        ("Vencido sin validar", None),
    ],
)
def test_filter_groups_do_not_recalculate_or_invent_states(raw, expected):
    assert filter_state(raw) == expected


def test_exactly_six_options_and_matching_multiple_states():
    assert list(STATE_FILTER_LABELS.values()) == [
        "Vencido",
        "Próximo",
        "Al día",
        "Sin plan",
        "Revisar",
        "Sin registro",
    ]
    source = ["Vencido MP1", "Vencido MP2", "Corresponde MP4", "Proximo MP3", "Al dia"]
    assert matching_display_states(source, ["vencido", "proximo"]) == source[:4]
    assert matching_display_states(source, ["sin_registro"]) == []
    assert source[-1] == "Al dia"


def test_mp_options_are_numeric_order_unique_and_never_missing_state_labels():
    assert available_next_mps(["MP10", "MP2", "MP1", "MP2", "Sin registro", "Revisar"]) == [
        "MP1",
        "MP2",
        "MP10",
    ]


def test_sort_options_and_attention_priority_are_stable():
    assert list(SORT_LABELS.values()) == [
        "Padrón: A a Z",
        "Padrón: Z a A",
        "Prioridad de atención",
        "Km restantes: menor a mayor",
        "Km restantes: mayor a menor",
        "Fecha estimada: más próxima",
    ]
    assert [SORT_PRIORITY[state] for state in PreventiveFilterState] == [1, 2, 6, 5, 3, 4]
