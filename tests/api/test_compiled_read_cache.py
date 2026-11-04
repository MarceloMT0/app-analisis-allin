from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from allin_api.compiled_read_cache import CompiledReadCache
from test_compatibility_api import db as db
from test_compatibility_api import request


def test_shared_build_failure_retry_revision_and_eviction():
    cache = CompiledReadCache(capacity=2)
    started, release = Event(), Event()
    calls = []

    def build():
        calls.append(1)
        started.set()
        assert release.wait(5)
        return (1,)

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(cache.get, ("batch", 1), build) for _ in range(4)]
        assert started.wait(5)
        release.set()
        assert [f.result() for f in futures] == [(1,)] * 4
    assert len(calls) == 1
    assert not cache.builds
    assert cache.get(("batch", 2), lambda: (2,)) == (2,)
    assert cache.get(("new-batch", 1), lambda: (3,)) == (3,)
    assert len(cache.values) == 2

    def fail():
        raise ValueError("incomplete")

    with pytest.raises(ValueError, match="incomplete"):
        cache.get("failed", fail)
    assert "failed" not in cache.values
    assert not cache.builds
    assert cache.get("failed", lambda: (4,)) == (4,)


def test_code_detail_reuses_snapshot_and_preserves_equivalent_provenance(db, monkeypatch):
    import allin_api.routes.components as components

    response = request(
        "POST",
        "/preventivos/componentes/OIL15/correccion",
        json={
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "equivalent_codes": ["ALT"],
            "reason": "Shared classification",
            "recalculate": False,
        },
    )
    assert response.status_code == 200, response.text
    expected = response.json()
    request("GET", "/preventivos/componentes/ALT").raise_for_status()
    monkeypatch.setattr(components, "_catalog", lambda *a: pytest.fail("catalog rebuilt"))
    detail = request("GET", "/preventivos/componentes/ALT")
    assert detail.status_code == 200, detail.text
    assert detail.json()["classification_id"] == expected["classification_id"]
    assert detail.json()["classification_reason"] == "Shared classification"
