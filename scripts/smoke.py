"""Check the loopback Compose gateway using reserved examples."""

import json
from http.client import HTTPConnection


def request(method, path, payload=None):
    connection = HTTPConnection("127.0.0.1", 8080, timeout=8)
    try:
        headers = {"Content-Type": "application/json"} if payload else {}
        connection.request(method, path, json.dumps(payload) if payload else None, headers)
        response = connection.getresponse()
        raw = response.read()
        return response.status, json.loads(raw) if raw else None
    finally:
        connection.close()


assert request("GET", "/health/ready")[1]["status"] == "ready"
for method, value in [("text", "Final warning: verify your account."),
                      ("url", "http://support.example@billing.example:8080/")]:
    status, result = request("POST", "/api/v1/analyze/" + method, {method: value})
    assert status == 200 and result["risk_band"] == "high" and result["risk_score"] is None
    feedback = {"analysis_id": result["analysis_id"], "reason": "unclear", "consent": True}
    assert request("POST", "/api/v1/feedback", feedback)[0] == 204
    assert request("POST", "/api/v1/feedback", feedback)[0] == 409
print("Gateway readiness, both analysis modes, and one-time feedback passed.")
