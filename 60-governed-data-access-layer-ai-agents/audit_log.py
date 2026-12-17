"""audit_log.py: an append-only, tamper-evident audit ledger (SHA-256 hash chain, one JSON object per line).

Every entry stores the hash of the entry before it. Editing, deleting or reordering any line breaks the chain,
and verify_chain() reports the first broken entry.
"""
from __future__ import annotations

import datetime as dt
import fcntl
import hashlib
import json
import os

GENESIS = "0" * 64
FIELDS = ("seq", "timestamp", "actor_sub", "agent_id", "role", "region", "question", "raw_sql", "rewritten_sql",
          "policy_decision", "stage", "blocked_reason", "row_count", "elapsed_ms", "prev_hash")


def entry_hash(entry: dict) -> str:
    body = {k: entry.get(k) for k in FIELDS}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class AuditLog:
    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)

    def entries(self) -> list:
        if not os.path.exists(self.path):
            return []
        with open(self.path) as f:
            return [json.loads(line) for line in f if line.strip()]

    def append(self, **fields) -> dict:
        with open(self.path, "a+") as f:              # append mode only; never rewrite
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            lines = [line for line in f.read().splitlines() if line.strip()]
            last = json.loads(lines[-1]) if lines else None
            entry = {k: fields.get(k) for k in FIELDS}
            entry["seq"] = (last["seq"] + 1) if last else 1
            entry["timestamp"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")
            entry["prev_hash"] = last["entry_hash"] if last else GENESIS
            entry["entry_hash"] = entry_hash(entry)
            f.write(json.dumps(entry, sort_keys=True) + "\n")
            f.flush(); os.fsync(f.fileno())
            fcntl.flock(f, fcntl.LOCK_UN)
        return entry


def verify_chain(path: str) -> dict:
    """Recompute every hash. Returns ok, entries checked, and the first broken sequence number (if any)."""
    prev = GENESIS
    n = 0
    if not os.path.exists(path):
        return dict(ok=True, entries=0, broken_at=None, reason="empty")
    with open(path) as f:
        for n, line in enumerate((l for l in f if l.strip()), start=1):
            e = json.loads(line)
            if e.get("prev_hash") != prev:
                return dict(ok=False, entries=n, broken_at=e.get("seq", n), reason="prev_hash does not match the previous entry")
            if entry_hash(e) != e.get("entry_hash"):
                return dict(ok=False, entries=n, broken_at=e.get("seq", n), reason="entry content changed after it was written")
            prev = e["entry_hash"]
    return dict(ok=True, entries=n, broken_at=None, reason="chain intact", head=prev)
