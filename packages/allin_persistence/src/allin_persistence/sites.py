"""Prepared historical attribution and bounded site reads; never read ERP in HTTP."""

from collections import defaultdict
from decimal import Decimal
from itertools import batched
from time import perf_counter

from allin_core.sites import SITE_WAREHOUSES, VERSION, event_key, site_options
from sqlalchemy import (
    Date,
    Integer,
    String,
    cast,
    column,
    func,
    insert,
    literal,
    select,
    text,
    values,
)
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


def _liquid_sites_by_window(session, source, liquid_id, windows):
    from allin_persistence.liquid_models import LiquidOutputEvidence as Evidence

    site = Evidence.payload["site"].as_string()
    names = defaultdict(list)
    for chunk in batched(windows, 1000):
        bounds = (
            values(
                column("ordinal", Integer),
                column("padron", String),
                column("start_day", Date),
                column("end_day", Date),
            )
            .data(chunk)
            .cte("liquid_site_window_bounds")
        )
        query = (
            select(bounds.c.ordinal, site)
            .select_from(Evidence)
            .join(
                bounds,
                (Evidence.padron == bounds.c.padron)
                & Evidence.day.between(bounds.c.start_day, bounds.c.end_day),
            )
            .where(
                Evidence.calculation_run_id == source,
                Evidence.liquid_id == liquid_id,
                site.is_not(None),
            )
            .distinct()
        )
        for ordinal, name in session.execute(query):
            names[ordinal].append(name)
    return names


def select_liquid_windows(session, run_id, source, liquid_id, rows, sites):
    """Select whole windows by participation; keep their original global comparisons."""
    if not sites:
        return rows
    require_sites(session, run_id, sites)
    windows = [
        (ordinal, row["padron"], row["window_start"], row["window_end"])
        for ordinal, row in enumerate(rows)
        if row["window_start"] and row["window_end"]
    ]
    names = _liquid_sites_by_window(session, source, liquid_id, windows)
    selected = set(sites)
    return [
        {**row, "sites": sorted(names[ordinal])}
        for ordinal, row in enumerate(rows)
        if selected.intersection(names.get(ordinal, ()))
    ]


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


_SITE_DOMAINS = ("historical", "repeated")


def _site_references(session, run_ids, products):
    if not run_ids:
        return {}
    references = CalculationProductReference
    return {
        (run_id, product): origin
        for run_id, product, origin in session.execute(
            select(
                references.calculation_run_id, references.product, references.source_run_id
            ).where(
                references.calculation_run_id.in_(run_ids),
                references.product.in_(products),
            )
        )
    }


def _site_markers(session, origins):
    if not origins:
        return {}
    return dict(
        session.execute(
            select(Published.calculation_run_id, Published.payload).where(
                Published.calculation_run_id.in_(origins),
                Published.kind == "sites-ready",
                Published.identity == "",
            )
        ).all()
    )


def _reuse_site_domains(session, run_id):
    current = _site_references(session, {run_id}, ("analysis", *_SITE_DOMAINS))
    source = current.get((run_id, "analysis"), run_id)
    domains = {domain: current.get((run_id, domain), run_id) for domain in _SITE_DOMAINS}
    previous = set(domains.values()) - {run_id}
    origin_refs = _site_references(
        session, previous, ("analysis", "historical_sites", "repeated_sites")
    )
    markers = _site_markers(session, previous | ({source} - {run_id}))
    remaining = {}
    for domain, origin in domains.items():
        if (
            origin == run_id
            or origin_refs.get((origin, "analysis"), origin) != source
            or markers.get(origin, {}).get("evidence_version") != PREPARATION_VERSION
        ):
            remaining[domain] = origin
            continue
        product = f"{domain}_sites"
        session.add(
            CalculationProductReference(
                calculation_run_id=run_id,
                product=product,
                source_run_id=origin_refs.get((origin, product), origin),
                signature=PREPARATION_VERSION,
            )
        )
    return source, markers.get(source, {}), remaining


def _copy_unchanged_evidence(session, run_id, domains, blocks, *, postgres):
    if not blocks or not domains or not postgres:
        return {}
    previous = blocks["analysis_origin"]
    if _site_metadata(session, previous).get("evidence_version") != PREPARATION_VERSION:
        return {}
    return {
        domain: _copy_site_evidence(
            session, run_id, previous, domain, destination, blocks["padrones"]
        )
        for domain, destination in domains.items()
    }


def _site_evidence_index(session, run_id, source, movements, index, *, needs_evidence):
    if index is not None:
        return index
    index = defaultdict(set)
    if source == run_id and movements:
        rows = session.execute(
            select(Movement.id, *MOVEMENT_KEY).where(Movement.calculation_run_id == source)
        )
        write_attributions(
            session,
            source,
            rows,
            {movement_key(movement): movement.site_slices for movement in movements},
            index,
        )
    elif needs_evidence:
        rows = session.execute(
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
        )
        for day, order, padron, code, component, system, site in rows:
            index[evidence_key(day, order, padron, code, component, system)].add(site)
    return index


def _event_sites(index, day, ot, padron, codes, component, system):
    return sorted(
        {
            site
            for code in codes
            for order in ot.split(" | ")
            for site in index.get(
                (str(day), order, padron, code, component.strip().upper(), system.strip().upper()),
                (),
            )
        }
    )


