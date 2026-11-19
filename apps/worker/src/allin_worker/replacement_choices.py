"""Persist choices for recipients with the same eligible replacement inputs."""

import hashlib

from allin_core.compatibility import normalized

from allin_worker.phase_cache import canonical


class ReplacementChoices:
    def __init__(self, phases):
        self.phases = phases
        self.previous = None
        self.rules = None
        self.entries = {}
        self.groups = {}
        self.shared = 0

    def group_key(self, key, candidates, policies):
        saved = self.groups.get(key)
        if saved is None:
            codes = {normalized(item.code) for item in candidates}
            rules = {code: policies.get(code) for code in codes}
            attributes = {
                condition["attribute"]
                for policy in rules.values()
                if policy is not None
                for rule in ("alternatives", "exclusions")
                for branch in policy.get(rule, [])
                for condition in branch
            }
            evidence = [
                (m.movement_date, m.work_order, m.padron, m.code, m.unit, m.description)
                for m in candidates
            ]
            saved = hashlib.sha256(canonical((rules, evidence))).hexdigest(), attributes
            self.groups[key] = saved
        return saved

    def get(self, key, local, fleet, profile, policies, select):
        if self.phases.force:
            return select()
        if key in self.entries:
            return self.entries[key][1]
        if self.previous is None:
            self.previous = self.phases.previous_payload("replacement_choices") or {}
            self.rules = hashlib.sha256(
                canonical(self.phases.rules("replacement_choices", ReplacementChoices.get))
            ).hexdigest()
        local_digest, local_fields = self.group_key(key, local, policies)
        fleet_digest, fleet_fields = self.group_key((None, *key[1:]), fleet, policies)
        fields = profile.get("fields", {})
        technical = {
            field: (fields[field].get("state"), fields[field].get("value_id"))
            for field in local_fields | fleet_fields
            if field in fields
        }
        signature = hashlib.sha256(
            canonical((self.rules, local_digest, fleet_digest, technical, bool(profile)))
        ).hexdigest()
        saved = self.previous.get(key)
        if saved is not None and saved[0] == signature:
            self.shared += 1
            result = saved[1]
        else:
            result = select()
        self.entries[key] = signature, result
        return result

    def snapshot(self):
        return self.entries

    def save(self):
        if not self.entries:
            return
        self.phases.call(
            "replacement_choices",
            {key: value[0] for key, value in self.entries.items()},
            self.snapshot,
        )
        self.phases.metrics["replacement_choices"].update(
            status="reused"
            if self.shared == len(self.entries)
            else "partial"
            if self.shared
            else "calculated",
            reason="matching candidates and destination profile",
            conserved=self.shared,
            rebuilt=len(self.entries) - self.shared,
        )
