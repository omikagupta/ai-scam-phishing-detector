"""Score with a checksum-pinned research artifact. The API does not import this module."""

import argparse
import hashlib
import hmac
import json
import math
import sys
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

MAX_BYTES = 8 * 1024 * 1024
VERSION = "tfidf-lr-1"


def export(model, path):
    vectorizer, regression = [step for _, step in model.steps]
    parameters = {
        "version": VERSION,
        "features": vectorizer.get_feature_names_out().tolist(),
        "idf": vectorizer.idf_.tolist(),
        "coefficients": regression.coef_[0].tolist(),
        "intercept": float(regression.intercept_[0]),
    }
    data = json.dumps(parameters, ensure_ascii=False, allow_nan=False).encode()
    if len(data) > MAX_BYTES:
        raise ValueError("Research artifact is too large.")
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def load(path, expected_sha256):
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Research artifact is too large.")
    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), expected_sha256):
        raise ValueError("Research artifact checksum mismatch.")
    payload = json.loads(data)
    features = payload["features"]
    if (
        payload["version"] != VERSION
        or not isinstance(features, list)
        or not 1 <= len(features) <= 30_000
        or not all(isinstance(feature, str) and feature for feature in features)
        or len(set(features)) != len(features)
    ):
        raise ValueError("Invalid research artifact schema.")
    idf = np.asarray(payload["idf"], dtype=float)
    coefficients = np.asarray(payload["coefficients"], dtype=float)
    intercept = float(payload["intercept"])
    if (
        idf.shape != (len(features),)
        or coefficients.shape != idf.shape
        or not np.isfinite(idf).all()
        or not np.isfinite(coefficients).all()
        or not math.isfinite(intercept)
        or np.any(idf < 1)
    ):
        raise ValueError("Invalid research artifact parameters.")
    return features, idf, coefficients, intercept


def decision(texts, parameters):
    features, idf, coefficients, intercept = parameters
    vectorizer = TfidfVectorizer(
        vocabulary={feature: index for index, feature in enumerate(features)},
        ngram_range=(1, 2),
        sublinear_tf=True,
        norm=None,
        use_idf=False,
    )
    matrix = vectorizer.fit_transform(texts).multiply(idf)
    return normalize(matrix) @ coefficients + intercept


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    parameters = load(args.artifact, args.sha256)
    text = sys.stdin.read(8001).strip()
    if not 1 <= len(text) <= 8000:
        parser.error("Provide 1 to 8000 characters on stdin.")
    print(
        json.dumps(
            {
                "decision_margin": float(decision([text], parameters)[0]),
                "method_version": VERSION,
                "calibrated": False,
            }
        )
    )
