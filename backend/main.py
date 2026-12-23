"""Anonymous Vercel entry point, separate from Docker."""

import os
from ipaddress import IPv6Address, ip_address

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from detector.api import app as api_app

ORIGIN = "https://ai-scam-phishing-detector-lyart.vercel.app"


class VercelIdentity:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def send_uncached(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "no-store"
                headers["X-Content-Type-Options"] = "nosniff"
            await send(message)

        if scope["type"] == "http":
            if not ingress_configured():
                response = JSONResponse({"detail": "Service unavailable."}, status_code=503)
                await response(scope, receive, send_uncached)
                return
            values = Headers(scope=scope).getlist("x-vercel-forwarded-for")
            try:
                if len(values) != 1 or "%" in values[0]:
                    raise ValueError
                address = ip_address(values[0])
                if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
                    address = address.ipv4_mapped
            except ValueError:
                response = JSONResponse(
                    {"detail": "Request identity unavailable."}, status_code=403
                )
                await response(scope, receive, send_uncached)
                return
            scope = dict(scope, client=(str(address), 0))
        await self.app(scope, receive, send_uncached)


def ingress_configured():
    return (
        os.getenv("VERCEL") == "1"
        and os.getenv("SIGNAL_VERCEL_WAF_READY") == "1"
        and os.getenv("CORS_ORIGINS") == ORIGIN
    )


app = api_app
app.add_middleware(VercelIdentity)
