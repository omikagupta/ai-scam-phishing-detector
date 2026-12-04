import asyncio
import json
import logging
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from detector.api import create_app

TEXT = "/api/v1/analyze/text"
FEEDBACK = "/api/v1/feedback"


def submit(client, analysis_id):
    return client.post(
        FEEDBACK,
        json={
            "analysis_id": analysis_id,
            "reason": "unclear",
            "consent": True,
        },
    )


def test_feedback_origin_expiry_capacity_and_duplicates(caplog):
    now = [100.0]
    with (
        TestClient(
            create_app(clock=lambda: now[0], feedback_capacity=2, feedback_ttl=10)
        ) as client,
        caplog.at_level(logging.INFO, logger="uvicorn.error"),
    ):
        assert submit(client, str(uuid4())).status_code == 404
        ids = [
            client.post(TEXT, json={"text": "sensitive-marker"}).json()["analysis_id"]
            for _ in range(3)
        ]
        assert submit(client, ids[0]).status_code == 404
        assert submit(client, ids[1]).status_code == 204
        assert submit(client, ids[1]).status_code == 409
        now[0] += 10
        assert submit(client, ids[2]).status_code == 404
    assert sum('"event": "feedback_count"' in record.message for record in caplog.records) == 1
    assert "sensitive-marker" not in caplog.text
    assert all(analysis_id not in caplog.text for analysis_id in ids)


def test_concurrent_feedback_accepts_only_one():
    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
        ) as client:
            value = (await client.post(TEXT, json={"text": "hello"})).json()["analysis_id"]
            statuses = [
                r.status_code
                for r in await asyncio.gather(*(submit(client, value) for _ in range(12)))
            ]
            assert statuses.count(204) == 1
            assert statuses.count(409) == 11

    asyncio.run(scenario())


def test_timeout_returns_slot_to_concurrent_requests():
    async def scenario():
        streaming = asyncio.Event()
        never = asyncio.Event()

        async def slow_body():
            yield b'{"text":'
            streaming.set()
            await never.wait()

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(request_timeout=0.15, max_active=1)),
            base_url="http://test",
        ) as client:
            stalled = asyncio.create_task(
                client.post(
                    TEXT,
                    content=slow_body(),
                    headers={"Content-Type": "application/json"},
                )
            )
            await asyncio.wait_for(streaming.wait(), 1)
            busy = await client.post(TEXT, json={"text": "hello"})
            assert busy.status_code == 503
            assert busy.headers["retry-after"] == "1"
            assert (await client.get("/health/live")).status_code == 200
            timed_out = await asyncio.wait_for(stalled, 2)
            assert timed_out.status_code == 504
            assert timed_out.headers["x-request-id"]
            assert (await client.post(TEXT, json={"text": "hello"})).status_code == 200

    asyncio.run(scenario())


def test_forwarded_clients_only_from_trusted_peer():
    now = [100.0]
    app = ProxyHeadersMiddleware(create_app(clock=lambda: now[0]), trusted_hosts="192.0.2.2")

    def post(client, forwarded):
        return client.post(TEXT, json={"text": "hello"}, headers={"X-Forwarded-For": forwarded})

    with TestClient(app, client=("192.0.2.99", 1234)) as client:
        for n in range(30):
            assert post(client, f"198.51.100.{n + 1}").status_code == 200
        limited = post(client, "203.0.113.9")
        assert limited.status_code == 429
        assert limited.headers["retry-after"] == "60"
        now[0] += 60
        assert post(client, "203.0.113.9").status_code == 200
    with TestClient(app, client=("192.0.2.2", 1234)) as client:
        for _ in range(30):
            assert post(client, "203.0.113.4").status_code == 200
        assert post(client, "203.0.113.4").status_code == 429
        assert post(client, "203.0.113.5").status_code == 200


@pytest.mark.parametrize(
    ("body", "status"),
    [
        (b'{"text":"discarded","text":"else"}', 422),
        (rb'{"text":"\ud800"}', 422),
        (b'{"text":"\xff"}', 422),
        (b'{"text":null}', 422),
    ],
)
def test_invalid_json_is_rejected_without_echo(body, status):
    with TestClient(create_app()) as client:
        response = client.post(TEXT, content=body, headers={"Content-Type": "Application/JSON"})
    assert response.status_code == status
    assert "discarded" not in response.text


def test_streaming_body_size_and_gzip():
    async def scenario():
        async def chunks():
            for _ in range(3):
                yield b"x" * (32 * 1024)

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
        ) as client:
            result = await client.post(
                TEXT, content=chunks(), headers={"Content-Type": "application/json"}
            )
            assert result.status_code == 413
            assert (
                await client.post(
                    TEXT, json={"text": "hello"}, headers={"Content-Encoding": "gzip"}
                )
            ).status_code == 415

    asyncio.run(scenario())


def test_untrusted_path_and_exception_are_absent_from_logs(monkeypatch, caplog):
    def failed(_value):
        raise ValueError("secret-exception-marker")

    monkeypatch.setattr("detector.api.text_signals", failed)
    with TestClient(create_app()) as client, caplog.at_level(logging.INFO, logger="uvicorn.error"):
        assert client.get("/secret-path?submitted=secret-query").status_code == 404
        response = client.post(TEXT, json={"text": "secret-body"})
    assert response.status_code == 500
    assert response.json() == {"detail": "Unexpected server error."}
    assert "secret-" not in caplog.text
    logs = [json.loads(record.message) for record in caplog.records]
    assert [entry["route"] for entry in logs] == ["unmatched", TEXT]
