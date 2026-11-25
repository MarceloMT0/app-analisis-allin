import importlib.util
import sys
from dataclasses import asdict, replace
from datetime import date
from pathlib import Path

import pytest
from allin_core import erp_events as erp
from allin_core.component_progress import (
    RecordedComponentChange,
    apply_change_minimums_to_context,
    build_component_context,
    enrich_package,
    item_progress,
    merge_context_vehicles,
)
from allin_core.maintenance_package import (
    PlanSourceRow,
    build_package_catalog,
    next_maintenance_package,
)
from allin_core.preventive_status import OdometerReading


def plan(n=2, **values):
    return PlanSourceRow(
        n,
        {
            "FAMILIA": "QA",
            "CODIGO_PRODUCTO": "FILTER.N",
            "ACTIVO_PLAN": "SI",
            "TIPOS_ACTIVIDAD": "CAMBIO",
            "FRECUENCIA_KM": 100,
            "MP_APLICA": "MP1",
            "ACTIVIDADES": "Cambiar filtro",
            "CANTIDAD": 1,
            "UNIDAD": "UN",
            **values,
        },
    )


def master(n=2, **values):
    return PlanSourceRow(
        n,
        {
            "Codigo Producto": "FILTER.N",
            "Activo en Ficha": "SI",
            "Componente Controlado": "Filtro",
            "Sistema": "Motor",
            "Descripcion ERP": "Filtro QA",
            "Cantidad Minima Cambio": 1,
            **values,
        },
    )


def sale(n=2, **values):
    return PlanSourceRow(
        n,
        {
            "Padron": "QA-1",
            "Codigo Producto": "FILTER.N",
            "Cantidad": 1,
            "Fecha Movimiento": "2026-09-01",
            "Orden Mantenimiento": "QA-OT",
            "Descripcion": "Filtro QA",
            "Unidad": "UN",
            **values,
        },
    )


def context(
    sales=None,
    plans=None,
    masters=None,
    readings=None,
    cutoff=date(2026, 9, 2),
    recorded=None,
):
    return build_component_context(
        plans or [plan()],
        masters or [master()],
        [sale()] if sales is None else sales,
        {"QA-1": ["QA-1", "", "OPERATIVO", "QA"]},
        {
            "QA-1": readings
            if readings is not None
            else [
                OdometerReading(date(2026, 9, 1), 1000, 1),
                OdometerReading(date(2026, 9, 2), 150, 2),
                OdometerReading(date(2026, 9, 3), 500, 3),
            ]
        },
        cutoff,
        recorded,
    )


def item():
    return next_maintenance_package(
        "QA", "MP1", True, build_package_catalog([plan()], [master()])
    ).changes[0]


def progress(ctx, target=None):
    return item_progress(target or item(), "QA", "QA-1", ctx)["progress"]


def test_incremental_vehicle_context_matches_rebuild_and_discards_removed_evidence():
    cutoff = date(2026, 9, 2)
    old_rows = [
        sale(2, Padron="QA-3", **{"Orden Mantenimiento": "OT-3"}),
        sale(3, Padron="QA-2", Cantidad=3, **{"Orden Mantenimiento": "OT-2"}),
        sale(4, Padron="QA-1", **{"Orden Mantenimiento": "OT-OLD"}),
    ]
    new_rows = [sale(5, Padron="QA-1", Cantidad=2, **{"Orden Mantenimiento": "OT-1"})]

    def build(padrons, sales, with_intervals=True):
        return build_component_context(
            [plan()],
            [master(**{"Cantidad Minima Cambio": 3})],
            sales,
            {p: [p, "", "OPERATIVO", "QA"] for p in padrons},
            {p: [OdometerReading(date(2026, 9, 1), 1_000)] for p in padrons},
            cutoff,
            output_interval_families={("FILTRO", "QA")} if with_intervals else None,
        )

    previous = build(("QA-1", "QA-2", "QA-3"), old_rows)
    rebuilt = build(("QA-1",), new_rows)
    combined = merge_context_vehicles(previous, rebuilt, {"QA-2"})
    expected = build(("QA-1", "QA-2"), [old_rows[1], *new_rows])
    assert combined == expected
    assert [row[1] for row in combined.output_interval_events] == ["OT-1", "OT-2"]
    assert [(row["padron"], row["work_order"]) for row in combined.insufficient_outputs] == [
        ("QA-1", "OT-1"),
    ]
    rebuilt_without_intervals = build(("QA-1",), new_rows, with_intervals=False)
    assert (
        merge_context_vehicles(previous, rebuilt_without_intervals, {"QA-2"}).output_interval_events
        is None
    )


