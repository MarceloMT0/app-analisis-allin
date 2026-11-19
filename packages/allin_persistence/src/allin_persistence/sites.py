"""Prepared historical attribution and bounded site reads; never read ERP in HTTP."""

from collections import defaultdict
from decimal import Decimal
from time import perf_counter

from allin_core.sites import SITE_WAREHOUSES, VERSION, event_key, site_options
from sqlalchemy import String, cast, func, insert, literal, select, text
from sqlalchemy.orm import aliased

from allin_persistence.bulk_publication import copy_table_rows
from allin_persistence.models import (
    DerivedAnalysisMovement as Movement,
)
from allin_persistence.models import (
    DerivedAnalysisSite as Attribution,
)
from allin_persistence.models import (
    DerivedHistoricalLifeInterval as Interval,
)
from allin_persistence.models import (
    DerivedRepeatedOutputCase as Repeated,
)
from allin_persistence.models import (
    DerivedSiteMembership as Membership,
)
from allin_persistence.performance_models import CalculationProductReference
from allin_persistence.performance_models import PublishedQueryData as Published
from allin_persistence.products import product_run_id

PREPARATION_VERSION = "site-evidence-v2"


def _site_metadata(session, run_id):
    row = session.get(Published, (run_id, "sites-ready", ""))
    return row.payload if row else dict(sites=[], sites_available=False)


def publication_sites(session, run_id):
    return {
        key: value
        for key, value in _site_metadata(session, run_id).items()
        if key != "evidence_version"
    }


def require_sites(session, run_id, sites):
    if sites and not publication_sites(session, run_id).get("sites_available"):
        from fastapi import HTTPException

        raise HTTPException(
            409, "Sede no disponible en esta publicación. Actualiza los datos explícitamente."
        )


def movement_model(session, run_id, sites=None):
    """One result per parent, even for OR across several sites. No duplicated costs."""
    if not sites:
        return Movement
    require_sites(session, run_id, sites)
    grouped = (
        select(
            Attribution.movement_id,
            func.sum(Attribution.quantity).label("quantity"),
            func.sum(Attribution.movement_count).label("movement_count"),
            func.sum(Attribution.estimated_cost).label("estimated_cost"),
        )
        .where(
            Attribution.calculation_run_id == product_run_id(session, run_id, "analysis"),
            Attribution.site.in_(sites),
        )
        .group_by(Attribution.movement_id)
        .subquery()
    )
    columns = [
        grouped.c[c.name].label(c.name)
        if c.name in ("quantity", "movement_count", "estimated_cost")
        else c
        for c in Movement.__table__.columns
    ]
    query = select(*columns).join(grouped, Movement.id == grouped.c.movement_id).subquery()
    return aliased(Movement, query, adapt_on_names=True)


def participation(session, run_id, domain, identity, sites):
    require_sites(session, run_id, sites)
    return cast(identity, String).in_(
        select(Membership.identity).where(
            Membership.calculation_run_id == product_run_id(session, run_id, f"{domain}_sites"),
            Membership.domain == domain,
            Membership.site.in_(sites),
        )
    )


def evidence_map(session, run_id, domain, identities):
    keys = [f"{domain}|{i}" for i in identities]
    if not keys:
        return {}
    return {
        row.identity.split("|", 1)[1]: row.payload
        for row in session.scalars(
            select(Published).where(
                Published.calculation_run_id == product_run_id(session, run_id, f"{domain}_sites"),
                Published.kind == "site-evidence",
                Published.identity.in_(keys),
            )
        )
    }


def output_sites(session, identities):
    result = defaultdict(list)
    if identities:
        for mid, site in session.execute(
            select(Attribution.movement_id, Attribution.site)
            .where(Attribution.movement_id.in_(identities))
            .order_by(Attribution.site)
        ):
            result[mid].append(site)
    return result


