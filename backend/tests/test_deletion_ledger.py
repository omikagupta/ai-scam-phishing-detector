import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from ops import backup

from detector.deletion_ledger import MAX_AGE, Ledger, LedgerError

IDENT = "c854feba-e7c3-44d1-ac40-b1c4ef364da2"
OTHER = "307ebbc0-9af5-461b-8de3-f8eea8b013f8"


@pytest.fixture
def ledger(tmp_path):
    clock = [1000]
    ledger = Ledger(
        tmp_path / "events.sqlite", tmp_path / "witness.sqlite", bytes(32), lambda: clock[0]
    )
    ledger.initialize()
    return ledger, clock


@pytest.mark.parametrize(
    "fault", ["missing", "stale", "corrupt", "rollback", "torn", "wrong_backup"]
)
def test_restore_refuses_unsafe_ledger_before_database_io(ledger, monkeypatch, fault):
    store, clock = ledger
    anchor, _ = store.verified()
    old_witness = store.witness.read_bytes()
    store.update([("account", IDENT)])
    receipt, _ = store.verified()
    if fault == "missing":
        store.witness.unlink()
    elif fault == "stale":
        clock[0] += MAX_AGE + 1
        receipt = None
    elif fault == "corrupt":
        with closing(sqlite3.connect(store.data)) as conn, conn:
            conn.execute("UPDATE events SET ident = ?", (OTHER,))
    elif fault == "rollback":
        store.witness.write_bytes(old_witness)
    elif fault == "torn":
        with closing(sqlite3.connect(store.data)) as conn, conn:
            conn.execute("DELETE FROM events")
    else:
        anchor[0] = OTHER
    payload = json.dumps(anchor[:3]).encode() + b"\nPGDMP"
    monkeypatch.setattr(backup, "checked", lambda *_: pytest.fail("Unexpected database access"))
    with pytest.raises((LedgerError, sqlite3.Error)):
        backup.restore("test", "signal_restore_test", payload, store, 1000, receipt)


def test_frozen_receipt_supports_delayed_restore_and_rejects_wrong_cutoff(ledger):
    store, clock = ledger
    store.update([("history", IDENT)])
    receipt, _ = store.verified(cutoff=1000)
    clock[0] += MAX_AGE + 1
    with pytest.raises(LedgerError):
        store.update()
    assert store.verified(cutoff=1000, receipt=receipt)[1]["history"] == {IDENT}
    with pytest.raises(LedgerError):
        store.verified(cutoff=1001, receipt=receipt)
    with pytest.raises(LedgerError):
        store.verified(cutoff=1000, receipt=receipt[:3] + [999])


def test_concurrent_erasure_writes_share_witness(ledger):
    store, _ = ledger
    with ThreadPoolExecutor(max_workers=2) as workers:
        list(workers.map(store.update, [[("account", IDENT)], [("history", OTHER)]]))
    checkpoint, records = store.verified()
    assert checkpoint[1] == 2
    assert records == {"account": {IDENT}, "history": {OTHER}}


def test_restore_reconciles_without_querying_source(ledger, monkeypatch):
    store, _ = ledger
    anchor, _ = store.verified()
    store.update([("account", IDENT), ("history", OTHER)])
    receipt, _ = store.verified()
    calls = []
    monkeypatch.setattr(backup, "checked", lambda command, data=None: calls.append((command, data)))
    payload = json.dumps(anchor[:3]).encode() + b"\nPGDMP"
    backup.restore("test", "signal_restore_test", payload, store, 1000, receipt)
    assert len(calls) == 4
    assert calls[0][0][-1] == "CREATE DATABASE signal_restore_test CONNECTION LIMIT 0"
    assert all("signal" not in command for command, _ in calls)
    assert calls[2][1] == b"PGDMP"
    instructions = calls[3][1]
    assert IDENT.encode() in instructions and OTHER.encode() in instructions
    assert b"DELETE FROM sessions" in instructions and b"30 days" in instructions


def test_missing_witness_blocks_private_erasure(ledger):
    import asyncio

    from fastapi import HTTPException

    from detector.account_store import AccountStore

    witness_pair, _ = ledger
    store = AccountStore("unused", private=True)
    store.ledger = witness_pair
    witness_pair.witness.unlink()
    with pytest.raises(HTTPException) as failure:
        asyncio.run(store.record_deletions([("account", IDENT)]))
    assert failure.value.status_code == 503
    assert IDENT not in failure.value.detail


def test_current_receipt_rejects_joint_rollback_and_replay(ledger, monkeypatch):
    store, _ = ledger
    old_receipt, _ = store.verified()
    snapshots = [(path, path.read_bytes()) for path in (store.data, store.witness)]
    # Both checkpoints have the same timestamp. The exact head must provide the fence.
    store.update([("account", IDENT)])
    current_receipt, _ = store.verified()
    payload = json.dumps(old_receipt[:3]).encode() + b"\nPGDMP"
    monkeypatch.setattr(backup, "checked", lambda *_: pytest.fail("Unexpected database access"))
    with pytest.raises(LedgerError):
        backup.restore("test", "signal_restore_test", payload, store, 1000, old_receipt)
    for path, snapshot in snapshots:
        path.write_bytes(snapshot)
    with pytest.raises(LedgerError):
        backup.restore("test", "signal_restore_test", payload, store, 1000, current_receipt)
    # A replayed receipt and matching files need the external incident-register check.
    assert store.verified(cutoff=1000, receipt=old_receipt)[1] == {
        "account": set(),
        "history": set(),
    }


@pytest.mark.parametrize("side", ["data", "witness"])
def test_commit_failure_preserves_acknowledgement_fence(ledger, monkeypatch, side):
    store, _ = ledger
    connection = store.connection

    def connect(path):
        conn = connection(path)
        if path == getattr(store, side):

            def authorize(action, operation, *_):
                if action == sqlite3.SQLITE_TRANSACTION and operation == "COMMIT":
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_OK

            conn.set_authorizer(authorize)
        return conn

    with monkeypatch.context() as patch:
        patch.setattr(store, "connection", connect)
        with pytest.raises(sqlite3.DatabaseError):
            store.update([("account", IDENT)])
    if side == "data":
        assert store.verified()[0][1] == 0
    else:
        with pytest.raises(LedgerError, match="independent witness disagree"):
            store.health()
        with pytest.raises(LedgerError, match="independent witness disagree"):
            store.verified()
        with pytest.raises(LedgerError, match="independent witness disagree"):
            store.update([("account", OTHER)])
