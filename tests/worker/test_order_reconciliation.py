import gzip
import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

from allin_core.erp_events import salidas_netas_por_anulacion
from allin_core.source_fingerprints import SourceScopes
from allin_persistence.performance_models import PhaseArtifact
from allin_worker import order_reconciliation
from allin_worker.order_reconciliation import OrderReconciliation
from allin_worker.phase_cache import canonical, decode
from test_phase_cache import _new_cache
from test_phase_cache import db as db


def _output(order, source_row):
    return {
        "Padron": "QA-1",
        "Codigo Producto": "FILTRO.N",
        "Cantidad": 5,
        "Fecha Movimiento": "2026-09-01",
        "Orden Mantenimiento": order,
        "Descripcion": "Filtro QA",
        "Unidad": "L",
        "_source_row": source_row,
    }


def test_order_rules_are_signed_once_for_both_unit_modes_and_cached_orders():
    output = _output("OT-1", 2)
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
    assert reconciliation.reused == 0
    load_index.assert_called_once_with()
    rules.assert_called_once_with("erp_reconciliation", salidas_netas_por_anulacion)

    previous = SimpleNamespace(
        force=False, previous_payload=Mock(return_value=reconciliation.snapshot()), rules=rules
    )
    next_run = OrderReconciliation(previous, load_index)
    assert next_run.reconcile(rows, fleet) == expected
    assert next_run.reused == 1 and next_run.rebuilt == 0


def test_reconciliation_repairs_only_the_order_with_an_unknown_source_row(db):
    factory, batch_id = db
    rows = [_output("OT-1", 2), _output("OT-2", 4)]
    fleet = {"QA-1": []}
    expected = salidas_netas_por_anulacion(rows, fleet)
    with factory.begin() as session:
        first = _new_cache(session, batch_id)
        try:
            original = OrderReconciliation(first, dict)
            assert original.reconcile(rows, fleet) == expected
            original.save()
            signature = first.metrics["erp_reconciliation"]["signature"]
            assert first.metrics["erp_reconciliation"]["status"] == "calculated"
        finally:
            first.close()
        artifact = session.get(PhaseArtifact, signature)
        saved = decode(json.loads(gzip.decompress(artifact.payload)))
        damaged = saved.copy()
        key = (False, "OT-1", "QA-1")
        order_signature, quantities, cancellations = damaged[key]
        _, remaining, initial = quantities[0]
        damaged[key] = order_signature, [(999, remaining, initial)], cancellations
        artifact.payload = gzip.compress(canonical(damaged), mtime=0)

        current = _new_cache(session, batch_id)
        try:
            current.run.published_at = first.run.published_at + timedelta(seconds=1)
            partial = OrderReconciliation(current, dict)
            assert partial.reconcile(rows, fleet) == expected
            partial.save()
            metrics = current.metrics["erp_reconciliation"]
            assert metrics["signature"] == signature
            assert metrics["status"] == "partial"
            assert (metrics["conserved"], metrics["rebuilt"]) == (1, 1)
        finally:
            current.close()
        session.flush()
        session.refresh(artifact)
        assert decode(json.loads(gzip.decompress(artifact.payload))) == saved

        next_run = _new_cache(session, batch_id)
        try:
            later = OrderReconciliation(next_run, dict)
            assert later.reconcile(rows, fleet) == expected
            assert (later.reused, later.rebuilt) == (2, 0)
            later.save()
            assert next_run.metrics["erp_reconciliation"]["status"] == "reused"
        finally:
            next_run.close()


