from types import SimpleNamespace
from unittest.mock import Mock

from allin_core.erp_events import salidas_netas_por_anulacion
from allin_worker.order_reconciliation import OrderReconciliation


def test_order_rules_are_signed_once_for_both_unit_modes_and_cached_orders():
    output = {
        "Padron": "QA-1",
        "Codigo Producto": "FILTRO.N",
        "Cantidad": 5,
        "Fecha Movimiento": "2026-09-01",
        "Orden Mantenimiento": "OT-1",
        "Descripcion": "Filtro QA",
        "Unidad": "L",
        "_source_row": 2,
    }
    cancellation = {
        **output,
        "Cantidad": -3,
        "Unidad": "GLN",
        "Descripcion Formulario": "ANULACION",
        "_source_row": 3,
    }
    rows, fleet = [output, cancellation], {"QA-1": []}
    rules = Mock(return_value="Reglas QA")
    phases = SimpleNamespace(force=False, previous_payload=Mock(return_value={}), rules=rules)
    load_index = Mock(return_value={})
    reconciliation = OrderReconciliation(phases, load_index)
    expected = salidas_netas_por_anulacion(rows, fleet)
    separate = salidas_netas_por_anulacion(rows, fleet, separate_units=True)

    assert expected != separate
    assert reconciliation.reconcile(rows, fleet) == expected
    assert reconciliation.reconcile(rows, fleet, separate_units=True) == separate
    assert reconciliation.reconcile(rows, fleet) == expected
    assert reconciliation.rebuilt == 2
    load_index.assert_called_once_with()
    rules.assert_called_once_with("erp_reconciliation", salidas_netas_por_anulacion)

    previous = SimpleNamespace(
        force=False, previous_payload=Mock(return_value=reconciliation.snapshot()), rules=rules
    )
    next_run = OrderReconciliation(previous, load_index)
    assert next_run.reconcile(rows, fleet) == expected
    assert next_run.reused == 1 and next_run.rebuilt == 0
