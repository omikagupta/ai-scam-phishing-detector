"""Verify fixed-schema diagnostics against the running local Compose gateway."""

import http.client
import json
import subprocess
import time
import uuid
from datetime import UTC, datetime


def request(method, path, *, payload=None, headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", 8080, timeout=8)
    try:
        connection.request(method, path, payload, headers or {})
        response = connection.getresponse()
        response.read()
        return response.status
    finally:
        connection.close()


def logs(since):
    return subprocess.run(
        ["docker", "compose", "logs", "--no-color", "--no-log-prefix", "--since", since, "web"],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )


def entries(output):
    return [
        json.loads(line)
        for line in output.splitlines()
        if line.startswith('{"event":"gateway_response"')
    ]


def main():
    marker = "private-probe-" + uuid.uuid4().hex
    since = datetime.now(UTC).isoformat()
    assert request("GET", f"/{marker}?query={marker}") == 404
    assert (
        request(
            "POST",
            f"/api/v1/analyze/text?query={marker}",
            payload=json.dumps({"text": "", "unexpected": marker}),
            headers={
                "Content-Type": "application/json",
                "User-Agent": marker,
                "Referer": f"http://example.test/{marker}",
            },
        )
        == 422
    )
    assert (
        request(
            "POST",
            f"/api/v1/analyze/url?query={marker}",
            headers={"Content-Type": "application/json", "Content-Length": "65537"},
        )
        == 413
    )

    for _ in range(10):
        recent = logs(since)
        assert marker not in recent.stdout + recent.stderr
        new_entries = entries(recent.stdout)
        if len(new_entries) >= 3:
            break
        time.sleep(0.1)
    observed = set()
    for event in new_entries:
        assert set(event) == {"event", "route", "status", "duration_s", "upstream_status"}
        assert event["duration_s"] >= 0
        observed.add((event["route"], event["status"], event["upstream_status"]))
    expected = {("other", 404, ""), ("analyze_text", 422, "422"), ("analyze_url", 413, "")}
    assert expected <= observed, "Expected both gateway and upstream failure events"
    print(
        "Gateway diagnostics distinguish local and upstream failures without logging probe content."
    )


if __name__ == "__main__":
    main()
