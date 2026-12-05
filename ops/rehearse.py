"""Offline Phase 6 rehearsal against a dedicated private Compose project."""

import argparse
import http.client
import ipaddress
import json
import os
import secrets
import ssl
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from ops.backup import (
    capture,
    checked,
    decrypt,
    docker,
    encrypt,
    ledger_from_environment,
    restore,
)

PROJECT = os.getenv("REHEARSAL_PROJECT", "signal-private")
PORT = int(os.getenv("PRIVATE_PORT", "8443"))
ORIGIN = f"https://127.0.0.1:{PORT}"
SECRET_DIR = Path(os.getenv("PRIVATE_SECRET_DIR", "data/private"))
ACCOUNT = "/api/v1/account/"
ANALYZE = "/api/v1/analyze/text"
MARKER = "phase6-probe-" + secrets.token_hex(6)
PASSWORD = secrets.token_urlsafe(20)
REPLICA_CODE = (
    "import http.client,json,sys;"
    "verb,path,body,headers=json.load(sys.stdin);"
    "conn=http.client.HTTPConnection('127.0.0.1',8000,timeout=7);"
    "conn.request(verb,path,body,headers); response=conn.getresponse();"
    "print(json.dumps([response.status,response.read().decode(),response.getheader('set-cookie')]))"
)


def prepare():
    SECRET_DIR.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in (
        "admin-password",
        "migration-password",
        "runtime-password",
        "backup-key",
        "ledger-key",
    ):
        (SECRET_DIR / name).write_text(secrets.token_hex(32), encoding="ascii")
    ledger = ledger_from_environment()
    for path in (ledger.data, ledger.witness):
        path.parent.mkdir(mode=0o700)
        # Disposable local fixture. The enclosing secret directory is owner-only.
        path.parent.chmod(0o777)
    ledger.initialize()
    for path in (ledger.data, ledger.witness):
        path.chmod(0o666)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "Signal Check local rehearsal")]
    )
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=2))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    (SECRET_DIR / "tls.crt").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (SECRET_DIR / "tls.key").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    print("Disposable rehearsal secrets generated in ignored local storage.")


def compose(*args):
    prefix = docker(PROJECT)
    return prefix[: prefix.index("exec")] + list(args)


def execute(*args, data=None):
    result = subprocess.run(
        compose(*args),
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=90,
        check=False,
    )
    if result.returncode:
        raise RuntimeError("The private Compose command failed.")
    return result.stdout


def tls_request(path, *, verb="GET", body=None, headers=None):
    context = ssl.create_default_context(cafile=str(SECRET_DIR / "tls.crt"))
    with_connection = http.client.HTTPSConnection(
        "127.0.0.1", PORT, context=context, timeout=8
    )
    try:
        with_connection.request(verb, path, body, headers or {})
        response = with_connection.getresponse()
        return (
            response.status,
            response.read().decode(),
            response.getheader("set-cookie"),
        )
    finally:
        with_connection.close()


def call(
    path,
    payload=None,
    *,
    session=None,
    replica=None,
    save=False,
    origin=ORIGIN,
    csrf=True,
    forwarded=None,
):
    headers = {}
    cookie, token = session or ("", "")
    if cookie:
        headers["Cookie"] = cookie
    if payload is not None:
        headers.update({"Content-Type": "application/json", "Origin": origin})
        if token and csrf:
            headers["X-CSRF-Token"] = token
        if save:
            headers["X-Save-Assessment"] = "1"
    if forwarded:
        headers["X-Forwarded-For"] = forwarded
    verb = "GET" if payload is None else "POST"
    body = None if payload is None else json.dumps(payload)
    if replica:
        packed = json.dumps([verb, path, body, headers]).encode()
        status, raw, header = json.loads(
            execute(
                "exec",
                "-T",
                "--index",
                str(replica),
                "api",
                "python",
                "-c",
                REPLICA_CODE,
                data=packed,
            )
        )
    else:
        status, raw, header = tls_request(path, verb=verb, body=body, headers=headers)
    if raw.startswith(("{", "[")):
        return status, json.loads(raw), header
    return status, None, header


def sql(statement, database="signal"):
    return (
        checked(
            docker(
                PROJECT,
                "psql",
                "-XAt",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                "postgres",
                "-d",
                database,
                "-c",
                statement,
            )
        )
        .decode()
        .strip()
    )


