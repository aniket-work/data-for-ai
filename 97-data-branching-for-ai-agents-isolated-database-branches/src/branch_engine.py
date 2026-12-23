"""Copy-on-Write (CoW) Database Branching & Three-Way Merge Engine for AI Agents.

Fictional Enterprise: Cairnstone Clearing & Treasury (250,000-row operational SQLite database).
100% local CPU, zero paid APIs, deterministic seed.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import shutil
import sqlite3
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Callable

PK_COLS: dict[str, str] = {
    "accounts": "account_id",
    "credit_limits": "limit_id",
    "fee_schedules": "fee_id",
    "settlement_ledger": "tx_id",
}

TABLE_COLS: dict[str, list[str]] = {
    "accounts": ["account_id", "client_code", "tier", "currency", "balance_cents", "status", "risk_score"],
    "credit_limits": ["limit_id", "account_id", "limit_cents", "utilization_bps", "approved_by"],
    "fee_schedules": ["fee_id", "account_id", "wire_fee_bps", "fx_spread_bps", "effective_quarter"],
    "settlement_ledger": ["tx_id", "account_id", "counterparty", "amount_cents", "fee_cents", "settlement_state", "value_date"],
}

BASE_ROW_COUNTS: dict[str, int] = {
    "accounts": 25_000,
    "credit_limits": 25_000,
    "fee_schedules": 25_000,
    "settlement_ledger": 175_000,
}


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sha256_short(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def build_cairnstone_dataset(db_path: Path, seed: int = 9701) -> dict[str, Any]:
    """Deterministically generate Cairnstone Clearing & Treasury's 250,000-row database."""
    t0 = time.perf_counter()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    rng = random.Random(seed)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=DELETE;")
    conn.execute("PRAGMA synchronous=OFF;")
    conn.execute("PRAGMA temp_store=MEMORY;")

    conn.executescript(
        """
        CREATE TABLE accounts (
            account_id INTEGER PRIMARY KEY,
            client_code TEXT NOT NULL,
            tier TEXT NOT NULL,
            currency TEXT NOT NULL,
            balance_cents INTEGER NOT NULL,
            status TEXT NOT NULL,
            risk_score REAL NOT NULL
        );
        CREATE TABLE credit_limits (
            limit_id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL,
            limit_cents INTEGER NOT NULL,
            utilization_bps INTEGER NOT NULL,
            approved_by TEXT NOT NULL
        );
        CREATE TABLE fee_schedules (
            fee_id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL,
            wire_fee_bps INTEGER NOT NULL,
            fx_spread_bps INTEGER NOT NULL,
            effective_quarter TEXT NOT NULL
        );
        CREATE TABLE settlement_ledger (
            tx_id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL,
            counterparty TEXT NOT NULL,
            amount_cents INTEGER NOT NULL,
            fee_cents INTEGER NOT NULL,
            settlement_state TEXT NOT NULL,
            value_date TEXT NOT NULL
        );
        """
    )

    tiers = ["TIER_1_INSTITUTIONAL", "TIER_2_COMMERCIAL", "TIER_3_REGIONAL"]
    currencies = ["USD", "EUR", "GBP", "CAD"]
    approvers = ["treasury_desk_a", "risk_committee_b", "clearing_ops_c"]
    counterparties = ["NORTH_CLEARING", "MERIDIAN_TRUST", "HARBOR_SETTLE", "SUMMIT_FX", "ALPINE_BANK"]
    states = ["SETTLED", "SETTLED", "SETTLED", "PENDING_BATCH", "CLEARED"]

    n_acc = BASE_ROW_COUNTS["accounts"]
    accounts_rows = []
    limits_rows = []
    fees_rows = []
    for i in range(1, n_acc + 1):
        tier = tiers[i % 3]
        curr = currencies[i % 4]
        bal = rng.randint(500_000, 95_000_000)
        risk = round(rng.uniform(0.05, 0.72), 3)
        accounts_rows.append((i, f"CSN-{i:05d}", tier, curr, bal, "ACTIVE", risk))
        lim = rng.randint(2_000_000, 250_000_000)
        util = rng.randint(200, 7800)
        limits_rows.append((i, i, lim, util, approvers[i % 3]))
        wire_bps = 12 if tier == "TIER_1_INSTITUTIONAL" else (24 if tier == "TIER_2_COMMERCIAL" else 38)
        fx_bps = 8 if tier == "TIER_1_INSTITUTIONAL" else (16 if tier == "TIER_2_COMMERCIAL" else 28)
        fees_rows.append((i, i, wire_bps, fx_bps, "2026-Q4"))

    n_tx = BASE_ROW_COUNTS["settlement_ledger"]
    tx_rows = []
    for tx_id in range(1, n_tx + 1):
        acc_id = rng.randint(1, n_acc)
        amt = rng.randint(25_000, 12_500_000)
        fee = max(100, int(amt * 0.0018))
        cp = counterparties[tx_id % len(counterparties)]
        st = states[tx_id % len(states)]
        day = (tx_id % 28) + 1
        tx_rows.append((tx_id, acc_id, cp, amt, fee, st, f"2026-12-{day:02d}"))

    with conn:
        conn.executemany("INSERT INTO accounts VALUES (?,?,?,?,?,?,?)", accounts_rows)
        conn.executemany("INSERT INTO credit_limits VALUES (?,?,?,?,?)", limits_rows)
        conn.executemany("INSERT INTO fee_schedules VALUES (?,?,?,?,?)", fees_rows)
        conn.executemany("INSERT INTO settlement_ledger VALUES (?,?,?,?,?,?,?)", tx_rows)
        conn.execute("CREATE INDEX idx_ledger_account ON settlement_ledger(account_id);")
        conn.execute("CREATE INDEX idx_limits_account ON credit_limits(account_id);")
        conn.execute("CREATE INDEX idx_fees_account ON fee_schedules(account_id);")

    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.close()

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    size_mb = round(db_path.stat().st_size / (1024 * 1024), 3)
    return {
        "db_path": str(db_path),
        "total_rows": sum(BASE_ROW_COUNTS.values()),
        "tables": dict(BASE_ROW_COUNTS),
        "size_mb": size_mb,
        "build_ms": elapsed_ms,
    }


