import pytest
from allin_core.component_fleet_sheet import (
    CriticalComponentSort,
    CriticalComponentState,
    build_component_fleet_detail,
    build_component_fleet_index,
    build_critical_component_comparison,
    planned_component_selections,
)


def test_planned_selection_includes_all_systems_and_deduplicates_only_planned_identities():
    index = [
        {"component": f"COMPONENTE {i}", "system": "MOTOR", "planned_vehicle_count": 1}
        for i in range(25)
    ]
    index += [
        index[0],
        {"component": "COMPONENTE 0", "system": "CAJA", "planned_vehicle_count": 2},
        {"component": "FUERA", "system": "MOTOR", "planned_vehicle_count": 0},
        {"component": "SIN PLAN PUBLICADO", "system": "MOTOR"},
    ]
    selected = planned_component_selections(index)
    assert len(selected) == 26
    assert ("COMPONENTE 0", "CAJA") in selected
    assert not any(component == "FUERA" for component, _ in selected)
    assert not any(component == "SIN PLAN PUBLICADO" for component, _ in selected)
    assert planned_component_selections([]) == []


def progress(*, remaining: int, percent: int) -> dict:
    return {
        "frequency_km": 10000,
        "frequency_source": "Plan familiar",
        "frequency_source_rows": [2],
        "distance_km": 10000 - remaining,
        "percent": percent,
        "bar_percent": min(percent, 100),
        "remaining_km": remaining,
        "over_plan": remaining < 0,
        "distance_label": "Km desde el último cambio",
        "reason": "",
        "evidence": None,
    }


def vehicle(padron: str, component: str, system: str, state: str, remaining: int) -> dict:
    return {
        "padron": padron,
        "plate": f"PL-{padron}",
        "family": "FAMILIA QA",
        "operational_status": "OPERATIVO",
        "sheet": {
            "cutoff_date": "2026-09-03",
            "current_odometer_km": 50000,
            "last_reading_date": "2026-09-02",
            "components": [
                {
                    "component": component,
                    "system": system,
                    "state": state,
                    "planned": True,
                    "catalog_codes": ["QA.N"],
                    "plan_codes": ["QA.N"],
                    "last_codes": ["QA.N"],
                    "progress": progress(
                        remaining=remaining,
                        percent=120 if remaining < 0 else 80,
                    ),
                }
            ],
        },
    }


def test_index_keeps_component_system_identity_and_summarizes_fleet():
    rows = [
        vehicle("20", "Filtro", "Motor", "Vigente", 2000),
        vehicle("10", "FILTRO", "Motor", "Vencido", -2000),
        vehicle("30", "Filtro", "Cabina", "Vigente", 3000),
    ]

    index = build_component_fleet_index(rows)

    assert len(index) == 2
    motor = next(item for item in index if item["system"] == "Motor")
    assert motor["vehicle_count"] == 2
    assert motor["attention_count"] == 1
    assert motor["state_counts"] == {"Vencido": 1, "Vigente": 1}
    assert motor["families"] == ["FAMILIA QA"]
    assert list(motor["state_counts"]) == ["Vencido", "Vigente"]


def test_index_orders_attention_before_component_name_and_missing_states_are_not_counted():
    rows = [
        vehicle("20", "A", "Motor", "Vigente", 2000),
        vehicle("10", "Z", "Motor", "Vencido", -2000),
    ]
    index = build_component_fleet_index(rows)
    assert [(row["component"], row["attention_count"]) for row in index] == [("Z", 1), ("A", 0)]


def test_detail_orders_attention_first_and_exposes_published_progress():
    rows = [
        vehicle("20", "Filtro", "Motor", "Vigente", 2000),
        vehicle("10", "FILTRO", "MOTOR", "Vencido", -2000),
    ]

    detail = build_component_fleet_detail(rows, component=" filtro ", system="motor")

    assert detail is not None
    assert (detail["component"], detail["system"]) == ("FILTRO", "MOTOR")
    assert detail["vehicle_count"] == 2
    assert [item["padron"] for item in detail["items"]] == ["10", "20"]
    assert detail["items"][0]["progress"]["remaining_km"] == -2000
    assert detail["attention_count"] == 1
    assert detail["state_counts"] == {"Vencido": 1, "Vigente": 1}
    assert (detail["items"][0]["plate"], detail["items"][0]["family"]) == ("PL-10", "FAMILIA QA")
    assert detail["items"][0]["operational_status"] == "OPERATIVO"
    assert detail["items"][0]["catalog_codes"] == ["QA.N"]
    assert detail["items"][0]["plan_codes"] == ["QA.N"]
    assert detail["items"][0]["last_codes"] == ["QA.N"]
    assert build_component_fleet_detail(rows, component="Filtro", system="Cabina") is None