def select_liquid_windows(session, run_id, source, liquid_id, rows, sites):
    """Select whole windows by participation; keep their original global comparisons."""
    if not sites:
        return rows
    require_sites(session, run_id, sites)
    from allin_persistence.liquid_models import LiquidOutputEvidence as Evidence

    starts = [r["window_start"] for r in rows if r["window_start"]]
    ends = [r["window_end"] for r in rows if r["window_end"]]
    if not starts or not ends:
        return []
    by_bus = defaultdict(list)
    for padron, day, site in session.execute(
        select(
            Evidence.padron,
            Evidence.day,
            Evidence.payload["site"].as_string(),
        ).where(
            Evidence.calculation_run_id == source,
            Evidence.liquid_id == liquid_id,
            Evidence.day.between(min(starts), max(ends)),
            Evidence.padron.in_([r["padron"] for r in rows]),
        )
    ):
        by_bus[padron].append((day, site))
    result = []
    for row in rows:
        if not row["window_start"]:
            continue
        names = sorted(
            {
                s
                for day, s in by_bus[row["padron"]]
                if row["window_start"] <= day <= row["window_end"] and s is not None
            }
        )
        if set(names).intersection(sites):
            result.append({**row, "sites": names})
    return result


ATTRIBUTION_BATCH = 1000
MOVEMENT_KEY = (
    Movement.movement_date,
    Movement.work_order,
    Movement.padron,
    Movement.code,
    Movement.description,
    Movement.component,
    Movement.system,
)


def movement_key(row):
    return (
        *event_key(row.movement_date, row.work_order, row.padron, row.code, row.description),
        row.component,
        row.system,
    )


def evidence_key(day, order, padron, code, component, system):
    return str(day), order, padron, code, component.strip().upper(), system.strip().upper()


def write_attributions(session, source, rows, slices, index):
    records = []
    count = 0
    for row in rows:
        for part in slices.pop(movement_key(row)):
            index[
                evidence_key(
                    row.movement_date,
                    row.work_order,
                    row.padron,
                    row.code,
                    row.component,
                    row.system,
                )
            ].add(part["site"])
            records.append(
                dict(
                    calculation_run_id=source,
                    movement_id=row.id,
                    site=part["site"],
                    quantity=Decimal(part["quantity"]),
                    movement_count=part["movement_count"],
                    estimated_cost=(
                        Decimal(part["estimated_cost"])
                        if part["estimated_cost"] is not None
                        else None
                    ),
                    source_rows=part["source_rows"],
                )
            )
            count += 1
            if len(records) == ATTRIBUTION_BATCH:
                session.execute(insert(Attribution), records)
                records.clear()
    if slices:
        raise ValueError("No se pudieron asociar todas las sedes de los movimientos.")
    if records:
        session.execute(insert(Attribution), records)
    return count


def insert_movements_with_sites(session, source, records, movements, index):
    slices = {movement_key(m): m.site_slices for m in movements}
    if len(slices) != len(movements):
        raise ValueError("La clave de movimiento de Análisis no es única.")
    started = perf_counter()
    rows = session.execute(insert(Movement).returning(Movement.id, *MOVEMENT_KEY), records).all()
    attributed = perf_counter()
    count = write_attributions(session, source, rows, slices, index)
    return count, (attributed - started) * 1000, (perf_counter() - attributed) * 1000


def copy_new_movements(session, run, assigned, serialize, index):
    """Write changed movements with their reserved IDs before their attributions."""
    if not assigned:
        return 0, 0, 0
    movement_table, site_table = Movement.__table__, Attribution.__table__
    movement_columns = tuple(column.name for column in movement_table.c)
    site_columns = tuple(column.name for column in site_table.c if column.name != "id")

    def movements():
        for identity, movement in assigned:
            yield {**serialize(movement, run.id, run.batch_id), "id": identity}

    def sites():
        for identity, movement in assigned:
            key = evidence_key(
                movement.movement_date,
                movement.work_order,
                movement.padron,
                movement.code,
                movement.component,
                movement.system,
            )
            for part in movement.site_slices:
                index[key].add(part["site"])
                yield {
                    **part,
                    "calculation_run_id": run.id,
                    "movement_id": identity,
                }

    started = perf_counter()
    copy_table_rows(session, movement_table, movement_columns, movements())
    attributed = perf_counter()
    count = copy_table_rows(session, site_table, site_columns, sites())
    return count, (attributed - started) * 1000, (perf_counter() - attributed) * 1000


