"""Local PostgreSQL lifecycle and bounded password hashing."""

import asyncio
import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import psycopg
from fastapi import HTTPException
from psycopg.rows import dict_row

from detector.deletion_ledger import Ledger

MIGRATIONS = Path(__file__).with_name("migrations")
DUMMY_HASH = bytes(48)


class AccountStore:
    def __init__(self, dsn, password=None, *, private=False):
        self.dsn = dsn
        self.password = password
        self.private = private
        self.ledger = None
        self.hash_slots = asyncio.Semaphore(2)

    @classmethod
    def from_environment(cls):
        dsn = os.getenv("DATABASE_URL")
        if not dsn:
            return None
        path = os.getenv("DATABASE_PASSWORD_FILE")
        return cls(
            dsn,
            Path(path).read_text(encoding="utf-8").strip() if path else None,
            private=os.getenv("ACCOUNT_DEPLOYMENT") == "private",
        )

    @asynccontextmanager
    async def connect(self):
        try:
            async with await psycopg.AsyncConnection.connect(
                self.dsn,
                password=self.password,
                row_factory=dict_row,
                connect_timeout=2,
                options="-c statement_timeout=2500 -c lock_timeout=1500",
            ) as connection:
                yield connection
        except psycopg.Error:
            raise HTTPException(503, "Account storage is temporarily unavailable.") from None

    async def record_deletions(self, records):
        if self.private and records:
            try:
                await asyncio.to_thread(self.ledger.update, records)
            except (OSError, ValueError, sqlite3.Error):
                raise HTTPException(
                    503, "Deletion verification is temporarily unavailable."
                ) from None

    async def verify_ledger(self):
        try:
            await asyncio.to_thread(self.ledger.health)
        except (OSError, ValueError, sqlite3.Error):
            raise HTTPException(503, "Deletion verification is temporarily unavailable.") from None

    async def heartbeat(self, audit):
        while True:
            await asyncio.sleep(30)
            try:
                await asyncio.to_thread(self.ledger.update)
            except (OSError, ValueError, sqlite3.Error):
                audit("deletion_ledger_unavailable")

    async def migrate(self):
        async with self.connect() as conn:
            await conn.execute("SELECT pg_advisory_xact_lock(782241)")
            await conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version text PRIMARY KEY, sha256 text NOT NULL, applied_at timestamptz DEFAULT now())"
            )
            applied = {
                row["version"]: row["sha256"]
                for row in await (
                    await conn.execute("SELECT version, sha256 FROM schema_migrations")
                ).fetchall()
            }
            files = sorted(MIGRATIONS.glob("*.sql"))
            if not files or set(applied) - {path.name for path in files}:
                raise RuntimeError("Unsupported account schema")
            for path in files:
                content = path.read_bytes()
                # Git checkouts may normalize line endings differently.
                content = content.replace(b"\r\n", b"\n")
                checksum = hashlib.sha256(content).hexdigest()
                if path.name in applied:
                    if applied[path.name] != checksum:
                        raise RuntimeError("Account migration checksum mismatch")
                    continue
                await conn.execute(content.decode("utf-8"))
                await conn.execute(
                    "INSERT INTO schema_migrations (version, sha256) VALUES (%s, %s)",
                    (path.name, checksum),
                )
            if self.private:
                await conn.execute("GRANT SELECT ON schema_migrations TO signal_runtime")
                await conn.execute(
                    "GRANT SELECT, INSERT, DELETE ON accounts, sessions, assessment_history "
                    "TO signal_runtime"
                )
                await conn.execute(
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON login_budget TO signal_runtime"
                )

    async def verify_schema(self):
        expected = {
            path.name: hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for path in MIGRATIONS.glob("*.sql")
        }
        async with self.connect() as conn:
            rows = await (
                await conn.execute("SELECT version, sha256 FROM schema_migrations")
            ).fetchall()
        if not expected or expected != {row["version"]: row["sha256"] for row in rows}:
            raise RuntimeError("Account schema is not at the expected revision")

    async def admit_login(self, digest):
        # A fixed bucket count bounds storage even during distributed abuse.
        if not self.password:
            raise HTTPException(503, "Shared login protection is unavailable.")
        keyed = hmac.digest(self.password.encode(), b"login-budget:" + digest, "sha256")
        bucket = int.from_bytes(keyed[:2], "big")
        async with self.connect() as conn:
            cursor = await conn.execute(
                "INSERT INTO login_budget (bucket, expires_at, attempts) "
                "VALUES (%s, now() + interval '5 minutes', 1) ON CONFLICT (bucket) DO UPDATE SET "
                "attempts = CASE WHEN login_budget.expires_at <= now() THEN 1 "
                "ELSE login_budget.attempts + 1 END, "
                "expires_at = CASE WHEN login_budget.expires_at <= now() "
                "THEN EXCLUDED.expires_at ELSE login_budget.expires_at END "
                "WHERE login_budget.expires_at <= now() OR login_budget.attempts < 10",
                (bucket,),
            )
            return cursor.rowcount == 1

    async def cleanup(self):
        async with self.connect() as conn:
            locked = await (
                await conn.execute("SELECT pg_try_advisory_xact_lock(782243) AS locked")
            ).fetchone()
            if not locked["locked"]:
                return
            await conn.execute("DELETE FROM login_budget WHERE expires_at <= now()")
            await conn.execute("DELETE FROM sessions WHERE expires_at <= now()")
            await conn.execute(
                "DELETE FROM assessment_history WHERE created_at <= now() - interval '30 days'"
            )

    async def derive(self, password, salt):
        await self.hash_slots.acquire()

        def work():
            return hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt,
                n=32768,
                r=8,
                p=3,
                maxmem=64 * 1024 * 1024,
                dklen=32,
            )

        task = asyncio.create_task(asyncio.to_thread(work))

        def release(done):
            self.hash_slots.release()
            if not done.cancelled():
                done.exception()

        task.add_done_callback(release)
        return await asyncio.shield(task)

    async def hash_password(self, password):
        salt = secrets.token_bytes(16)
        return salt + await self.derive(password, salt)

    async def verify_password(self, password, stored):
        candidate = stored if stored is not None else DUMMY_HASH
        digest = await self.derive(password, candidate[:16])
        return hmac.compare_digest(digest, candidate[16:]) and stored is not None

    @asynccontextmanager
    async def lifecycle(self, audit):
        if self.private:
            await self.verify_schema()
            self.ledger = Ledger.from_paths(
                os.environ["DELETION_LEDGER_PATH"],
                os.environ["DELETION_WITNESS_PATH"],
                os.environ["DELETION_KEY_FILE"],
            )
            try:
                await asyncio.to_thread(self.ledger.verified)
            except (OSError, ValueError, sqlite3.Error):
                raise RuntimeError("Deletion ledger startup verification failed.") from None
        else:
            await self.migrate()
        await self.cleanup()

        async def housekeeping():
            while True:
                await asyncio.sleep(3600)
                try:
                    await self.cleanup()
                except HTTPException:
                    audit("retention_retry")

        tasks = [asyncio.create_task(housekeeping())]
        if self.private:
            tasks.append(asyncio.create_task(self.heartbeat(audit)))
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            with suppress(asyncio.CancelledError):
                await asyncio.gather(*tasks)


if __name__ == "__main__":
    store = AccountStore.from_environment()
    if not store or not store.private:
        raise SystemExit("Use the private migration service configuration.")
    try:
        asyncio.run(store.migrate())
    except (HTTPException, OSError, RuntimeError):
        raise SystemExit("Account schema migration failed.") from None