@dataclass
class InvariantCheck:
    name: str
    passed: bool
    detail: str
    violation_count: int


@dataclass
class MergeResult:
    branch_name: str
    target_branch: str
    status: str  # merged | conflict | blocked_invariant
    commit_id: str | None
    applied_ops: int
    conflicts: list[dict[str, Any]]
    invariant_report: dict[str, Any]
    elapsed_ms: float


class CoWBranchStore:
    """Git-like Copy-on-Write database branching engine with cell-level diffs, invariant gates & 3-way merge."""

    def __init__(self, root_dir: Path, base_db_path: Path):
        self.root_dir = Path(root_dir)
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.branches_dir = self.root_dir / "branches"
        self.branches_dir.mkdir(parents=True, exist_ok=True)
        self.main_db = self.root_dir / "main.db"
        self.meta_db = self.root_dir / "meta.db"

        if not self.main_db.exists():
            shutil.copy2(base_db_path, self.main_db)

        self._init_meta()

    def _meta(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.meta_db))
        conn.row_factory = sqlite3.Row
        return conn

    def _main(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.main_db))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_meta(self) -> None:
        conn = self._meta()
        with conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS commits (
                    commit_id TEXT PRIMARY KEY,
                    parent_id TEXT,
                    branch_name TEXT NOT NULL,
                    author_agent TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    delta_ops_count INTEGER NOT NULL,
                    delta_json TEXT NOT NULL,
                    state_hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS branches (
                    branch_name TEXT PRIMARY KEY,
                    head_commit_id TEXT NOT NULL,
                    base_commit_id TEXT NOT NULL,
                    parent_branch TEXT NOT NULL,
                    overlay_path TEXT,
                    author_agent TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            row = conn.execute("SELECT COUNT(*) AS c FROM branches WHERE branch_name='main'").fetchone()
            if row["c"] == 0:
                init_hash = sha256_short({"db": "cairnstone_main_v1", "rows": 250000})
                cid = f"c0_{init_hash[:8]}"
                now = utc_now()
                conn.execute(
                    "INSERT INTO commits VALUES (?,?,?,?,?,?,?,?,?)",
                    (cid, None, "main", "system", "Initial 250,000-row Cairnstone snapshot", now, 0, "[]", init_hash),
                )
                conn.execute(
                    "INSERT INTO branches VALUES (?,?,?,?,?,?,?,?,?)",
                    ("main", cid, cid, "", str(self.main_db), "system", "Production ledger baseline", "active", now),
                )
        conn.close()

    def get_branch(self, branch_name: str) -> dict[str, Any]:
        conn = self._meta()
        row = conn.execute("SELECT * FROM branches WHERE branch_name=?", (branch_name,)).fetchone()
        conn.close()
        if not row:
            raise KeyError(f"Unknown branch: {branch_name}")
        return dict(row)

    def list_branches(self) -> list[dict[str, Any]]:
        conn = self._meta()
        rows = [dict(r) for r in conn.execute("SELECT * FROM branches ORDER BY created_at, branch_name").fetchall()]
        conn.close()
        for b in rows:
            p = Path(b["overlay_path"]) if b["overlay_path"] else None
            b["size_kb"] = round(p.stat().st_size / 1024.0, 2) if (p and p.exists()) else 0.0
        return rows

    def list_commits(self) -> list[dict[str, Any]]:
        conn = self._meta()
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT commit_id, parent_id, branch_name, author_agent, message, created_at, delta_ops_count, state_hash "
                "FROM commits ORDER BY rowid"
            ).fetchall()
        ]
        conn.close()
        return rows

    def create_branch(
        self,
        branch_name: str,
        parent_branch: str = "main",
        author_agent: str = "agent",
        purpose: str = "experiment",
    ) -> dict[str, Any]:
        """Create an isolated Copy-on-Write branch in milliseconds with zero base-table duplication."""
        t0 = time.perf_counter()
        parent = self.get_branch(parent_branch)
        overlay_path = self.branches_dir / f"{branch_name}.overlay.db"
        if overlay_path.exists():
            overlay_path.unlink()

        ov = sqlite3.connect(str(overlay_path))
        ov.execute("PRAGMA journal_mode=DELETE;")
        ov.execute("PRAGMA synchronous=OFF;")
        with ov:
            ov.execute(
                """
                CREATE TABLE delta_ops (
                    op_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    table_name TEXT NOT NULL,
                    pk_val INTEGER NOT NULL,
                    op_type TEXT NOT NULL,
                    row_json TEXT,
                    prev_row_json TEXT,
                    changed_cols_json TEXT NOT NULL
                );
                """
            )
            ov.execute("CREATE INDEX idx_delta_tbl_pk ON delta_ops(table_name, pk_val);")
        # If branching from a non-main branch, copy only its tiny overlay ops
        if parent_branch != "main" and parent["overlay_path"] and Path(parent["overlay_path"]).exists():
            pov = sqlite3.connect(parent["overlay_path"])
            ops = pov.execute(
                "SELECT table_name, pk_val, op_type, row_json, prev_row_json, changed_cols_json FROM delta_ops ORDER BY op_id"
            ).fetchall()
            pov.close()
            if ops:
                with ov:
                    ov.executemany(
                        "INSERT INTO delta_ops(table_name, pk_val, op_type, row_json, prev_row_json, changed_cols_json) VALUES (?,?,?,?,?,?)",
                        ops,
                    )
        ov.close()

        now = utc_now()
        conn = self._meta()
        with conn:
            conn.execute(
                "INSERT OR REPLACE INTO branches VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    branch_name,
                    parent["head_commit_id"],
                    parent["head_commit_id"],
                    parent_branch,
                    str(overlay_path),
                    author_agent,
                    purpose,
                    "active",
                    now,
                ),
            )
        conn.close()

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)
        size_kb = round(overlay_path.stat().st_size / 1024.0, 2)
        return {
            "branch_name": branch_name,
            "parent_branch": parent_branch,
            "base_commit_id": parent["head_commit_id"],
            "overlay_path": str(overlay_path),
            "create_ms": elapsed_ms,
            "overlay_kb": size_kb,
        }

    def _get_base_row(self, table_name: str, pk_val: int) -> dict[str, Any] | None:
        pk_col = PK_COLS[table_name]
        conn = self._main()
        row = conn.execute(f"SELECT * FROM {table_name} WHERE {pk_col}=?", (pk_val,)).fetchone()
        conn.close()
        return dict(row) if row else None

    def _load_overlay_map(self, branch_name: str) -> dict[tuple[str, int], dict[str, Any]]:
        b = self.get_branch(branch_name)
        if branch_name == "main" or not b["overlay_path"] or not Path(b["overlay_path"]).exists():
            return {}
        ov = sqlite3.connect(b["overlay_path"])
        ov.row_factory = sqlite3.Row
        rows = ov.execute("SELECT * FROM delta_ops ORDER BY op_id").fetchall()
        ov.close()
        merged: dict[tuple[str, int], dict[str, Any]] = {}
        for r in rows:
            key = (r["table_name"], int(r["pk_val"]))
            merged[key] = {
                "table_name": r["table_name"],
                "pk_val": int(r["pk_val"]),
                "op_type": r["op_type"],
                "row": json.loads(r["row_json"]) if r["row_json"] else None,
                "prev_row": json.loads(r["prev_row_json"]) if r["prev_row_json"] else None,
                "changed_cols": json.loads(r["changed_cols_json"]),
            }
        return merged

    def read_row(self, branch_name: str, table_name: str, pk_val: int) -> dict[str, Any] | None:
        """Copy-on-Write read: overlay first, fallback to immutable base main.db."""
        if branch_name != "main":
            ov_map = self._load_overlay_map(branch_name)
            key = (table_name, pk_val)
            if key in ov_map:
                entry = ov_map[key]
                return None if entry["op_type"] == "DELETE" else entry["row"]
        return self._get_base_row(table_name, pk_val)

    def write_update(self, branch_name: str, table_name: str, pk_val: int, updates: dict[str, Any]) -> dict[str, Any]:
        """Copy-on-Write update: only writes the modified row into the branch overlay."""
        assert branch_name != "main", "Direct unverified writes to main are forbidden; use a branch!"
        b = self.get_branch(branch_name)
        current = self.read_row(branch_name, table_name, pk_val)
        if current is None:
            raise ValueError(f"Row {table_name}#{pk_val} does not exist on branch {branch_name}")
        base_row = self._get_base_row(table_name, pk_val) or current
        new_row = dict(current)
        changed = {}
        for col, val in updates.items():
            if col not in TABLE_COLS[table_name]:
                raise ValueError(f"Invalid column {col} for {table_name}")
            if new_row.get(col) != val:
                changed[col] = {"old": base_row.get(col), "new": val}
                new_row[col] = val
        # Accumulate changed columns relative to base_row
        full_changed = {
            c: {"old": base_row.get(c), "new": new_row.get(c)}
            for c in TABLE_COLS[table_name]
            if base_row.get(c) != new_row.get(c)
        }
        ov = sqlite3.connect(b["overlay_path"])
        with ov:
            ov.execute(
                "INSERT INTO delta_ops(table_name, pk_val, op_type, row_json, prev_row_json, changed_cols_json) VALUES (?,?,?,?,?,?)",
                (table_name, pk_val, "UPDATE", json.dumps(new_row), json.dumps(base_row), json.dumps(full_changed)),
            )
        ov.close()
        return new_row

    def write_updates_batch(self, branch_name: str, table_name: str, batch: list[tuple[int, dict[str, Any]]]) -> int:
        """Batched Copy-on-Write updates inside a single overlay transaction."""
        assert branch_name != "main", "Direct unverified writes to main are forbidden; use a branch!"
        b = self.get_branch(branch_name)
        pk_col = PK_COLS[table_name]
        pks = [pk for pk, _ in batch]
        ph = ",".join("?" for _ in pks)
        mconn = self._main()
        base_rows = {
            int(r[pk_col]): dict(r)
            for r in mconn.execute(f"SELECT * FROM {table_name} WHERE {pk_col} IN ({ph})", pks).fetchall()
        }
        mconn.close()
        ov_map = self._load_overlay_map(branch_name)
        to_insert = []
        for pk_val, updates in batch:
            base_row = base_rows.get(pk_val)
            current = ov_map[(table_name, pk_val)]["row"] if (table_name, pk_val) in ov_map else base_row
            if current is None:
                continue
            new_row = dict(current)
            for col, val in updates.items():
                new_row[col] = val
            ref = base_row or current
            full_changed = {
                c: {"old": ref.get(c), "new": new_row.get(c)}
                for c in TABLE_COLS[table_name]
                if ref.get(c) != new_row.get(c)
            }
            to_insert.append((table_name, pk_val, "UPDATE", json.dumps(new_row), json.dumps(ref), json.dumps(full_changed)))
        ov = sqlite3.connect(b["overlay_path"])
        ov.execute("PRAGMA synchronous=OFF;")
        with ov:
            ov.executemany(
                "INSERT INTO delta_ops(table_name, pk_val, op_type, row_json, prev_row_json, changed_cols_json) VALUES (?,?,?,?,?,?)",
                to_insert,
            )
        ov.close()
        return len(to_insert)

    def write_insert(self, branch_name: str, table_name: str, row_dict: dict[str, Any]) -> dict[str, Any]:
        assert branch_name != "main", "Direct unverified writes to main are forbidden!"
        b = self.get_branch(branch_name)
        pk_col = PK_COLS[table_name]
        pk_val = int(row_dict[pk_col])
        ov = sqlite3.connect(b["overlay_path"])
        changed = {c: {"old": None, "new": row_dict.get(c)} for c in TABLE_COLS[table_name]}
        with ov:
            ov.execute(
                "INSERT INTO delta_ops(table_name, pk_val, op_type, row_json, prev_row_json, changed_cols_json) VALUES (?,?,?,?,?,?)",
                (table_name, pk_val, "INSERT", json.dumps(row_dict), None, json.dumps(changed)),
            )
        ov.close()
        return row_dict

    def write_delete_range(self, branch_name: str, table_name: str, pk_start: int, pk_end: int) -> int:
        """Simulate a bulk DELETE inside the isolated branch overlay."""
        assert branch_name != "main", "Direct unverified writes to main are forbidden!"
        b = self.get_branch(branch_name)
        pk_col = PK_COLS[table_name]
        mconn = self._main()
        rows = [
            dict(r)
            for r in mconn.execute(
                f"SELECT * FROM {table_name} WHERE {pk_col} BETWEEN ? AND ?", (pk_start, pk_end)
            ).fetchall()
        ]
        mconn.close()
        ov = sqlite3.connect(b["overlay_path"])
        with ov:
            ov.executemany(
                "INSERT INTO delta_ops(table_name, pk_val, op_type, row_json, prev_row_json, changed_cols_json) VALUES (?,?,?,?,?,?)",
                [
                    (table_name, int(r[pk_col]), "DELETE", None, json.dumps(r), json.dumps({"_deleted": {"old": False, "new": True}}))
                    for r in rows
                ],
            )
        ov.close()
        return len(rows)

    def commit_branch(self, branch_name: str, author_agent: str, message: str) -> dict[str, Any]:
        """Record an immutable commit node in the Branch DAG."""
        b = self.get_branch(branch_name)
        ov_map = self._load_overlay_map(branch_name)
        ops_list = list(ov_map.values())
        state_hash = sha256_short({"parent": b["head_commit_id"], "ops": ops_list})
        cid = f"c_{state_hash[:10]}"
        now = utc_now()
        conn = self._meta()
        with conn:
            conn.execute(
                "INSERT OR REPLACE INTO commits VALUES (?,?,?,?,?,?,?,?,?)",
                (cid, b["head_commit_id"], branch_name, author_agent, message, now, len(ops_list), json.dumps(ops_list), state_hash),
            )
            conn.execute("UPDATE branches SET head_commit_id=? WHERE branch_name=?", (cid, branch_name))
        conn.close()
        return {"commit_id": cid, "branch_name": branch_name, "ops": len(ops_list), "state_hash": state_hash}

    def diff_branch(self, branch_name: str) -> dict[str, Any]:
        """Compute exact row- and cell-level diff of a branch against its base commit."""
        ov_map = self._load_overlay_map(branch_name)
        inserts, updates, deletes = [], [], []
        cell_changes = 0
        for entry in ov_map.values():
            if entry["op_type"] == "INSERT":
                inserts.append(entry)
                cell_changes += len(entry["changed_cols"])
            elif entry["op_type"] == "UPDATE":
                updates.append(entry)
                cell_changes += len(entry["changed_cols"])
            elif entry["op_type"] == "DELETE":
                deletes.append(entry)
                cell_changes += 1
        digest = sha256_short({"branch": branch_name, "inserts": len(inserts), "updates": len(updates), "deletes": len(deletes), "cells": cell_changes})
        return {
            "branch_name": branch_name,
            "summary": {
                "rows_inserted": len(inserts),
                "rows_updated": len(updates),
                "rows_deleted": len(deletes),
                "total_rows_touched": len(ov_map),
                "total_cells_changed": cell_changes,
                "diff_digest": digest,
            },
            "sample_updates": updates[:15],
            "sample_inserts": inserts[:10],
            "sample_deletes": deletes[:10],
        }

    def check_invariants(self, branch_name: str) -> dict[str, Any]:
        """Automated Invariant Gate: validates balances, credit/fee bounds, FK integrity & row-count guardrails."""
        t0 = time.perf_counter()
        ov_map = self._load_overlay_map(branch_name)
        checks: list[InvariantCheck] = []

        # 1. No negative balances
        neg_bal = []
        for entry in ov_map.values():
            if entry["table_name"] == "accounts" and entry["op_type"] in ("INSERT", "UPDATE") and entry["row"]:
                if int(entry["row"]["balance_cents"]) < 0:
                    neg_bal.append(entry["pk_val"])
        checks.append(
            InvariantCheck(
                name="no_negative_balances",
                passed=len(neg_bal) == 0,
                detail="All account balances >= 0 cents" if not neg_bal else f"Negative balance on account_id(s): {neg_bal[:5]}",
                violation_count=len(neg_bal),
            )
        )

        # 2. Credit limit & fee bounds
        bound_viols = []
        for entry in ov_map.values():
            if entry["op_type"] in ("INSERT", "UPDATE") and entry["row"]:
                if entry["table_name"] == "credit_limits":
                    lim = int(entry["row"]["limit_cents"])
                    if lim < 100_000 or lim > 500_000_000:
                        bound_viols.append(f"credit_limits#{entry['pk_val']}={lim}")
                elif entry["table_name"] == "fee_schedules":
                    wf = int(entry["row"]["wire_fee_bps"])
                    if wf < 1 or wf > 150:
                        bound_viols.append(f"fee_schedules#{entry['pk_val']}={wf}bps")
        checks.append(
            InvariantCheck(
                name="credit_and_fee_bounds",
                passed=len(bound_viols) == 0,
                detail="Credit limits in [$1k, $5M] & wire fees in [1, 150] bps" if not bound_viols else f"Out-of-bounds: {bound_viols[:5]}",
                violation_count=len(bound_viols),
            )
        )

        # 3. FK integrity (every settlement_ledger.account_id must exist in effective accounts table)
        fk_viols = []
        deleted_accounts = {e["pk_val"] for e in ov_map.values() if e["table_name"] == "accounts" and e["op_type"] == "DELETE"}
        inserted_accounts = {e["pk_val"] for e in ov_map.values() if e["table_name"] == "accounts" and e["op_type"] == "INSERT"}
        mconn = self._main()
        for entry in ov_map.values():
            if entry["table_name"] == "settlement_ledger" and entry["op_type"] in ("INSERT", "UPDATE") and entry["row"]:
                aid = int(entry["row"]["account_id"])
                if aid in deleted_accounts:
                    fk_viols.append(f"tx#{entry['pk_val']}->deleted_acc#{aid}")
                elif aid not in inserted_accounts:
                    exists = mconn.execute("SELECT 1 FROM accounts WHERE account_id=?", (aid,)).fetchone()
                    if not exists:
                        fk_viols.append(f"tx#{entry['pk_val']}->missing_acc#{aid}")
        mconn.close()
        checks.append(
            InvariantCheck(
                name="fk_integrity",
                passed=len(fk_viols) == 0,
                detail="100% settlement_ledger -> accounts FK integrity" if not fk_viols else f"Orphaned FK refs: {fk_viols[:5]}",
                violation_count=len(fk_viols),
            )
        )

        # 4. Row-count guardrail (no >5% mass deletion on any table)
        del_counts: dict[str, int] = {}
        for entry in ov_map.values():
            if entry["op_type"] == "DELETE":
                del_counts[entry["table_name"]] = del_counts.get(entry["table_name"], 0) + 1
        mass_del = []
        for tbl, dcnt in del_counts.items():
            pct = (dcnt / BASE_ROW_COUNTS[tbl]) * 100.0
            if pct > 5.0:
                mass_del.append(f"{tbl}: -{dcnt} rows ({pct:.1f}%)")
        checks.append(
            InvariantCheck(
                name="row_count_guardrail",
                passed=len(mass_del) == 0,
                detail="All table row deletions within <= 5% guardrail" if not mass_del else f"Mass deletion blocked: {mass_del}",
                violation_count=len(mass_del),
            )
        )

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)
        all_passed = all(c.passed for c in checks)
        return {
            "branch_name": branch_name,
            "passed": all_passed,
            "latency_ms": elapsed_ms,
            "checks": [asdict(c) for c in checks],
            "failed_checks": [c.name for c in checks if not c.passed],
        }

    def _main_deltas_since(self, base_commit_id: str) -> dict[tuple[str, int, str], Any]:
        """Collect all cell-level writes committed to main AFTER base_commit_id."""
        conn = self._meta()
        main_head = conn.execute("SELECT head_commit_id FROM branches WHERE branch_name='main'").fetchone()["head_commit_id"]
        if main_head == base_commit_id:
            conn.close()
            return {}
        # Walk backwards from main_head to base_commit_id
        chain = []
        cur = main_head
        while cur and cur != base_commit_id:
            row = conn.execute("SELECT commit_id, parent_id, delta_json FROM commits WHERE commit_id=?", (cur,)).fetchone()
            if not row:
                break
            chain.append(json.loads(row["delta_json"]))
            cur = row["parent_id"]
        conn.close()

        cell_writes: dict[tuple[str, int, str], Any] = {}
        for ops in reversed(chain):
            for op in ops:
                tbl, pk = op["table_name"], int(op["pk_val"])
                if op["op_type"] == "DELETE":
                    cell_writes[(tbl, pk, "_deleted")] = True
                else:
                    for col, ch in op["changed_cols"].items():
                        cell_writes[(tbl, pk, col)] = ch["new"]
        return cell_writes

    def merge_branch(self, branch_name: str, target_branch: str = "main") -> MergeResult:
        """Three-Way Merge with Automated Invariant Gate & Cell-Level Conflict Detection."""
        t0 = time.perf_counter()
        assert target_branch == "main", "This demo merges into main"
        b = self.get_branch(branch_name)
        inv = self.check_invariants(branch_name)
        if not inv["passed"]:
            conn = self._meta()
            with conn:
                conn.execute("UPDATE branches SET status='blocked_invariant' WHERE branch_name=?", (branch_name,))
            conn.close()
            return MergeResult(
                branch_name=branch_name,
                target_branch=target_branch,
                status="blocked_invariant",
                commit_id=None,
                applied_ops=0,
                conflicts=[],
                invariant_report=inv,
                elapsed_ms=round((time.perf_counter() - t0) * 1000, 3),
            )

        ov_map = self._load_overlay_map(branch_name)
        main_since_base = self._main_deltas_since(b["base_commit_id"])

        # Three-way cell-level conflict detection
        conflicts: list[dict[str, Any]] = []
        for entry in ov_map.values():
            tbl, pk = entry["table_name"], entry["pk_val"]
            for col, ch in entry["changed_cols"].items():
                key = (tbl, pk, col)
                if key in main_since_base:
                    main_val = main_since_base[key]
                    branch_val = ch["new"]
                    if main_val != branch_val:
                        conflicts.append({
                            "table": tbl,
                            "pk": pk,
                            "column": col,
                            "base_val": ch["old"],
                            "main_val": main_val,
                            "branch_val": branch_val,
                        })

        if conflicts:
            conn = self._meta()
            with conn:
                conn.execute("UPDATE branches SET status='conflict' WHERE branch_name=?", (branch_name,))
            conn.close()
            return MergeResult(
                branch_name=branch_name,
                target_branch=target_branch,
                status="conflict",
                commit_id=None,
                applied_ops=0,
                conflicts=conflicts,
                invariant_report=inv,
                elapsed_ms=round((time.perf_counter() - t0) * 1000, 3),
            )

        # Atomic apply to main.db
        mconn = self._main()
        with mconn:
            for entry in ov_map.values():
                tbl = entry["table_name"]
                pk_col = PK_COLS[tbl]
                pk_val = entry["pk_val"]
                if entry["op_type"] == "DELETE":
                    mconn.execute(f"DELETE FROM {tbl} WHERE {pk_col}=?", (pk_val,))
                elif entry["op_type"] == "INSERT":
                    cols = TABLE_COLS[tbl]
                    ph = ",".join("?" for _ in cols)
                    mconn.execute(
                        f"INSERT OR REPLACE INTO {tbl} ({','.join(cols)}) VALUES ({ph})",
                        [entry["row"][c] for c in cols],
                    )
                elif entry["op_type"] == "UPDATE":
                    # Apply only changed columns so non-overlapping concurrent column edits on same row are preserved!
                    changed_cols = list(entry["changed_cols"].keys())
                    if changed_cols:
                        set_clause = ", ".join(f"{c}=?" for c in changed_cols)
                        vals = [entry["changed_cols"][c]["new"] for c in changed_cols] + [pk_val]
                        mconn.execute(f"UPDATE {tbl} SET {set_clause} WHERE {pk_col}=?", vals)
        mconn.close()

        # Record merge commit on main
        ops_list = list(ov_map.values())
        meta = self._meta()
        main_head = meta.execute("SELECT head_commit_id FROM branches WHERE branch_name='main'").fetchone()["head_commit_id"]
        state_hash = sha256_short({"parent": main_head, "merged": branch_name, "ops": len(ops_list)})
        cid = f"m_{state_hash[:10]}"
        now = utc_now()
        with meta:
            meta.execute(
                "INSERT INTO commits VALUES (?,?,?,?,?,?,?,?,?)",
                (cid, main_head, "main", b["author_agent"], f"Merge {branch_name} -> main", now, len(ops_list), json.dumps(ops_list), state_hash),
            )
            meta.execute("UPDATE branches SET head_commit_id=? WHERE branch_name='main'", (cid,))
            meta.execute("UPDATE branches SET status='merged' WHERE branch_name=?", (branch_name,))
        meta.close()

        return MergeResult(
            branch_name=branch_name,
            target_branch=target_branch,
            status="merged",
            commit_id=cid,
            applied_ops=len(ops_list),
            conflicts=[],
            invariant_report=inv,
            elapsed_ms=round((time.perf_counter() - t0) * 1000, 3),
        )

    def discard_branch(self, branch_name: str) -> dict[str, Any]:
        """Instant zero-blast-radius discard of an experiment or faulty branch."""
        t0 = time.perf_counter()
        b = self.get_branch(branch_name)
        if b["overlay_path"] and Path(b["overlay_path"]).exists():
            Path(b["overlay_path"]).unlink()
        conn = self._meta()
        with conn:
            conn.execute("UPDATE branches SET status='discarded' WHERE branch_name=?", (branch_name,))
        conn.close()
        return {
            "branch_name": branch_name,
            "status": "discarded",
            "discard_ms": round((time.perf_counter() - t0) * 1000, 3),
        }


if __name__ == "__main__":
    base = Path(__file__).resolve().parent.parent / "data/cairnstone_main.db"
    info = build_cairnstone_dataset(base)
    print("Built Cairnstone dataset:", json.dumps(info, indent=2))
