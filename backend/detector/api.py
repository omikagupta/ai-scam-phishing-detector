import json
import os
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from detector.feedback import FeedbackRegistry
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
    *, request_timeout=4, max_active=16, clock=monotonic, feedback_capacity=4096, feedback_ttl=900
):
    app = FastAPI(
        title="Scam and Phishing Detector",
        version="0.2.0",
        docs_url=None,
        redoc_url=None,
        redirect_slashes=False,
    )
    registry = FeedbackRegistry(feedback_capacity, feedback_ttl, clock)
    feedback_counts = dict.fromkeys(("risk_too_high", "risk_too_low", "unclear"), 0)
    app.add_middleware(Protection, timeout=request_timeout, max_active=max_active, clock=clock)

    def issue(findings):
        result = assess(findings)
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
        return issue(text_signals(message.text))

    @app.post("/api/v1/analyze/url", response_model=Assessment)
    async def analyze_url(url: URL):
        try:
            return issue(url_signals(url.url))
        except ValueError:
            raise HTTPException(422, "Enter a valid HTTP or HTTPS URL or domain.") from None

    @app.post("/api/v1/feedback", status_code=204)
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


app = create_app()
