import pytest
from allin_core.maintenance_execution import group_maintenance_execution
from allin_core.maintenance_package import (
    PlanSourceRow,
    available_maintenance_types,
    build_package_catalog,
    next_maintenance_package,
    parse_plan_mps,
    plan_quantity,
)


def _plan(row_number=12, **changes):
    return PlanSourceRow(
        row_number,
        {
            "FAMILIA": "Familia QA",
            "ACTIVO_PLAN": "SI",
            "TIPOS_ACTIVIDAD": "CAMBIO",
            "MP_APLICA": "MP2, MP6",
            "CODIGO_PRODUCTO": "QA.N",
            "CANTIDAD": 1,
            "CANTIDAD_POR_MP": "MP2: 1; MP6: 2,5",
            "ACTIVIDADES": "Cambiar filtro",
            "UNIDAD": "UN",
            **changes,
        },
    )


def test_plan_authority_specific_quantity_and_source_trace():
    master = PlanSourceRow(
        45,
        {
            "Codigo Producto": "QA.N",
            "Activo en Ficha": "NO",
            "Componente Controlado": "Filtro",
            "Sistema": "Motor",
            "Descripcion ERP": "Filtro QA",
        },
    )
    catalog = build_package_catalog([_plan()], [master])
    package = next_maintenance_package(" familia   qa ", "MP6", True, catalog)
    assert package.status == "ready"
    item = package.changes[0]
    assert (item.quantity, item.description, item.component, item.system) == (
        2.5,
        "Filtro QA",
        "Filtro",
        "Motor",
    )
    assert item.source_row == 12 and item.master_source_rows == (45,)
    assert not item.warnings  # Inactive master is NOT a warning or an exclusion.
    assert not next_maintenance_package("Otra familia", "MP6", False, catalog).changes
    assert not next_maintenance_package("Familia QA", "MP1", True, catalog).changes


def test_activities_pending_codes_and_ambiguous_master_are_explicit():
    rows = [
        _plan(),
        _plan(13, CODIGO_PRODUCTO="COTIZAR", CANTIDAD=None, CANTIDAD_POR_MP=""),
        _plan(14, TIPOS_ACTIVIDAD="INSPECCION", CODIGO_PRODUCTO="", ACTIVIDADES="Revisar"),
        _plan(15, ACTIVO_PLAN="NO"),
    ]
    masters = [
        PlanSourceRow(2, {"Codigo Producto": "QA.N", "Componente Controlado": "A"}),
        PlanSourceRow(3, {"Codigo Producto": "QA.N", "Componente Controlado": "B"}),
    ]
    package = next_maintenance_package(
        "Familia QA", "MP2", True, build_package_catalog(rows, masters)
    )
    assert package.status == "review"
    assert len(package.changes) == len(package.pending) == len(package.tasks) == 1
    assert package.changes[0].component == ""
    assert package.changes[0].master_source_rows == (2, 3)
    assert package.pending[0].quantity is None
    assert package.pending[0].warnings
    assert package.tasks[0].activity == "Revisar"


def test_execution_groups_only_identical_part_activities_and_keeps_tasks_separate():
    rows = [
        _plan(),
        _plan(13, CODIGO_PRODUCTO="SECOND.N"),
        _plan(14, TIPOS_ACTIVIDAD="INSPECCION", CODIGO_PRODUCTO="", ACTIVIDADES="Revisar"),
    ]
    package = next_maintenance_package("Familia QA", "MP2", True, build_package_catalog(rows, []))
    part_groups, tasks = group_maintenance_execution(
        (*package.changes, *package.pending, *package.tasks)
    )
    assert len(part_groups) == 1
    assert part_groups[0].activity == "Cambiar filtro"
    assert [item.source_row for item in part_groups[0].items] == [12, 13]
    assert [item.source_row for item in tasks] == [14]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", None),
        (None, None),
        ("abc", None),
        ("NaN", None),
        ("Infinity", None),
        ("2,5", 2.5),
        (0, 0),
        ("50%", 0.5),
    ],
)
def test_quantity_never_invents_unknown_or_nonfinite_values(raw, expected):
    assert plan_quantity({"CANTIDAD": raw}, "MP2")[0] == expected


def test_no_next_mp_and_missing_package_are_distinct():
    assert next_maintenance_package("QA", "Sin registro", True, {}).status == "no_next_mp"
    assert next_maintenance_package("QA", "MP2", False, {}).status == "no_family_plan"
    assert next_maintenance_package("QA", "MP2", True, {}).status == "no_package"
    assert parse_plan_mps("mp2, MP6, MP10") == ["MP2", "MP6", "MP10"]


@pytest.mark.parametrize("applications", ["MP 2, mp2, MP6", "MP2, MP\t6, MP6"])
def test_duplicate_mp_spellings_apply_a_plan_row_once_and_keep_explicit_quantities(applications):
    plan = _plan(
        MP_APLICA=applications,
        CANTIDAD=8,
        CANTIDAD_POR_MP="MP 2: 1; MP\t6: 2,5",
    )
    catalog = build_package_catalog([plan, _plan(13, FAMILIA="Otra", MP_APLICA="MP1")], [])

    assert available_maintenance_types(" familia  QA ", catalog) == ["MP2", "MP6"]
    for mp, quantity in [("MP2", 1), ("MP6", 2.5)]:
        result = next_maintenance_package("Familia QA", mp, True, catalog)
        assert [(item.source_row, item.quantity) for item in result.changes] == [(12, quantity)]


@pytest.mark.parametrize(
    "column, less_specific, preferred",
    [
        ("Activo en Ficha", "NO", "SI"),
        ("Componente Controlado", "", "Filtro"),
        ("Sistema", "", "Motor"),
    ],
)
def test_master_precedence_keeps_all_evidence_rows(column, less_specific, preferred):
    master = {
        "Codigo Producto": "QA.N",
        "Activo en Ficha": "SI",
        "Componente Controlado": "Filtro",
        "Sistema": "Motor",
    }
    sources = [
        PlanSourceRow(2, master | {column: less_specific, "Descripcion ERP": "Secundaria"}),
        PlanSourceRow(3, master | {column: preferred, "Descripcion ERP": "Preferida"}),
    ]
    package = next_maintenance_package(
        "Familia QA", "MP2", True, build_package_catalog([_plan()], sources)
    )
    (item,) = package.changes
    assert package.status == "ready"
    assert (item.description, item.component, item.system) == ("Preferida", "Filtro", "Motor")
    assert item.master_source_rows == (2, 3)


@pytest.mark.parametrize(
    "types, result_kind, status, warnings",
    [
        ("INSPECCION", "tasks", "ready", ()),
        ("SIN TIPO", "tasks", "review", ("Tipo de actividad pendiente de definir en el plan.",)),
        ("", "tasks", "review", ("Tipo de actividad pendiente de definir en el plan.",)),
        (
            "CAMBIO",
            "changes",
            "review",
            (
                "Cantidad no indicada en el plan.",
                "Codigo sin clasificacion en el maestro; se mantiene en el plan.",
            ),
        ),
    ],
)
def test_package_distinguishes_unclassified_changes_from_tasks(
    types, result_kind, status, warnings
):
    plan = _plan(TIPOS_ACTIVIDAD=types, CANTIDAD_POR_MP="", CANTIDAD="")
    package = next_maintenance_package("Familia QA", "MP2", True, build_package_catalog([plan], []))
    (item,) = getattr(package, result_kind)
    assert item.warnings == warnings
    assert item.quantity is None
    assert package.status == status
