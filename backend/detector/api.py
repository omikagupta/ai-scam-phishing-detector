import asyncio
import json
import logging
import os
from collections import OrderedDict
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from detector.rules import VERSION, risk_band, text_signals, url_signals

log = logging.getLogger("uvicorn.error")
LIMITS = [
    "This rule-based assessment cannot guarantee safety. A low band means few visible signals.",
    "Rules mainly cover English phrases and visible URL structure. Language, context, and tactics vary.",
    "No URL is fetched and no sender, destination, or reputation is verified.",
]
MAX_BODY = 64 * 1024


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Message(Input):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]


class URL(Input):
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]


class Feedback(Input):
    analysis_id: UUID
    reason: Literal["risk_too_high", "risk_too_low", "unclear"]
    consent: Literal[True]


class Indicator(BaseModel):
    code: str
    explanation: str
    weight: int


class Assessment(BaseModel):
    analysis_id: UUID
    classification: Literal["signals_detected", "no_signals_detected"]
    risk_band: Literal["low", "review", "high"]
    risk_score: None = None
    indicators: list[Indicator]
    model_version: str
    limitations: list[str]


def assess(findings):
    return Assessment(
        analysis_id=uuid4(),
        classification="signals_detected" if findings else "no_signals_detected",
        risk_band=risk_band(findings),
        indicators=findings,
        model_version=VERSION,
        limitations=LIMITS,
    )


def create_app():
    app = FastAPI(
        title="Scam and Phishing Detector", version="0.1.0", docs_url=None, redoc_url=None
    )
    window = OrderedDict()
    feedback_counts = dict.fromkeys(("risk_too_high", "risk_too_low", "unclear"), 0)
    active = 0

    @app.middleware("http")
    async def protect(request: Request, call_next):
        nonlocal active
        started = monotonic()
        request_id = str(uuid4())
        path = request.url.path
        limited = path.startswith("/api/v1/") and request.method == "POST"
        admitted = False
        try:
            if limited:
                if active >= 16:
                    raise HTTPException(503, "Service busy. Try again shortly.")
                while window and next(iter(window.values()))[0] <= started - 60:
                    window.popitem(last=False)
                peer = request.client.host if request.client else "unknown"
                since, count = window.get(peer, (started, 0))
                if count >= 30 or (peer not in window and len(window) >= 4096):
                    raise HTTPException(429, "Too many requests. Try again in one minute.")
                window[peer] = (since, count + 1)
                active += 1
                admitted = True
            async with asyncio.timeout(4):
                if limited:
                    if (
                        request.headers.get("content-type", "").split(";")[0].strip()
                        != "application/json"
                    ):
                        raise HTTPException(415, "Send a JSON request.")
                    body = bytearray()
                    async for chunk in request.stream():
                        if len(body) + len(chunk) > MAX_BODY:
                            raise HTTPException(413, "Request body too large.")
                        body.extend(chunk)
                    try:
                        payload = json.loads(body.decode("utf-8"))
                    except (ValueError, RecursionError):
                        raise HTTPException(422, "Enter valid JSON.") from None
                    if not isinstance(payload, dict) or any(
                        not isinstance(value, (str, bool)) for value in payload.values()
                    ):
                        raise HTTPException(
                            422, "Use a flat JSON object with the documented fields."
                        )
                    # Starlette replays an already cached body to the downstream parser.
                    request._body = bytes(body)
                result = await call_next(request)
        except HTTPException as exc:
            result = JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        except TimeoutError:
            result = JSONResponse({"detail": "Request timed out."}, status_code=504)
        except Exception:  # noqa: BLE001 - unexpected exceptions may contain submitted content.
            result = JSONResponse({"detail": "Unexpected server error."}, status_code=500)
        finally:
            if admitted:
                active -= 1
        result.headers["X-Request-ID"] = request_id
        result.headers["Cache-Control"] = "no-store"
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["Referrer-Policy"] = "no-referrer"
        result.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        route = request.scope.get("route")
        log.info(
            json.dumps(
                {
                    "request_id": request_id,
                    "route": getattr(route, "path", "unmatched"),
                    "status": result.status_code,
                    "latency_ms": round((monotonic() - started) * 1000, 2),
                }
            )
        )
        return result

    @app.exception_handler(RequestValidationError)
    async def invalid_input(_request, _exc):
        return JSONResponse(
            {"detail": "Enter valid input within the documented limits."}, status_code=422
        )

    @app.get("/health/live")
    async def live():
        return {"status": "live"}

    @app.get("/health/ready")
    async def ready():
        return {"status": "ready", "version": VERSION}

    @app.get("/api/v1/model/info")
    async def model_info():
        return {
            "model_version": VERSION,
            "method": "rules",
            "ml_available": False,
            "calibrated": False,
            "limitations": LIMITS,
        }

    @app.post("/api/v1/analyze/text", response_model=Assessment)
    async def analyze_text(message: Message):
        return assess(text_signals(message.text))

    @app.post("/api/v1/analyze/url", response_model=Assessment)
    async def analyze_url(url: URL):
        try:
            return assess(url_signals(url.url))
        except ValueError:
            raise HTTPException(422, "Enter a valid HTTP or HTTPS URL or domain.") from None

    @app.post("/api/v1/feedback", status_code=204)
    async def submit_feedback(feedback: Feedback):
        feedback_counts[feedback.reason] += 1
        log.info(
            json.dumps(
                {
                    "event": "feedback_count",
                    "reason": feedback.reason,
                    "count": feedback_counts[feedback.reason],
                }
            )
        )
        return Response(status_code=204)

    origins = [
        origin.strip() for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip()
    ]
    if "*" in origins:
        raise ValueError("CORS_ORIGINS must contain explicit origins.")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        expose_headers=["X-Request-ID"],
    )
    return app


app = create_app()
