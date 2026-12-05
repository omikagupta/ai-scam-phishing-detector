"""Run with the account stack enabled, inside its API container."""

import hashlib
import http.client
import json
import os
import secrets
from http.cookies import SimpleCookie
from pathlib import Path

import psycopg

ROOT = "/api/v1/account/"
ORIGIN = os.environ["ACCOUNT_ORIGIN"]
MARKER = "private-phase-check-" + secrets.token_hex(6)
PASSWORD = secrets.token_urlsafe(18)


def call(path, body=None, session=None, *, origin=ORIGIN, csrf=True, save=False):
    headers = {}
    cookie, token = session or ("", "")
    if cookie:
        headers["Cookie"] = cookie
    if body is not None:
        headers.update({"Content-Type": "application/json", "Origin": origin})
        if csrf and token:
            headers["X-CSRF-Token"] = token
        if save:
            headers["X-Save-Assessment"] = "1"
    connection = http.client.HTTPConnection("127.0.0.1", 8000, timeout=7)
    try:
        connection.request(
            "GET" if body is None else "POST",
            path,
            None if body is None else json.dumps(body),
            headers,
        )
        reply = connection.getresponse()
        raw = reply.read()
        assert MARKER.encode() not in raw and PASSWORD.encode() not in raw
        return reply.status, json.loads(raw) if raw else None, reply.getheader("Set-Cookie")
    finally:
        connection.close()


def identity(username):
    return {"username": username, "password": PASSWORD}


def login(username):
    code, result, header = call(ROOT + "login", identity(username))
    assert code == 200
    jar = SimpleCookie()
    jar.load(header)
    cookie = jar["__Host-signal_session"]
    assert cookie["secure"] and cookie["httponly"] and cookie["samesite"] == "strict"
    assert cookie["path"] == "/" and not cookie["domain"]
    return ("__Host-signal_session=" + cookie.value, result["csrf"])


def db():
    password = Path(os.environ["DATABASE_PASSWORD_FILE"]).read_text().strip()
    return psycopg.connect(os.environ["DATABASE_URL"], password=password)


def main():
    assert call(ROOT + "session")[1] == {"available": True, "account": None}
    alice, bob = ("phase_" + secrets.token_hex(6) for _ in range(2))
    assert call(ROOT + "register", identity(alice), origin="https://untrusted.example")[0] == 403
    assert call(ROOT + "register", identity(alice))[0] == 201
    assert call(ROOT + "register", identity(bob))[0] == 201
    first, second = login(alice), login(bob)
    assert call(ROOT + "session", session=first)[1]["csrf"] == first[1]
    assert call(ROOT + "history", session=None)[0] == 401

    analyze = "/api/v1/analyze/text"
    assert call(analyze, {"text": MARKER}, first)[0] == 200
    assert call(ROOT + "history", session=first)[1] == []
    assert call(analyze, {"text": MARKER}, first, csrf=False, save=True)[0] == 403
    assert (
        call(analyze, {"text": MARKER}, first, origin="https://untrusted.example", save=True)[0]
        == 403
    )
    code, result, _ = call(analyze, {"text": MARKER}, first, save=True)
    assert code == 200 and result["risk_score"] is None
    item = {"id": result["analysis_id"]}
    assert (
        call(ROOT + "history?kind=text&band=low&q=rules", session=first)[1][0]["id"] == item["id"]
    )
    assert call(ROOT + "history?q=%25", session=first)[1] == []
    assert call(ROOT + "history", session=second)[1] == []
    assert call(ROOT + "history/delete", item, second)[0] == 404
    assert call(ROOT + "history/delete", item, first, csrf=False)[0] == 403
    assert call(ROOT + "history/delete", item, first)[0] == 204
    assert call(ROOT + "history", session=first)[1] == []

    assert call(analyze, {"text": MARKER}, first, save=True)[0] == 200
    assert call(ROOT + "history/clear", {}, first)[0] == 204
    assert call(ROOT + "history", session=first)[1] == []
    assert call(analyze, {"text": MARKER}, first, save=True)[0] == 200
    token = first[0].split("=", 1)[1]
    with db() as conn:
        digest = hashlib.sha256(token.encode()).digest()
        assert (
            conn.execute(
                "SELECT token_hash FROM sessions WHERE token_hash = %s", (digest,)
            ).fetchone()[0]
            == digest
        )
        conn.execute(
            "UPDATE assessment_history SET created_at = now() - interval '31 days' "
            "WHERE user_id = (SELECT id FROM accounts WHERE username = %s)",
            (alice,),
        )
    assert call(ROOT + "history", session=first)[1] == []
    assert call(ROOT + "delete", {"password": PASSWORD}, first)[0] == 204
    assert call(ROOT + "history", session=first)[0] == 401
    with db() as conn:
        assert (
            conn.execute("SELECT id FROM accounts WHERE username = %s", (alice,)).fetchone() is None
        )
        assert (
            conn.execute(
                "SELECT token_hash FROM sessions WHERE token_hash = %s", (digest,)
            ).fetchone()
            is None
        )
        conn.execute(
            "UPDATE sessions SET expires_at = now() WHERE user_id = (SELECT id FROM accounts WHERE username = %s)",
            (bob,),
        )
    assert call(ROOT + "history", session=second)[0] == 401
    with db() as conn:
        conn.execute(
            "UPDATE sessions SET expires_at = now() + interval '1 hour' "
            "WHERE user_id = (SELECT id FROM accounts WHERE username = %s)",
            (bob,),
        )
    assert call(ROOT + "logout", {}, second)[0] == 204
    assert call(ROOT + "history", session=second)[0] == 401
    # Account endpoints use a separate eight-per-minute peer budget.
    assert call(ROOT + "login", {"username": bob, "password": "incorrect"})[0] == 401
    assert call(ROOT + "login", {"username": bob, "password": "incorrect"})[0] == 401
    assert call(ROOT + "login", {"username": bob, "password": "incorrect"})[0] == 429
    with db() as conn:
        conn.execute("DELETE FROM accounts WHERE username = %s", (bob,))
    print("Account isolation, session lifecycle, CSRF, retention and rate limits passed.")


if __name__ == "__main__":
    main()
