from fastapi.testclient import TestClient
from ops.render.run import ingress_config

from detector.api import create_app


def test_demo_omits_accounts_even_with_database_env(monkeypatch):
    monkeypatch.setenv("SIGNAL_PUBLIC_DEMO", "1")
    monkeypatch.setenv("DATABASE_URL", "invalid")
    monkeypatch.setenv("DATABASE_PASSWORD_FILE", "/nonexistent-demo-secret")
    with TestClient(create_app()) as client:
        assert client.get("/health/ready").status_code == 200
        assert client.get("/api/v1/account/session").status_code == 404
        assert client.post("/api/v1/account/register", json={}).status_code == 404
        result = client.post("/api/v1/analyze/url", json={"url": "https://example.test"})
        assert result.status_code == 200
        assert result.json()["risk_score"] is None


def test_proxy_configuration_has_no_default_trust():
    import pytest

    for invalid in (None, "", "0.0.0.0/0", "::/0", "192.0.2.1; include /etc/nginx/config"):
        with pytest.raises(ValueError):
            ingress_config(invalid)
    config = ingress_config("192.0.2.1/32,2001:db8::1/128")
    assert "set_real_ip_from 192.0.2.1/32;" in config
    assert "set_real_ip_from 2001:db8::1/128;" in config
    assert "real_ip_recursive on;" in config