def test_progress_uses_cutoff_not_next_mp_target_and_retains_over_100():
    p = progress(context())
    assert (p["distance_km"], p["percent"], p["bar_percent"], p["remaining_km"]) == (
        150,
        150,
        100,
        -50,
    )
    assert p["over_plan"]
    assert p["evidence"]["source_rows"] == [2]
    assert p["evidence"]["odometer_km"] == 1000
    assert p["frequency_source_rows"] == [2]


def test_frequency_technical_exception_is_by_vehicle_not_just_code():
    ctx = replace(
        context(),
        operational_frequencies={
            "FILTER.N": (10000, "Frecuencia de la variante"),
            ("QA-1", "FILTER.N"): (15000, "Excepción técnica de la variante"),
        },
    )
    assert progress(ctx)["frequency_km"] == 15000
    other = item_progress(item(), "QA", "QA-2", ctx)["progress"]
    assert other["frequency_km"] == 10000
    ctx.operational_frequencies[("QA-1", "FILTER.N")] = (
        None,
        "Faltan datos para evaluar una excepción de frecuencia.",
    )
    assert progress(ctx)["frequency_km"] is None
    assert progress(ctx)["percent"] is None


def test_zero_distance_is_valid_and_distinct_from_missing():
    p = progress(context(cutoff=date(2026, 9, 1)))
    assert p["distance_km"] == p["percent"] == 0
    missing = progress(context(sales=[]))
    assert missing["distance_label"] == "Sin registro"
    assert missing["percent"] is missing["distance_km"] is missing["evidence"] is None


def test_partial_minimum_preserves_cross_day_cancellation_and_kit_group():
    parent = master(2, GrupoComponente="KIT", EXPANDE_GRUPO="SI")
    child = master(
        3,
        **{
            "Codigo Producto": "MEMBER.N",
            "Componente Controlado": "Miembro",
            "GrupoComponente": "KIT",
        },
    )
    original = [parent, child]
    effective = [
        PlanSourceRow(2, {**parent.values, "Cantidad Minima Cambio": 2}),
        child,
    ]
    plans = [plan()]
    sales = [
        sale(4, Cantidad=2),
        sale(5, **{"Fecha Movimiento": "2026-09-02", "Descripcion Formulario": "ANULACION"}),
        sale(6, **{"Codigo Producto": "MEMBER.N", "Descripcion": "Miembro", "Cantidad": 3}),
        sale(7, **{"Orden Mantenimiento": "OT-2", "Cantidad": 3}),
    ]
    fleet = {"QA-1": ["QA-1", "", "OPERATIVO", "QA"]}
    cutoff = date(2026, 9, 2)
    readings = {"QA-1": [OdometerReading(cutoff, 1000, 1)]}
    baseline = build_component_context(plans, original, sales, fleet, readings, cutoff)
    partial = apply_change_minimums_to_context(
        baseline, plans, original, effective, sales, fleet, readings
    )
    full = build_component_context(plans, effective, sales, fleet, readings, cutoff)
    assert partial == full
    assert full.insufficient_outputs[0]["source_rows"] == [4]
    assert full.insufficient_outputs[0]["quantity"] == 1
    assert any(event[3] == "MEMBER.N" for event in full.historical_events)