def comparison_vehicle(padron: str, items: list[tuple[str, str, str, int, int]]) -> dict:
    source = vehicle(padron, *items[0][:3], items[0][3])
    source["sheet"]["components"] = [
        {
            "component": component,
            "system": system,
            "state": state,
            "planned": True,
            "catalog_codes": [f"{component}.N"],
            "plan_codes": [f"{component}.N"],
            "last_codes": [f"{component}.N"],
            "progress": progress(remaining=remaining, percent=percent),
        }
        for component, system, state, remaining, percent in items
    ]
    return source


def test_critical_comparison_prioritizes_count_then_percentage_without_inventing_missing():
    rows = [
        comparison_vehicle(
            "10",
            [
                ("Aceite", "Motor", "Vencido", -5000, 150),
                ("Filtro", "Motor", "Vencido", -1000, 110),
            ],
        ),
        comparison_vehicle("20", [("Aceite", "Motor", "Vencido", -8000, 180)]),
        comparison_vehicle("30", [("Aceite", "Motor", "Proximo", 500, 95)]),
    ]
    selections = [("Aceite", "Motor"), ("Filtro", "Motor")]

    result = build_critical_component_comparison(rows, selections=selections)

    assert result["selection_count"] == 2
    assert [item["padron"] for item in result["items"]] == ["10", "20"]
    assert result["items"][0]["overdue_count"] == 2
    assert result["items"][1]["matched_count"] == 1
    assert result["items"][1]["worst_excess_percent"] == 80
    assert len(result["items"][1]["components"]) == 1


def test_critical_comparison_can_include_upcoming_and_sort_by_percentage():
    rows = [
        comparison_vehicle("10", [("Aceite", "Motor", "Vencido", -5000, 150)]),
        comparison_vehicle("20", [("Aceite", "Motor", "Vencido", -8000, 180)]),
        comparison_vehicle("30", [("Aceite", "Motor", "Proximo", 500, 95)]),
    ]

    result = build_critical_component_comparison(
        rows,
        selections=[("Aceite", "Motor")],
        included_states=[CriticalComponentState.OVERDUE, CriticalComponentState.UPCOMING],
        sort=CriticalComponentSort.PERCENT_DESC,
    )

    assert [item["padron"] for item in result["items"]] == ["20", "10", "30"]
    assert result["items"][2]["upcoming_count"] == 1


def test_critical_comparison_preserves_numeric_padron_and_distance_orders():
    rows = [
        comparison_vehicle("10", [("Aceite", "Motor", "Vencido", -5000, 180)]),
        comparison_vehicle("2", [("Aceite", "Motor", "Vencido", -8000, 150)]),
        comparison_vehicle("1", [("Aceite", "Cabina", "Vencido", -10000, 200)]),
        comparison_vehicle("A", [("Aceite", "Motor", "Proximo", 100, 95)]),
    ]
    filters = {
        "selections": [("Aceite", "Motor"), (" ACEITE ", "motor"), ("", "")],
        "included_states": [CriticalComponentState.OVERDUE, CriticalComponentState.UPCOMING],
    }
    by_distance = build_critical_component_comparison(
        rows, **filters, sort=CriticalComponentSort.OVERDUE_KM_DESC
    )
    assert by_distance["selection_count"] == 1
    assert [item["padron"] for item in by_distance["items"]] == ["2", "10", "A"]
    assert [item["worst_overdue_km"] for item in by_distance["items"]] == [8000, 5000, None]

    by_padron = build_critical_component_comparison(
        rows, **filters, sort=CriticalComponentSort.PADRON_ASC
    )
    assert [item["padron"] for item in by_padron["items"]] == ["2", "10", "A"]


