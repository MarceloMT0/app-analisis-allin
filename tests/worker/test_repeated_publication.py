from dataclasses import replace
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from allin_core.repeated_outputs import OutputQuotaPolicy, build_repeated_output_cases
from allin_persistence.models import DerivedRepeatedOutputCase
from allin_worker.calculate_preventivos import _repeated_case_row
from allin_worker.repeated_publication import calculate_repeated_blocks, publish_repeated_blocks
from sqlalchemy import select
from test_analysis_artifacts import _movement
from test_phase_cache import _new_cache
from test_phase_cache import db as db


def _out(padron, day, component="FILTRO", quantity=1, *, family="FAMILIA A"):
    when = date(2026, 9, 1) + timedelta(days=day)
    return replace(
        _movement(),
        movement_date=when,
        movement_month=when.strftime("%Y-%m"),
        work_order=f"OT-{padron}-{day}",
        padron=padron,
        family=family,
        component=component,
        quantity=quantity,
        odometer_km=10_000 + day * 70,
        unit="GL" if component == "ACEITE MOTOR" else "UN",
    )


def _cases_input():
    ordinary = [_out(padron, day) for padron in ("100", "200") for day in (0, 10)]
    liquid = [_out(f"B{index:02d}", index - 20, "ACEITE MOTOR", 5) for index in range(10)] + [
        _out("100", 10, "ACEITE MOTOR", 9)
    ]
    policies = [
        OutputQuotaPolicy("  aceite motor ", "FAMILIA A", "liquid", "GL", None, 15000),
        OutputQuotaPolicy("FILTRO", "OTHER FAMILY", "installed_units", "UN", 5, 10000),
    ]
    return ordinary + liquid, policies


def _phases(*, dialect="postgresql", force=False):
    return SimpleNamespace(
        force=force,
        rules=lambda *_: "rules",
        session=SimpleNamespace(
            get_bind=lambda: SimpleNamespace(dialect=SimpleNamespace(name=dialect))
        ),
    )


def _build(phases, rows, keys, policies, *, dependencies=("policies",), previous=None):
    return calculate_repeated_blocks(
        phases, rows, keys, policies, dependencies, _repeated_case_row, previous=previous
    )


def test_repeated_partial_keeps_ordinary_origin_and_recalculates_liquids_with_all_evidence():
    rows, policies = _cases_input()
    keys = {"100": "unchanged", "200": "revised", **{f"B{i:02d}": "same" for i in range(10)}}
    previous_keys = {**keys, "200": "before"}
    phases = _phases(force=True)
    full = _build(phases, rows, keys, policies)
    origin = object()
    previous = (origin, {"signature": full.signature, "blocks": previous_keys})
    partial = _build(_phases(), rows, keys, policies, previous=previous)

    assert partial.previous is origin
    assert partial.kept == keys.keys() - {"200"}
    assert partial.liquids == {"ACEITE MOTOR"}
    assert partial.cases == [
        case for case in full.cases if case.padron == "200" or case.component == "ACEITE MOTOR"
    ]
    assert {case.component for case in full.cases} == {"FILTRO", "ACEITE MOTOR"}
    oil = [
        case for case in partial.cases if case.component == "ACEITE MOTOR" and case.padron == "100"
    ]
    assert any(case.median_sample_count == 10 for case in oil)


@pytest.mark.parametrize("state", ["forced", "sqlite", "no-blocks", "new-dependencies"])
def test_repeated_uses_previous_blocks_only_for_compatible_partial_postgres(state):
    rows, policies = _cases_input()
    expected = build_repeated_output_cases(rows, policies)
    keys = {"100": "same", "200": "same"}
    original = _build(_phases(force=True), rows, keys, policies)
    previous = (object(), {"signature": original.signature, "blocks": keys})
    phases = _phases(
        dialect="sqlite" if state == "sqlite" else "postgresql", force=state == "forced"
    )
    current = _build(
        phases,
        rows,
        {} if state == "no-blocks" else keys,
        policies,
        dependencies=("updated",) if state == "new-dependencies" else ("policies",),
        previous=previous,
    )

    assert current.cases == expected
    assert current.kept == set()
    assert current.previous is (previous[0] if state == "new-dependencies" else None)


def test_repeated_sqlite_persists_every_case_in_chunks_and_preserves_output_order(db):
    factory, batch_id = db
    engine = factory.kw["bind"]
    model = DerivedRepeatedOutputCase
    model.__table__.create(engine)
    rows = [_out(str(padron), day) for padron in range(100, 105) for day in (0, 10)]
    with factory.begin() as session:
        phases = _new_cache(session, batch_id)
        try:
            output = _build(phases, rows, {}, [])
            assert len(output.cases) == 5
            result = publish_repeated_blocks(session, phases.run, output, _repeated_case_row, 2)
            published = list(
                session.scalars(
                    select(model)
                    .where(model.calculation_run_id == phases.run.id)
                    .order_by(model.id)
                )
            )
            assert [case.case_key for case in published] == [case.case_key for case in output.cases]
            assert result == {"rows": 5, "rows_copied": 0, "vehicles_reused": 0}
        finally:
            phases.close()
