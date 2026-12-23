import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ORIGIN = "https://ai-scam-phishing-detector-lyart.vercel.app"
PATH = "/api/v1/analyze/url"


@pytest.fixture
def load_demo(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("SIGNAL_VERCEL_WAF_READY", "1")
    monkeypatch.setenv("CORS_ORIGINS", ORIGIN)
    monkeypatch.setenv("DATABASE_URL", "invalid")
    monkeypatch.setenv("DATABASE_PASSWORD_FILE", "/missing-secret")

    def load():
        # Exercise a cold Vercel import even when earlier tests loaded the Docker app.
        monkeypatch.delitem(sys.modules, "detector.api", raising=False)
        spec = importlib.util.spec_from_file_location(
            "signal_vercel_entry", Path(__file__).parents[1] / "main.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return TestClient(module.app)

    return load


def test_requires_waf_attestation(load_demo, monkeypatch):
    monkeypatch.delenv("SIGNAL_VERCEL_WAF_READY")
    with load_demo() as client:
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.headers["cache-control"] == "no-store"


def test_route_isolation_cors_and_identity(load_demo):
    with load_demo() as client:
        headers = {"X-Vercel-Forwarded-For": "192.0.2.1", "Origin": ORIGIN}
        for path in (
            "/api/v1/account/session",
            "/api/v1/account/login",
            "/api/v1/feedback",
            "/openapi.json",
            "/internal/metrics",
        ):
            assert client.get(path, headers=headers).status_code == 404
            assert client.post(path, headers=headers, json={}).status_code == 404
        preflight = {
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        }
        assert client.options(PATH, headers=headers | preflight).status_code == 200
        assert (
            client.options(
                PATH,
                headers=headers
                | preflight
                | {
                    "Origin": "https://other.example",
                },
            ).status_code
            == 400
        )
        for bad in (
            {"X-Forwarded-For": "192.0.2.1"},
            {"X-Vercel-Forwarded-For": "192.0.2.1, 192.0.2.2"},
        ):
            assert (
                client.post(PATH, headers=bad, json={"url": "https://example.test"}).status_code
                == 403
            )
        headers["X-Vercel-Forwarded-For"] = "192.0.2.3"
        for index in range(30):
            result = client.post(
                PATH,
                headers=headers
                | {
                    "X-Forwarded-For": f"198.51.100.{index + 1}",
                },
                json={"url": "https://example.test"},
            )
            assert result.status_code == 200
        assert result.headers["access-control-allow-origin"] == ORIGIN
        assert result.headers["cache-control"] == "no-store"
        assert result.headers["x-content-type-options"] == "nosniff"
        assert "access-control-allow-credentials" not in result.headers
        assert result.json()["risk_score"] is None
        assert (
            client.post(
                PATH,
                headers={
                    "X-Vercel-Forwarded-For": "::ffff:192.0.2.3",
                },
                json={"url": "https://example.test"},
            ).status_code
            == 429
        )
        assert (
            client.post(
                PATH,
                headers={
                    "X-Vercel-Forwarded-For": "192.0.2.2",
                },
                json={"url": "https://example.test"},
            ).status_code
            == 200
        )