def register(username):
    payload = {"username": username, "password": PASSWORD}
    assert call(ACCOUNT + "register", payload)[0] == 201
    status, output, cookie = call(ACCOUNT + "login", payload)
    assert status == 200 and all(
        flag in cookie for flag in ("Secure", "HttpOnly", "SameSite=strict")
    )
    return cookie.split(";", 1)[0], output["csrf"]


def runtime_permissions():
    code = """
import os
from pathlib import Path
import psycopg
password = Path(os.environ["DATABASE_PASSWORD_FILE"]).read_text().strip()
with psycopg.connect(os.environ["DATABASE_URL"], password=password, autocommit=True) as conn:
    for statement in ("CREATE TABLE forbidden_phase6_probe (id int)",
                      "DELETE FROM schema_migrations", "UPDATE accounts SET username = 'denied'"):
        try:
            conn.execute(statement)
        except psycopg.errors.InsufficientPrivilege:
            continue
        raise AssertionError("Unexpected runtime privilege")
"""
    execute("exec", "-T", "api", "python", "-", data=code.encode())


def verify_forwarding():
    context = ssl.create_default_context(cafile=str(SECRET_DIR / "tls.crt"))
    connection = http.client.HTTPSConnection(
        "127.0.0.1", PORT, context=context, timeout=8
    )
    try:
        for index in range(10):
            connection.request(
                "POST",
                ACCOUNT + "login",
                "{",
                {
                    "Origin": ORIGIN,
                    "Content-Type": "application/json",
                    "X-Forwarded-For": f"192.0.2.{index + 1}",
                },
            )
            response = connection.getresponse()
            response.read()
            if response.status == 429:
                return
            assert response.status == 422
    finally:
        connection.close()
    raise AssertionError(
        "Forged forwarding headers escaped the shared gateway peer budget"
    )


def verify_replica_shutdown():
    ids = execute("ps", "-q", "api").decode().splitlines()
    assert len(ids) == 2
    victim = ids[-1]
    checked(["docker", "stop", "--time", "12", victim])
    try:
        # The app shuts down within its grace period, and the gateway still has a live backend.
        inspect = checked(
            ["docker", "inspect", "--format", "{{.State.ExitCode}}", victim]
        )
        assert inspect.strip() in {b"0", b"143"}
        for _ in range(12):
            if call("/health/ready")[0] == 200:
                break
            time.sleep(1)
        else:
            raise AssertionError("Gateway did not recover with one replica stopped")
    finally:
        checked(["docker", "start", victim])


