import socket

import pytest
from fastapi.testclient import TestClient

from detector.api import create_app


@pytest.fixture
def client():
    with TestClient(create_app()) as session:
        yield session


def test_text_deterministic_and_private(client):
    submitted = "ＵＲＧＥＮＴ: send your code. <script>private-marker</script>"
    responses = [client.post("/api/v1/analyze/text", json={"text": submitted}) for _ in range(2)]
    assert all(response.status_code == 200 for response in responses)
    left, right = [response.json() for response in responses]
    assert left.pop("analysis_id") != right.pop("analysis_id")
    assert left == right
    assert left["risk_band"] == "high"
    assert left["risk_score"] is None
    assert "private-marker" not in responses[0].text
    assert responses[0].headers["cache-control"] == "no-store"
    assert responses[0].headers["x-request-id"]


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("https://bücher.example/", "international_domain"),
        ("xn--bcher-kva.example", "international_domain"),
        ("https://bit.ly/example", "short_link"),
        ("http://a.example@192.0.2.1/", "url_userinfo"),
    ],
)
def test_url_is_offline(client, monkeypatch, url, code):
    def forbid(*_args, **_kwargs):
        pytest.fail("URL analysis attempted network access")

    monkeypatch.setattr(socket, "getaddrinfo", forbid)
    monkeypatch.setattr(socket.socket, "connect", forbid)
    response = client.post("/api/v1/analyze/url", json={"url": url})
    assert response.status_code == 200
    assert code in {item["code"] for item in response.json()["indicators"]}


@pytest.mark.parametrize(
    "url",
    [
        "file:///example",
        "https://",
        "bad",
        "http://a.example:99999",
        "https://a.example\\b",
        "https://a.example/\nfoo",
        "https://a.example/\n",
        "https://[2001:db8::1]suffix/",
        "https://[fe80::1%25eth0]/",
        "https://example.org:",
        "https://example.org:0",
        "https://example.org../",
        "https://127.1/",
        "https://0x7f.0.0.1/",
        "https://one@two@example.org/",
    ],
)
def test_invalid_url(client, url):
    assert client.post("/api/v1/analyze/url", json={"url": url}).status_code == 422


@pytest.mark.parametrize(
    "url", ["example.org:443/?next=https://example.net", "https://[2001:db8::1]/"]
)
def test_valid_authority_with_nested_url_or_ipv6(client, url):
    assert client.post("/api/v1/analyze/url", json={"url": url}).status_code == 200


def test_validation_and_health(client):
    route = "/api/v1/analyze/text"
    assert client.post(route, content="{}").status_code == 415
    assert client.post(route, json={"text": " "}).status_code == 422
    assert client.post(route, json={"text": "a" * 8001}).status_code == 422
    assert client.post(route, json={"text": "a" * 70000}).status_code == 413
    nested = "[" * 2000 + "0" + "]" * 2000
    assert (
        client.post(route, content=nested, headers={"content-type": "application/json"}).status_code
        == 422
    )
    assert client.get("/health/live").json() == {"status": "live"}
    assert client.get("/health/ready").json()["status"] == "ready"
    assert client.get("/api/v1/model/info").json()["ml_available"] is False


def test_rate_limit(client):
    for _ in range(30):
        assert client.post("/api/v1/analyze/text", json={"text": "hello"}).status_code == 200
    assert client.post("/api/v1/analyze/text", json={"text": "hello"}).status_code == 429


def test_feedback_requires_opt_in_and_disallows_content(client):
    result = client.post("/api/v1/analyze/text", json={"text": "hello"}).json()
    body = {"analysis_id": result["analysis_id"], "reason": "unclear", "consent": False}
    assert client.post("/api/v1/feedback", json=body).status_code == 422
    body["consent"] = True
    assert client.post("/api/v1/feedback", json={**body, "text": "private"}).status_code == 422
    assert client.post("/api/v1/feedback", json=body).status_code == 204
