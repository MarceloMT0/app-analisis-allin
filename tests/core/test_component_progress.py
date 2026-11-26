import importlib.util
import sys
from dataclasses import asdict, replace
from datetime import date
from pathlib import Path

import pytest
from allin_core import erp_events as erp
from allin_core.component_management import IndependentComponentPolicy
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
    *,
    liquid_scope=None,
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
        output_interval_families=liquid_scope,
    )


def item():
    return next_maintenance_package(
        "QA", "MP1", True, build_package_catalog([plan()], [master()])
    ).changes[0]


def progress(ctx, target=None, **options):
    return item_progress(target or item(), "QA", "QA-1", ctx, **options)["progress"]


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


def test_plan_frequency_precedes_independent_policy_and_keeps_its_provenance():
    policy = IndependentComponentPolicy("Filtro", 200)
    policies = {"FILTRO": policy}
    planned = replace(context(), independent_policies=policies)
    assert progress(planned, allow_independent=True)["frequency_source_rows"] == [2]
    assert progress(planned, allow_independent=True)["frequency_km"] == 100

    absent = replace(context(plans=[plan(FRECUENCIA_KM=None)]), independent_policies=policies)
    assert progress(absent)["frequency_km"] is None
    assert (
        progress(replace(absent, independent_policies={}), allow_independent=True)["frequency_km"]
        is None
    )
    independent = progress(absent, allow_independent=True)
    assert (
        independent["frequency_km"],
        independent["frequency_source"],
        independent["percent"],
    ) == (
        200,
        "Control independiente",
        75,
    )
    assert independent["frequency_source_rows"] == []

    not_applicable = replace(
        absent, independent_policies={"FILTRO": replace(policy, restrict_codes_by_family=True)}
    )
    unavailable = progress(not_applicable, allow_independent=True)
    assert unavailable["reason"] == "Código no válido para la familia del vehículo."
    assert unavailable["evidence"]["source_rows"] == [2]
    assert unavailable["frequency_km"] is unavailable["distance_km"] is None


@pytest.mark.parametrize("frequency", [0.0, float("inf"), float("nan"), None])
def test_explicit_unresolved_operational_frequency_retains_erp_evidence_without_falling_back(
    frequency,
):
    ctx = replace(
        context(),
        operational_frequencies={
            ("QA-1", "FILTER.N"): (frequency, "Referencia vigente sin resolver")
        },
    )

    result = progress(ctx)

    assert result["frequency_source"] == "Referencia vigente sin resolver"
    assert result["frequency_source_rows"] == []
    assert result["frequency_km"] is result["percent"] is None
    assert result["over_plan"] is False
    assert result["evidence"]["source_rows"] == [2]
    if frequency is None:
        assert result["reason"] == "Referencia vigente sin resolver"
        assert result["distance_km"] is None
    else:
        assert result["reason"] == "Sin frecuencia válida en el plan familiar."
        assert result["distance_km"] == 150


def test_plan_component_frequency_evidence_uses_sorted_rows_of_the_active_references():
    plans = [
        plan(9, CODIGO_PRODUCTO="OTHER.N"),
        plan(4, CODIGO_PRODUCTO="ALTERNATE.N"),
        plan(3, CODIGO_PRODUCTO="OTHER.N", ACTIVO_PLAN="NO"),
        plan(5, CODIGO_PRODUCTO="OTHER.N", TIPOS_ACTIVIDAD="INSPECCION"),
    ]
    masters = [
        master(),
        master(3, **{"Codigo Producto": "OTHER.N"}),
        master(4, **{"Codigo Producto": "ALTERNATE.N"}),
    ]

    result = progress(context(plans=plans, masters=masters))

    assert result["frequency_km"] == 100
    assert result["frequency_source"] == "Plan familiar por componente uniforme"
    assert result["frequency_source_rows"] == [4, 9]


