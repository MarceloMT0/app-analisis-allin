from datetime import date

from allin_core import ComponentCodeFamilies, IndependentComponentPolicy
from allin_core.component_progress import RecordedComponentChange, build_component_context
from allin_core.maintenance_package import PlanSourceRow
from allin_core.preventive_status import OdometerReading
from allin_core.vehicle_sheet import (
    build_vehicle_component_sheet,
    component_upcoming_threshold,
    update_vehicle_sheet_tracking,
)


def row(number: int, **values) -> PlanSourceRow:
    return PlanSourceRow(number, values)


def sources():
    plans = [
        row(
            2,
            FAMILIA="QA",
            CODIGO_PRODUCTO="FILTER.N",
            ACTIVO_PLAN="SI",
            TIPOS_ACTIVIDAD="CAMBIO",
            FRECUENCIA_KM=100,
        ),
        row(
            3,
            FAMILIA="OTRA",
            CODIGO_PRODUCTO="UNRELATED.N",
            ACTIVO_PLAN="SI",
            TIPOS_ACTIVIDAD="CAMBIO",
            FRECUENCIA_KM=500,
        ),
    ]
    masters = [
        row(
            10,
            **{
                "Codigo Producto": "FILTER.N",
                "Componente Controlado": "Filtro",
                "Sistema": "Motor",
                "Activo en Ficha": "SI",
                "Cantidad Minima Cambio": 1,
            },
        ),
        row(
            11,
            **{
                "Codigo Producto": "UNRELATED.N",
                "Componente Controlado": "Ajeno",
                "Sistema": "Otro",
                "Activo en Ficha": "SI",
                "Cantidad Minima Cambio": 1,
            },
        ),
    ]
    return plans, masters


def test_tracking_is_by_exact_component_system_and_includes_codes_with_negative_row_flag():
    plans, masters = sources()
    masters.extend(
        [
            row(
                12,
                **{
                    "Codigo Producto": "FILTER-NEW.N",
                    "Componente Controlado": "Filtro",
                    "Sistema": "Motor",
                    "Activo en Ficha": "NO",
                },
            ),
            row(
                13,
                **{
                    "Codigo Producto": "NOT-TRACKED.N",
                    "Componente Controlado": "Filtro",
                    "Sistema": "Otro",
                    "Activo en Ficha": "NO",
                },
            ),
        ]
    )
    sales = [
        row(
            20 + i,
            **{
                "Padron": "QA-1",
                "Codigo Producto": code,
                "Cantidad": 1,
                "Fecha Movimiento": "2026-09-01",
                "Orden Mantenimiento": code,
                "Descripcion": "Salida",
                "Unidad": "UN",
            },
        )
        for i, code in enumerate(["FILTER-NEW.N", "NOT-TRACKED.N"])
    ]
    ctx = build_component_context(
        plans,
        masters,
        sales,
        {"QA-1": ["QA-1", "", "OPERATIVO", "QA"]},
        {"QA-1": [OdometerReading(date(2026, 9, 1), 1000, 1)]},
        date(2026, 9, 1),
    )
    sheet = build_vehicle_component_sheet(
        padron="QA-1",
        family="QA",
        operational_status="OPERATIVO",
        plan_rows=plans,
        master_rows=masters,
        context=ctx,
    )
    assert [(r["component"], r["system"]) for r in sheet["components"]] == [("Filtro", "Motor")]
    item = sheet["components"][0]
    assert item["catalog_codes"] == ["FILTER-NEW.N", "FILTER.N"]
    assert item["progress"]["evidence"]["codes"] == ["FILTER-NEW.N"]
    explicit = build_vehicle_component_sheet(
        padron="QA-1",
        family="QA",
        operational_status="OPERATIVO",
        plan_rows=plans,
        master_rows=masters,
        context=ctx,
        tracking_overrides={("FILTRO", "MOTOR"): False, ("FILTRO", "OTRO"): True},
    )
    assert [(r["component"], r["system"]) for r in explicit["components"]] == [("Filtro", "Otro")]
    assert sum(explicit["state_counts"].values()) == 1
    assert sheet["components"][0] == item
    added = build_vehicle_component_sheet(
        padron="QA-1",
        family="QA",
        operational_status="OPERATIVO",
        plan_rows=plans,
        master_rows=[masters[-1]],
        context=ctx,
        tracking_overrides={("FILTRO", "OTRO"): True},
    )
    assert (
        update_vehicle_sheet_tracking(sheet, {("FILTRO", "MOTOR")}, added["components"]) == explicit
    )


def test_sheet_includes_family_plan_and_uses_shared_progress():
    plans, masters = sources()
    context = build_component_context(
        plans,
        masters,
        [
            row(
                20,
                **{
                    "Padron": "QA-1",
                    "Codigo Producto": "FILTER.N",
                    "Cantidad": 1,
                    "Fecha Movimiento": "2026-09-01",
                    "Orden Mantenimiento": "OT-1",
                    "Descripcion": "Filtro QA",
                    "Unidad": "UN",
                },
            )
        ],
        {"QA-1": ["QA-1", "ABC", "OPERATIVO", "QA"]},
        {
            "QA-1": [
                OdometerReading(date(2026, 9, 1), 1000, 1),
                OdometerReading(date(2026, 9, 2), 95, 2),
            ]
        },
        date(2026, 9, 2),
    )
    sheet = build_vehicle_component_sheet(
        padron="QA-1",
        family="QA",
        operational_status="OPERATIVO",
        plan_rows=plans,
        master_rows=masters,
        context=context,
    )
    assert sheet["rules_version"] == "vehicle-sheet-v5-explicit-tracking"
    assert sheet["current_odometer_km"] == 1095
    assert [item["component"] for item in sheet["components"]] == ["Filtro"]
    component = sheet["components"][0]
    assert component["state"] == "Proximo"
    assert component["progress"]["percent"] == 95
    assert component["progress"]["evidence"]["work_order"] == "OT-1"


