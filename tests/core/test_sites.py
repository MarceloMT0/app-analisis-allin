from datetime import date
from decimal import Decimal

from allin_core.analysis import build_analysis_movements
from allin_core.maintenance_package import PlanSourceRow
from allin_core.sites import (
    MISSING_SITE,
    contributions,
    import_site_summary,
    site_key,
    warehouse_in_site,
)


def test_names_missing_and_explicit_aliases():
    assert site_key("  Berlín  ") == "BERLIN"
    assert site_key("sede  nueva") == "SEDE NUEVA"
    assert site_key(None) == MISSING_SITE
    assert import_site_summary([{}, {"Sede": "Sede Nueva"}]) == dict(
        column_present=True,
        sites=[
            dict(value="SEDE NUEVA", label="SEDE NUEVA"),
            dict(value=MISSING_SITE, label="Sin sede"),
        ],
        missing_rows=1,
        unmapped_sites=["SEDE NUEVA"],
    )


def test_attribution_after_cancellation_does_not_change_operational_grouping():
    master = [
        PlanSourceRow(
            2,
            {
                "Codigo Producto": "A.N",
                "Componente Controlado": "FILTRO",
                "Sistema": "MOTOR",
                "Activo en Ficha": "SI",
                "Precio Referencial": 10,
                "Moneda": "PEN",
                "Cantidad Minima Cambio": 5,
            },
        )
    ]
    base = {
        "Fecha Movimiento": date(2026, 1, 1),
        "Orden Mantenimiento": "1",
        "Padron": "888",
        "Codigo Producto": "A.N",
        "Descripcion": "FILTRO",
    }
    sales = [
        PlanSourceRow(3, {**base, "Cantidad": 6, "Sede": "COGORNO"}),
        PlanSourceRow(4, {**base, "Cantidad": 4, "Sede": "BERLIN"}),
        PlanSourceRow(
            5,
            {
                **base,
                "Fecha Movimiento": date(2026, 1, 2),
                "Cantidad": 2,
                "Descripcion Formulario": "ANULACION",
                "Sede": "",
            },
        ),
    ]
    fleet = {"888": ["888", "", "OPERATIVO", "F1"]}
    before = build_analysis_movements(
        [],
        master,
        [
            PlanSourceRow(r.row_number, {k: v for k, v in r.values.items() if k != "Sede"})
            for r in sales
        ],
        fleet,
        {},
        date(2026, 1, 3),
    )
    after = build_analysis_movements([], master, sales, fleet, {}, date(2026, 1, 3))
    assert len(before) == len(after) == 1
    a, b = after[0], before[0]
    assert (a.quantity, a.movement_count, a.estimated_cost) == (
        b.quantity,
        b.movement_count,
        b.estimated_cost,
    )
    assert sum(Decimal(p["quantity"]) for p in a.site_slices) == Decimal(str(a.quantity)) == 8
    assert sum(Decimal(p["estimated_cost"]) for p in a.site_slices) == 80
    assert {p["site"] for p in a.site_slices} == {"COGORNO", "BERLIN"}
    assert sum(p["movement_count"] for p in a.site_slices) == 2
    assert {r["row"] for p in a.site_slices for r in p["source_rows"]} == {3, 4}


def test_complete_cancellation_cannot_be_resurrected_by_site():
    from allin_core.erp_events import salidas_netas_por_anulacion
    from allin_core.sites import net_site_index

    row = {
        "Fecha Movimiento": date(2026, 1, 1),
        "Orden Mantenimiento": "1",
        "Padron": "888",
        "Codigo Producto": "A.N",
        "Cantidad": 2,
        "Sede": "COGORNO",
    }
    net, _ = salidas_netas_por_anulacion(
        [row, {**row, "Sede": "BERLIN", "Descripcion Formulario": "ANULACION"}], {"888": []}
    )
    assert not net_site_index(net)


def test_site_cost_split_conserves_the_total_and_assigns_the_rounding_remainder_once():
    groups = {
        "MANCHAY": [{"Cantidad": "1", "_source_row": 17, "Sede": "Manchay"}],
        "COGORNO": [{"Cantidad": "4", "_source_row": 19, "Sede": "Cogorno"}],
        "BERLIN": [
            {"Cantidad": "0.25", "_source_row": 15, "Sede": "Berlín"},
            {"Cantidad": "0.75", "_source_row": 16, "Sede": "BERLIN"},
        ],
    }
    split = contributions(groups, Decimal("10"))
    assert [(row["site"], Decimal(row["quantity"]), row["movement_count"]) for row in split] == [
        ("BERLIN", Decimal(1), 2),
        ("COGORNO", Decimal(4), 1),
        ("MANCHAY", Decimal(1), 1),
    ]
    assert [Decimal(row["estimated_cost"]) for row in split] == [
        Decimal("1.666667"),
        Decimal("6.666667"),
        Decimal("1.666666"),
    ]
    assert split[0]["source_rows"] == [
        {"row": 15, "site_raw": "Berlín"},
        {"row": 16, "site_raw": "BERLIN"},
    ]
    assert [row["estimated_cost"] for row in contributions(groups, None)] == [None] * 3
    assert [Decimal(row["estimated_cost"]) for row in contributions(groups, 0)] == [0] * 3


def test_site_warehouse_matches_only_assigned_warehouses_and_keeps_unknown_distinct():
    assert warehouse_in_site("D001", "COGORNO")
    assert not warehouse_in_site("D008", "COGORNO")
    assert not warehouse_in_site("D001", "SEDE NUEVA")
    assert not warehouse_in_site("D001", MISSING_SITE)
    assert warehouse_in_site("NO DECLARADO", MISSING_SITE)