def _confirmed_change(**changes):
    return RecordedComponentChange(
        **{
            "maintenance_record_id": "confirmacion",
            "plan_source_row": 7,
            "padron": "QA-1",
            "performed_on": date(2026, 9, 1),
            "work_order": "QA-OT",
            "odometer_km": 1000,
            "code": "FILTER.N",
            "component": "Filtro",
            "system": "Motor",
            "quantity": 1,
            "unit": "UN",
            **changes,
        }
    )


@pytest.mark.parametrize(
    ("date_, odometer, ot, source"),
    [
        (date(2026, 8, 31), 1100, "ZZ-APP", "erp_evidence"),
        (date(2026, 9, 1), 990, "ZZ-APP", "erp_evidence"),
        (date(2026, 9, 1), 1000, "AA-APP", "erp_evidence"),
        (date(2026, 9, 1), 1000, "QA-OT", "app_confirmation"),
        (date(2026, 9, 1), 1000, "ZZ-APP", "app_confirmation"),
    ],
)
def test_latest_replacement_compares_date_odometer_then_ot_and_prefers_app_on_exact_tie(
    date_, odometer, ot, source
):
    recorded = _confirmed_change(performed_on=date_, odometer_km=odometer, work_order=ot)

    assert progress(context(recorded=[recorded]))["evidence"]["kind"] == source


def test_replacement_of_another_code_at_cutoff_ignores_future_or_unclassified_changes():
    newer = _confirmed_change(
        maintenance_record_id="otro código",
        performed_on=date(2026, 9, 2),
        code="OTHER.N",
        odometer_km=1100,
        work_order="",
        unit="",
        quantity=None,
    )
    ctx = context(
        recorded=[
            _confirmed_change(),
            newer,
            replace(newer, performed_on=date(2026, 9, 3)),
            replace(newer, component="", odometer_km=1150),
        ]
    )

    assert set(ctx.recorded_component) == {("QA-1", "FILTRO", "MOTOR")}
    assert ctx.recorded_component[("QA-1", "FILTRO", "MOTOR")] == newer
    result = item_progress(item(), "QA", "QA-1", ctx)
    evidence = result["progress"]["evidence"]
    assert evidence["codes"] == ["OTHER.N"]
    assert evidence["work_order"] is evidence["unit"] is evidence["quantity"] is None
    assert evidence["maintenance_record_id"] == "otro código"
    assert result["progress"]["distance_km"] == 50
    assert any("otro código: OTHER.N" in warning for warning in result["warnings"])


def test_zero_cutoff_odometer_is_missing_progress_but_positive_fractional_km_are_usable():
    first, cutoff = date(2026, 9, 1), date(2026, 9, 2)
    readings = [OdometerReading(first, 0.25, 1), OdometerReading(cutoff, 0.5, 2)]
    usable = progress(context(readings=readings, plans=[plan(FRECUENCIA_KM=0.5)]))
    assert (
        usable["distance_km"],
        usable["percent"],
        usable["remaining_km"],
        usable["over_plan"],
    ) == (0.5, 100, 0, False)

    zero = progress(context(readings=[readings[0], OdometerReading(cutoff, -0.25, 2)]))
    assert zero["distance_km"] is zero["percent"] is None
    assert zero["reason"] == "El kilometraje del último cambio o del corte no es utilizable."
    assert zero["evidence"]["odometer_km"] == 0.25


def test_erp_evidence_keeps_source_rows_and_refuses_to_pick_one_of_two_units():
    ctx = context(
        sales=[
            sale(9, Unidad="L", **{"Orden Mantenimiento": ""}),
            sale(4, Unidad="", **{"Unidad Medida": "GLN", "Orden Mantenimiento": ""}),
        ]
    )

    evidence = progress(ctx)["evidence"]

    assert evidence["work_order"] is evidence["unit"] is None
    assert evidence["source_rows"] == [4, 9]
    assert evidence["quantity"] == 2


