from datetime import date

import pytest
from allin_core import ANALYSIS_RULES_VERSION, build_analysis_movements
from allin_core.maintenance_package import PlanSourceRow


def source(row: int, **values) -> PlanSourceRow:
    return PlanSourceRow(row_number=row, values=values)


def test_analysis_builds_classified_net_movements_at_cutoff() -> None:
    master = [
        source(
            2,
            **{
                "Codigo Producto": "ACEITE.N",
                "Componente Controlado": "ACEITE MOTOR",
                "Sistema": "MOTOR",
                "Activo en Ficha": "SI",
                "Frecuencia Km": 15000,
                "Cantidad Minima Cambio": 1,
                "Precio Referencial": 10,
                "Moneda": "PEN",
            },
        )
    ]
    sales = [
        source(
            10,
            **{
                "Fecha Movimiento": date(2026, 8, 1),
                "Orden Mantenimiento": "OT-1",
                "Padron": "500",
                "Codigo Producto": "ACEITE.N",
                "Descripcion": "ACEITE ERP",
                "Cantidad": 2,
            },
        ),
        source(
            11,
            **{
                "Fecha Movimiento": date(2026, 8, 2),
                "Orden Mantenimiento": "OT-1",
                "Padron": "500",
                "Codigo Producto": "ACEITE.N",
                "Descripcion": "ANULA ACEITE",
                "Cantidad": 1,
                "Descripcion Formulario": "ANULACION",
            },
        ),
        source(
            12,
            **{
                "Fecha Movimiento": date(2026, 9, 5),
                "Orden Mantenimiento": "OT-FUTURA",
                "Padron": "500",
                "Codigo Producto": "ACEITE.N",
                "Descripcion": "FUERA DEL CORTE",
                "Cantidad": 1,
            },
        ),
        source(
            13,
            **{
                "Fecha Movimiento": date(2026, 8, 3),
                "Orden Mantenimiento": "OT-SIN-CLASIFICAR",
                "Padron": "500",
                "Codigo Producto": "DESCONOCIDO.N",
                "Descripcion": "SIN MAESTRO",
                "Cantidad": 1,
            },
        ),
    ]
    movements = build_analysis_movements(
        [],
        master,
        sales,
        {"500": ["500", "ABC-123", "OPERATIVO", "FAMILIA A"]},
        {"500": [(date(2026, 8, 1), 1000, 1000)]},
        date(2026, 9, 2),
    )

    assert ANALYSIS_RULES_VERSION == "analysis-general-v2"
    assert len(movements) == 1
    movement = movements[0]
    assert movement.padron == "500"
    assert movement.family == "FAMILIA A"
    assert movement.component == "ACEITE MOTOR"
    assert movement.quantity == 1
    assert movement.estimated_cost == 10
    assert movement.odometer_km == 1000


def test_analysis_rejects_non_finite_quantities() -> None:
    with pytest.raises(ValueError, match="no finita"):
        build_analysis_movements(
            [],
            [],
            [
                source(
                    44,
                    **{
                        "Fecha Movimiento": date(2026, 9, 1),
                        "Padron": "500",
                        "Cantidad": float("inf"),
                    },
                )
            ],
            {"500": ["500", "", "OPERATIVO", "FAMILIA A"]},
            {},
            date(2026, 9, 2),
        )