def verify():
    assert call("/health/ready")[0] == 200
    assert call("/internal/metrics")[0] == 404
    assert (
        tls_request(
            ANALYZE,
            verb="POST",
            body='{"text":',
            headers={"Content-Type": "application/json"},
        )[0]
        == 422
    )
    runtime_permissions()
    suffix = secrets.token_hex(5)
    first, second = register("p6a_" + suffix), register("p6b_" + suffix)
    assert call(ACCOUNT + "session", session=first, replica=1)[1]["account"]
    assert call(ACCOUNT + "session", session=first, replica=2)[1]["account"]
    assert call(ACCOUNT + "history", session=second, replica=2)[1] == []
    assert (
        call(
            ANALYZE, {"text": MARKER}, session=first, save=True, csrf=False, replica=2
        )[0]
        == 403
    )
    assert (
        call(
            ANALYZE,
            {"text": MARKER},
            session=first,
            save=True,
            origin="https://other.test",
            replica=2,
        )[0]
        == 403
    )
    status, analysis, _ = call(
        ANALYZE, {"text": MARKER}, session=first, save=True, replica=1
    )
    status2, preserved, _ = call(
        ANALYZE, {"text": MARKER}, session=first, save=True, replica=2
    )
    assert status == status2 == 200 and analysis["risk_score"] is None
    assert (
        call(
            ACCOUNT + "history/delete",
            {"id": analysis["analysis_id"]},
            session=second,
            replica=2,
        )[0]
        == 404
    )
    payload = {"username": "unknown_" + suffix, "password": PASSWORD}
    for index in range(10):
        assert call(ACCOUNT + "login", payload, replica=1 + index % 2)[0] == 401
    assert call(ACCOUNT + "login", payload, replica=2)[0] == 429
    metrics = call("/internal/metrics", replica=2)[1]
    assert any(
        row["route"] == ACCOUNT + "login" and row["status"] == "401"
        for row in metrics["requests"]
    )
    assert MARKER not in json.dumps(metrics)
    sql(
        "INSERT INTO assessment_history (id,user_id,kind,band,version,created_at) "
        "SELECT gen_random_uuid(),id,'url','low','rules-v1',now()-interval '31 days' "
        f"FROM accounts WHERE username = 'p6a_{suffix}'"
    )

    key = bytes.fromhex((SECRET_DIR / "backup-key").read_text())
    encrypted_file = SECRET_DIR / f"rehearsal-{suffix}.enc"
    ledger = ledger_from_environment()
    with encrypted_file.open("xb") as stream:
        stream.write(encrypt(capture(PROJECT, ledger), key))
    archive = encrypted_file.read_bytes()
    try:
        decrypt(archive[:-1] + bytes([archive[-1] ^ 1]), key)
    except ValueError:
        pass
    else:
        raise AssertionError("Tampered encrypted backup accepted")
    witness = ledger.witness
    detached = witness.with_suffix(".detached")
    witness.rename(detached)
    try:
        assert call("/health/ready", replica=1)[0] == 503
        assert call(ANALYZE, {"text": MARKER}, replica=2)[0] == 200
        assert (
            call(
                ACCOUNT + "history/delete",
                {"id": analysis["analysis_id"]},
                session=first,
                replica=1,
            )[0]
            == 503
        )
        assert (
            sql(
                "SELECT count(*) FROM assessment_history WHERE id = "
                f"'{analysis['analysis_id']}'"
            )
            == "1"
        )
    finally:
        detached.rename(witness)
    cutoff = int(time.time())
    assert (
        call(
            ACCOUNT + "history/delete",
            {"id": analysis["analysis_id"]},
            session=first,
            replica=1,
        )[0]
        == 204
    )
    assert (
        call(ACCOUNT + "delete", {"password": PASSWORD}, session=second, replica=2)[0]
        == 204
    )
    assert call(ACCOUNT + "session", session=second, replica=1)[1]["account"] is None
    target = "signal_restore_" + suffix
    receipt, _ = ledger.verified(cutoff=cutoff)
    restore(PROJECT, target, decrypt(archive, key), ledger, cutoff, receipt)
    assert sql("SELECT count(*) FROM sessions", target) == "0"
    assert (
        sql(f"SELECT datconnlimit FROM pg_database WHERE datname = '{target}'", target)
        == "0"
    )
    assert (
        sql(
            f"SELECT username FROM accounts WHERE username IN ('p6a_{suffix}', 'p6b_{suffix}')",
            target,
        )
        == f"p6a_{suffix}"
    )
    assert (
        sql(
            "SELECT h.id FROM assessment_history h JOIN accounts a ON a.id = h.user_id "
            f"WHERE a.username = 'p6a_{suffix}'",
            target,
        )
        == preserved["analysis_id"]
    )

    execute("stop", "db")
    try:
        assert call("/health/ready", replica=1)[0] == 503
        assert call("/internal/metrics", replica=1)[1]["database_ready"] is False
        assert call(ANALYZE, {"text": MARKER}, replica=1)[0] == 200
    finally:
        execute("start", "db")
    for _ in range(20):
        if call("/health/ready", replica=1)[0] == 200:
            break
        time.sleep(1)
    else:
        raise AssertionError("Database readiness did not recover")
    assert call("/internal/metrics", replica=1)[1]["database_ready"] is True
    assert call(ACCOUNT + "logout", {}, session=first, replica=2)[0] == 204
    assert call(ACCOUNT + "history", session=first, replica=1)[0] == 401
    verify_forwarding()
    verify_replica_shutdown()
    logs = execute("logs", "--no-color").decode()
    assert all(
        value not in logs for value in (MARKER, PASSWORD, first[0].split("=", 1)[1])
    )
    print(
        "Private TLS, isolated roles, two-replica sessions and login limit, encrypted restore, erasure and DB recovery passed."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "verify"])
    args = parser.parse_args()
    (prepare if args.action == "prepare" else verify)()
