"""Encrypted private-stack backup and restore into an isolated database."""

import argparse
import json
import os
import re
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path
from threading import Timer

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.detector.deletion_ledger import Ledger

MAGIC = b"signal-check-backup-v2\n"
LIMIT = 64 * 1024 * 1024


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


def ledger_from_environment():
    secrets = Path(os.getenv("PRIVATE_SECRET_DIR", "data/private"))
    return Ledger.from_paths(
        Path(os.getenv("PHASE_LEDGER_DIR", str(secrets / "ledger"))) / "events.sqlite",
        Path(os.getenv("PHASE_WITNESS_DIR", str(secrets / "witness")))
        / "witness.sqlite",
        secrets / "ledger-key",
    )


def capture(project, ledger):
    anchor, _ = ledger.verified()
    return (
        json.dumps(anchor[:3], separators=(",", ":")).encode() + b"\n" + dump(project)
    )


def restore(project, target, payload, ledger, cutoff, receipt=None):
    if not re.fullmatch(r"signal_restore_[a-z0-9_]{1,32}", target):
        raise ValueError("Restore target must be a new signal_restore_* database.")
    header, separator, archive = payload.partition(b"\n")
    if not separator or len(header) > 256 or not archive.startswith(b"PGDMP"):
        raise ValueError("Backup has no valid ledger anchor.")
    anchor = json.loads(header)
    if type(anchor) is not list or len(anchor) != 3:
        raise ValueError("Invalid backup ledger anchor.")
    _, records = ledger.verified(anchor=anchor, cutoff=cutoff, receipt=receipt)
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
            "postgres",
            "-c",
            f"CREATE DATABASE {target} CONNECTION LIMIT 0",
        )
    )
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
        b"BEGIN;\nCREATE TEMP TABLE deleted_accounts(id uuid PRIMARY KEY);\n"
        b"CREATE TEMP TABLE deleted_history(id uuid PRIMARY KEY);\n"
        b"COPY deleted_accounts FROM STDIN;\n"
        + b"".join(x.encode("ascii") + b"\n" for x in sorted(records["account"]))
        + b"\\.\nCOPY deleted_history FROM STDIN;\n"
        + b"".join(x.encode("ascii") + b"\n" for x in sorted(records["history"]))
        + b"\\.\nDELETE FROM sessions;\nDELETE FROM login_budget;\n"
        + b"DELETE FROM accounts a WHERE EXISTS (SELECT 1 FROM deleted_accounts s WHERE s.id = a.id);\n"
        + b"DELETE FROM assessment_history h WHERE created_at <= now() - interval '30 days' "
        + b"OR EXISTS (SELECT 1 FROM deleted_history s WHERE s.id = h.id);\nCOMMIT;\n"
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
    parser.add_argument(
        "operation",
        choices=["backup", "restore", "freeze-receipt", "initialize-ledger"],
    )
    parser.add_argument("--project", default="signal-private")
    parser.add_argument("--key", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--target")
    parser.add_argument(
        "--receipt", type=Path, help="Trusted out-of-band freeze receipt file"
    )
    parser.add_argument(
        "--cutoff", help="Trusted freeze timestamp in ISO 8601 with offset"
    )
    parser.add_argument("--confirm-writes-frozen", action="store_true")
    parser.add_argument("--confirm-new-ledger", action="store_true")
    args = parser.parse_args()
    try:
        ledger = ledger_from_environment()
        if args.operation == "initialize-ledger":
            if not args.confirm_new_ledger:
                raise ValueError("New ledger setup requires explicit confirmation.")
            ledger.initialize()
            print("New ledger epoch initialized.")
            return
        cutoff = None
        if args.operation != "backup":
            if not args.confirm_writes_frozen or not args.cutoff:
                raise ValueError("Freeze source writes and provide a trusted cutoff.")
            moment = datetime.fromisoformat(args.cutoff)
            if moment.utcoffset() is None:
                raise ValueError("A timezone-aware cutoff is required.")
            cutoff = int(moment.timestamp())
        if args.operation == "freeze-receipt":
            if not args.receipt:
                raise ValueError("A receipt destination is required.")
            state, _ = ledger.verified(cutoff=cutoff)
            with args.receipt.open("x", encoding="ascii") as stream:
                json.dump(state, stream)
            return
        if not args.key or not args.archive:
            raise ValueError("Supply the backup key and archive paths.")
        with args.key.open("rb") as key_file:
            key = bytes.fromhex(key_file.read(129).decode("ascii").strip())
        if len(key) != 32:
            raise ValueError("Use a 32-byte hex-encoded backup key.")
        if args.operation == "backup":
            data = encrypt(capture(args.project, ledger), key)
            with args.archive.open("xb") as stream:
                stream.write(data)
            print("Encrypted backup written.")
        else:
            if not args.target or not args.receipt:
                raise ValueError(
                    "Supply a new restore target and the independent freeze receipt."
                )
            with args.receipt.open(encoding="ascii") as stream:
                receipt = json.loads(stream.read(512))
            if not isinstance(receipt, list):
                raise ValueError("Invalid freeze receipt.")
            with args.archive.open("rb") as stream:
                data = stream.read(LIMIT + 512)
            if len(data) >= LIMIT + 512:
                raise ValueError("Backup exceeds the local limit.")
            restore(
                args.project, args.target, decrypt(data, key), ledger, cutoff, receipt
            )
            print("Isolated restore reconciled; sessions invalidated.")
    except (OSError, ValueError, sqlite3.Error, subprocess.TimeoutExpired):
        parser.exit(1, "Backup or restore failed. Keep the restore target isolated.\n")


if __name__ == "__main__":
    main()