def test_small_outputs_keep_all_net_groups_without_changing_last_change():
    ctx = context(
        masters=[master(**{"Cantidad Minima Cambio": 2})],
        sales=[
            sale(2, Cantidad=0.5),
            sale(3, Cantidad=0.5),
            sale(4, Cantidad=1, **{"Orden Mantenimiento": "SECOND"}),
            sale(5, Cantidad=3, **{"Orden Mantenimiento": "VALID"}),
            sale(6, Cantidad=1, **{"Orden Mantenimiento": "CANCELLED"}),
            sale(
                7,
                Cantidad=-1,
                **{"Orden Mantenimiento": "CANCELLED", "Descripcion Formulario": "ANULACION"},
            ),
            sale(8, Cantidad=3, **{"Orden Mantenimiento": "PARTIAL"}),
            sale(
                9,
                Cantidad=-2,
                **{"Orden Mantenimiento": "PARTIAL", "Descripcion Formulario": "ANULACION"},
            ),
            sale(10, Cantidad=0.1, **{"Fecha Movimiento": "2026-09-03"}),
        ],
    )
    rows = {row["work_order"]: row for row in ctx.insufficient_outputs}
    assert set(rows) == {"QA-OT", "SECOND", "PARTIAL"}
    assert rows["QA-OT"]["quantity"] == 1
    assert rows["QA-OT"]["source_rows"] == [2, 3]
    assert rows["QA-OT"]["movement_count"] == 2
    assert rows["QA-OT"]["units"] == ["UN"]
    assert rows["PARTIAL"]["quantity"] == 1
    assert all(r["minimum_quantity"] == 2 for r in rows.values())
    assert progress(ctx)["evidence"]["work_order"] == "VALID"
    assert progress(context(sales=[sale(Cantidad=0.5)]))["evidence"] is None


def test_small_outputs_preserve_description_grouping_and_original_units():
    ctx = context(
        sales=[
            sale(2, Cantidad=0.2, Unidad="GLN"),
            sale(3, Cantidad=0.2, Unidad="L"),
            sale(4, Cantidad=0.7, Descripcion="Otra descripción", Unidad=""),
        ],
    )
    assert len(ctx.insufficient_outputs) == 2
    assert ctx.insufficient_outputs[0]["units"] == ["GLN", "L"]
    assert ctx.insufficient_outputs[0]["quantity"] == 0.4
    assert ctx.insufficient_outputs[1]["units"] == [""]
    assert progress(ctx)["evidence"] is None


def test_confirmed_app_change_is_direct_evidence_and_newer_than_erp():
    recorded = RecordedComponentChange(
        maintenance_record_id="record-1",
        plan_source_row=2,
        padron="QA-1",
        performed_on=date(2026, 9, 2),
        work_order="OT-APP",
        odometer_km=1100,
        code="FILTER.N",
        component="Filtro",
        system="Motor",
        quantity=1,
        unit="UN",
    )
    result = progress(context(recorded=[recorded]))
    assert result["distance_km"] == 50
    assert result["percent"] == 50
    assert result["evidence"]["kind"] == "app_confirmation"
    assert result["evidence"]["maintenance_record_id"] == "record-1"


def test_confirmed_app_change_without_odometer_waits_for_same_day_reading():
    recorded = RecordedComponentChange(
        maintenance_record_id="record-without-km",
        plan_source_row=2,
        padron="QA-1",
        performed_on=date(2026, 9, 2),
        work_order="OT-APP",
        odometer_km=None,
        code="FILTER.N",
        component="Filtro",
        system="Motor",
        quantity=1,
        unit="UN",
    )
    waiting = progress(context(recorded=[recorded], readings=[], sales=[]))
    assert waiting["evidence"] is None

    completed = progress(context(recorded=[recorded]))
    assert completed["evidence"]["kind"] == "app_confirmation"
    assert completed["evidence"]["odometer_km"] == 1150


@pytest.mark.parametrize("frequency", [None, 0, -1, "NaN", "Infinity"])
def test_invalid_plan_frequency_never_uses_master_or_historical_average(frequency):
    p = progress(
        context(plans=[plan(FRECUENCIA_KM=frequency)], masters=[master(**{"Frecuencia Km": 200})])
    )
    assert p["frequency_km"] is p["percent"] is None
    assert p["distance_km"] == 150


def test_total_partial_future_cancellations_and_minimum_quantity():
    cancelled = sale(3, **{"Cantidad": -1, "Descripcion Formulario": "ANULACION"})
    assert progress(context(sales=[sale(), cancelled]))["evidence"] is None
    partial = progress(context(sales=[sale(Cantidad=2), cancelled]))
    assert partial["evidence"]["quantity"] == 1
    assert partial["evidence"]["cancellation_rows"] == [3]
    assert progress(context(sales=[sale(Cantidad=0.5)]))["evidence"] is None
    future = sale(
        3,
        **{"Cantidad": -1, "Descripcion Formulario": "ANULACION", "Fecha Movimiento": "2026-09-03"},
    )
    assert progress(context(sales=[sale(), future]))["percent"] == 150


