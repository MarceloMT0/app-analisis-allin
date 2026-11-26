from dataclasses import replace
from datetime import date

import pytest
from allin_core.component_code_usage import build_component_code_usages, empty_code_usage
from allin_core.component_progress import RecordedComponentChange
from allin_core.preventive_status import OdometerReading
from test_component_progress import context, master, sale


def usage_context(sales, **kwargs):
    return context(
        sales=sales,
        masters=[master(), master(3, **{"Codigo Producto": "OTHER.N"})],
        readings=[
            OdometerReading(date(2026, 9, d), km, d)
            for d, km in [(1, 1000), (2, 100), (3, 50), (4, 20), (5, 30)]
        ],
        cutoff=date(2026, 9, 5),
        **kwargs,
    )


def test_next_component_change_closes_exact_code_not_the_current_odometer():
    c = usage_context(
        [
            sale(),
            sale(
                3,
                **{
                    "Codigo Producto": "OTHER.N",
                    "Fecha Movimiento": "2026-09-03",
                    "Orden Mantenimiento": "OT-B",
                },
            ),
        ]
    )
    rows = {row["code"]: row for row in build_component_code_usages(c, [])}
    assert rows["FILTER.N"]["status"] == "reemplazado"
    assert rows["FILTER.N"]["distance_km"] == 150
    assert rows["FILTER.N"]["end"]["codes"] == ["OTHER.N"]
    assert rows["OTHER.N"]["status"] == "en_uso"
    assert rows["OTHER.N"]["distance_km"] == 50


def test_last_occurrence_of_same_code_starts_a_new_interval():
    c = usage_context(
        [
            sale(),
            sale(
                3,
                **{
                    "Fecha Movimiento": "2026-09-04",
                    "Orden Mantenimiento": "OT-4",
                },
            ),
        ]
    )
    row = build_component_code_usages(c, [])[0]
    assert row["start"]["date"] == "2026-09-04"
    assert row["distance_km"] == 30
    assert row["end"] is None


def test_small_outputs_and_cancelled_outputs_do_not_close_the_interval():
    c = usage_context(
        [
            sale(),
            sale(
                3,
                **{
                    "Codigo Producto": "OTHER.N",
                    "Cantidad": 0.5,
                    "Fecha Movimiento": "2026-09-02",
                    "Orden Mantenimiento": "SMALL",
                },
            ),
            sale(
                4,
                **{
                    "Codigo Producto": "OTHER.N",
                    "Fecha Movimiento": "2026-09-03",
                    "Orden Mantenimiento": "CANCELLED",
                },
            ),
            sale(
                5,
                **{
                    "Codigo Producto": "OTHER.N",
                    "Fecha Movimiento": "2026-09-03",
                    "Orden Mantenimiento": "CANCELLED",
                    "Descripcion Formulario": "ANULACION",
                },
            ),
        ]
    )
    rows = build_component_code_usages(c, [])
    assert len(rows) == 1
    assert rows[0]["status"] == "en_uso" and rows[0]["distance_km"] == 200


def confirmation(day, code="OTHER.N", km=None, ot=None):
    return RecordedComponentChange(
        str(day),
        2,
        "QA-1",
        date(2026, 9, day),
        ot or f"APP-{day}",
        km,
        code,
        "Filtro",
        "Motor",
        1,
        "UN",
    )


def test_confirmations_use_the_first_successor_not_only_the_last_of_each_code():
    c = usage_context([sale()])
    rows = {
        r["code"]: r
        for r in build_component_code_usages(
            c, [confirmation(2), confirmation(3, "FILTER.N"), confirmation(4)]
        )
    }
    assert rows["FILTER.N"]["start"]["date"] == "2026-09-03"
    assert rows["FILTER.N"]["distance_km"] == 20
    assert rows["OTHER.N"]["distance_km"] == 30


def test_same_work_order_app_and_erp_are_one_change_with_app_odometer():
    c = usage_context([sale()])
    row = build_component_code_usages(c, [confirmation(1, "FILTER.N", 1050, "QA-OT")])[0]
    assert row["status"] == "en_uso" and row["distance_km"] == 150
    assert row["start"]["kind"] == "app_confirmation"
    assert row["start"]["source_rows"] == [2]
    assert row["start"]["maintenance_record_ids"] == ["1"]


def test_recorded_change_without_odometer_uses_first_reading_that_day():
    day = date(2026, 9, 1)
    cutoff = date(2026, 9, 2)
    series = [
        OdometerReading(day, 1000, 1),
        OdometerReading(day, 30, 2),
        OdometerReading(cutoff, 170, 3),
        OdometerReading(date(2026, 9, 3), 400, 4),
    ]
    recorded = confirmation(1, "FILTER.N", ot="QA-OT")
    c = context(readings=series, cutoff=cutoff, recorded=[recorded])
    row = build_component_code_usages(c, [recorded])[0]
    assert c.recorded_component[("QA-1", "FILTRO", "MOTOR")].odometer_km == 1000
    assert row["start"]["odometer_km"] == 1000
    assert row["start"]["source_rows"] == [2]
    assert row["distance_km"] == 200


