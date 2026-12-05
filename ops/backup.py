"""Encrypted private-stack backup and restore into an isolated database."""

import argparse
import os
import re
import subprocess
from pathlib import Path
from threading import Timer

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"signal-check-backup-v1\n"
LIMIT = 64 * 1024 * 1024
UUID = re.compile(rb"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")


def docker(project, *args):
    return [
        "docker",
        "compose",
        "-p",
        project,
        "-f",
        "compose.yaml",
        "-f",
        "compose.accounts.yaml",
        "-f",
        "compose.private.yaml",
        "exec",
        "-T",
        "db",
        *args,
    ]


def checked(command, payload=None):
    result = subprocess.run(
        command,
        input=payload,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=90,
        check=False,
    )
    if result.returncode:
        raise ValueError(
            "Database operation failed. Inspect isolated environment status."
        )
    return result.stdout


def dump(project):
    # The dump client writes a bounded stream; no plaintext archive is written to disk.
    with subprocess.Popen(
        docker(project, "pg_dump", "-U", "postgres", "-Fc", "signal"),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as process:
        timeout = Timer(60, process.kill)
        timeout.start()
        try:
            archive = process.stdout.read(LIMIT + 1)
            if len(archive) > LIMIT or process.wait(timeout=60):
                raise ValueError("Backup exceeds the local limit or pg_dump failed.")
            return archive
        finally:
            timeout.cancel()
            if process.poll() is None:
                process.kill()


def encrypt(archive, key):
    nonce = os.urandom(12)
    return MAGIC + nonce + AESGCM(key).encrypt(nonce, archive, MAGIC)


def decrypt(data, key):
    if not data.startswith(MAGIC) or len(data) < len(MAGIC) + 28:
        raise ValueError("Unrecognized backup envelope.")
    nonce = data[len(MAGIC) : len(MAGIC) + 12]
    try:
        return AESGCM(key).decrypt(nonce, data[len(MAGIC) + 12 :], MAGIC)
    except InvalidTag:
        raise ValueError("Backup integrity verification failed.") from None


def active_ids(project):
    # A single SQL statement gives both allowlists one PostgreSQL snapshot.
    reply = checked(
        docker(
            project,
            "psql",
            "-XAt",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            "signal",
            "-c",
            "SELECT 'a:' || id::text FROM accounts UNION ALL SELECT 'h:' || id::text "
            "FROM assessment_history WHERE created_at > now() - interval '30 days'",
        )
    )
    groups = {b"a": [], b"h": []}
    for row in reply.splitlines():
        kind, sep, ident = row.partition(b":")
        if not sep or kind not in groups or not UUID.fullmatch(ident):
            raise ValueError("Unexpected authoritative reconciliation data.")
        groups[kind].append(ident)
    return groups


def restore(project, target, archive):
    if not re.fullmatch(r"signal_restore_[a-z0-9_]{1,32}", target):
        raise ValueError("Restore target must be a new signal_restore_* database.")
    allowed = active_ids(project)
    checked(docker(project, "createdb", "-U", "postgres", target))
    checked(
        docker(
            project,
            "psql",
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            target,
            "-c",
            f"REVOKE CONNECT ON DATABASE {target} FROM PUBLIC",
        )
    )
    checked(
        docker(
            project,
            "pg_restore",
            "-U",
            "postgres",
            "-d",
            target,
            "--exit-on-error",
            "--single-transaction",
            "--no-owner",
            "--no-acl",
        ),
        archive,
    )
    instructions = (
        b"BEGIN;\nCREATE TEMP TABLE surviving_accounts(id uuid PRIMARY KEY);\n"
        b"CREATE TEMP TABLE surviving_history(id uuid PRIMARY KEY);\n"
        b"COPY surviving_accounts FROM STDIN;\n"
        + b"".join(x + b"\n" for x in allowed[b"a"])
        + b"\\.\nCOPY surviving_history FROM STDIN;\n"
        + b"".join(x + b"\n" for x in allowed[b"h"])
        + b"\\.\nDELETE FROM sessions;\nDELETE FROM login_budget;\n"
        + b"DELETE FROM accounts a WHERE NOT EXISTS (SELECT 1 FROM surviving_accounts s WHERE s.id = a.id);\n"
        + b"DELETE FROM assessment_history h WHERE created_at <= now() - interval '30 days' "
        + b"OR NOT EXISTS (SELECT 1 FROM surviving_history s WHERE s.id = h.id);\nCOMMIT;\n"
    )
    checked(
        docker(
            project,
            "psql",
            "-Xq",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            target,
        ),
        instructions,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["backup", "restore"])
    parser.add_argument("--project", default="signal-private")
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--target")
    parser.add_argument("--confirm-writes-frozen", action="store_true")
    args = parser.parse_args()
    try:
        with args.key.open("rb") as key_file:
            key = bytes.fromhex(key_file.read(129).decode("ascii").strip())
        if len(key) != 32:
            raise ValueError("Use a 32-byte hex-encoded backup key.")
        if args.operation == "backup":
            data = encrypt(dump(args.project), key)
            with args.archive.open("xb") as stream:
                stream.write(data)
            print("Encrypted backup written.")
        else:
            if not args.target or not args.confirm_writes_frozen:
                raise ValueError(
                    "Freeze source writes and supply a new restore target."
                )
            with args.archive.open("rb") as stream:
                data = stream.read(LIMIT + 128)
            if len(data) >= LIMIT + 128:
                raise ValueError("Backup exceeds the local limit.")
            restore(args.project, args.target, decrypt(data, key))
            print("Isolated restore reconciled; sessions invalidated.")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        parser.exit(1, "Backup or restore failed. Keep the restore target isolated.\n")


if __name__ == "__main__":
    main()