def test_newer_multicode_blocks_older_valid_change_without_inventing_single_code():
    for code in ("FILTER.R", "FILTER.U", "FILTER.UNKNOWN"):
        ctx = context(
            sales=[
                sale(),
                sale(3, **{"Fecha Movimiento": "2026-09-02"}),
                sale(4, **{"Codigo Producto": code, "Fecha Movimiento": "2026-09-02"}),
            ],
            masters=[master(), master(3, **{"Codigo Producto": code})],
        )
        p = progress(ctx)
        assert p["evidence"]["date"] == "2026-09-02"
        assert p["percent"] is None
        assert "sin resolver" in p["reason"]


def test_code_without_repaired_suffix_is_new_and_can_confirm_single_change():
    ctx = context(
        sales=[sale(**{"Codigo Producto": "WEICHAI8"})],
        masters=[master(**{"Codigo Producto": "WEICHAI8"})],
    )
    p = progress(ctx)
    assert p["evidence"]["condition"] == "Nuevo"
    assert p["percent"] == 150


@pytest.mark.parametrize(
    "readings,reason",
    [
        ([], "no es utilizable"),
        ([OdometerReading(date(2026, 9, 2), 10, 1)], "no es utilizable"),
        (
            [OdometerReading(date(2026, 9, 1), 100, 1), OdometerReading(date(2026, 9, 2), -10, 2)],
            "menor",
        ),
    ],
)
def test_invalid_km_is_not_a_percentage(readings, reason):
    p = progress(context(readings=readings))
    assert p["percent"] is None and reason in p["reason"]


def test_event_after_last_reading_is_explicitly_not_calculable():
    ctx = context(
        sales=[sale(**{"Fecha Movimiento": "2026-09-02"})],
        readings=[OdometerReading(date(2026, 9, 1), 100, 1)],
    )
    assert "Falta kilometraje" in progress(ctx)["reason"]


def test_uniform_component_fallback_and_conflicting_plan_frequencies():
    p = progress(
        context(
            plans=[plan(CODIGO_PRODUCTO="FILTER.R")],
            masters=[master(), master(3, **{"Codigo Producto": "FILTER.R"})],
        )
    )
    assert p["frequency_km"] == 100
    assert p["frequency_source"] == "Plan familiar por componente uniforme"
    assert p["frequency_source_rows"] == [2]
    assert progress(context(plans=[plan(), plan(3, FRECUENCIA_KM=200)]))["percent"] is None


def test_ambiguity_stays_unresolved_but_tracking_does_not_discard_history():
    ctx = context(masters=[master(), master(3, **{"Componente Controlado": "Otro"})])
    assert progress(ctx)["percent"] is None
    untracked = context(masters=[master(**{"Activo en Ficha": "NO"})])
    assert progress(untracked)["evidence"]["codes"] == ["FILTER.N"]


def test_all_codes_of_a_tracked_component_recognize_changes_after_cancellation_and_minimum():
    ctx = context(
        masters=[
            master(),
            master(
                3,
                **{
                    "Codigo Producto": "OTHER.N",
                    "Activo en Ficha": "NO",
                    "Cantidad Minima Cambio": 2,
                },
            ),
        ],
        sales=[
            sale(),
            sale(
                3,
                **{
                    "Codigo Producto": "OTHER.N",
                    "Cantidad": 2,
                    "Orden Mantenimiento": "NEW",
                    "Fecha Movimiento": "2026-09-02",
                },
            ),
            sale(
                4,
                **{
                    "Codigo Producto": "OTHER.N",
                    "Cantidad": 1,
                    "Orden Mantenimiento": "SMALL",
                    "Fecha Movimiento": "2026-09-02",
                },
            ),
            sale(
                5,
                **{
                    "Codigo Producto": "OTHER.N",
                    "Cantidad": 2,
                    "Orden Mantenimiento": "VOID",
                    "Fecha Movimiento": "2026-09-02",
                },
            ),
            sale(
                6,
                **{
                    "Codigo Producto": "OTHER.N",
                    "Cantidad": -2,
                    "Orden Mantenimiento": "VOID",
                    "Fecha Movimiento": "2026-09-02",
                    "Descripcion Formulario": "ANULACION",
                },
            ),
        ],
    )
    p = progress(ctx)
    assert p["evidence"]["codes"] == ["OTHER.N"]
    assert p["evidence"]["work_order"] == "NEW"
    assert p["distance_km"] == 0
    assert {r["work_order"] for r in ctx.insufficient_outputs} == {"SMALL"}


