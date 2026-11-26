import tracemalloc
from datetime import date

import pytest
from allin_core import erp_events as erp
from allin_core.maintenance_package import PlanSourceRow

DAY = date(2026, 11, 24)
NEXT_DAY = date(2026, 11, 25)


def _movement(number, *, day=DAY, order="OT-A", code="A.N", quantity=1, **extra):
    return {
        "_source_row": number,
        "Fecha Movimiento": day,
        "Orden Mantenimiento": order,
        "Padron": "800",
        "Codigo Producto": code,
        "Cantidad": quantity,
        "Unidad": "L",
        "Descripcion": "Pieza",
        **extra,
    }


def _master(code="A.N", **extra):
    return {
        "Codigo Producto": code,
        "Componente Controlado": "Filtro",
        "Sistema": "Motor",
        "Activo en Ficha": "SI",
        **extra,
    }


@pytest.mark.parametrize("empty", [None, ""])
def test_missing_erp_number_uses_the_supplied_default_without_reading_numeric_rows_as_empty(empty):
    assert erp.num(empty, 19) == 19
    assert erp.num(0, 19) == 0
    assert erp.num("25,5 %", 19) == 0.255


def test_source_sales_at_cutoff_keeps_traceability_and_filters_before_validating_quantities():
    included = [PlanSourceRow(11, _movement(81)), PlanSourceRow(12, _movement(82, day=NEXT_DAY))]
    excluded = [
        PlanSourceRow(20, _movement(90, day="sin fecha", quantity=float("inf"))),
        PlanSourceRow(21, _movement(91, day=date(2026, 11, 26), quantity=float("inf"))),
        PlanSourceRow(22, _movement(92, Padron="fuera", quantity=float("inf"))),
    ]

    assert list(erp.source_sales_at_cutoff([*excluded, *included], {"800": []}, NEXT_DAY)) == [
        {**source.values, "_source_row": source.row_number} for source in included
    ]
    assert [source.values["_source_row"] for source in included] == [81, 82]
    invalid = PlanSourceRow(77, _movement(99, quantity=float("inf")))
    with pytest.raises(ValueError, match="Cantidad ERP no finita en fila 77"):
        list(erp.source_sales_at_cutoff([invalid], {"800": []}, NEXT_DAY))


def _historical_change(*, day=DAY, order="OT-A", padron="800", component="Filtro", km=20):
    return [
        day,
        order,
        padron,
        "A.N",
        "Pieza",
        1,
        component,
        "Motor",
        "",
        km,
        "Nuevo",
        "",
        "Sin frecuencia",
        "Nuevo",
        "Codigo unico",
    ]


def test_last_change_requires_date_padron_component_and_positive_odometer_and_compares_actual_ot():
    previous = _historical_change()
    winner = _historical_change(order="OT-Z")
    fractional = _historical_change(padron="801", km=0.5)
    unsupported = [
        _historical_change(day="sin fecha"),
        _historical_change(padron=""),
        _historical_change(component=""),
        _historical_change(day=NEXT_DAY, km=0),
    ]

    assert erp.build_last_change_index([previous, winner, fractional, *unsupported]) == {
        ("800", "FILTRO", "MOTOR"): winner,
        ("801", "FILTRO", "MOTOR"): fractional,
    }


@pytest.mark.parametrize("separate_units", [False, True])
def test_reconciliation_normalizes_unit_aliases_and_ignores_invalid_or_zero_outputs(separate_units):
    rows = [
        _movement(2, day="sin fecha", quantity=7),
        _movement(3, Padron="fuera", quantity=7),
        _movement(4, quantity=0),
        _movement(5, quantity=5, Unidad=" l "),
        _movement(
            6,
            quantity=-2,
            Unidad="",
            **{"Unidad Medida": "L", "Descripcion Formulario": "ANULACION"},
        ),
        _movement(7, quantity=1, Unidad="GLN", **{"Descripcion Formulario": "ANULACION"}),
    ]

    net, audit = erp.salidas_netas_por_anulacion(rows, {"800": []}, separate_units=separate_units)

    if separate_units:
        assert [(row["_source_row"], row["Cantidad"]) for row in net] == [(5, 3)]
        assert audit == [
            ["OT-A", "800", "A.N", 0, 1, 0, 1, 0, 1, "ANULACION_SIN_SALIDA"],
            ["OT-A", "800", "A.N", 5, 2, 3, 0, 1, 1, "SALIDA_PARCIALMENTE_ANULADA"],
        ]
    else:
        assert [(row["_source_row"], row["Cantidad"]) for row in net] == [(5, 2)]
        assert audit == [["OT-A", "800", "A.N", 5, 3, 2, 0, 1, 2, "SALIDA_PARCIALMENTE_ANULADA"]]


