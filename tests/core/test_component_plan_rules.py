from allin_core.component_plan import ComponentPlanSetting, apply_component_plan_settings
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
        [inspected, replaced, brakes, other_family], master, [], [manual, excluded]
    )

    assert [r.row_number for r in result] == [2, 3, 5, -25]
    assert [r.values["MP_APLICA"] for r in result] == ["MP2", "MP1 | MP2", "MP1 | MP2", "MP1"]
    assert result[1] is replaced and result[2] is other_family
    assert inspected.values["MP_APLICA"] == "MP1 | MP2"
    assert result[-1].values["CANTIDAD"] == 2