def test_sheet_uses_confirmed_app_change_and_marks_non_operational_vehicle():
    plans, masters = sources()
    context = build_component_context(
        plans,
        masters,
        [],
        {"QA-1": ["QA-1", "ABC", "INOPERATIVO", "QA"]},
        {"QA-1": [OdometerReading(date(2026, 9, 2), 1000, 1)]},
        date(2026, 9, 2),
        [
            RecordedComponentChange(
                maintenance_record_id="record-1",
                plan_source_row=2,
                padron="QA-1",
                performed_on=date(2026, 9, 2),
                work_order="OT-APP",
                odometer_km=1000,
                code="FILTER.N",
                component="Filtro",
                system="Motor",
                quantity=1,
                unit="UN",
            )
        ],
    )
    sheet = build_vehicle_component_sheet(
        padron="QA-1",
        family="QA",
        operational_status="INOPERATIVO",
        plan_rows=plans,
        master_rows=masters,
        context=context,
    )
    assert sheet["components"][0]["state"] == "Inoperativo"
    assert sheet["components"][0]["progress"]["evidence"]["kind"] == "app_confirmation"


def test_threshold_parameter_is_bounded():
    assert component_upcoming_threshold([{"Parametro": "UMBRAL_PROXIMO_PCT", "Valor": 0.2}]) == 0.2
    assert component_upcoming_threshold([{"Parametro": "UMBRAL_PROXIMO_PCT", "Valor": 2}]) == 0.1


def test_sheet_uses_independent_policy_for_observed_component_outside_plan():
    plans, masters = sources()
    masters.append(
        row(
            12,
            **{
                "Codigo Producto": "ALT.N",
                "Componente Controlado": "Alternador",
                "Sistema": "Eléctrico",
                "Activo en Ficha": "SI",
                "Cantidad Minima Cambio": 1,
            },
        )
    )
    context = build_component_context(
        plans,
        masters,
        [
            row(
                30,
                **{
                    "Padron": "QA-1",
                    "Codigo Producto": "ALT.N",
                    "Cantidad": 1,
                    "Fecha Movimiento": "2026-09-01",
                    "Orden Mantenimiento": "OT-ALT",
                    "Descripcion": "Alternador",
                    "Unidad": "UN",
                },
            )
        ],
        {"QA-1": ["QA-1", "ABC", "OPERATIVO", "QA"]},
        {
            "QA-1": [
                OdometerReading(date(2026, 9, 1), 1000, 1),
                OdometerReading(date(2026, 9, 2), 90, 2),
            ]
        },
        date(2026, 9, 2),
        independent_policies=[
            IndependentComponentPolicy(component="Alternador", default_frequency_km=180)
        ],
    )
    sheet = build_vehicle_component_sheet(
        padron="QA-1",
        family="QA",
        operational_status="OPERATIVO",
        plan_rows=plans,
        master_rows=masters,
        context=context,
    )
    alternator = next(item for item in sheet["components"] if item["component"] == "Alternador")
    assert alternator["planned"] is False
    assert alternator["progress"]["frequency_km"] == 180
    assert alternator["progress"]["frequency_source"] == "Control independiente"
    assert alternator["progress"]["percent"] == 50


def test_independent_policy_adds_missing_record_only_to_compatible_family():
    plans, masters = sources()
    masters.append(
        row(
            12,
            **{
                "Codigo Producto": "ALT.N",
                "Componente Controlado": "Alternador",
                "Sistema": "Eléctrico",
                "Activo en Ficha": "SI",
            },
        )
    )
    policy = IndependentComponentPolicy(
        component="Alternador",
        default_frequency_km=180000,
        restrict_codes_by_family=True,
        code_families=(ComponentCodeFamilies(code="ALT.N", families=("QA",)),),
    )
    context = build_component_context(
        plans,
        masters,
        [],
        {"QA-1": ["QA-1", "ABC", "OPERATIVO", "QA"]},
        {"QA-1": [OdometerReading(date(2026, 9, 2), 1000, 1)]},
        date(2026, 9, 2),
        independent_policies=[policy],
    )
    compatible = build_vehicle_component_sheet(
        padron="QA-1",
        family="QA",
        operational_status="OPERATIVO",
        plan_rows=plans,
        master_rows=masters,
        context=context,
    )
    alternator = next(
        item for item in compatible["components"] if item["component"] == "Alternador"
    )
    assert alternator["state"] == "Sin registro"
    assert alternator["progress"]["frequency_km"] == 180000

    incompatible = build_vehicle_component_sheet(
        padron="QA-2",
        family="OTRA",
        operational_status="OPERATIVO",
        plan_rows=plans,
        master_rows=masters,
        context=context,
    )
    assert all(item["component"] != "Alternador" for item in incompatible["components"])