def test_cancellation_at_quantity_tolerance_keeps_net_movement_and_zero_audit_state():
    rows = [
        _movement(2, quantity=0.25),
        _movement(3, quantity=1e-6, **{"Descripcion Formulario": "ANULACION"}),
    ]

    net, audit = erp.salidas_netas_por_anulacion(rows, {"800": []})

    assert len(net) == 1 and net[0]["Cantidad"] == 0.25
    assert audit == [["OT-A", "800", "A.N", 0.25, 1e-6, 0.25, 0, 1, 1, "ANULACION_CANTIDAD_CERO"]]


def test_frequency_index_ignores_blank_keys_but_preserves_a_positive_fractional_plan():
    plan = {
        "FAMILIA": "FA",
        "CODIGO_PRODUCTO": "A.N",
        "ACTIVO_PLAN": "SI",
        "TIPOS_ACTIVIDAD": "Inspección | Cambio ",
        "FRECUENCIA_KM": 0.25,
    }
    exact, component = erp.build_family_component_frequency_lookup(
        [plan, {**plan, "FAMILIA": ""}, {**plan, "CODIGO_PRODUCTO": ""}],
        [_master(), _master(**{"Componente Controlado": ""})],
    )

    assert exact == {("FA", "A.N"): 0.25}
    assert component == {("FA", "FILTRO"): 0.25}


def test_component_index_takes_smallest_nonzero_official_frequency_without_replacing_first_labels():
    sources = {
        "Maestro": [
            _master(
                f"CODE-{frequency}", **{"Frecuencia Km": frequency, "Componente Controlado": label}
            )
            for frequency, label in [
                (0, "Filtro"),
                (100, "filtro"),
                (50, "FILTRO"),
                (70, "Filtro"),
                (0, "FILTRO"),
            ]
        ],
        "Salidas": [],
    }

    assert erp.build_salidas_eventos(sources, {}, {})[3] == {
        ("FILTRO", "MOTOR"): ["Filtro", "Motor", 50]
    }


def test_outputs_group_by_ot_and_description_and_keep_the_first_small_output_on_an_exact_tie():
    sources = {
        "Maestro": [
            _master(**{"Cantidad Minima Cambio": 3, "Precio Referencial": 2, "Moneda": "PEN"})
        ],
        "Salidas": [
            _movement(7, day=NEXT_DAY, order="A-REP", quantity=0.5, Descripcion="A"),
            _movement(
                4,
                day=NEXT_DAY,
                order="A-REP",
                quantity=0.5,
                Descripcion="A",
                Unidad="",
                **{"Unidad Medida": "GLN"},
            ),
            _movement(8, day=NEXT_DAY, order="A-REP", quantity=1, Descripcion="Z"),
            _movement(3, order="Z-ANT", quantity=1),
            _movement(2, order="M-IGUAL", quantity=3, Padron="801"),
        ],
    }
    evidence = []
    fleet = {"800": ["800", "", "Operativo", "FA"], "801": ["801", "", "Operativo"]}
    raw, pending, events, _, analysis, audit, insufficient = erp.build_salidas_eventos(
        sources,
        fleet,
        {},
        insufficient_outputs=evidence,
    )

    assert not pending and not audit
    assert [(row[0], row[1], row[4], row[5], row[6]) for row in raw] == [
        (DAY.isoformat(), "M-IGUAL", "Pieza", 3, 1),
        (DAY.isoformat(), "Z-ANT", "Pieza", 1, 1),
        (NEXT_DAY.isoformat(), "A-REP", "A", 1, 2),
        (NEXT_DAY.isoformat(), "A-REP", "Z", 1, 1),
    ]
    assert [(row[0], row[3], row[14]) for row in analysis] == [
        (DAY.isoformat(), "800", 2),
        (DAY.isoformat(), "801", 6),
        (NEXT_DAY.isoformat(), "800", 2),
        (NEXT_DAY.isoformat(), "800", 2),
    ]
    assert [(row[1], row[2], row[5]) for row in events] == [("M-IGUAL", "801", 3)]
    assert [(row[0], row[1], row[4], row[5]) for row in insufficient] == [
        (NEXT_DAY.isoformat(), "A-REP", "A", 1)
    ]
    assert [(row["source_rows"], row["units"], row["movement_count"]) for row in evidence] == [
        ([4, 7], ["GLN", "L"], 2),
        ([8], ["L"], 1),
        ([3], ["L"], 1),
    ]
    assert erp.build_salidas_eventos(sources, fleet, {}) == (
        raw,
        pending,
        events,
        {("FILTRO", "MOTOR"): ["Filtro", "Motor", 0]},
        analysis,
        audit,
        insufficient,
    )


