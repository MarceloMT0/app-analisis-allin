"""Revisions change atomically with ORM operations, never with unrelated audit reads."""

from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Session

from allin_persistence.performance_models import DomainRevision

DOMAINS = {
    "operation_alert_settings": ("alert_policy",),
    "operation_component_interventions": ("maintenance",),
    "operation_component_campaigns": ("campaigns",),
    "operation_component_minimum_settings": ("minimum_quantity",),
    "operation_component_minimum_quantities": ("minimum_quantity",),
    "operation_component_classifications": ("catalog", "classification"),
    "operation_component_frequencies": ("frequency",),
    "operation_component_code_states": ("catalog",),
    "operation_component_workspace": ("frequency", "compatibility", "keywords", "consumption"),
    "operation_compatibility_subjects": ("catalog", "compatibility"),
    "operation_compatibility_policies": ("frequency", "compatibility"),
    "operation_component_variants": ("frequency", "compatibility", "keywords"),
    "operation_variant_keywords": ("keywords",),
    "operation_vehicle_technical_corrections": ("technical",),
    "technical_values": ("technical",),
    "technical_aliases": ("technical",),
    "operation_independent_component_policies": ("frequency",),
    "operation_plan_sequence_intervals": ("plan",),
    "operation_plan_code_substitutions": ("plan",),
    "operation_component_plan_settings": ("catalog", "plan"),
    "operation_maintenance_records": ("maintenance",),
    "operation_maintenance_execution_items": ("maintenance",),
    "operation_alert_actions": ("alerts",),
    "operation_repeated_output_quota_policies": ("consumption",),
}


def revision_key(session, domains=("catalog", "frequency")):
    rows = dict(session.execute(select(DomainRevision.domain, DomainRevision.version)).all())
    return tuple((domain, rows.get(domain, 0)) for domain in domains)


def changed_domains(row, is_new):
    name = row.__table__.name
    if name == "operation_compatibility_subjects" and not is_new:
        state = inspect(row)
        domains = list(DOMAINS[name])
        if any(state.attrs[key].history.has_changes() for key in ("component", "system")):
            domains.append("classification")
        return domains
    if name == "operation_component_workspace":
        groups = {
            "tracking": ("ficha_tracking",),
            "frequency": (
                "default_frequency_km",
                "variant_frequencies",
                "code_frequencies",
                "frequency_exceptions",
                "family_frequencies",
            ),
            "compatibility": ("default_alternatives",),
            "keywords": ("keywords", "dismissed_codes"),
            "consumption": ("consumption_policy",),
        }
        state = inspect(row)
        if is_new:
            if row.ficha_tracking is None:
                return DOMAINS[name]
            return [
                domain
                for domain, columns in groups.items()
                if any(getattr(row, column) not in (None, [], {}) for column in columns)
            ]
        return [
            domain
            for domain, columns in groups.items()
            if any(state.attrs[column].history.has_changes() for column in columns)
        ]
    return DOMAINS.get(name, ())


def _bump_domain_versions(connection, domains):
    if connection.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif connection.dialect.name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        raise RuntimeError("Unsupported revision database")
    upsert = insert(DomainRevision).values([{"domain": domain, "version": 1} for domain in domains])
    connection.execute(
        upsert.on_conflict_do_update(
            index_elements=[DomainRevision.domain], set_={"version": DomainRevision.version + 1}
        )
    )


@event.listens_for(Session, "before_flush")
def revise_operations(session, flush_context, instances):
    # Session.new/dirty/deleted each materialize an IdentitySet. Snapshot once:
    # checking session.new for every derived row made large publications quadratic.
    new, dirty, deleted = session.new, session.dirty, session.deleted
    # Acquire overlapping revision row locks in the same order across transactions.
    domains = sorted(
        {
            domain
            for row in new.union(dirty).union(deleted)
            if row.__table__.name in DOMAINS
            if row in new or row in deleted or session.is_modified(row)
            for domain in changed_domains(row, row in new or row in deleted)
        }
    )
    if domains:
        _bump_domain_versions(session.connection(), domains)