def reserve_movement_ids(session, count):
    return session.scalars(
        text("""
            SELECT nextval((
                SELECT pg_get_serial_sequence('derived_analysis_movements', 'id')
            )::regclass)
            FROM generate_series(1, :count)
        """),
        {"count": count},
    ).all()


def copy_movement_blocks(session, origin, run, assignments, index):
    """Copy verified whole vehicles with new identifiers and remap their attributions."""
    if not assignments:
        return 0
    table = Movement.__table__
    columns = [c.name for c in table.c if c.name not in {"id", "calculation_run_id", "batch_id"}]
    names = ", ".join(columns)
    selected = ", ".join(f"old.{name}" for name in columns)
    padrones, ordinals, new_ids = zip(*assignments, strict=True)
    rows = session.execute(
        text(f"""
            WITH ranked AS (
                SELECT id, padron, row_number() OVER (PARTITION BY padron ORDER BY id) AS ordinal
                FROM derived_analysis_movements
                WHERE calculation_run_id = :origin AND padron = ANY(:padrones)
            ),
            assigned AS (
                SELECT * FROM unnest(
                    CAST(:assigned_padrones AS text[]), CAST(:ordinals AS bigint[]),
                    CAST(:new_ids AS bigint[])
                ) AS a(padron, ordinal, new_id)
            ),
            mapped AS (
                SELECT ranked.id AS old_id, a.new_id
                FROM ranked JOIN assigned a USING (padron, ordinal)
            ),
            movements AS (
                INSERT INTO derived_analysis_movements (id, calculation_run_id, batch_id, {names})
                SELECT mapped.new_id, :run, :batch, {selected}
                FROM mapped JOIN derived_analysis_movements old ON old.id = mapped.old_id
                WHERE old.calculation_run_id = :origin
                RETURNING id, movement_date, work_order, padron, code, component, system
            ),
            sites AS (
                INSERT INTO derived_analysis_sites (
                    calculation_run_id, movement_id, site, quantity, movement_count,
                    estimated_cost, source_rows
                )
                SELECT :run, m.id, a.site, a.quantity, a.movement_count,
                       a.estimated_cost, a.source_rows
                FROM movements m JOIN mapped ON mapped.new_id = m.id
                JOIN derived_analysis_sites a ON a.movement_id = mapped.old_id
                WHERE a.calculation_run_id = :origin
                RETURNING movement_id, site
            )
            SELECT m.id, m.movement_date, m.work_order, m.padron, m.code, m.component, m.system,
                   sites.site
            FROM movements m LEFT JOIN sites ON sites.movement_id = m.id
        """),
        {
            "origin": origin,
            "run": run.id,
            "batch": run.batch_id,
            "padrones": sorted(set(padrones)),
            "assigned_padrones": list(padrones),
            "ordinals": list(ordinals),
            "new_ids": list(new_ids),
        },
    )
    seen = set()
    attributions = 0
    for movement_id, day, order, padron, code, component, system, site in rows:
        seen.add(movement_id)
        if site is not None:
            index[evidence_key(day, order, padron, code, component, system)].add(site)
            attributions += 1
    if len(seen) != len(assignments):
        raise ValueError("El origen de Análisis no contiene todos los movimientos esperados.")
    return attributions