def test_group_parent_expansion_and_direct_precedence():
    masters = [
        master(**{"GrupoComponente": "Kit"}),
        master(
            3,
            **{
                "Codigo Producto": "KIT.N",
                "GrupoComponente": "Kit",
                "Componente Controlado": "Kit",
                "EXPANDE_GRUPO": "SI",
            },
        ),
    ]
    parent = sale(**{"Codigo Producto": "KIT.N"})
    inherited = progress(context(sales=[parent], masters=masters))
    assert inherited["evidence"]["codes"] == ["KIT.N"]
    direct = progress(context(sales=[parent, sale(3)], masters=masters))
    assert direct["evidence"]["codes"] == ["FILTER.N"]


def test_mixed_activity_and_position_warning_stays_in_detail_data():
    target = replace(
        item(),
        activity_types=("INSPECCION", "CAMBIO"),
        description="FORRO DE ZAPATA POST.",
        activity="CAMBIAR FORRO DELANTERO",
    )
    warnings = item_progress(target, "QA", "QA-1", context())["warnings"]
    assert any("mixta" in warning for warning in warnings)
    assert any("posición" in warning for warning in warnings)


def test_inspections_group_only_identical_activity_without_losing_rows():
    plans = [
        plan(),
        plan(3, TIPOS_ACTIVIDAD="INSPECCION", ACTIVIDADES="Revisar filtro"),
        plan(4, TIPOS_ACTIVIDAD="INSPECCION", ACTIVIDADES="Revisar filtro"),
        plan(5, TIPOS_ACTIVIDAD="INSPECCION", ACTIVIDADES="Revisar otro filtro"),
    ]
    package = next_maintenance_package("QA", "MP1", True, build_package_catalog(plans, [master()]))
    result = enrich_package(asdict(package), "QA-1", context())
    assert len(result["tasks"]) == 3
    assert len(result["inspection_groups"]) == 2
    assert [r["source_row"] for r in result["inspection_groups"][0]["references"]] == [3, 4]


def test_nonfinite_movements_fail_before_reconciliation():
    with pytest.raises(ValueError, match="no finita"):
        context(sales=[sale(Cantidad=float("inf"))])


def test_net_reconciliation_handles_excess_and_no_matching_sale():
    net, audit = erp.salidas_netas_por_anulacion(
        [
            sale().values,
            sale(Cantidad=-2, **{"Descripcion Formulario": "ANULACION"}).values,
            sale(**{"Codigo Producto": "OTHER.N", "Descripcion Formulario": "ANULACION"}).values,
        ],
        {"QA-1": []},
    )
    assert net == []
    assert {row[-1] for row in audit} == {"ANULACION_EXCEDE_SALIDA", "ANULACION_SIN_SALIDA"}


def test_reconciliation_keeps_date_priority_ties_fallback_and_order_scope():
    def movement(number, day, quantity, **values):
        return sale(
            Cantidad=quantity,
            **{"Fecha Movimiento": date(2026, 9, day), "_source_row": number, **values},
        ).values

    rows = [
        movement(5, 10, 6),
        movement(1, 5, 2, Descripcion="Z"),
        movement(2, 5, 4, Descripcion="A"),
        movement(3, 5, 2, Descripcion="A"),
        movement(4, 7, 3),
        movement(9, 8, 3, **{"Orden Mantenimiento": "INDEPENDIENTE"}),
        movement(8, 8, -2, **{"Descripcion Formulario": "ANULACION"}),
        movement(7, 5, -5, **{"Descripcion Formulario": "ANULACION"}),
        movement(6, 4, -2, **{"Descripcion Formulario": "ANULACION"}),
    ]
    net, audit = erp.salidas_netas_por_anulacion(rows, {"QA-1": []})
    assert [(row["_source_row"], row["Cantidad"]) for row in net] == [
        (9, 3),
        (3, 1),
        (1, 2),
        (4, 1),
        (5, 4),
    ]
    assert audit == [
        ["QA-OT", "QA-1", "FILTER.N", 17, 9, 8, 0, 5, 3, "SALIDA_PARCIALMENTE_ANULADA"]
    ]
    assert rows[0]["Cantidad"] == 6


