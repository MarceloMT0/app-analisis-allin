"""ASGI instrumentation and explicit cache policy for the integrated application."""

import logging
import re
from time import perf_counter
from uuid import uuid4

from allin_persistence.telemetry import request_metrics
from starlette.middleware.gzip import GZipMiddleware

logger = logging.getLogger("allin.performance")
HASHED_ASSET = re.compile(r"[-.][A-Za-z0-9_-]{8,}\.(?:js|css|png|webp|svg|woff2?)$")


def _cache_control(path):
    if path.startswith("/assets/"):
        if HASHED_ASSET.search(path):
            return b"public, max-age=31536000, immutable"
        return b"public, max-age=0, must-revalidate"
    if path in ("/", "/index.html") or path.startswith("/app"):
        return b"no-cache"
    return b"private, no-store"


def _timing_header(metrics, elapsed):
    timing = f"app;dur={elapsed:.2f}, sql;dur={metrics.get('sql', 0):.2f}"
    if "catalog" in metrics:
        timing += f", catalog;dur={metrics['catalog']:.2f}"
    if "catalog_cache" in metrics:
        timing += f', catalog-cache;desc="{metrics["catalog_cache"]}"'
    return timing.encode()


def _measured_headers(headers, path, metrics, elapsed):
    result = [(key, value) for key, value in headers if key.lower() != b"cache-control"]
    result.append((b"x-request-id", metrics["request_id"].encode()))
    result.append((b"server-timing", _timing_header(metrics, elapsed)))
    result.append((b"cache-control", _cache_control(path)))
    return result


class AllinGZipMiddleware:
    def __init__(self, app, minimum_size=1024, compresslevel=5):
        self.app = app
        self.compressed = GZipMiddleware(
            app, minimum_size=minimum_size, compresslevel=compresslevel
        )

    async def __call__(self, scope, receive, send):
        compressed_file = (
            scope.get("path", "")
            .lower()
            .endswith((".png", ".webp", ".avif", ".jpg", ".jpeg", ".gif", ".woff2", ".zip", ".gz"))
        )
        await (self.app if compressed_file else self.compressed)(scope, receive, send)


class PerformanceMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        metrics = {"request_id": uuid4().hex}
        token = request_metrics.set(metrics)
        started = perf_counter()
        size = 0

        async def measured_send(message):
            nonlocal size
            if message["type"] == "http.response.start":
                elapsed = (perf_counter() - started) * 1000
                headers = _measured_headers(
                    message.get("headers", []), scope["path"], metrics, elapsed
                )
                message = {**message, "headers": headers}
            elif message["type"] == "http.response.body":
                size += len(message.get("body", b""))
            await send(message)

        try:
            await self.app(scope, receive, measured_send)
        finally:
            route = getattr(scope.get("route"), "path", "static")
            # Route template deliberately excludes actual identifiers and query strings.
            logger.info(
                "request=%s route=%s ms=%.2f bytes=%d metrics=%s",
                metrics["request_id"],
                route,
                (perf_counter() - started) * 1000,
                size,
                metrics,
            )
            request_metrics.reset(token)