def test_erp_replacement_classification_can_be_ambiguous_independently_of_planned_code():
    ctx = context(
        sales=[sale(**{"Codigo Producto": "OTHER.N"})],
        masters=[
            master(),
            master(3, **{"Codigo Producto": "OTHER.N"}),
            master(4, **{"Codigo Producto": "OTHER.N", "Sistema": "Hidráulico"}),
        ],
    )

    result = progress(ctx)

    assert result["evidence"]["codes"] == ["OTHER.N"]
    assert result["reason"] == "La clasificación del último evento requiere revisión."
    assert result["percent"] is None


def test_enriched_package_keeps_blank_inspections_separate_and_reports_the_reading_at_cutoff():
    task = asdict(item())
    tasks = [
        {**task, "activity": "   ", "source_row": 3},
        {**task, "activity": "", "source_row": 4},
        {**task, "activity": "Revisar   filtro", "source_row": 5},
    ]
    days = [date(2026, 8, 31), date(2026, 9, 1), date(2026, 9, 2), date(2026, 9, 3)]
    readings = [
        OdometerReading(day, km, i)
        for i, (day, km) in enumerate(zip(days, [900, 100, 150, 500], strict=True))
    ]
    result = enrich_package(
        {"family": "QA", "changes": [], "pending": [], "tasks": tasks},
        "QA-1",
        context(readings=readings),
    )

    assert [group["title"] for group in result["inspection_groups"]] == [
        "Actividad no indicada",
        "Actividad no indicada",
        "Revisar filtro",
    ]
    assert [group["references"][0]["source_row"] for group in result["inspection_groups"]] == [
        3,
        4,
        5,
    ]
    assert (result["cutoff_odometer_km"], result["last_reading_date"]) == (1150, "2026-09-02")


@pytest.mark.parametrize("first, latest", [("10", "11"), ("OT-A", "OT-B")])
def test_latest_erp_replacement_compares_ot_identifiers_on_the_same_day(first, latest):
    ctx = context(
        sales=[
            sale(2, **{"Orden Mantenimiento": first}),
            sale(3, **{"Orden Mantenimiento": latest}),
        ]
    )

    assert progress(ctx)["evidence"]["work_order"] == latest
    assert progress(ctx)["evidence"]["source_rows"] == [3]


def test_partial_minimum_keeps_original_context_when_unchanged_and_rejects_unpaired_master_rows():
    original = [master()]
    plans, sales = [plan()], [sale()]
    fleet = {"QA-1": ["QA-1", "", "Operativo", "QA"]}
    readings = {"QA-1": [OdometerReading(date(2026, 9, 2), 1000, 1)]}
    baseline = build_component_context(plans, original, sales, fleet, readings, date(2026, 9, 2))

    assert (
        apply_change_minimums_to_context(
            baseline, plans, original, original, sales, fleet, readings
        )
        is baseline
    )
    with pytest.raises(ValueError, match="zip"):
        apply_change_minimums_to_context(baseline, plans, original, [], sales, fleet, readings)


def test_erp_evidence_uses_a_single_original_unit_from_the_legacy_unit_column():
    result = progress(context(sales=[sale(Unidad="", **{"Unidad Medida": "GLN"})]))

    assert result["evidence"]["unit"] == "GLN"


def test_app_confirmation_keeps_the_first_plan_row_and_prefers_exact_code_at_equal_marker():
    record = _confirmed_change(maintenance_record_id="record-a")
    other_code = replace(record, maintenance_record_id="record-z", code="OTHER.N")
    ctx = context(recorded=[record, replace(record, plan_source_row=8), other_code])

    assert ctx.recorded_component[("QA-1", "FILTRO", "MOTOR")].code == "OTHER.N"
    evidence = progress(ctx)["evidence"]
    assert evidence["maintenance_record_id"] == "record-a"
    assert evidence["plan_source_row"] == 7
    assert evidence["codes"] == ["FILTER.N"]