def test_reconciliation_groups_units_only_when_requested():
    rows = [
        sale(Cantidad=5, Unidad="L").values,
        sale(Cantidad=-3, Unidad="GLN", **{"Descripcion Formulario": "ANULACION"}).values,
    ]
    fleet = {"QA-1": []}
    net, _ = erp.salidas_netas_por_anulacion(rows, fleet)
    assert [(row["Unidad"], row["Cantidad"]) for row in net] == [("L", 2)]
    net, audit = erp.salidas_netas_por_anulacion(rows, fleet, separate_units=True)
    assert [(row["Unidad"], row["Cantidad"]) for row in net] == [("L", 5)]
    assert audit[0][-1] == "ANULACION_SIN_SALIDA"


@pytest.mark.parametrize(
    "outputs,cancellations,expected",
    [
        ([(1, 2e-6), (2, 1e-6)], [(3, 2e-6)], []),
        ([(1, 5e-6)], [(2, 1e-6)], [5e-6]),
        ([(1, 5e-6), (2, 2.25e-6)], [(2, 1.25e-6), (3, 2e-6)], [3e-6]),
    ],
)
def test_reconciliation_skips_outputs_and_residuals_at_quantity_tolerance(
    outputs, cancellations, expected
):
    def movement(day, quantity, form):
        return sale(
            Cantidad=quantity,
            **{"Fecha Movimiento": date(2026, 9, day), "Descripcion Formulario": form},
        ).values

    rows = [movement(day, quantity, "SALIDA") for day, quantity in outputs]
    rows.extend(movement(day, -quantity, "ANULACION") for day, quantity in cancellations)
    net, _ = erp.salidas_netas_por_anulacion(rows, {"QA-1": []})

    assert [row["Cantidad"] for row in net] == pytest.approx(expected)


def test_extracted_erp_rules_match_frozen_generator_on_synthetic_group_and_cancellation():
    path = Path(__file__).resolve().parents[2] / "legacy/source/crear_ficha_local_v1.py"
    spec = importlib.util.spec_from_file_location("component_reference", path)
    reference = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(reference)
    finally:
        sys.dont_write_bytecode = previous
    masters = [
        master(**{"GrupoComponente": "Kit"}).values,
        master(
            3,
            **{
                "Codigo Producto": "KIT.N",
                "GrupoComponente": "Kit",
                "Componente Controlado": "Kit",
                "EXPANDE_GRUPO": "SI",
            },
        ).values,
    ]
    sales = [
        sale(Cantidad=2).values,
        sale(Cantidad=-1, **{"Descripcion Formulario": "ANULACION"}).values,
        sale(**{"Codigo Producto": "KIT.N"}).values,
    ]
    fleet = {"QA-1": ["QA-1", "", "OPERATIVO", "QA"]}
    sources = {"Maestro": masters, "PlanComponentes": [plan().values], "Salidas": sales}
    km = {"QA-1": [(date(2026, 9, 1), 1000, 1000)]}
    assert erp.salidas_netas_por_anulacion(sales, fleet) == reference.salidas_netas_por_anulacion(
        sales, fleet
    )
    actual = erp.build_salidas_eventos(sources, fleet, km)
    expected = reference.build_salidas_eventos(sources, fleet, km)
    assert actual == expected
    assert erp.build_last_change_index(actual[2]) == reference.build_last_change_index(expected[2])


