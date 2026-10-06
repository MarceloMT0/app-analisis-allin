import asyncio

import httpx
from allin_api.config import get_settings
from allin_api.main import app


async def _get_health() -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        return await client.get("/health")


def test_health_endpoint(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    get_settings.cache_clear()
    try:
        response = asyncio.run(_get_health())
    finally:
        get_settings.cache_clear()

    assert response.status_code == 200
    assert response.json() == {
        "service": "allin-api",
        "status": "ok",
        "environment": "development",
    }