def test_unclassified_plan_item_shows_review_without_inventing_evidence():
    result = progress(context(), replace(item(), component=""))

    assert result["evidence"] is result["distance_km"] is None
    assert result["distance_label"] == "Revisar"
    assert result["reason"] == "La clasificación de la pieza requiere revisión."


def test_valid_progress_keeps_one_decimal_and_does_not_add_a_mixed_activity_warning():
    selected = replace(item(), activity="Revisar delantero y posterior", description="Zapata POST.")
    result = item_progress(selected, "QA", "QA-1", context(plans=[plan(FRECUENCIA_KM=400)]))

    assert result["progress"]["percent"] == 37.5
    assert not any("mixta" in warning or "posición" in warning for warning in result["warnings"])


def _manual_change(**fields):
    return {
        "id": "synthetic-intervention",
        "padron": "QA-1",
        "component": "FILTRO",
        "system": "MOTOR",
        "performed_on": "2026-09-02",
        "odometer_km": 1100,
        "life_km": 100,
        "condition": "new",
        "code": "",
        "campaign_name": "",
        "notes": "Trabajo externo",
        "updated_at": "2026-09-02",
        **fields,
    }


def test_external_replacement_can_match_the_erp_marker_without_claiming_the_previous_code():
    replacement = _manual_change(performed_on="2026-09-01", odometer_km=1000)
    result = progress(replace(context(), interventions=[replacement]))

    assert result["frequency_source"] == "Reemplazo externo"
    assert result["frequency_source_rows"] == []
    assert result["distance_km"] == 150
    assert result["evidence"]["condition"] == "Nuevo externo"
    assert result["evidence"]["codes"] == []
    assert result["evidence"]["resolution"] == "Intervención sin salida ERP"
    assert result["evidence"]["base_frequency_km"] is None


@pytest.mark.parametrize(
    ("readings", "odometer", "reason", "distance"),
    [
        ([], 0, "Falta kilometraje válido posterior a la intervención.", None),
        ([(2, 0)], 0, "Falta kilometraje válido posterior a la intervención.", None),
        ([(2, 0.75)], 0.75, "", 0),
        ([(1, 1000)], 1000, "Falta kilometraje hasta la fecha de la intervención.", None),
    ],
)
def test_intervention_retains_evidence_and_checks_odometer_and_reading_day(
    readings, odometer, reason, distance
):
    records = [OdometerReading(date(2026, 9, day), km, day) for day, km in readings]
    intervention = _manual_change(odometer_km=odometer, condition="repair")
    ctx = replace(context(readings=records, sales=[]), interventions=[intervention])

    result = progress(ctx)

    assert (result["reason"], result["distance_km"]) == (reason, distance)
    assert result["evidence"]["kind"] == "manual_intervention"
    assert result["evidence"]["codes"] == []
    assert result["evidence"]["condition"] == "Reparado"


def test_intervention_keeps_classification_under_review_even_with_a_valid_odometer():
    ctx = replace(context(), interventions=[_manual_change()], ambiguous_codes={"FILTER.N"})

    result = progress(ctx)

    assert result["evidence"]["kind"] == "manual_intervention"
    assert result["distance_km"] is None
    assert result["reason"] == "La clasificación de la pieza requiere revisión."