class _SiteEvidenceWriter:
    def __init__(self, session, run_id, *, postgres):
        self.session = session
        self.run_id = run_id
        self.postgres = postgres
        self.batch_size = 8_000 if postgres else ATTRIBUTION_BATCH
        self.memberships = []
        self.evidence = []
        self.count = 0
        self.write_ms = 0.0

    def flush(self):
        if not self.evidence:
            return
        started = perf_counter()
        if self.postgres:
            copy_table_rows(
                self.session,
                Published.__table__,
                ("calculation_run_id", "kind", "identity", "payload"),
                self.evidence,
            )
            if self.memberships:
                copy_table_rows(
                    self.session,
                    Membership.__table__,
                    ("calculation_run_id", "domain", "identity", "site"),
                    self.memberships,
                )
        else:
            if self.memberships:
                self.session.execute(insert(Membership), self.memberships)
            self.session.execute(insert(Published), self.evidence)
        self.evidence.clear()
        self.memberships.clear()
        self.write_ms += (perf_counter() - started) * 1000

    def save(self, domain, identity, payload):
        self.count += 1
        for site in payload["sites"]:
            self.memberships.append(
                dict(
                    calculation_run_id=self.run_id, domain=domain, identity=str(identity), site=site
                )
            )
        self.evidence.append(
            dict(
                calculation_run_id=self.run_id,
                kind="site-evidence",
                identity=f"{domain}|{identity}",
                payload=payload,
            )
        )
        if len(self.evidence) >= self.batch_size:
            self.flush()


def _remaining_site_rows(session, run_id, domain, destination, copied, model, *columns):
    if destination is None:
        return ()
    query = select(model.id, model.padron, model.component, model.system, *columns).where(
        model.calculation_run_id == destination
    )
    if copied:
        query = query.outerjoin(
            Published,
            (Published.calculation_run_id == run_id)
            & (Published.kind == "site-evidence")
            & (Published.identity == literal(f"{domain}|") + cast(model.id, String)),
        ).where(Published.identity.is_(None))
    return session.execute(query.execution_options(yield_per=1000))


def _write_repeated_sites(writer, index, destination, copied):
    rows = _remaining_site_rows(
        writer.session, writer.run_id, "repeated", destination, copied, Repeated, Repeated.events
    )
    for row in rows:
        events = [
            {
                **entry,
                "sites": _event_sites(
                    index,
                    entry["date"],
                    entry["work_order"],
                    row.padron,
                    entry["codes"],
                    row.component,
                    row.system,
                ),
            }
            for entry in row.events
        ]
        writer.save(
            "repeated",
            row.id,
            dict(
                sites=sorted({site for entry in events for site in entry["sites"]}), events=events
            ),
        )


def _write_historical_sites(writer, index, destination, copied):
    rows = _remaining_site_rows(
        writer.session,
        writer.run_id,
        "historical",
        destination,
        copied,
        Interval,
        Interval.start_date,
        Interval.end_date,
        Interval.evidence,
    )
    for row in rows:
        evidence = row.evidence
        start = _event_sites(
            index,
            row.start_date,
            evidence.get("start_work_order", ""),
            row.padron,
            evidence.get("start_codes", []),
            row.component,
            row.system,
        )
        end = _event_sites(
            index,
            row.end_date,
            evidence.get("end_work_order", ""),
            row.padron,
            evidence.get("end_codes", []),
            row.component,
            row.system,
        )
        writer.save(
            "historical",
            row.id,
            dict(sites=sorted(set(start + end)), start_sites=start, end_sites=end),
        )


def prepare_sites(session, run, movements=(), *, index=None, copied_blocks=None):
    """Caller owns transaction. Reused source products remain immutable."""
    session.flush()
    source, source_sites, domains = _reuse_site_domains(session, run.id)
    postgres = session.get_bind().dialect.name == "postgresql"
    matched_started = perf_counter()
    copied = _copy_unchanged_evidence(session, run.id, domains, copied_blocks, postgres=postgres)
    matched_ms = (perf_counter() - matched_started) * 1000

    inherited_sites = source_sites.get("version") == VERSION
    index = _site_evidence_index(
        session,
        run.id,
        source,
        movements,
        index,
        needs_evidence=bool(domains) or not inherited_sites,
    )

    evidence_started = perf_counter()
    writer = _SiteEvidenceWriter(session, run.id, postgres=postgres)
    _write_repeated_sites(writer, index, domains.get("repeated"), copied.get("repeated"))
    _write_historical_sites(writer, index, domains.get("historical"), copied.get("historical"))
    writer.flush()
    prepare_ms = (perf_counter() - evidence_started) * 1000 - writer.write_ms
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
                    if inherited_sites
                    else site_options(site for values in index.values() for site in values)
                ),
                warehouse_sites=SITE_WAREHOUSES,
            ),
        )
    )
    reused_domains = len(_SITE_DOMAINS) - len(domains)
    return {
        "rebuilt_evidence": writer.count,
        "copied_evidence": copied,
        "match_and_copy_evidence_ms": matched_ms,
        "prepare_evidence_ms": prepare_ms,
        "write_evidence_ms": writer.write_ms,
        "reused_domains": reused_domains,
        "status": "reused"
        if reused_domains == len(_SITE_DOMAINS)
        else "partial"
        if reused_domains or any(copied.values())
        else "calculated",
        "reason": "movement origin and observation identities",
    }
