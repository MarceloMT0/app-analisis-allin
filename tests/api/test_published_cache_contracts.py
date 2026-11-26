from types import SimpleNamespace
from uuid import uuid4

from allin_api.published_cache import cached_publication_read
from allin_api.routes import preventivos


def test_publication_cache_reuses_canonical_filters_and_never_reuses_a_stale_result(monkeypatch):
    batch = SimpleNamespace(id=uuid4())
    run = SimpleNamespace(id=uuid4())
    stale = uuid4()
    builds = []
    monkeypatch.setattr(preventivos, "_latest_batch", lambda session: batch)
    monkeypatch.setattr(preventivos, "_latest_calculation_run", lambda session, identity: run)

    @cached_publication_read
    def read(session, ranking, force_stale=False):
        builds.append((ranking, force_stale))
        return SimpleNamespace(
            calculation_id=stale if force_stale else run.id, values=[ranking["primary"]]
        )

    original = read(object(), {"primary": "A", "fallback": "B"})
    original.values.append("mutable caller value")
    same = read(object(), {"fallback": "B", "primary": "A"})
    assert same.values == ["A"]
    assert len(builds) == 1
    for _ in range(2):
        assert read(object(), {"primary": "A", "fallback": "B"}, True).calculation_id == stale
    assert [force for _, force in builds] == [False, True, True]


def test_publication_cache_evicts_the_oldest_inactive_filter(monkeypatch):
    batch = SimpleNamespace(id=uuid4())
    run = SimpleNamespace(id=uuid4())
    builds = []
    monkeypatch.setattr(preventivos, "_latest_batch", lambda session: batch)
    monkeypatch.setattr(preventivos, "_latest_calculation_run", lambda session, identity: run)

    @cached_publication_read
    def read(session, family):
        builds.append(family)
        return SimpleNamespace(calculation_id=run.id, family=family)

    for family in range(64):
        assert read(None, family).family == family
    assert read(None, 0).family == 0
    assert len(builds) == 64
    assert read(None, 64).family == 64
    assert read(None, 64).family == 64
    assert read(None, 0).family == 0
    assert len(builds) == 65
    assert read(None, 1).family == 1
    assert len(builds) == 66
    assert builds[-1] == 1