def _copy_site_evidence(session, run_id, previous, domain, destination, padrones):
    model, fields = {
        "repeated": (Repeated, ("case_key", "events")),
        "historical": (Interval, ("start_date", "end_date", "evidence")),
    }[domain]
    table = model.__tablename__
    equality = " AND ".join(
        f"old.{field} = new.{field}" for field in ("padron", "component", "system", *fields)
    )
    # The freshly inserted target has no planner statistics yet. Hash/merge joins
    # bound the work by the selected products even on the first publication.
    planner = session.scalar(text("SELECT current_setting('enable_nestloop')"))
    session.execute(text("SET LOCAL enable_nestloop = off"))
    count = session.scalar(
        text(
            f"""
            WITH copied AS (
                INSERT INTO {Published.__tablename__}
                    (calculation_run_id, kind, identity, payload)
                SELECT DISTINCT ON (new.id)
                    :run, 'site-evidence', :prefix || new.id, evidence.payload
                FROM {table} AS new
                JOIN {table} AS old ON {equality}
                JOIN {Published.__tablename__} AS evidence
                  ON evidence.calculation_run_id = :old_site
                 AND evidence.kind = 'site-evidence'
                 AND evidence.identity = :prefix || old.id
                WHERE new.calculation_run_id = :destination
                  AND old.calculation_run_id = :old
                  AND new.padron = ANY(:padrones)
                  AND old.padron = ANY(:padrones)
                ORDER BY new.id, old.id
                RETURNING identity, payload
            ), membership AS (
                INSERT INTO {Membership.__tablename__}
                    (calculation_run_id, domain, identity, site)
                SELECT :run, :domain, split_part(identity, '|', 2), site
                FROM copied, jsonb_array_elements_text(payload->'sites') AS site
            )
            SELECT count(*) FROM copied
            """
        ),
        dict(
            run=run_id,
            destination=destination,
            old=product_run_id(session, previous, domain),
            old_site=product_run_id(session, previous, f"{domain}_sites"),
            domain=domain,
            prefix=f"{domain}|",
            padrones=sorted(padrones),
        ),
    )
    session.execute(text("SELECT set_config('enable_nestloop', :value, true)"), {"value": planner})
    return count


