"""ASGI instrumentation and explicit cache policy for the integrated application."""

import logging
import re
from time import perf_counter
from uuid import uuid4

from allin_persistence.telemetry import request_metrics
from starlette.middleware.gzip import GZipMiddleware

logger = logging.getLogger("allin.performance")
HASHED_ASSET = re.compile(r"[-.][A-Za-z0-9_-]{8,}\.(?:js|css|png|webp|svg|woff2?)$")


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
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", metrics["request_id"].encode()))
                timing = f"app;dur={elapsed:.2f}, sql;dur={metrics.get('sql', 0):.2f}"
                if "catalog" in metrics:
                    timing += f", catalog;dur={metrics['catalog']:.2f}"
                if "catalog_cache" in metrics:
                    timing += f', catalog-cache;desc="{metrics["catalog_cache"]}"'
                headers.append((b"server-timing", timing.encode()))
                path = scope["path"]
                policy = (
                    "public, max-age=31536000, immutable"
                    if path.startswith("/assets/") and HASHED_ASSET.search(path)
                    else "no-cache"
                    if path in ("/", "/index.html") or path.startswith("/app")
                    else "public, max-age=0, must-revalidate"
                    if path.startswith("/assets/")
                    else "private, no-store"
                )
                headers = [(k, v) for k, v in headers if k.lower() != b"cache-control"]
                headers.append((b"cache-control", policy.encode()))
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
