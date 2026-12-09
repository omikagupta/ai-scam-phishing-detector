import json
import os
from contextlib import asynccontextmanager
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from detector.account_store import AccountStore
from detector.accounts import AUTH_LIMIT_ROUTES, GET_ROUTES, POST_ROUTES, Accounts, audit
from detector.feedback import FeedbackRegistry
from detector.metrics import Metrics
from detector.protection import Protection, log
from detector.rules import VERSION, risk_band, text_signals, url_signals

LIMITS = [
    "This rule-based assessment cannot guarantee safety. A low band means few visible signals.",
    "Rules mainly cover English phrases and visible URL structure. Language, context, and tactics vary.",
    "No URL is fetched and no sender, destination, or reputation is verified.",
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Message(Input):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]


class URL(Input):
    url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]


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


def create_app(
    *,
    request_timeout=4,
    max_active=16,
    clock=monotonic,
    feedback_capacity=4096,
    feedback_ttl=900,
    public_demo=False,
):
    public_demo = public_demo or os.getenv("SIGNAL_PUBLIC_DEMO") == "1"
    store = None if public_demo else AccountStore.from_environment()
    accounts = Accounts(store, os.getenv("ACCOUNT_ORIGIN", "http://127.0.0.1:8080"), clock)
    if store and store.private and not accounts.origin.startswith("https://"):
        raise ValueError("Private accounts require an HTTPS origin.")
    metrics = Metrics()

    @asynccontextmanager
    async def lifespan(_app):
        if not store:
            yield
        else:
            async with store.lifecycle(audit):
                yield

    app = FastAPI(
        title="Scam and Phishing Detector",
        version="0.2.0",
        docs_url=None,
        openapi_url=None if public_demo else "/openapi.json",
        redoc_url=None,
        redirect_slashes=False,
        lifespan=lifespan,
    )
    registry = FeedbackRegistry(feedback_capacity, feedback_ttl, clock)
    feedback_counts = dict.fromkeys(("risk_too_high", "risk_too_low", "unclear"), 0)
    app.add_middleware(
        Protection,
        timeout=request_timeout,
        max_active=max_active,
        clock=clock,
        account_posts=() if public_demo else POST_ROUTES,
        account_gets=() if public_demo else GET_ROUTES,
        auth_limits=() if public_demo else AUTH_LIMIT_ROUTES,
        metrics=metrics,
    )
    if not public_demo:
        app.include_router(accounts.router())

    async def issue(findings, request, kind):
        result = assess(findings)
        if request.headers.get("x-save-assessment") == "1":
            if not store:
                raise HTTPException(503, "Saved history is unavailable.")
            await accounts.save(request, result, kind)
        if not public_demo:
            registry.register(result.analysis_id)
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
        if store:
            try:
                async with store.connect() as connection:
                    await connection.execute("SELECT 1")
            except HTTPException:
                metrics.database_ready = False
                raise
            metrics.database_ready = True
            if store.private:
                await store.verify_ledger()
        return {"status": "ready", "version": VERSION}

    async def internal_metrics(request: Request):
        if not request.client or request.client.host not in {"127.0.0.1", "::1"}:
            raise HTTPException(404, "Not found.")
        return metrics.snapshot()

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
    async def analyze_text(message: Message, request: Request):
        return await issue(text_signals(message.text), request, "text")

    @app.post("/api/v1/analyze/url", response_model=Assessment)
    async def analyze_url(url: URL, request: Request):
        try:
            findings = url_signals(url.url)
        except ValueError:
            raise HTTPException(422, "Enter a valid HTTP or HTTPS URL or domain.") from None
        return await issue(findings, request, "url")

    async def submit_feedback(feedback: Feedback):
        outcome = registry.consume(feedback.analysis_id)
        if outcome == "unknown":
            raise HTTPException(
                404, "This assessment is unavailable for feedback. Analyze it again."
            )
        if outcome == "duplicate":
            raise HTTPException(409, "Feedback was already submitted for this assessment.")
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

    if not public_demo:
        app.add_api_route("/internal/metrics", internal_metrics, include_in_schema=False)
        app.add_api_route("/api/v1/feedback", submit_feedback, methods=["POST"], status_code=204)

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
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    return app


app = create_app(public_demo=os.getenv("VERCEL") == "1")
