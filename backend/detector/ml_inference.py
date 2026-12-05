"""Opt-in, non-HTTP inference for a separately approved artifact."""

import hashlib
import hmac
import json
import math
import os
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

ARTIFACT_VERSION = "signal-check-tfidf-v2"
MAX_BYTES = 8 * 1024 * 1024
MAX_TEXT = 8000
MIN_VOCABULARY_COVERAGE = 0.20
UNCERTAINTY_MARGIN = 0.10
ANALYZERS = {"word": (1, 2), "char": (3, 5)}


class Artifact(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: str
    model_id: str = Field(pattern=r"^[a-z0-9_-]{1,64}$")
    analyzer: str
    features: list[str] = Field(min_length=1, max_length=30_000)
    idf: list[float]
    coefficients: list[float]
    intercept: float
    calibration_slope: float
    calibration_intercept: float
    threshold: float = Field(ge=0, le=1)
    approved_scopes: list[str] = Field(max_length=6)

    @model_validator(mode="after")
    def validate_parameters(self):
        size = len(self.features)
        if self.version != ARTIFACT_VERSION or self.analyzer not in ANALYZERS:
            raise ValueError("Unsupported artifact version or analyzer")
        if (
            len(set(self.features)) != size
            or any(not 1 <= len(x) <= 512 for x in self.features)
            or len(self.idf) != size
            or len(self.coefficients) != size
        ):
            raise ValueError("Inconsistent feature dimensions")
        parameters = [
            *self.idf,
            *self.coefficients,
            self.intercept,
            self.calibration_slope,
            self.calibration_intercept,
        ]
        if any(not math.isfinite(x) or abs(x) > 10_000 for x in parameters):
            raise ValueError("Invalid model parameters")
        if any(x < 1 for x in self.idf) or self.calibration_slope <= 0:
            raise ValueError("Invalid IDF or calibration slope")
        if any(not re.fullmatch(r"(?:en|es|hi)/(?:email|sms)", x) for x in self.approved_scopes):
            raise ValueError("Unrecognized scope")
        return self


@dataclass(frozen=True)
class Prediction:
    status: str
    model_id: str | None = None
    label: str | None = None
    probability: float | None = None


def make_analyzer(kind):
    from sklearn.feature_extraction.text import TfidfVectorizer

    return TfidfVectorizer(analyzer=kind, ngram_range=ANALYZERS[kind]).build_analyzer()


def selective_mask(probability, coverage, threshold):
    # Keep floating-point representations of the closed endpoints inside the band.
    return (abs(probability - threshold) > UNCERTAINTY_MARGIN + 1e-15) & (
        coverage >= MIN_VOCABULARY_COVERAGE
    )


class InferenceEngine:
    def __init__(self, artifact=None):
        self.artifact = artifact
        if artifact is not None:
            self.analyzer = make_analyzer(artifact.analyzer)
            self.weights = dict(
                zip(artifact.features, zip(artifact.idf, artifact.coefficients), strict=True)
            )

    @classmethod
    def from_environment(cls, env=None):
        env = os.environ if env is None else env
        if env.get("SIGNAL_CHECK_ML_INFERENCE") != "1":
            return cls()
        expected = env.get("SIGNAL_CHECK_ML_SHA256", "")
        path = env.get("SIGNAL_CHECK_ML_ARTIFACT")
        if not path or not re.fullmatch(r"[a-f0-9]{64}", expected):
            raise ValueError("ML requires a local artifact and an independently pinned SHA-256")
        with Path(path).open("rb") as file:
            data = file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES or not hmac.compare_digest(
            hashlib.sha256(data).hexdigest(), expected
        ):
            raise ValueError("ML artifact size or integrity check failed")
        try:
            artifact = Artifact.model_validate_json(data)
        except ValueError:
            raise ValueError("ML artifact validation failed") from None
        return cls(artifact)

    def predict(self, text, *, language=None, channel=None):
        model = self.artifact
        if model is None:
            return Prediction("disabled")
        if f"{language}/{channel}" not in model.approved_scopes:
            return Prediction("unsupported_scope", model.model_id)
        if not isinstance(text, str) or not 1 <= len(text) <= MAX_TEXT or not text.strip():
            return Prediction("invalid_input", model.model_id)
        counts = Counter(self.analyzer(text))
        weighted = [
            (1 + math.log(count), self.weights[token])
            for token, count in counts.items()
            if token in self.weights
        ]
        coverage = len(weighted) / max(1, len(counts))
        if coverage < MIN_VOCABULARY_COVERAGE:
            return Prediction("out_of_vocabulary", model.model_id)
        norm = math.sqrt(sum((tf * idf) ** 2 for tf, (idf, _) in weighted))
        score = sum(tf * idf * coefficient for tf, (idf, coefficient) in weighted) / norm
        margin = model.calibration_slope * (score + model.intercept) + model.calibration_intercept
        probability = 1 / (1 + math.exp(-max(-700, min(700, margin))))
        if not selective_mask(probability, coverage, model.threshold):
            return Prediction("uncertain", model.model_id)
        label = "phishing" if probability >= model.threshold else "below_threshold"
        return Prediction("scored", model.model_id, label, probability)


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", required=True)
    parser.add_argument("--channel", choices=["email", "sms"], required=True)
    args = parser.parse_args()
    try:
        engine = InferenceEngine.from_environment()
    except (OSError, ValueError):
        parser.exit(2, "ML artifact configuration or integrity check failed.\n")
    text = sys.stdin.read(MAX_TEXT + 1) if engine.artifact is not None else ""
    print(json.dumps(asdict(engine.predict(text, language=args.language, channel=args.channel))))


if __name__ == "__main__":
    main()
