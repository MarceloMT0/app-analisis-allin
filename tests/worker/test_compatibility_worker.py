from allin_persistence import compatibility as stored
from allin_worker import compatibility as worker
from sqlalchemy import event
from test_compatibility_api import db as db


def test_seed_oils_shares_the_catalog_across_proposals_and_saved_policies(db, monkeypatch):
    _, url, batch = db
    loads = []
    effective_catalog = stored.effective_catalog

    def observe(session, batch_id):
        loads.append(batch_id)
        return effective_catalog(session, batch_id)

    monkeypatch.setattr(stored, "effective_catalog", observe)
    monkeypatch.setattr(worker, "effective_catalog", observe)
    preview = worker.seed_oils(url)
    assert loads == [batch]
    loads.clear()
    result = worker.seed_oils(url, apply=True)
    assert result["proposals"] == preview["proposals"]
    assert sorted(result["applied"]) == ["OIL10", "OIL15"]
    assert loads == [batch]


def test_oil_review_batches_variant_reads_and_compatibility_reuses_policy_metadata(db, monkeypatch):
    factory, url, batch = db
    worker.seed_oils(url, apply=True)
    engine = factory.kw["bind"]
    monkeypatch.setattr(worker, "build_engine", lambda _: engine)
    variant_reads = []

    def count_variants(conn, cursor, statement, parameters, context, many):
        if statement.startswith("SELECT") and "FROM operation_component_variants" in statement:
            variant_reads.append(statement)

    event.listen(engine, "before_cursor_execute", count_variants)
    try:
        previews = worker.organize_seeded_oils(url)["proposals"]
    finally:
        event.remove(engine, "before_cursor_execute", count_variants)
    assert previews == [
        {"name": "ACEITE 15W40", "codes": ["OIL15"]},
        {"name": "ACEITE 10W40", "codes": ["OIL10"]},
    ]
    assert len(variant_reads) == 1

    prepared = []
    evaluation_metadata = worker.evaluation_metadata

    def measured(policy):
        prepared.append(policy["code"])
        return evaluation_metadata(policy)

    monkeypatch.setattr(worker, "evaluation_metadata", measured)
    calculated = worker.calculate_compatibility(url, batch)
    assert calculated.result_count == 14
    assert sorted(prepared) == ["OIL10", "OIL15"]
