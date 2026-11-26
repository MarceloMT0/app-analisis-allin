import asyncio
import logging
from types import SimpleNamespace

import httpx
import pytest
from allin_api.performance import AllinGZipMiddleware, PerformanceMiddleware
from allin_persistence import telemetry
from allin_persistence.telemetry import request_metrics
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, literal, select


def test_compression_cache_revalidation_and_private_metrics(tmp_path, caplog):
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "chunk-abcd1234.js").write_text("const value = 1;" * 500)
    (assets / "picture.webp").write_bytes(b"encoded-image" * 500)
    (tmp_path / "index.html").write_text("<html>Allin</html>")
    app = FastAPI()
    app.add_middleware(AllinGZipMiddleware, minimum_size=1024, compresslevel=5)
    app.add_middleware(PerformanceMiddleware)

    @app.get("/data")
    def data():
        request_metrics.get().update(catalog=2.5, catalog_cache="hit")
        return {"value": "x" * 5000}

    app.mount("/", StaticFiles(directory=tmp_path, html=True))
    caplog.set_level(logging.INFO, logger="allin.performance")

    async def verify():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get(
                "/data?padron=DO-NOT-LOG", headers={"Accept-Encoding": "gzip"}
            )
            assert response.headers["content-encoding"] == "gzip"
            assert response.headers["cache-control"] == "private, no-store"
            assert (
                response.headers["x-request-id"] and "sql;dur=" in response.headers["server-timing"]
            )
            assert 'catalog;dur=2.50, catalog-cache;desc="hit"' in response.headers["server-timing"]
            assert response.json()["value"] == "x" * 5000
            identity = await client.get("/data", headers={"Accept-Encoding": "identity"})
            assert "content-encoding" not in identity.headers
            asset = await client.get("/assets/chunk-abcd1234.js")
            assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"
            unchanged = await client.get(
                "/assets/chunk-abcd1234.js", headers={"If-None-Match": asset.headers["etag"]}
            )
            assert unchanged.status_code == 304
            image = await client.get("/assets/picture.webp")
            assert "content-encoding" not in image.headers
            assert image.headers["cache-control"] == "public, max-age=0, must-revalidate"
            html = await client.get("/index.html")
            assert html.headers["cache-control"] == "no-cache"

    asyncio.run(verify())
    messages = " ".join(r.getMessage() for r in caplog.records if r.name == "allin.performance")
    assert "DO-NOT-LOG" not in messages
    assert "x" * 100 not in messages


def test_telemetry_phases_accumulate_even_on_failure_and_only_in_the_active_context(monkeypatch):
    ticks = iter([10, 10.125, 20, 20.25, 30, 40])
    monkeypatch.setattr(telemetry, "perf_counter", lambda: next(ticks))
    metrics = {}
    token = request_metrics.set(metrics)
    try:
        telemetry.annotate(catalog_cache="hit")
        telemetry.publication("analysis", "reference")
        telemetry.publication("stock", None)
        with telemetry.phase("catalog"):
            pass
        with pytest.raises(ValueError, match="synthetic"):
            with telemetry.phase("catalog"):
                raise ValueError("synthetic")
    finally:
        request_metrics.reset(token)

    assert metrics == {
        "catalog_cache": "hit",
        "publications": {"analysis": "reference", "stock": None},
        "catalog": 375,
    }
    telemetry.annotate(catalog_cache="miss")
    telemetry.publication("analysis", "ignored")
    with telemetry.phase("catalog"):
        pass
    assert metrics["catalog"] == 375
    assert metrics["catalog_cache"] == "hit"


def test_telemetry_counts_valid_zero_and_negative_or_missing_rowcounts_without_recording_sql(
    monkeypatch,
):
    ticks = iter([10, 10.125, 20, 20.25, 30, 30.5, 40, 41, 50, 52])
    monkeypatch.setattr(telemetry, "perf_counter", lambda: next(ticks))
    cursors = [
        SimpleNamespace(rowcount=0),
        SimpleNamespace(rowcount=7),
        SimpleNamespace(),
        SimpleNamespace(rowcount="7"),
        SimpleNamespace(rowcount=-3),
    ]
    metrics = {}
    token = request_metrics.set(metrics)
    try:
        for cursor in cursors:
            context = SimpleNamespace()
            telemetry.before_sql(None, cursor, "statement sentinel", ("sentinel",), context, False)
            telemetry.after_sql(None, cursor, "statement sentinel", ("sentinel",), context, False)
    finally:
        request_metrics.reset(token)
    assert metrics == {"sql": 3875, "sql_count": 5, "sql_rows_known": 7, "sql_rowcount_unknown": 3}


def test_sqlalchemy_listener_records_only_queries_in_the_instrumented_context():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    try:
        with engine.connect() as connection:
            assert connection.scalar(select(literal("synthetic"))) == "synthetic"
            metrics = {}
            token = request_metrics.set(metrics)
            try:
                assert connection.scalar(select(literal("synthetic"))) == "synthetic"
            finally:
                request_metrics.reset(token)
            assert connection.scalar(select(literal("ignored"))) == "ignored"
    finally:
        engine.dispose()
    assert set(metrics) == {"sql", "sql_count", "sql_rowcount_unknown"}
    assert metrics["sql_count"] == metrics["sql_rowcount_unknown"] == 1
    assert metrics["sql"] >= 0
