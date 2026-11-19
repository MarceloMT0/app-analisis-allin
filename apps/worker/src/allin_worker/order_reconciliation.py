"""Reuse recent ERP reconciliation only where source row provenance is identical."""

import hashlib
from collections import defaultdict

from allin_core import erp_events as erp
from allin_core.source_fingerprints import digest_row, order_scope

from allin_worker.phase_cache import canonical


class OrderReconciliation:
    def __init__(self, phases, load_index):
        self.phases = phases
        self.previous = None
        self.load_index = load_index
        self.source_index = None
        self.entries = {}
        self.reused = 0
        self.rebuilt = 0

    def reconcile(self, rows, fleet, *, separate_units=False):
        if self.phases.force:
            return erp.salidas_netas_por_anulacion(rows, fleet, separate_units=separate_units)
        if self.previous is None:
            self.previous = self.phases.previous_payload("erp_reconciliation") or {}
            self.source_index = self.load_index()
        scopes = defaultdict(list)
        for row in rows:
            scopes[order_scope(row)].append(row)
        net, cancellations = [], []
        rules = hashlib.sha256(
            canonical(self.phases.rules("erp_reconciliation", erp.salidas_netas_por_anulacion))
        ).hexdigest()
        for (order, padron), group in sorted(scopes.items()):
            identity = separate_units, order, padron
            source = self.source_index.get((order, padron))
            if source and source[1] == len(group):
                fingerprint = source[0]
            else:
                digest = hashlib.sha256()
                for row in group:
                    payload = {key: value for key, value in row.items() if key != "_source_row"}
                    digest_row(digest, (row["_source_row"], payload))
                fingerprint = digest.hexdigest()
            signature = hashlib.sha256(canonical((rules, fingerprint))).hexdigest()
            saved = self.entries.get(identity) or self.previous.get(identity)
            if saved and saved[0] == signature:
                self.reused += int(identity not in self.entries)
                _, quantities, reconciled = saved
                originals = {row["_source_row"]: row for row in group}
                resolved = []
                for row_number, remaining, original in quantities:
                    row = originals[row_number]
                    resolved.append(
                        {
                            **row,
                            "Cantidad": remaining,
                            "_qty_original": original,
                            "_qty_neta": remaining,
                            "_fecha": erp.as_date(row["Fecha Movimiento"]),
                            "_ot": order,
                            "_padron": padron,
                            "_code": erp.upper_key(row.get("Codigo Producto")),
                        }
                    )
            else:
                self.rebuilt += 1
                resolved, reconciled = erp.salidas_netas_por_anulacion(
                    group, fleet, separate_units=separate_units
                )
                quantities = [
                    (row["_source_row"], row["_qty_neta"], row["_qty_original"]) for row in resolved
                ]
                saved = signature, quantities, reconciled
            self.entries[identity] = saved
            net.extend(resolved)
            cancellations.extend(reconciled)
        return net, cancellations

    def save(self):
        if not self.entries:
            return
        self.phases.call(
            "erp_reconciliation",
            {key: item[0] for key, item in self.entries.items()},
            self.snapshot,
        )
        self.phases.metrics["erp_reconciliation"].update(
            status="partial"
            if self.reused and self.rebuilt
            else "reused"
            if self.reused
            else "calculated",
            reason="order fingerprints",
            conserved=self.reused,
            rebuilt=self.rebuilt,
        )

    def snapshot(self):
        return self.entries
