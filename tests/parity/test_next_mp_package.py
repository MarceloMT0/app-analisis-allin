import runpy
import sys
from pathlib import Path

from allin_core.maintenance_package import (
    PlanSourceRow,
    build_package_catalog,
    next_maintenance_package,
)

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/check_next_mp_parity.py"


def test_excel_reference_load_does_not_write_bytecode(tmp_path, monkeypatch):
    load_reference = runpy.run_path(str(SCRIPT))["load_reference"]
    source = tmp_path / "reference.py"
    source.write_text("SENTINEL = 'QA'\n", encoding="utf-8")
    monkeypatch.setitem(load_reference.__globals__, "LEGACY_PATH", source)
    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    monkeypatch.setattr(sys, "pycache_prefix", None)

    assert load_reference().SENTINEL == "QA"
    assert not (tmp_path / "__pycache__").exists()
    assert sys.dont_write_bytecode is False


def test_planned_changes_match_excel_generator_with_inactive_and_ambiguous_master():
    helpers = runpy.run_path(str(SCRIPT))
    plan = [
        {
            "FAMILIA": "Familia QA",
            "CODIGO_PRODUCTO": "QA.N",
            "MP_APLICA": "MP2, MP6",
            "TIPOS_ACTIVIDAD": "CAMBIO",
            "ACTIVIDADES": "Cambiar filtro",
            "ACTIVO_PLAN": "SI",
            "CANTIDAD": 1,
            "CANTIDAD_POR_MP": "MP6: 2.5",
            "UNIDAD": "UN",
        },
        {
            "FAMILIA": "Familia QA",
            "CODIGO_PRODUCTO": "AMB.N",
            "MP_APLICA": "MP6",
            "TIPOS_ACTIVIDAD": "INSPECCION | CAMBIO",
            "ACTIVO_PLAN": "SI",
            "CANTIDAD": None,
        },
    ]
    master = [
        {
            "Codigo Producto": "QA.N",
            "Activo en Ficha": "NO",
            "Componente Controlado": "Filtro",
            "Sistema": "Motor",
            "Descripcion ERP": "Filtro QA",
        },
        {"Codigo Producto": "AMB.N", "Componente Controlado": "A", "Sistema": "Motor"},
        {"Codigo Producto": "AMB.N", "Componente Controlado": "B", "Sistema": "Motor"},
    ]
    vehicles = [
        ("QA-1", "Familia QA", "MP6"),
        ("QA-2", " familia  qa ", "MP2"),
        ("QA-3", "Otra", "MP6"),
        ("QA-4", "Familia QA", "MP10"),
    ]
    expected = helpers["expected_packages"](
        helpers["load_reference"](), {"PlanComponentes": plan, "Maestro": master}, vehicles
    )
    catalog = build_package_catalog(
        [PlanSourceRow(i, row) for i, row in enumerate(plan, 2)],
        [PlanSourceRow(i, row) for i, row in enumerate(master, 2)],
    )
    for padron, family, mp in vehicles:
        package = next_maintenance_package(family, mp, True, catalog)
        actual = [
            tuple(getattr(item, field) for field in helpers["FIELDS"]) for item in package.changes
        ]
        assert actual == expected[padron]