def test_prepared_order_digest_skips_row_hashes_only_at_exact_scope_size(db, monkeypatch):
    factory, batch_id = db
    rows = [_output("OT-1", 2), _output("OT-2", 4)]
    all_rows = [*rows, {**_output("OT-2", 5), "Fecha Movimiento": "2026-09-04"}]
    evidence = SourceScopes("Salidas")
    for row in all_rows:
        cells = dict(row)
        evidence.add(cells.pop("_source_row"), cells)
    prepared = {tuple(scope): value for scope, value in evidence.manifest()["scopes"]}
    digest_row = order_reconciliation.digest_row
    hashed = []

    def record(digest, indexed_row):
        hashed.append(indexed_row[0])
        return digest_row(digest, indexed_row)

    monkeypatch.setattr(order_reconciliation, "digest_row", record)
    fleet = {"QA-1": []}
    with factory.begin() as session:
        original = _new_cache(session, batch_id)
        try:
            first = OrderReconciliation(original, lambda: prepared)
            assert first.reconcile(rows, fleet) == salidas_netas_por_anulacion(rows, fleet)
            first.save()
            assert hashed == [4]
        finally:
            original.close()

        without_index = _new_cache(session, batch_id)
        try:
            cold = OrderReconciliation(without_index, dict)
            assert cold.reconcile(rows, fleet) == salidas_netas_por_anulacion(rows, fleet)
            assert (cold.reused, cold.rebuilt) == (2, 0)
            assert hashed == [4, 2, 4]
        finally:
            without_index.close()

        current = _new_cache(session, batch_id)
        try:
            changed = [rows[0], {**rows[1], "Cantidad": 9}]
            second = OrderReconciliation(current, lambda: prepared)
            assert second.reconcile(changed, fleet) == salidas_netas_por_anulacion(changed, fleet)
            second.save()
            assert hashed == [4, 2, 4, 4]
            metrics = current.metrics["erp_reconciliation"]
            assert (metrics["conserved"], metrics["rebuilt"]) == (1, 1)
            assert metrics["status"] == "partial"
        finally:
            current.close()


def test_forced_reconciliation_reads_erp_without_preparing_or_saving_cache(db):
    factory, batch_id = db
    with factory.begin() as session:
        phases = _new_cache(session, batch_id, force=True)
        try:
            load_index = Mock(
                side_effect=AssertionError("forced mode must not read a review index")
            )
            stage = OrderReconciliation(phases, load_index)
            rows, fleet = [_output("OT-1", 2)], {"QA-1": []}
            assert stage.reconcile(rows, fleet) == salidas_netas_por_anulacion(rows, fleet)
            stage.save()
            assert "erp_reconciliation" not in phases.metrics
            load_index.assert_not_called()
        finally:
            phases.close()


def test_reconciliation_publishes_new_provenance_when_quantities_are_unchanged(db):
    factory, batch_id = db
    fleet = {"QA-1": []}
    original = {**_output("OT-1", 2), "Sede": "LIMA"}
    revised = {**original, "Sede": "CALLAO"}
    with factory.begin() as session:
        signatures = []
        previous_date = None
        for row in (original, revised, revised):
            phases = _new_cache(session, batch_id)
            try:
                if previous_date is not None:
                    phases.run.published_at = previous_date + timedelta(seconds=1)
                previous_date = phases.run.published_at
                stage = OrderReconciliation(phases, dict)
                assert stage.reconcile([row], fleet) == salidas_netas_por_anulacion([row], fleet)
                stage.save()
                signatures.append(phases.metrics["erp_reconciliation"]["signature"])
            finally:
                phases.close()
        assert signatures[0] != signatures[1] == signatures[2]
        assert (stage.reused, stage.rebuilt) == (1, 0)


def test_repair_does_not_replace_an_already_valid_snapshot_for_a_smaller_scope(db):
    factory, batch_id = db
    rows = [_output("OT-1", 2), _output("OT-2", 4)]
    fleet = {"QA-1": []}
    with factory.begin() as session:
        small = _new_cache(session, batch_id)
        try:
            first = OrderReconciliation(small, dict)
            first.reconcile(rows[:1], fleet)
            first.save()
            small_signature = small.metrics["erp_reconciliation"]["signature"]
        finally:
            small.close()

        larger = _new_cache(session, batch_id)
        try:
            larger.run.published_at = small.run.published_at + timedelta(seconds=1)
            second = OrderReconciliation(larger, dict)
            second.reconcile(rows, fleet)
            second.save()
            artifact = session.get(PhaseArtifact, larger.metrics["erp_reconciliation"]["signature"])
            marker = decode(json.loads(gzip.decompress(artifact.payload)))
            key = (False, "OT-1", "QA-1")
            signature, _, cancellations = marker[key]
            marker[key] = signature, [(999, 5.0, 5.0)], cancellations
            artifact.payload = gzip.compress(canonical(marker), mtime=0)
        finally:
            larger.close()

        current = _new_cache(session, batch_id)
        try:
            third = OrderReconciliation(current, dict)
            assert third.reconcile(rows[:1], fleet) == salidas_netas_por_anulacion(rows[:1], fleet)
            assert third.rebuilt == 1
            third.save()
            session.flush()
            assert current.metrics["erp_reconciliation"]["signature"] == small_signature
            preserved = session.get(PhaseArtifact, small_signature)
            assert preserved.source_run_id == small.run.id
        finally:
            current.close()
