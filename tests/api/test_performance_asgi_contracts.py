import asyncio
import logging
from types import SimpleNamespace

import httpx
from allin_api import performance
from allin_persistence.telemetry import request_metrics
from fastapi import FastAPI
from starlette.responses import PlainTextResponse


def test_instrumentation_measures_streamed_response_and_template_without_request_parameters(
    caplog, monkeypatch
):
    caplog.set_level(logging.INFO, logger="allin.performance")
    ticks = iter((100.0, 100.125, 100.375))
    monkeypatch.setattr(performance, "perf_counter", lambda: next(ticks))
    original = {"request_id": "outer"}
    received = []

    async def app(scope, _receive, send):
        scope["route"] = SimpleNamespace(path="/app/datos/{view}")
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"cache-control", b"private"), (b"x-other", b"present")],
            }
        )
        await send({"type": "http.response.body", "body": b"123", "more_body": True})
        await send({"type": "http.response.body", "body": b"45678"})

    async def run():
        async def receive():
            return {"type": "http.request"}

        async def send(message):
            received.append(message)

        token = request_metrics.set(original)
        try:
            await performance.PerformanceMiddleware(app)(
                {
                    "type": "http",
                    "path": "/app/datos/sin-datos",
                    "query_string": b"scope=PRIVATE-SCOPE",
                },
                receive,
                send,
            )
            assert request_metrics.get() is original
        finally:
            request_metrics.reset(token)

    asyncio.run(run())
    assert [entry["type"] for entry in received] == [
        "http.response.start",
        "http.response.body",
        "http.response.body",
    ]
    headers = received[0]["headers"]
    assert [value for key, value in headers if key.lower() == b"cache-control"] == [b"no-cache"]
    assert (b"x-other", b"present") in headers
    assert (b"server-timing", b"app;dur=125.00, sql;dur=0.00") in headers
    identity = dict(headers)[b"x-request-id"].decode()
    assert len(identity) == 32
    [message] = caplog.messages
    assert f"request={identity} route=/app/datos/{{view}} ms=375.00 bytes=8" in message
    assert "/sin-datos" not in message
    assert "PRIVATE-SCOPE" not in message


def test_instrumentation_passes_lifespan_without_timing_or_http_headers(caplog):
    caplog.set_level(logging.INFO, logger="allin.performance")

    async def app(scope, receive, send):
        assert scope == {"type": "lifespan"}
        assert request_metrics.get() is None
        message = await receive()
        await send({"type": message["type"] + ".complete"})

    async def run():
        messages = []

        async def receive():
            return {"type": "lifespan.startup"}

        async def send(message):
            messages.append(message)

        await performance.PerformanceMiddleware(app)({"type": "lifespan"}, receive, send)
        assert messages == [{"type": "lifespan.startup.complete"}]

    asyncio.run(run())
    assert caplog.messages == []


def test_shell_revalidates_and_read_responses_stay_private_by_path():
    app = FastAPI()
    app.add_middleware(performance.PerformanceMiddleware)

    @app.get("/{resource:path}")
    async def read(resource: str):
        return PlainTextResponse(resource)

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            expected = {
                "/": "no-cache",
                "/index.html": "no-cache",
                "/app/datos/panel": "no-cache",
                "/preventivos/publicaciones/estado": "private, no-store",
            }
            for path, directive in expected.items():
                response = await client.get(path)
                assert response.status_code == 200, response.text
                assert response.headers["cache-control"] == directive

    asyncio.run(run())
