"""Bound API work and sanitize operational logs at the ASGI boundary."""

import asyncio
import json
import logging
from collections import OrderedDict
from time import monotonic
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

log = logging.getLogger("uvicorn.error")
MAX_BODY = 64 * 1024
POST_PATHS = {"/api/v1/analyze/text", "/api/v1/analyze/url", "/api/v1/feedback"}
LOG_PATHS = POST_PATHS | {"/health/live", "/health/ready", "/api/v1/model/info", "/openapi.json"}


class Rejected(Exception):
    def __init__(self, status, detail, headers=None):
        self.status = status
        self.detail = detail
        self.headers = headers


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON fields")
    return fields


async def bounded_body(headers, receive):
    media_type = headers.get("content-type", "").partition(";")[0].strip().lower()
    if (
        media_type != "application/json"
        or headers.get("content-encoding", "identity") != "identity"
    ):
        raise Rejected(415, "Send uncompressed JSON.")
    length = headers.get("content-length")
    if length is not None:
        if not length.isascii() or not length.isdecimal():
            raise Rejected(400, "Invalid Content-Length.")
        if len(length) > 5 or int(length) > MAX_BODY:
            raise Rejected(413, "Request body too large.")
    body = bytearray()
    while True:
        event = await receive()
        if event["type"] == "http.disconnect":
            raise Rejected(400, "Client disconnected.")
        chunk = event.get("body", b"")
        if len(body) + len(chunk) > MAX_BODY:
            raise Rejected(413, "Request body too large.")
        body.extend(chunk)
        if not event.get("more_body"):
            break
    try:
        payload = json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)
        if not isinstance(payload, dict) or any(
            type(value) not in (str, bool) for value in payload.values()
        ):
            raise ValueError("Expected flat JSON")
        for key, value in payload.items():
            key.encode("utf-8")
            if isinstance(value, str):
                value.encode("utf-8")
    except (ValueError, RecursionError):
        raise Rejected(422, "Use valid JSON with the documented fields.") from None
    return bytes(body)


class Protection:
    def __init__(
        self,
        app,
        *,
        timeout=4,
        max_active=16,
        clock=monotonic,
        account_posts=(),
        account_gets=(),
        auth_limits=(),
        metrics=None,
    ):
        self.app = app
        self.timeout = timeout
        self.max_active = max_active
        self.clock = clock
        self.active = 0
        self.window = OrderedDict()
        self.auth_window = OrderedDict()
        self.post_paths = POST_PATHS.union(account_posts)
        self.get_paths = frozenset(account_gets)
        self.log_paths = LOG_PATHS.union(account_posts, account_gets)
        self.auth_limits = frozenset(auth_limits)
        self.metrics = metrics

    def admit(self, scope, now):
        if self.active >= self.max_active:
            raise Rejected(503, "Service busy. Try again shortly.", {"Retry-After": "1"})
        auth = scope["path"] in self.auth_limits
        window = self.auth_window if auth else self.window
        while window and next(iter(window.values()))[0] <= now - 60:
            window.popitem(last=False)
        peer = (scope.get("client") or ("unknown",))[0]
        since, count = window.get(peer, (now, 0))
        if count >= (8 if auth else 30) or (peer not in window and len(window) >= 4096):
            raise Rejected(429, "Too many requests. Try again shortly.", {"Retry-After": "60"})
        window[peer] = (since, count + 1)
        self.active += 1

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = self.clock()
        request_id = str(uuid4())
        path = scope["path"]
        bounded_post = path in self.post_paths and scope["method"] == "POST"
        limited = bounded_post or (path in self.get_paths and scope["method"] == "GET")
        admitted = False
        status = 500
        response_started = False
        response_events = []

        async def collect_response(event):
            # The application serves bounded JSON responses and has no streaming routes.
            response_events.append(event)

        async def send_response(event):
            nonlocal status, response_started
            if event["type"] == "http.response.start":
                response_started = True
                status = event["status"]
                headers = MutableHeaders(scope=event)
                headers["X-Request-ID"] = request_id
                headers["Cache-Control"] = "no-store"
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
            await send(event)

        try:
            if limited:
                self.admit(scope, started)
                admitted = True
            async with asyncio.timeout(self.timeout):
                downstream_receive = receive
                if bounded_post:
                    body = await bounded_body(Headers(scope=scope), receive)
                    delivered = False

                    async def replay():
                        nonlocal delivered
                        if delivered:
                            return await receive()
                        delivered = True
                        return {"type": "http.request", "body": body, "more_body": False}

                    downstream_receive = replay
                await self.app(scope, downstream_receive, collect_response)
            for event in response_events:
                await send_response(event)
        except Rejected as exc:
            await JSONResponse({"detail": exc.detail}, exc.status, headers=exc.headers)(
                scope, receive, send_response
            )
        except TimeoutError:
            if not response_started:
                await JSONResponse({"detail": "Request timed out."}, 504)(
                    scope, receive, send_response
                )
        except Exception:  # noqa: BLE001 - downstream exceptions can include submitted content.
            if not response_started:
                await JSONResponse({"detail": "Unexpected server error."}, 500)(
                    scope, receive, send_response
                )
        finally:
            if admitted:
                self.active -= 1
            route = path if path in self.log_paths else "unmatched"
            latency = (self.clock() - started) * 1000
            if self.metrics and path != "/internal/metrics":
                self.metrics.observe(route, status, latency)
            log.info(
                json.dumps(
                    {
                        "request_id": request_id,
                        "route": route,
                        "status": status,
                        "latency_ms": round(latency, 2),
                    }
                )
            )