def test_liquid_quantity_flags_only_nontrivial_cancellations_with_no_unit():
    issue = "Anulación sin unidad; cantidad neta no confirmada."
    rows = [
        sale(2, Unidad="L", Cantidad=0.5, **{"Orden Mantenimiento": "INCIERTA"}),
        sale(
            3,
            Unidad="",
            Cantidad=-0.25,
            **{"Orden Mantenimiento": "INCIERTA", "Descripcion Formulario": "ANULACION"},
        ),
        sale(4, Unidad="L", Cantidad=0.75, **{"Orden Mantenimiento": "CONOCIDA"}),
        sale(
            5,
            Unidad="",
            Cantidad=-0.25,
            **{
                "Orden Mantenimiento": "CONOCIDA",
                "Descripcion Formulario": "ANULACION",
                "Unidad Medida": "L",
            },
        ),
        sale(6, Unidad="L", Cantidad=0.5, **{"Orden Mantenimiento": "TOLERANCIA"}),
        sale(
            7,
            Unidad="",
            Cantidad=1e-6,
            **{"Orden Mantenimiento": "TOLERANCIA", "Descripcion Formulario": "ANULACION"},
        ),
        sale(8, Unidad="", Cantidad=0.5, **{"Orden Mantenimiento": "SIN UNIDAD"}),
    ]
    ctx = context(sales=rows, liquid_scope={("FILTRO", "QA")})

    assert {key[2]: amounts for key, amounts in ctx.output_interval_quantities.items()} == {
        "INCIERTA": [{"unit": "L", "quantity": 0.5, "issue": issue}],
        "CONOCIDA": [{"unit": "L", "quantity": 0.5, "issue": ""}],
        "TOLERANCIA": [{"unit": "L", "quantity": 0.5, "issue": ""}],
        "SIN UNIDAD": [{"unit": "", "quantity": 0.5, "issue": ""}],
    }
    assert [event[1] for event in ctx.output_interval_events] == [
        "CONOCIDA",
        "INCIERTA",
        "SIN UNIDAD",
        "TOLERANCIA",
    ]
    assert ctx.historical_events == []


def test_liquid_refill_builds_only_a_direct_event_without_expanding_a_kit():
    masters = [
        master(GrupoComponente="Kit"),
        master(
            3,
            **{
                "Codigo Producto": "KIT.N",
                "Componente Controlado": "Kit",
                "GrupoComponente": "Kit",
                "EXPANDE_GRUPO": "SI",
            },
        ),
    ]
    ctx = context(
        masters=masters,
        sales=[sale(5, Cantidad=0.25, **{"Codigo Producto": "KIT.N"})],
        liquid_scope={("FILTRO", "QA"), ("KIT", "QA")},
    )

    assert ctx.historical_events == []
    assert [(row[3], row[6], row[5]) for row in ctx.output_interval_events] == [
        ("KIT.N", "Kit", 0.25)
    ]


def test_incremental_liquid_merge_orders_by_original_unit_before_date():
    scope = {("FILTRO", "QA")}
    rebuilt = context(
        sales=[
            sale(6, Unidad="L"),
            sale(7, Unidad="", **{"Unidad Medida": "GLN", "Fecha Movimiento": "2026-09-02"}),
        ],
        liquid_scope=scope,
    )

    merged = merge_context_vehicles(context(sales=[]), rebuilt, set())

    assert [row["_source_row"] for row in merged.liquid_net_rows] == [7, 6]
    assert merged.output_interval_quantities == {
        ("QA-1", "2026-09-01", "QA-OT", "FILTRO", "MOTOR"): [
            {"unit": "L", "quantity": 1, "issue": ""}
        ],
        ("QA-1", "2026-09-02", "QA-OT", "FILTRO", "MOTOR"): [
            {"unit": "GLN", "quantity": 1, "issue": ""}
        ],
    }


def test_context_builds_operational_and_liquid_events_without_materializing_unused_facts(
    monkeypatch,
):
    materialized = []
    build_events = erp.build_salidas_eventos

    def observe_build(*args, **kwargs):
        result = build_events(*args, **kwargs)
        raw, pending, _, _, analysis, _, _ = result
        materialized.append((len(raw), len(pending), len(analysis)))
        return result

    monkeypatch.setattr(erp, "build_salidas_eventos", observe_build)

    ctx = context(sales=[sale()], liquid_scope={("FILTRO", "QA")})

    assert [row[1] for row in ctx.historical_events] == ["QA-OT"]
    assert [row[1] for row in ctx.output_interval_events] == ["QA-OT"]
    assert materialized == [(0, 0, 0), (0, 0, 0)]
