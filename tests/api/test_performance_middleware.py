import asyncio
import logging

import httpx
from allin_api.performance import AllinGZipMiddleware, PerformanceMiddleware
from allin_persistence.telemetry import request_metrics
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles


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
