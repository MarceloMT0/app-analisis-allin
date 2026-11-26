from allin_core.component_plan import (
    ComponentPlanSetting,
    apply_component_plan_settings,
    available_plan_slots,
    family_plan_slots,
    manual_plan_rows,
)
from allin_core.maintenance_package import PlanSourceRow


def test_only_matching_activity_and_exact_component_system_lose_the_overridden_mp():
    base = {
        "FAMILIA": "FLOTA UNO",
        "CODIGO_PRODUCTO": "P.N",
        "MP_APLICA": "MP1 | MP2",
        "ACTIVO_PLAN": "SI",
        "ACTIVIDADES": "Revisar filtro",
        "TIPOS_ACTIVIDAD": "INSPECCIÓN",
    }
    inspected = PlanSourceRow(2, base)
    replaced = PlanSourceRow(3, {**base, "TIPOS_ACTIVIDAD": "CAMBIO"})
    brakes = PlanSourceRow(4, {**base, "CODIGO_PRODUCTO": "B.N", "MP_APLICA": "MP1"})
    other_family = PlanSourceRow(5, {**base, "FAMILIA": "FLOTA DOS"})
    inactive = PlanSourceRow(6, {**base, "ACTIVO_PLAN": "NO"})
    master = [
        PlanSourceRow(
            i,
            {
                "Codigo Producto": code,
                "Componente Controlado": "Filtro",
                "Sistema": system,
                "Activo en Ficha": "SI",
            },
        )
        for i, (code, system) in enumerate((("P.N", "Motor"), ("B.N", "Frenos")), 2)
    ]
    manual = ComponentPlanSetting(
        1,
        "FILTRO",
        "MOTOR",
        "FLOTA UNO",
        "MP1",
        "manual",
        [
            dict(
                code="P.N",
                activity="Revisar filtro",
                activity_type="INSPECCION",
                quantity=2,
                unit="UN",
            )
        ],
    )
    excluded = ComponentPlanSetting(2, "FILTRO", "FRENOS", "FLOTA UNO", "MP1", "excluded", [])

    result = apply_component_plan_settings(
        [inspected, replaced, brakes, other_family, inactive], master, [], [manual, excluded]
    )

    assert [r.row_number for r in result] == [2, 3, 5, 6, -25]
    assert result[0].values["MP_APLICA"] == "MP2"
    assert result[1] is replaced and result[2] is other_family
    assert result[3] is inactive
    assert inspected.values["MP_APLICA"] == "MP1 | MP2"
    assert result[-1].values["MP_APLICA"] == "MP1"
    assert result[-1].values["CANTIDAD"] == 2


def test_plan_slots_require_matching_active_sources_and_hide_mp_zero():
    base = {
        "FAMILIA": " Flota Uno ",
        "CODIGO_PRODUCTO": "p.n",
        "MP_APLICA": "MP2 | MP10",
        "ACTIVO_PLAN": "SI",
    }
    selected = PlanSourceRow(2, base)
    plan = [
        selected,
        PlanSourceRow(3, {**base, "CODIGO_PRODUCTO": "B.N", "MP_APLICA": "MP3"}),
        PlanSourceRow(4, {**base, "ACTIVO_PLAN": "NO", "MP_APLICA": "MP4"}),
        PlanSourceRow(5, {**base, "FAMILIA": "Otra", "MP_APLICA": "MP5"}),
        PlanSourceRow(6, {**base, "FAMILIA": "Sin Ciclo", "MP_APLICA": "MP0"}),
        PlanSourceRow(7, {**base, "FAMILIA": "", "MP_APLICA": "MP7"}),
    ]
    sequence = [
        PlanSourceRow(
            8,
            {
                "FAMILIA": "FLOTA UNO",
                "ACTIVO": "SI",
                "MP_ACTUAL": "MP0",
                "MP_SIGUIENTE_BASE": "MP1",
            },
        )
    ]
    special = [
        PlanSourceRow(
            9, {"FAMILIA": "FLOTA UNO", "ACTIVO": "SI", "MP_BASE": "MP1", "MP_ESPECIAL": "MP20"}
        )
    ]

    assert family_plan_slots(plan, {"P.N"}, "FLOTA UNO") == {"MP2": [selected], "MP10": [selected]}
    assert available_plan_slots(plan, sequence, special) == {
        "FLOTA UNO": ["MP1", "MP2", "MP3", "MP10", "MP20"],
        "OTRA": ["MP5"],
    }


def test_manual_source_row_numbers_stay_stable_when_a_code_is_outside_scope():
    item = {
        "code": "A.N",
        "activity": "Cambio",
        "activity_type": "CAMBIO",
        "quantity": 1,
        "unit": "UN",
    }
    plan = ComponentPlanSetting(
        2,
        "FILTRO",
        "MOTOR",
        "FLOTA UNO",
        "MP1",
        "manual",
        [item, {**item, "code": "B.N"}, {**item, "activity": "Cambio secundario"}],
    )
    full = manual_plan_rows(plan, {"A.N", "B.N"})
    assert [row.row_number for row in full] == [-50, -51, -52]
    assert manual_plan_rows(plan, {"A.N"}) == [full[0], full[2]]
