"""HMAC-chained deletion events with a separately stored high-water witness."""

import hashlib
import hmac
import json
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from uuid import UUID, uuid4

MAX_AGE = 300
MAX_EVENTS = 1_000_000
GENESIS = "0" * 64
SCHEMA = "CREATE TABLE state (singleton INTEGER PRIMARY KEY CHECK (singleton=1), doc TEXT NOT NULL)"
EVENTS = "CREATE TABLE events (seq INTEGER PRIMARY KEY, kind TEXT, ident TEXT, mac TEXT)"


class LedgerError(ValueError):
    pass


class Ledger:
    def __init__(self, data, witness, key, clock=time.time):
        self.data, self.witness = Path(data), Path(witness)
        if len(key) != 32 or self.data.resolve() == self.witness.resolve():
            raise LedgerError("Ledger requires distinct stores and a 32-byte key")
        self.key, self.clock = key, clock

    @classmethod
    def from_paths(cls, data, witness, key_file):
        return cls(data, witness, bytes.fromhex(Path(key_file).read_text(encoding="ascii").strip()))

    def mac(self, domain, *fields):
        data = json.dumps([domain, *fields], separators=(",", ":")).encode()
        return hmac.digest(self.key, data, hashlib.sha256).hex()

    def connection(self, path):
        if not path.is_file():
            raise LedgerError("Deletion ledger or witness is missing")
        return sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=0.75)

    def put(self, conn, identity, seq, head, stamp):
        fields = (identity, seq, head, stamp)
        doc = json.dumps([*fields, self.mac("checkpoint", *fields)], separators=(",", ":"))
        conn.execute("INSERT OR REPLACE INTO state VALUES (1, ?)", (doc,))

    def checkpoint(self, conn):
        row = conn.execute("SELECT doc FROM state WHERE singleton=1").fetchone()
        if not row:
            raise LedgerError("Missing ledger checkpoint")
        try:
            identity, seq, head, stamp, signature = json.loads(row[0])
            valid = (
                TypeCheck.identity(identity)
                and type(seq) is int
                and 0 <= seq <= MAX_EVENTS
                and TypeCheck.digest(head)
                and type(stamp) is int
                and isinstance(signature, str)
                and hmac.compare_digest(
                    signature, self.mac("checkpoint", identity, seq, head, stamp)
                )
                and (seq != 0 or head == GENESIS)
            )
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise LedgerError("Invalid ledger checkpoint")
        return identity, seq, head, stamp

    def initialize(self):
        identity, stamp = str(uuid4()), int(self.clock())
        for path, events in ((self.data, True), (self.witness, False)):
            # Exclusive create: never silently replace a lost or older side of an existing ledger.
            with path.open("xb"):
                pass
            with closing(self.connection(path)) as conn, conn:
                conn.execute(SCHEMA)
                if events:
                    conn.execute(EVENTS)
                self.put(conn, identity, 0, GENESIS, stamp)
        return identity

    def pair(self, data, witness):
        left, right = self.checkpoint(data), self.checkpoint(witness)
        if left != right:
            raise LedgerError("Deletion ledger and independent witness disagree")
        return left

    def require_fresh(self, stamp, cutoff=None):
        now = int(self.clock())
        if stamp > now or now - stamp > MAX_AGE or (cutoff is not None and stamp < cutoff):
            raise LedgerError("Deletion ledger witness is stale or has an invalid clock")
        return now

    def health(self):
        with (
            closing(self.connection(self.data)) as data,
            closing(self.connection(self.witness)) as witness,
        ):
            data.execute("BEGIN IMMEDIATE")
            witness.execute("BEGIN IMMEDIATE")
            self.require_fresh(self.pair(data, witness)[3])

    def update(self, records=()):
        with (
            closing(self.connection(self.data)) as data,
            closing(self.connection(self.witness)) as witness,
        ):
            data.execute("PRAGMA synchronous=FULL")
            witness.execute("PRAGMA synchronous=FULL")
            data.execute("BEGIN IMMEDIATE")
            witness.execute("BEGIN IMMEDIATE")
            identity, seq, head, stamp = self.pair(data, witness)
            now = self.require_fresh(stamp)
            for kind, value in records:
                ident = str(value)
                if kind not in {"account", "history"} or not TypeCheck.identity(ident):
                    raise LedgerError("Invalid deletion record")
                seq += 1
                if seq > MAX_EVENTS:
                    raise LedgerError("Ledger capacity reached")
                head = self.mac("event", identity, seq, kind, ident, head)
                data.execute("INSERT INTO events VALUES (?, ?, ?, ?)", (seq, kind, ident, head))
            self.put(data, identity, seq, head, now)
            self.put(witness, identity, seq, head, now)
            # Neither database can commit atomically with the other. A torn pair locks out writes
            # and restore; an API erasure commits only after both durable writes complete.
            data.commit()
            witness.commit()

    def verified(self, *, anchor=None, cutoff=None, receipt=None):
        with (
            closing(self.connection(self.data)) as data,
            closing(self.connection(self.witness)) as witness,
        ):
            data.execute("BEGIN IMMEDIATE")
            witness.execute("BEGIN IMMEDIATE")
            identity, last, expected, stamp = self.pair(data, witness)
            current = [identity, last, expected, stamp]
            if receipt is None:
                self.require_fresh(stamp, cutoff)
            elif (
                receipt != current
                or cutoff is None
                or not 0 <= stamp - cutoff <= MAX_AGE
                or stamp > int(self.clock())
            ):
                raise LedgerError("Independent freeze receipt does not match the witnessed head")
            if anchor is not None and (
                not isinstance(anchor, list)
                or len(anchor) != 3
                or anchor[0] != identity
                or type(anchor[1]) is not int
                or not 0 <= anchor[1] <= last
                or not TypeCheck.digest(anchor[2])
                or (anchor[1] == 0 and anchor[2] != GENESIS)
            ):
                raise LedgerError("Backup belongs to a different or newer ledger")
            head, count = GENESIS, 0
            records = {"account": set(), "history": set()}
            for seq, kind, ident, signature in data.execute(
                "SELECT seq,kind,ident,mac FROM events ORDER BY seq"
            ):
                count += 1
                if (
                    count != seq
                    or seq > last
                    or kind not in records
                    or not TypeCheck.identity(ident)
                    or not TypeCheck.digest(signature)
                ):
                    raise LedgerError("Deletion ledger has inconsistent events")
                head = self.mac("event", identity, seq, kind, ident, head)
                if not hmac.compare_digest(head, signature):
                    raise LedgerError("Deletion ledger event authentication failed")
                if anchor is not None and seq == anchor[1] and head != anchor[2]:
                    raise LedgerError("Backup ledger anchor is inconsistent")
                records[kind].add(ident)
            if count != last or head != expected:
                raise LedgerError("Deletion ledger does not match the witnessed head")
            return current, records


class TypeCheck:
    @staticmethod
    def identity(value):
        try:
            return isinstance(value, str) and str(UUID(value)) == value
        except ValueError:
            return False

    @staticmethod
    def digest(value):
        return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None