def test_critical_comparison_reports_reviews_and_clamps_healthy_measures_to_zero():
    row = comparison_vehicle(
        "1",
        [
            ("FILTRO", "", "Vencido", -12.3456, 120.26),
            ("VALVULA", "MOTOR", "Revisar", 800, 125),
            ("UNIDAD", "MOTOR", "Proximo", 300, 95),
        ],
    )
    result = build_critical_component_comparison(
        [row],
        selections=[("FILTRO", ""), ("VALVULA", "MOTOR"), ("UNIDAD", "MOTOR"), ("", "MOTOR")],
    )
    assert result["selection_count"] == 3
    (summary,) = result["items"]
    assert (summary["overdue_count"], summary["review_count"], summary["upcoming_count"]) == (
        1,
        1,
        1,
    )
    assert summary["worst_excess_percent"] == 20.3
    assert summary["worst_overdue_km"] == 12.346
    ranked = summary["components"]
    assert [item["component"] for item in ranked] == ["FILTRO", "UNIDAD", "VALVULA"]
    assert ranked[1]["excess_percent"] == ranked[1]["overdue_km"] == 0


def test_critical_comparison_sorts_positive_fraction_before_zero_and_missing_percent():
    rows = [
        comparison_vehicle("1", [("A", "MOTOR", "Revisar", 10000, 0)]),
        comparison_vehicle("2", [("A", "MOTOR", "Revisar", 9975, 0.25)]),
        comparison_vehicle("3", [("A", "MOTOR", "Revisar", 0, 0)]),
    ]
    rows[2]["sheet"]["components"][0]["progress"]["percent"] = None
    result = build_critical_component_comparison(
        rows,
        selections=[("A", "MOTOR")],
        included_states=[CriticalComponentState.REVIEW],
        sort=CriticalComponentSort.PERCENT_DESC,
    )
    assert [item["padron"] for item in result["items"]] == ["2", "1", "3"]
    assert [item["worst_percent"] for item in result["items"]] == [0.25, 0, None]


@pytest.mark.parametrize(
    "sort", [CriticalComponentSort.PERCENT_DESC, CriticalComponentSort.OVERDUE_KM_DESC]
)
def test_critical_comparison_breaks_equal_measurements_by_overdue_count(sort):
    rows = [
        comparison_vehicle("1", [("A", "MOTOR", "Vencido", -8000, 180)]),
        comparison_vehicle(
            "2",
            [
                ("A", "MOTOR", "Vencido", -8000, 180),
                ("B", "MOTOR", "Vencido", -5000, 150),
            ],
        ),
    ]
    result = build_critical_component_comparison(
        rows,
        selections=[("A", "MOTOR"), ("B", "MOTOR")],
        sort=sort,
    )
    assert [item["padron"] for item in result["items"]] == ["2", "1"]


def test_fleet_search_includes_codes_and_respects_wildcards_and_exact_systems():
    from allin_core.component_fleet_sheet import search_component_fleet_index

    index = [
        {"component": "FILTRO", "system": "MOTOR"},
        {"component": "FILTRO", "system": "CABINA"},
        {"component": "GRASA", "system": ""},
    ]
    codes = {("FILTRO", "MOTOR"): ["0108.1.N", "0108.2.R"], ("FILTRO", "CABINA"): ["0108.3.N"]}
    assert len(search_component_fleet_index(index, "*FILTRO*")) == 2
    assert [
        v["matched_codes"] for v in search_component_fleet_index(index, "*.R", code_options=codes)
    ] == [["0108.2.R"]]
    assert [
        v["system"] for v in search_component_fleet_index(index, "0108*", ["MOTOR"], codes)
    ] == ["MOTOR"]
    assert [
        v["system"] for v in search_component_fleet_index(index, "filtro motor", code_options=codes)
    ] == ["MOTOR"]
    assert search_component_fleet_index(index, "%", code_options=codes) == []
    assert len(search_component_fleet_index(index, "*", code_options=codes)) == 3
    assert index == [
        {"component": "FILTRO", "system": "MOTOR"},
        {"component": "FILTRO", "system": "CABINA"},
        {"component": "GRASA", "system": ""},
    ]
