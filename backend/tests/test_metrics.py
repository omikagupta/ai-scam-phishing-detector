from fastapi.testclient import TestClient

from detector.api import create_app


def test_metrics_use_fixed_routes_and_are_loopback_only():
    app = create_app()
    with TestClient(app, client=("127.0.0.1", 9000)) as client:
        assert client.get("/private-probe?secret=marker").status_code == 404
        assert (
            client.post("/api/v1/analyze/url", json={"url": "https://example.test"}).status_code
            == 200
        )
        response = client.get("/internal/metrics")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        snapshot = response.json()
        assert snapshot["database_ready"] is None
        assert {"route": "unmatched", "status": "4xx", "count": 1} in snapshot["requests"]
        assert snapshot["latency_buckets"]["/api/v1/analyze/url"]["+Inf"] == 1
        assert "private-probe" not in response.text and "marker" not in response.text
    with TestClient(create_app(), client=("192.0.2.7", 9000)) as remote:
        assert remote.get("/internal/metrics").status_code == 404
