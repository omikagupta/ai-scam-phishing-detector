"""Run inside a disposable demo container with only 127.0.0.2 trusted."""

import http.client
import json
import socket
import time


def request(path, *, peer="127.0.0.2", chain=None, payload=None):
    headers = {"Content-Type": "application/json"}
    if chain:
        headers["X-Forwarded-For"] = chain
    conn = http.client.HTTPConnection(
        "127.0.0.1", 10000, source_address=(peer, 0), timeout=5
    )
    try:
        conn.request("GET" if payload is None else "POST", path, payload, headers)
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


for _ in range(40):
    try:
        if request("/health/ready")[0] == 200:
            break
    except OSError:
        pass
    time.sleep(0.25)
else:
    raise AssertionError("Demo failed readiness")

assert request("/")[0] == 200
body = json.dumps({"text": "Synthetic demo: verify your account now."})
endpoint = "/api/v1/analyze/text"
assert request(endpoint, peer="127.0.0.3", chain="192.0.2.3", payload=body)[0] == 403
assert request(endpoint, payload=body)[0] == 403
assert request(endpoint, chain="127.0.0.2", payload=body)[0] == 403

for path in (
    "/api/v1/account/session",
    "/api/v1/account/login",
    "/api/v1/account/history",
    "/api/v1/%61ccount/delete",
    "/openapi.json",
    "/internal/metrics",
):
    assert request(path, chain="192.0.2.1")[0] == 404
    assert request(path, chain="192.0.2.1", payload="{}")[0] == 404
api = http.client.HTTPConnection("127.0.0.1", 8000, timeout=5)
try:
    api.request("GET", "/api/v1/account/session")
    assert api.getresponse().status == 404
finally:
    api.close()

# All forged leftmost addresses still share one effective client's quota.
codes = [
    request(endpoint, chain=f"198.51.100.{i}, 192.0.2.1, 127.0.0.2", payload=body)[0]
    for i in range(1, 13)
]
assert codes[0] == 200 and 429 in codes
status, response = request(
    "/api/v1/analyze/url",
    chain="192.0.2.2, 127.0.0.2",
    payload=json.dumps({"url": "http://support.example@billing.example:8080/"}),
)
assert status == 200 and json.loads(response)["risk_score"] is None
container_ip = socket.gethostbyname(socket.gethostname())
assert not container_ip.startswith("127.")
try:
    socket.create_connection((container_ip, 8000), timeout=1).close()
except ConnectionRefusedError:
    pass
else:
    raise AssertionError("FastAPI is reachable on the container network interface")
print(
    "Anonymous routes, direct-peer rejection, forged header quota and independent quota passed."
)