@pytest.mark.parametrize("facts", [False, True])
@pytest.mark.parametrize("minimum", [False, True])
@pytest.mark.parametrize("expand", [False, True])
def test_erp_events_preserve_independent_fact_minimum_and_kit_controls(facts, minimum, expand):
    known = master(
        **{
            "GrupoComponente": "Kit",
            "EXPANDE_GRUPO": "NO",
            "Cantidad Minima Cambio": 2,
        }
    )
    parent = master(
        2,
        **{
            "Codigo Producto": "KIT.U",
            "GrupoComponente": "Kit",
            "Componente Controlado": "Kit",
            "EXPANDE_GRUPO": "SI",
        },
    )
    sales = [
        sale(3, **{"Orden Mantenimiento": "01-REFILL", "_source_row": 3}),
        sale(4, **{"Orden Mantenimiento": "02-KIT", "Codigo Producto": "KIT.U"}),
        sale(5, **{"Orden Mantenimiento": "03-UNKNOWN", "Codigo Producto": "UNKNOWN"}),
    ]
    fleet = {"QA-1": ["QA-1", "", "OPERATIVO", "QA"]}
    km = {"QA-1": [(date(2026, 9, 1), 1000, 1000)]}
    sources = {"Maestro": [known.values, parent.values], "Salidas": [row.values for row in sales]}
    evidence = []
    raw, pending, events, components, analysis, audit, below_minimum = erp.build_salidas_eventos(
        sources,
        fleet,
        km,
        include_fact_rows=facts,
        apply_minimum_quantities=minimum,
        expand_groups=expand,
        insufficient_outputs=evidence,
    )
    assert bool(raw) == bool(pending) == bool(analysis) == facts
    if facts:
        assert raw[-1][-1] == erp.TXT_PENDIENTE
        assert pending[0][0] == "UNKNOWN"
        assert {row[5] for row in analysis} == {"FILTER.N", "KIT.U"}
    assert set(components) == {("FILTRO", "MOTOR"), ("KIT", "MOTOR")}
    assert audit == []
    assert bool(below_minimum) == bool(evidence) == minimum
    if minimum:
        assert evidence[0]["source_rows"] == [3]
        assert evidence[0]["minimum_quantity"] == 2
    expected = []
    if not minimum:
        expected.append(("01-REFILL", "Filtro", "Nuevo"))
    if expand:
        expected.append(("02-KIT", "Filtro", "Reparado"))
    expected.append(("02-KIT", "Kit", "Reparado"))
    assert [(row[1], row[6], row[13]) for row in events] == expected


def test_erp_event_frequency_preserves_separate_families_for_the_same_code():
    sources = {
        "Maestro": [master().values],
        "PlanComponentes": [
            plan(FAMILIA="QA A", FRECUENCIA_KM=100).values,
            plan(FAMILIA="QA B", FRECUENCIA_KM=200).values,
        ],
        "Salidas": [
            sale(Padron="QA-1", **{"Orden Mantenimiento": "OT-A-1"}).values,
            sale(Padron="QA-1", **{"Orden Mantenimiento": "OT-A-2"}).values,
            sale(Padron="QA-2", **{"Orden Mantenimiento": "OT-B"}).values,
        ],
    }
    fleet = {"QA-1": ["QA-1", "", "", " qa   a "], "QA-2": ["QA-2", "", "", "QA B"]}
    events = erp.build_salidas_eventos(sources, fleet, {})[2]
    assert [(row[1], row[11], row[12]) for row in events] == [
        ("OT-A-1", 100, "Plan familiar por codigo"),
        ("OT-A-2", 100, "Plan familiar por codigo"),
        ("OT-B", 200, "Plan familiar por codigo"),
    ]


def test_family_frequency_uses_rounded_uniformity_only_for_the_component():
    near = 100.0000001
    masters = [master().values, master(**{"Codigo Producto": "OTHER.N"}).values]
    plans = [
        plan(FRECUENCIA_KM=near).values,
        plan(FRECUENCIA_KM=100.0000002).values,
        plan(CODIGO_PRODUCTO="OTHER.N", FRECUENCIA_KM=100).values,
        plan(FAMILIA="Otra", FRECUENCIA_KM=100).values,
        plan(FAMILIA="Otra", CODIGO_PRODUCTO="OTHER.N", FRECUENCIA_KM=None).values,
        plan(FAMILIA="Distinta", FRECUENCIA_KM=100).values,
        plan(FAMILIA="Distinta", CODIGO_PRODUCTO="OTHER.N", FRECUENCIA_KM=100.000004).values,
    ]
    exact, component = erp.build_family_component_frequency_lookup(plans, masters)
    assert exact == {
        ("QA", "OTHER.N"): 100,
        ("OTRA", "FILTER.N"): 100,
        ("DISTINTA", "FILTER.N"): 100,
        ("DISTINTA", "OTHER.N"): 100.000004,
    }
    assert component == {("QA", "FILTRO"): near}


def test_nonfinite_imported_frequency_never_reaches_erp_events():
    sources = {
        "Maestro": [master(**{"Frecuencia Km": "Infinity"}).values],
        "PlanComponentes": [plan(FRECUENCIA_KM="Infinity").values],
        "Salidas": [sale().values],
    }
    result = erp.build_salidas_eventos(sources, {"QA-1": ["QA-1", "", "", "QA"]}, {})
    assert result[2][0][11:13] == ["", erp.TXT_SIN_FRECUENCIA]
    assert result[3][("FILTRO", "MOTOR")][2] == 0
