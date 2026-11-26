from datetime import date

import pytest
from allin_core import ANALYSIS_RULES_VERSION, build_analysis_movements
from allin_core.maintenance_package import PlanSourceRow


def source(row: int, **values) -> PlanSourceRow:
    return PlanSourceRow(row_number=row, values=values)


def test_analysis_builds_all_net_movements_at_cutoff() -> None:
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

    assert ANALYSIS_RULES_VERSION == "analysis-general-v4-all-net-outputs"
    assert len(movements) == 2
    assert movements[1].code == "DESCONOCIDO.N"
    assert movements[1].component == movements[1].system == ""
    assert movements[1].estimated_cost is None
    movement = movements[0]
    assert movement.padron == "500"
    assert movement.family == "FAMILIA A"
    assert movement.component == "ACEITE MOTOR"
    assert movement.quantity == 1
    assert movement.estimated_cost == 10
    assert movement.odometer_km == 1000


def test_analysis_includes_untracked_codes_and_ambiguous_classification_only_once():
    masters = [
        source(
            2,
            **{
                "Codigo Producto": "A.N",
                "Componente Controlado": "FILTRO",
                "Sistema": "MOTOR",
                "Activo en Ficha": "NO",
                "Precio Referencial": 0,
            },
        ),
        source(
            3,
            **{
                "Codigo Producto": "B.N",
                "Componente Controlado": "FILTRO",
                "Sistema": "MOTOR",
                "Activo en Ficha": "SI",
            },
        ),
        source(
            4,
            **{
                "Codigo Producto": "B.N",
                "Componente Controlado": "OTRO",
                "Sistema": "",
                "Activo en Ficha": "NO",
            },
        ),
    ]
    sales = [
        source(
            i + 10,
            **{
                "Fecha Movimiento": "2026-01-01",
                "Padron": "671",
                "Codigo Producto": code,
                "Cantidad": 1,
                "Unidad": "UN",
                "Orden Mantenimiento": code,
                "Sede": "COGORNO",
            },
        )
        for i, code in enumerate(["A.N", "B.N", "UNKNOWN.N"])
    ]
    sales.append(
        source(
            20,
            **{
                **sales[2].values,
                "Descripcion Formulario": "ANULACION",
                "Fecha Movimiento": "2026-01-02",
                "Cantidad": -1,
                "Sede": "",
            },
        )
    )
    rows = build_analysis_movements(
        [], masters, sales, {"671": ["671", "", "", "QA"]}, {}, date(2026, 1, 3)
    )
    assert len(rows) == 2
    assert sum(row.quantity for row in rows) == 2
    assert rows[0].component == "FILTRO"
    assert rows[0].estimated_cost == 0
    assert rows[1].component == rows[1].system == ""
    assert rows[1].code == "B.N"
    assert all(sum(float(s["quantity"]) for s in r.site_slices) == r.quantity for r in rows)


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


def test_analysis_keeps_optional_amounts_unknown_when_float_conversion_overflows():
    master = source(
        3,
        **{
            "Codigo Producto": "A.N",
            "Componente Controlado": "FILTRO",
            "Sistema": "MOTOR",
            "Frecuencia Km": "1e500",
            "Precio Referencial": "1e500",
        },
    )
    sale = source(
        4,
        **{
            "Fecha Movimiento": date(2026, 9, 1),
            "Padron": "500",
            "Codigo Producto": "A.N",
            "Cantidad": 2,
        },
    )
    rows = build_analysis_movements([], [master], [sale], {"500": []}, {}, date(2026, 9, 1))
    assert len(rows) == 1
    assert rows[0].frequency_km is None
    assert rows[0].reference_price is None
    assert rows[0].estimated_cost is None


@pytest.mark.parametrize(("frequency", "expected_frequency"), [(0, None), (1, 1.0)])
def test_analysis_keeps_frequency_and_units_with_grouped_source_rows(frequency, expected_frequency):
    day = date(2026, 9, 1)
    master = source(
        3,
        **{
            "Codigo Producto": "A.N",
            "Frecuencia Km": frequency,
            "Precio Referencial": "12.5",
            "Moneda": "PEN",
        },
    )
    movement = {
        "Fecha Movimiento": day,
        "Orden Mantenimiento": "OT-1",
        "Padron": "500",
        "Codigo Producto": "A.N",
        "Descripcion": "ACEITE",
    }
    sales = [
        source(4, **movement, Cantidad=2, Unidad="gl", Sede="Berlín"),
        source(5, **movement, Cantidad=3, Unidad="UN", Sede="Cogorno", **{"Unidad Medida": "GL"}),
        source(6, Cantidad=100, **{**movement, "Fecha Movimiento": "fecha inválida"}),
    ]

    (row,) = build_analysis_movements(
        [], [master], sales, {"500": ["500", "", "OPERATIVO"]}, {}, day
    )

    assert row.family == ""
    assert row.frequency_km == expected_frequency
    assert (row.unit, row.movement_count, row.quantity) == ("GL", 2, 5)
    assert (row.reference_price, row.currency, row.estimated_cost) == (12.5, "PEN", 62.5)
    assert [
        (site["site"], site["movement_count"], site["source_rows"]) for site in row.site_slices
    ] == [
        ("BERLIN", 1, [{"row": 4, "site_raw": "Berlín"}]),
        ("COGORNO", 1, [{"row": 5, "site_raw": "Cogorno"}]),
    ]