def test_multicode_and_unordered_same_day_changes_are_not_claimed_installed():
    for day, ot in [("2026-09-01", "QA-OT"), ("2026-09-01", "OTHER-OT")]:
        c = usage_context(
            [
                sale(),
                sale(
                    3,
                    **{
                        "Codigo Producto": "OTHER.N",
                        "Fecha Movimiento": day,
                        "Orden Mantenimiento": ot,
                    },
                ),
            ]
        )
        rows = build_component_code_usages(c, [])
        assert rows and all(r["status"] == "revisar" for r in rows)
        assert all(r["distance_km"] is None for r in rows)


def test_unknown_or_decreasing_odometer_and_missing_readings_are_not_zero_life():
    c = usage_context([sale()])
    for km in [[], [(date(2026, 9, 5), 10, 10)]]:
        row = build_component_code_usages(replace(c, km={"QA-1": km}), [])[0]
        assert row["status"] == "revisar" and row["distance_km"] is None


def test_no_evidence_and_future_confirmations_do_not_invent_an_installation():
    c = usage_context([])
    assert build_component_code_usages(c, [confirmation(6)]) == []
    assert empty_code_usage("FILTER.N")["status"] == "sin_registro"


def test_only_external_replacement_closes_existing_exact_code_use():
    base = usage_context([sale()])
    fields = {"padron": "QA-1", "component": "Filtro", "system": "Motor"}
    history = [
        {
            **fields,
            "id": "repair",
            "condition": "repair",
            "performed_on": "2026-09-02",
            "odometer_km": 1100,
            "code": "",
        },
        {
            **fields,
            "id": "install",
            "condition": "new",
            "performed_on": "2026-09-05",
            "odometer_km": 1170,
            "code": "OTHER.N",
        },
        {
            **fields,
            "id": "future",
            "condition": "new",
            "performed_on": "2026-09-06",
            "odometer_km": 1300,
            "code": "FUTURE.N",
        },
    ]
    rows = {
        row["code"]: row
        for row in build_component_code_usages(replace(base, interventions=history), [])
    }
    assert set(rows) == {"FILTER.N", "OTHER.N"}
    assert rows["FILTER.N"]["distance_km"] == 170
    assert rows["FILTER.N"]["end"]["intervention_id"] == "install"
    assert rows["OTHER.N"]["distance_km"] == 30


def test_closed_installed_code_can_use_confirmed_anchors_at_equal_odometer():
    base = context(
        sales=[],
        cutoff=date(2026, 9, 5),
        readings=[OdometerReading(date(2026, 9, 1), 1000)],
    )
    changes = [confirmation(2, "FILTER.N", 1040), confirmation(3, "OTHER.N", 1040)]
    rows = {row["code"]: row for row in build_component_code_usages(base, changes)}
    assert rows["FILTER.N"]["status"] == "reemplazado"
    assert rows["FILTER.N"]["distance_km"] == 0
    assert rows["OTHER.N"]["status"] == "revisar"
    assert empty_code_usage("FILTER.N")["distance_km"] is None


def test_code_usage_applies_cutoff_to_erp_and_app_evidence_inclusively():
    base = usage_context(
        [
            sale(2, **{"Fecha Movimiento": "2026-09-04"}),
            sale(3, **{"Fecha Movimiento": "2026-09-05", "Orden Mantenimiento": "ERP-FUTURA"}),
        ]
    )
    limited = replace(base, cutoff=date(2026, 9, 4))
    result = build_component_code_usages(
        limited, [confirmation(4, "OTHER.N", 1180), confirmation(5, "APP-FUTURO.N", 1200)]
    )
    rows = {row["code"]: row for row in result}
    assert set(rows) == {"FILTER.N", "OTHER.N"}
    assert rows["FILTER.N"]["start"]["date"] == "2026-09-04"
    assert rows["FILTER.N"]["start"]["kind"] == "erp_evidence"
    assert rows["OTHER.N"]["start"]["date"] == "2026-09-04"
    assert rows["OTHER.N"]["start"]["kind"] == "app_confirmation"


@pytest.mark.parametrize("anchor", [0, -1, float("inf"), float("nan")])
def test_unknown_odometer_sorts_before_a_real_subkilometer_change(anchor):
    base = context(
        sales=[],
        readings=[OdometerReading(date(2026, 9, 5), 1.5)],
        cutoff=date(2026, 9, 5),
    )
    changes = [confirmation(4, "FILTER.N", anchor, "A"), confirmation(4, "OTHER.N", 0.5, "B")]
    rows = {row["code"]: row for row in build_component_code_usages(base, changes)}
    assert rows["FILTER.N"]["start"]["odometer_km"] is None
    assert rows["FILTER.N"]["end"]["odometer_km"] == 0.5
    assert rows["FILTER.N"]["status"] == "revisar"
    assert rows["OTHER.N"]["status"] == "en_uso" and rows["OTHER.N"]["distance_km"] == 1


def test_same_day_and_odometer_with_missing_work_order_stays_unresolved():
    base = usage_context([])
    manual = {
        "padron": "QA-1",
        "component": "Filtro",
        "system": "Motor",
        "id": "install",
        "condition": "new",
        "performed_on": "2026-09-05",
        "odometer_km": 1200,
        "code": "FILTER.N",
    }
    c = replace(base, interventions=[manual])
    result = build_component_code_usages(c, [confirmation(5, "OTHER.N", 1200)])
    assert [item["code"] for item in result] == ["FILTER.N", "OTHER.N"]
    assert all(item["status"] == "revisar" and item["distance_km"] is None for item in result)
    assert result[0]["start"]["work_order"] is None
    assert result[0]["end"]["work_order"] == "APP-5"