def prepare_sites(session, run, movements=(), *, index=None, copied_blocks=None):
    """Caller owns transaction. Reused source products remain immutable."""
    session.flush()
    source = product_run_id(session, run.id, "analysis")
    source_sites = publication_sites(session, source) if source != run.id else {}
    site_domains = {}
    for domain in ("historical", "repeated"):
        origin = product_run_id(session, run.id, domain)
        site_domains[domain] = origin
        if (
            origin == run.id
            or product_run_id(session, origin, "analysis") != source
            or _site_metadata(session, origin).get("evidence_version") != PREPARATION_VERSION
        ):
            continue
        session.add(
            CalculationProductReference(
                calculation_run_id=run.id,
                product=f"{domain}_sites",
                source_run_id=product_run_id(session, origin, f"{domain}_sites"),
                signature=PREPARATION_VERSION,
            )
        )
        del site_domains[domain]

    matched_started = perf_counter()
    copied = {}
    if copied_blocks and site_domains and session.get_bind().dialect.name == "postgresql":
        previous = copied_blocks["analysis_origin"]
        if _site_metadata(session, previous).get("evidence_version") == PREPARATION_VERSION:
            for domain, destination in site_domains.items():
                copied[domain] = _copy_site_evidence(
                    session, run.id, previous, domain, destination, copied_blocks["padrones"]
                )

    matched_ms = (perf_counter() - matched_started) * 1000
    if index is None:
        index = defaultdict(set)
        if source == run.id and movements:
            rows = session.execute(
                select(Movement.id, *MOVEMENT_KEY).where(Movement.calculation_run_id == source)
            )
            write_attributions(
                session,
                source,
                rows,
                {movement_key(m): m.site_slices for m in movements},
                index,
            )
        elif site_domains or source_sites.get("version") != VERSION:
            for day, order, padron, code, component, system, site in session.execute(
                select(
                    Movement.movement_date,
                    Movement.work_order,
                    Movement.padron,
                    Movement.code,
                    Movement.component,
                    Movement.system,
                    Attribution.site,
                )
                .join(Attribution, Attribution.movement_id == Movement.id)
                .where(Attribution.calculation_run_id == source)
                .distinct()
                .execution_options(yield_per=5000)
            ):
                index[evidence_key(day, order, padron, code, component, system)].add(site)

    def event_sites(day, ot, padron, codes, component, system):
        return sorted(
            {
                s
                for code in codes
                for order in ot.split(" | ")
                for s in index.get(
                    (
                        str(day),
                        order,
                        padron,
                        code,
                        component.strip().upper(),
                        system.strip().upper(),
                    ),
                    (),
                )
            }
        )

    evidence_started = perf_counter()
    published_columns = ("calculation_run_id", "kind", "identity", "payload")
    membership_columns = ("calculation_run_id", "domain", "identity", "site")
    postgres = session.get_bind().dialect.name == "postgresql"
    batch_size = 8_000 if postgres else ATTRIBUTION_BATCH
    memberships = []
    evidence = []
    count = 0
    write_ms = 0.0

    def flush_evidence():
        nonlocal write_ms
        started = perf_counter()
        if evidence:
            if postgres:
                copy_table_rows(session, Published.__table__, published_columns, evidence)
                if memberships:
                    copy_table_rows(session, Membership.__table__, membership_columns, memberships)
            else:
                if memberships:
                    session.execute(insert(Membership), memberships)
                session.execute(insert(Published), evidence)
            evidence.clear()
            memberships.clear()
            write_ms += (perf_counter() - started) * 1000

    def save(domain, identity, payload):
        nonlocal count
        count += 1
        for site in payload["sites"]:
            memberships.append(
                dict(calculation_run_id=run.id, domain=domain, identity=str(identity), site=site)
            )
        evidence.append(
            dict(
                calculation_run_id=run.id,
                kind="site-evidence",
                identity=f"{domain}|{identity}",
                payload=payload,
            )
        )

        if len(evidence) >= batch_size:
            flush_evidence()

    def remaining(domain, model, *columns):
        if domain not in site_domains:
            return ()
        query = select(model.id, model.padron, model.component, model.system, *columns).where(
            model.calculation_run_id == site_domains[domain]
        )
        if copied.get(domain):
            query = query.outerjoin(
                Published,
                (Published.calculation_run_id == run.id)
                & (Published.kind == "site-evidence")
                & (Published.identity == literal(f"{domain}|") + cast(model.id, String)),
            ).where(Published.identity.is_(None))
        return session.execute(query.execution_options(yield_per=1000))

    for row in remaining("repeated", Repeated, Repeated.events):
        events = [
            {
                **e,
                "sites": event_sites(
                    e["date"], e["work_order"], row.padron, e["codes"], row.component, row.system
                ),
            }
            for e in row.events
        ]
        save(
            "repeated",
            row.id,
            dict(sites=sorted({s for e in events for s in e["sites"]}), events=events),
        )
    for row in remaining(
        "historical", Interval, Interval.start_date, Interval.end_date, Interval.evidence
    ):
        e = row.evidence
        start = event_sites(
            row.start_date,
            e.get("start_work_order", ""),
            row.padron,
            e.get("start_codes", []),
            row.component,
            row.system,
        )
        end = event_sites(
            row.end_date,
            e.get("end_work_order", ""),
            row.padron,
            e.get("end_codes", []),
            row.component,
            row.system,
        )
        save(
            "historical",
            row.id,
            dict(sites=sorted(set(start + end)), start_sites=start, end_sites=end),
        )
    flush_evidence()
    prepare_ms = (perf_counter() - evidence_started) * 1000 - write_ms
    session.add(
        Published(
            calculation_run_id=run.id,
            kind="sites-ready",
            identity="",
            payload=dict(
                version=VERSION,
                evidence_version=PREPARATION_VERSION,
                sites_available=True,
                sites=(
                    source_sites["sites"]
                    if source_sites.get("version") == VERSION
                    else site_options(s for values in index.values() for s in values)
                ),
                warehouse_sites=SITE_WAREHOUSES,
            ),
        )
    )
    reused_domains = 2 - len(site_domains)
    return {
        "rebuilt_evidence": count,
        "copied_evidence": copied,
        "match_and_copy_evidence_ms": matched_ms,
        "prepare_evidence_ms": prepare_ms,
        "write_evidence_ms": write_ms,
        "reused_domains": reused_domains,
        "status": "reused"
        if reused_domains == 2
        else "partial"
        if reused_domains or any(copied.values())
        else "calculated",
        "reason": "movement origin and observation identities",
    }