def test_pending_counts_net_output_groups_and_sorts_by_count_then_code():
    sources = {
        "Maestro": [],
        "Salidas": [
            _movement(2, code="WAIT", quantity=2),
            _movement(3, code="WAIT", quantity=3),
            _movement(4, code="WAIT", order="OT-B", day=NEXT_DAY, quantity=4, Padron="801"),
            _movement(5, code="A-WAIT", Descripcion="Z"),
            _movement(6, code="B-WAIT", Descripcion="A"),
        ],
    }

    _, pending, *_ = erp.build_salidas_eventos(sources, {"800": [], "801": []}, {})

    assert pending == [
        ["WAIT", "Pieza", 2, 9, "800 | 801", NEXT_DAY.isoformat(), erp.TXT_PENDIENTE],
        ["A-WAIT", "Z", 1, 1, "800", DAY.isoformat(), erp.TXT_PENDIENTE],
        ["B-WAIT", "A", 1, 1, "800", DAY.isoformat(), erp.TXT_PENDIENTE],
    ]


def test_prepared_outputs_are_used_only_with_their_audit_and_still_require_a_date_and_vehicle():
    original = _movement(2, order="ORIGEN")
    prepared = [
        _movement(3, order="PREPARADA"),
        _movement(4, order="SIN FECHA", day="sin fecha"),
        _movement(5, order="OTRO VEHICULO", Padron="fuera"),
    ]
    sources = {"Maestro": [_master()], "Salidas": [original]}
    fleet = {"800": []}
    audit = [["muestra de conciliación"]]

    complete = erp.build_salidas_eventos(sources, fleet, {}, prepared, audit)
    assert [row[1] for row in complete[2]] == ["PREPARADA"]
    assert complete[5] == audit
    for net, reconciliation in [(prepared, None), (None, audit)]:
        result = erp.build_salidas_eventos(sources, fleet, {}, net, reconciliation)
        assert [row[1] for row in result[2]] == ["ORIGEN"]
        assert result[5] == []


def test_inherited_event_uses_target_component_frequency_and_direct_evidence_wins_on_same_ot():
    group = {"GrupoComponente": "Kit"}
    sources = {
        "Maestro": [
            _master(**group),
            _master(
                "KIT.U",
                **{
                    **group,
                    "Componente Controlado": "Kit",
                    "EXPANDE_GRUPO": "SI",
                    "Frecuencia Km": 300,
                },
            ),
        ],
        "PlanComponentes": [
            {
                "FAMILIA": "FA",
                "CODIGO_PRODUCTO": "A.N",
                "ACTIVO_PLAN": "SI",
                "TIPOS_ACTIVIDAD": "CAMBIO",
                "FRECUENCIA_KM": 100,
            }
        ],
        "Salidas": [
            _movement(2, code="KIT.U", order="H-ONLY"),
            _movement(3, code="KIT.U", order="J-SAME"),
            _movement(4, order="J-SAME"),
        ],
    }

    events = erp.build_salidas_eventos(sources, {"800": ["800", "", "Operativo", "FA"]}, {})[2]

    assert [(row[1], row[3], row[6], row[11], row[12]) for row in events] == [
        ("H-ONLY", "KIT.U", "Filtro", 100, "Plan familiar por componente uniforme"),
        ("J-SAME", "A.N", "Filtro", 100, "Plan familiar por codigo"),
        ("H-ONLY", "KIT.U", "Kit", 300, "Frecuencia oficial del codigo"),
        ("J-SAME", "KIT.U", "Kit", 300, "Frecuencia oficial del codigo"),
    ]


def test_without_an_evidence_collector_grouped_movements_do_not_retain_each_source_row():
    count = 32_768
    net = [_movement(2)] * count
    sources = {"Maestro": [_master()], "Salidas": []}
    fleet = {"800": []}

    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    baseline = tracemalloc.get_traced_memory()[0]
    tracemalloc.reset_peak()
    try:
        result = erp.build_salidas_eventos(
            sources,
            fleet,
            {},
            net,
            [],
            include_fact_rows=False,
            apply_minimum_quantities=False,
        )
    finally:
        peak = tracemalloc.get_traced_memory()[1]
        if not was_tracing:
            tracemalloc.stop()

    assert len(result[2]) == 1 and result[2][0][5] == count
    assert peak - baseline < 128 * 1024
