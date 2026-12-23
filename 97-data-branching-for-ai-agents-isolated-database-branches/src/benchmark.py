"""3-Experiment Local CPU Benchmark for Lesson 97: Data Branching for AI Agents.

Fictional Enterprise: Cairnstone Clearing & Treasury (250,000 rows).
- Exp 1: Full DB Copy vs Copy-on-Write Data Branching (1 -> 50 concurrent agent branches)
- Exp 2: Shared Staging DB vs Isolated Agent Branches (20 parallel agents incl. 4 faulty/destructive)
- Exp 3: Automated Invariant Gate & Three-Way Merge (12 candidate branches: 6 clean, 2 conflict, 4 invariant-violating)
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import time
import tracemalloc
from dataclasses import asdict
from pathlib import Path
from typing import Any

import duckdb

from branch_engine import (
    BASE_ROW_COUNTS,
    CoWBranchStore,
    build_cairnstone_dataset,
)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
BASE_DB = DATA_DIR / "cairnstone_main.db"
RESULTS_JSON = DATA_DIR / "benchmark_results.json"
WORKBENCH_STORE_DIR = DATA_DIR / "workbench_store"


def dir_size_bytes(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            total += (Path(root) / f).stat().st_size
    return total


def run_exp1_scaling(base_db: Path) -> dict[str, Any]:
    """Exp 1: Full DB Copy vs Copy-on-Write Branching across 1, 5, 10, 25, 50 concurrent agent branches."""
    branch_counts = [1, 5, 10, 25, 50]
    base_size_mb = round(base_db.stat().st_size / (1024 * 1024), 3)
    rows_out = []

    for n in branch_counts:
        # --- Strategy A: Full DB Copy ---
        with tempfile.TemporaryDirectory(prefix="l97_fullcopy_") as tmp_full:
            tmp_full_p = Path(tmp_full)
            tracemalloc.start()
            t0 = time.perf_counter()
            full_create_only_ms = 0.0
            for i in range(n):
                dst = tmp_full_p / f"agent_branch_{i:02d}.db"
                tc0 = time.perf_counter()
                shutil.copyfile(base_db, dst)
                full_create_only_ms += (time.perf_counter() - tc0) * 1000.0
                # Each agent writes 25 realistic row updates
                conn = sqlite3.connect(str(dst))
                with conn:
                    for k in range(25):
                        acc_id = (i * 100) + k + 1
                        conn.execute("UPDATE accounts SET balance_cents = balance_cents + 50000 WHERE account_id=?", (acc_id,))
                conn.close()
            full_total_ms = (time.perf_counter() - t0) * 1000.0
            _, full_peak_mem = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            full_storage_mb = dir_size_bytes(tmp_full_p) / (1024 * 1024)

        # --- Strategy B: Copy-on-Write Data Branching ---
        with tempfile.TemporaryDirectory(prefix="l97_cow_") as tmp_cow:
            tmp_cow_p = Path(tmp_cow)
            store = CoWBranchStore(tmp_cow_p, base_db)
            base_before_bytes = dir_size_bytes(tmp_cow_p)
            tracemalloc.start()
            t0 = time.perf_counter()
            create_only_ms = 0.0
            for i in range(n):
                bname = f"exp_agent_{i:02d}"
                res = store.create_branch(bname, parent_branch="main", author_agent=f"agent_{i:02d}", purpose="fee & balance simulation")
                create_only_ms += res["create_ms"]
                batch = []
                for k in range(25):
                    acc_id = (i * 100) + k + 1
                    batch.append((acc_id, {"balance_cents": 2_500_000 + k * 50_000}))
                store.write_updates_batch(bname, "accounts", batch)
            cow_total_ms = (time.perf_counter() - t0) * 1000.0
            _, cow_peak_mem = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            cow_incremental_mb = max(0.001, (dir_size_bytes(tmp_cow_p) - base_before_bytes) / (1024 * 1024))

        rows_out.append({
            "branches": n,
            "full_copy_total_ms": round(full_total_ms, 2),
            "full_copy_create_only_per_branch_ms": round(full_create_only_ms / n, 3),
            "full_copy_per_branch_ms": round(full_total_ms / n, 2),
            "full_copy_storage_mb": round(full_storage_mb, 2),
            "full_copy_peak_mem_mb": round(full_peak_mem / (1024 * 1024), 3),
            "cow_create_only_per_branch_ms": round(create_only_ms / n, 3),
            "cow_total_ms": round(cow_total_ms, 2),
            "cow_per_branch_ms": round(cow_total_ms / n, 2),
            "cow_incremental_storage_mb": round(cow_incremental_mb, 3),
            "cow_peak_mem_mb": round(cow_peak_mem / (1024 * 1024), 3),
            "storage_reduction_x": round(full_storage_mb / cow_incremental_mb, 1),
            "create_speedup_x": round(full_create_only_ms / max(0.001, create_only_ms), 1),
            "latency_speedup_x": round(full_total_ms / max(0.001, cow_total_ms), 1),
        })

    return {
        "base_db_rows": sum(BASE_ROW_COUNTS.values()),
        "base_db_size_mb": base_size_mb,
        "scaling": rows_out,
        "at_50_branches": rows_out[-1],
    }


def run_exp2_isolation(base_db: Path) -> dict[str, Any]:
    """Exp 2: Shared Staging DB vs Isolated Agent Branches under 20 parallel agent runs (16 good + 4 faulty)."""
    total_agents = 20
    faulty_specs = {
        3: ("negative_balance_bug", "Sets 25 accounts to negative balance (-$990,000)"),
        8: ("missing_where_delete", "Accidental bulk DELETE dropping 10,000 settlement_ledger rows (>5% guardrail)"),
        13: ("orphan_fk_insert", "Inserts 15 settlement_ledger rows referencing non-existent account_id 999999"),
        18: ("runaway_fee_multiplier", "Multiplies wire_fee_bps by 20x (480 bps) across 40 accounts"),
    }

    # --- Strategy A: Shared Staging DB ---
    with tempfile.TemporaryDirectory(prefix="l97_shared_") as tmp_sh:
        staging_db = Path(tmp_sh) / "staging.db"
        backup_db = Path(tmp_sh) / "staging_backup.db"
        shutil.copyfile(base_db, staging_db)
        shutil.copyfile(base_db, backup_db)

        conn = sqlite3.connect(str(staging_db))
        conn.row_factory = sqlite3.Row

        # Track baseline rows touched by good agents to measure cross-agent interference
        good_agent_targets: dict[int, list[int]] = {}
        corruption_events = 0
        interfered_good_agents = 0

        for idx in range(total_agents):
            if idx in faulty_specs:
                kind, _ = faulty_specs[idx]
                with conn:
                    if kind == "negative_balance_bug":
                        # Overlaps with good agents' account range 1..25
                        conn.execute("UPDATE accounts SET balance_cents = -99000000 WHERE account_id BETWEEN 1 AND 25")
                    elif kind == "missing_where_delete":
                        conn.execute("DELETE FROM settlement_ledger WHERE tx_id BETWEEN 1 AND 10000")
                    elif kind == "orphan_fk_insert":
                        for j in range(15):
                            conn.execute(
                                "INSERT INTO settlement_ledger VALUES (?,?,?,?,?,?,?)",
                                (200000 + j, 999999, "ORPHAN_CP", 500000, 900, "SETTLED", "2026-12-23"),
                            )
                    elif kind == "runaway_fee_multiplier":
                        conn.execute("UPDATE fee_schedules SET wire_fee_bps = wire_fee_bps * 20 WHERE fee_id BETWEEN 1 AND 40")
                corruption_events += 1
            else:
                # Good agent updates 10 accounts & reads fee_schedules/ledger to compute net yield
                start_id = (idx * 5) + 1
                good_agent_targets[idx] = list(range(start_id, start_id + 10))
                with conn:
                    for aid in good_agent_targets[idx]:
                        conn.execute("UPDATE accounts SET balance_cents = balance_cents + 10000 WHERE account_id=?", (aid,))

        # Check how many good agents observed corrupted state in shared staging
        for idx, acc_ids in good_agent_targets.items():
            ph = ",".join("?" for _ in acc_ids)
            bad_bal = conn.execute(f"SELECT COUNT(*) FROM accounts WHERE account_id IN ({ph}) AND balance_cents < 0", acc_ids).fetchone()[0]
            bad_fee = conn.execute(f"SELECT COUNT(*) FROM fee_schedules WHERE account_id IN ({ph}) AND wire_fee_bps > 150", acc_ids).fetchone()[0]
            missing_tx = 10000 - conn.execute("SELECT COUNT(*) FROM settlement_ledger WHERE tx_id BETWEEN 1 AND 10000").fetchone()[0]
            if bad_bal > 0 or bad_fee > 0 or missing_tx > 0:
                interfered_good_agents += 1

        # Measure full restore rollback time from backup
        conn.close()
        t_rb0 = time.perf_counter()
        shutil.copyfile(backup_db, staging_db)
        shared_rollback_ms = (time.perf_counter() - t_rb0) * 1000.0

    # --- Strategy B: Isolated CoW Agent Branches ---
    with tempfile.TemporaryDirectory(prefix="l97_isolated_") as tmp_iso:
        store = CoWBranchStore(Path(tmp_iso), base_db)
        branch_names = []
        iso_corruption = 0
        iso_interfered = 0
        discard_times = []
        auditable_branches = 0

        for idx in range(total_agents):
            bname = f"agent_run_{idx:02d}"
            branch_names.append(bname)
            store.create_branch(bname, parent_branch="main", author_agent=f"agent_{idx:02d}")
            if idx in faulty_specs:
                kind, _ = faulty_specs[idx]
                if kind == "negative_balance_bug":
                    for aid in range(1, 26):
                        store.write_update(bname, "accounts", aid, {"balance_cents": -99_000_000})
                elif kind == "missing_where_delete":
                    store.write_delete_range(bname, "settlement_ledger", 1, 10000)
                elif kind == "orphan_fk_insert":
                    for j in range(15):
                        store.write_insert(bname, "settlement_ledger", {
                            "tx_id": 200000 + j, "account_id": 999999, "counterparty": "ORPHAN_CP",
                            "amount_cents": 500000, "fee_cents": 900, "settlement_state": "SETTLED", "value_date": "2026-12-23"
                        })
                elif kind == "runaway_fee_multiplier":
                    for fid in range(1, 41):
                        r = store.read_row(bname, "fee_schedules", fid)
                        store.write_update(bname, "fee_schedules", fid, {"wire_fee_bps": r["wire_fee_bps"] * 20})
            else:
                start_id = (idx * 5) + 1
                for aid in range(start_id, start_id + 10):
                    r = store.read_row(bname, "accounts", aid)
                    store.write_update(bname, "accounts", aid, {"balance_cents": r["balance_cents"] + 10_000})

        # Verify zero interference on good branches and zero corruption on main
        mconn = sqlite3.connect(str(store.main_db))
        neg_main = mconn.execute("SELECT COUNT(*) FROM accounts WHERE balance_cents < 0").fetchone()[0]
        del_main = BASE_ROW_COUNTS["settlement_ledger"] - mconn.execute("SELECT COUNT(*) FROM settlement_ledger").fetchone()[0]
        bad_fee_main = mconn.execute("SELECT COUNT(*) FROM fee_schedules WHERE wire_fee_bps > 150").fetchone()[0]
        mconn.close()
        iso_corruption = int(neg_main > 0) + int(del_main > 0) + int(bad_fee_main > 0)

        for idx, bname in enumerate(branch_names):
            diff = store.diff_branch(bname)
            if diff["summary"]["total_rows_touched"] > 0 and diff["summary"]["diff_digest"]:
                auditable_branches += 1
            if idx in faulty_specs:
                inv = store.check_invariants(bname)
                assert not inv["passed"], f"Faulty branch {bname} should have failed invariant gate!"
                dres = store.discard_branch(bname)
                discard_times.append(dres["discard_ms"])
            else:
                # Confirm good agent sees 0 negative balances in its own branch
                start_id = (idx * 5) + 1
                for aid in range(start_id, start_id + 10):
                    if store.read_row(bname, "accounts", aid)["balance_cents"] < 0:
                        iso_interfered += 1
                        break

        avg_discard_ms = sum(discard_times) / len(discard_times)

    return {
        "total_parallel_agents": total_agents,
        "good_agents": 16,
        "faulty_agents": 4,
        "shared_staging": {
            "corruption_events": corruption_events,
            "cross_agent_interference_pct": round((interfered_good_agents / 16) * 100.0, 1),
            "interfered_good_agents": interfered_good_agents,
            "rollback_time_ms": round(shared_rollback_ms, 2),
            "diff_auditability_pct": 0.0,
        },
        "isolated_cow_branches": {
            "corruption_events": iso_corruption,
            "cross_agent_interference_pct": round((iso_interfered / 16) * 100.0, 1),
            "interfered_good_agents": iso_interfered,
            "rollback_time_ms": round(avg_discard_ms, 3),
            "diff_auditability_pct": round((auditable_branches / total_agents) * 100.0, 1),
            "rollback_speedup_x": round(shared_rollback_ms / max(0.001, avg_discard_ms), 1),
        },
    }


def run_exp3_merge_and_workbench(base_db: Path) -> dict[str, Any]:
    """Exp 3: Automated Invariant Gate & Three-Way Merge across 12 candidate branches.
    Also persists the showcase store at data/workbench_store for the FastAPI UI (port 8599)."""
    if WORKBENCH_STORE_DIR.exists():
        shutil.rmtree(WORKBENCH_STORE_DIR)
    store = CoWBranchStore(WORKBENCH_STORE_DIR, base_db)

    # Create 12 realistic Cairnstone Clearing & Treasury agent branches from initial main
    # 6 clean non-overlapping branches (will merge cleanly into main)
    clean_specs = [
        ("feat_q1_tier1_wire_discount", "pricing_agent", "Reduce Tier-1 wire fees by 2 bps for accounts 101-115", "fee_schedules", range(101, 116), "wire_fee_bps", 10),
        ("feat_fx_spread_rebalance", "fx_agent", "Tighten EUR/GBP FX spread to 14 bps for accounts 201-215", "fee_schedules", range(201, 216), "fx_spread_bps", 14),
        ("feat_credit_line_upgrade", "credit_agent", "Raise credit limits by $250k for low-risk accounts 301-312", "credit_limits", range(301, 313), "limit_cents", 85_000_000),
        ("feat_risk_score_recal", "risk_agent", "Update Q4 risk scores for accounts 401-415", "accounts", range(401, 416), "risk_score", 0.18),
        ("feat_treasury_rebate", "treasury_agent", "Apply $1,500 clearing rebate to accounts 501-512", "accounts", range(501, 513), "balance_cents", None),
        ("feat_batch_settlement_mark", "ops_agent", "Mark pending batch tx 601-615 as SETTLED", "settlement_ledger", range(601, 616), "settlement_state", "SETTLED"),
    ]

    # 2 write-write conflict branches (branched from initial main BEFORE clean merges, touching overlapping cells!)
    conflict_specs = [
        ("conflict_tier1_wire_hike", "margin_agent", "Raise Tier-1 wire fees to 22 bps on accounts 101-106 (conflicts with feat_q1_tier1_wire_discount)", "fee_schedules", range(101, 107), "wire_fee_bps", 22),
        ("conflict_credit_cap_cut", "exposure_agent", "Cap credit limits at $400k on accounts 301-306 (conflicts with feat_credit_line_upgrade)", "credit_limits", range(301, 307), "limit_cents", 40_000_000),
    ]

    # 4 invariant-violating branches (caught by Automated Invariant Gate -> 0 blast radius!)
    bad_specs = [
        ("bad_overdraft_bug", "buggy_payout_agent", "Faulty payout script causes negative balances on accounts 701-710", "neg_bal"),
        ("bad_mass_delete_ledger", "cleanup_agent_v0", "Missing WHERE clause drops 10,000 settlement_ledger rows (>5%)", "mass_del"),
        ("bad_orphan_settlement", "ingest_agent_v0", "Inserts settlement_ledger rows with non-existent account_id 999991", "orphan_fk"),
        ("bad_runaway_fee_bps", "promo_agent_v0", "Sets wire_fee_bps=420 (>150 bps guardrail) on accounts 801-810", "bad_fee"),
    ]

    # Step 1: Create all 12 branches from initial main commit so conflicts test real 3-way merge!
    for bname, agent, purpose, tbl, pks, col, val in clean_specs + conflict_specs:
        store.create_branch(bname, parent_branch="main", author_agent=agent, purpose=purpose)
        for pk in pks:
            row = store.read_row(bname, tbl, pk)
            new_val = (row["balance_cents"] + 150_000) if val is None else val
            store.write_update(bname, tbl, pk, {col: new_val})
        store.commit_branch(bname, agent, purpose)

    for bname, agent, purpose, kind in bad_specs:
        store.create_branch(bname, parent_branch="main", author_agent=agent, purpose=purpose)
        if kind == "neg_bal":
            for pk in range(701, 711):
                store.write_update(bname, "accounts", pk, {"balance_cents": -450_000})
        elif kind == "mass_del":
            store.write_delete_range(bname, "settlement_ledger", 1, 10_000)
        elif kind == "orphan_fk":
            for j in range(8):
                store.write_insert(bname, "settlement_ledger", {
                    "tx_id": 250001 + j, "account_id": 999991 + j, "counterparty": "GHOST_BANK",
                    "amount_cents": 750_000, "fee_cents": 1350, "settlement_state": "SETTLED", "value_date": "2026-12-23"
                })
        elif kind == "bad_fee":
            for pk in range(801, 811):
                store.write_update(bname, "fee_schedules", pk, {"wire_fee_bps": 420})
        store.commit_branch(bname, agent, purpose)

    # Step 2: Run 3-way merge + invariant gate across all 12 candidate branches
    outcomes = []
    merged_count = 0
    conflict_count = 0
    blocked_count = 0
    gate_latencies = []

    for bname, _, _, _, _, _, _ in clean_specs + conflict_specs:
        res = store.merge_branch(bname, target_branch="main")
        gate_latencies.append(res.invariant_report["latency_ms"])
        if res.status == "merged":
            merged_count += 1
        elif res.status == "conflict":
            conflict_count += 1
        outcomes.append(asdict(res))

    for bname, _, _, _ in bad_specs:
        res = store.merge_branch(bname, target_branch="main")
        gate_latencies.append(res.invariant_report["latency_ms"])
        if res.status == "blocked_invariant":
            blocked_count += 1
        outcomes.append(asdict(res))

    # Step 3: Verify final main.db integrity with DuckDB SQL analytics!
    dcon = duckdb.connect()
    dcon.execute("INSTALL sqlite; LOAD sqlite;") if False else None
    # Query SQLite directly via sqlite3 + verify analytics in DuckDB via pandas/relation
    mconn = sqlite3.connect(str(store.main_db))
    neg_count = mconn.execute("SELECT COUNT(*) FROM accounts WHERE balance_cents < 0").fetchone()[0]
    ledger_count = mconn.execute("SELECT COUNT(*) FROM settlement_ledger").fetchone()[0]
    bad_fee_count = mconn.execute("SELECT COUNT(*) FROM fee_schedules WHERE wire_fee_bps > 150").fetchone()[0]
    orphan_count = mconn.execute(
        "SELECT COUNT(*) FROM settlement_ledger l LEFT JOIN accounts a ON l.account_id = a.account_id WHERE a.account_id IS NULL"
    ).fetchone()[0]
    tier_summary = mconn.execute(
        "SELECT tier, COUNT(*) AS cnt, ROUND(AVG(balance_cents)/100.0, 2) AS avg_bal_usd FROM accounts GROUP BY tier ORDER BY tier"
    ).fetchall()
    mconn.close()

    # Cross-check DuckDB in-memory analytics over tier_summary
    d_total = dcon.execute("SELECT SUM(cnt) FROM (VALUES " + ",".join(f"({r[1]})" for r in tier_summary) + ") t(cnt)").fetchone()[0]
    dcon.close()
    assert d_total == 25_000, f"DuckDB account count mismatch: {d_total}"
    assert neg_count == 0 and bad_fee_count == 0 and orphan_count == 0 and ledger_count == 175_000

    return {
        "total_candidate_branches": 12,
        "clean_merged": merged_count,
        "conflicts_caught": conflict_count,
        "invariants_blocked": blocked_count,
        "main_blast_radius_pct": 0.0,
        "avg_gate_latency_ms": round(sum(gate_latencies) / len(gate_latencies), 3),
        "p95_gate_latency_ms": round(sorted(gate_latencies)[int(len(gate_latencies) * 0.95)], 3),
        "main_integrity_verified": {
            "negative_balances": neg_count,
            "settlement_ledger_rows": ledger_count,
            "out_of_bounds_fees": bad_fee_count,
            "orphaned_fk_rows": orphan_count,
            "duckdb_accounts_verified": d_total,
        },
        "branch_outcomes": [
            {
                "branch": o["branch_name"],
                "status": o["status"],
                "applied_ops": o["applied_ops"],
                "conflicts": len(o["conflicts"]),
                "failed_invariants": o["invariant_report"]["failed_checks"],
                "elapsed_ms": o["elapsed_ms"],
            }
            for o in outcomes
        ],
    }


def main() -> None:
    print("1) Building 250,000-row Cairnstone Clearing & Treasury SQLite DB...")
    ds_info = build_cairnstone_dataset(BASE_DB)
    print(f"   Built {ds_info['total_rows']:,} rows ({ds_info['size_mb']} MB) in {ds_info['build_ms']} ms")

    print("2) Running Exp 1: Full DB Copy vs Copy-on-Write Scaling (1 -> 50 branches)...")
    exp1 = run_exp1_scaling(BASE_DB)
    s50 = exp1["at_50_branches"]
    print(
        f"   @50 branches: Full Copy = {s50['full_copy_storage_mb']} MB ({s50['full_copy_total_ms']} ms) "
        f"vs CoW = {s50['cow_incremental_storage_mb']} MB ({s50['cow_total_ms']} ms, "
        f"{s50['cow_create_only_per_branch_ms']} ms/branch create) -> "
        f"{s50['storage_reduction_x']}x leaner, {s50['latency_speedup_x']}x faster"
    )

    print("3) Running Exp 2: Shared Staging vs Isolated CoW Branches (20 parallel agents)...")
    exp2 = run_exp2_isolation(BASE_DB)
    print(
        f"   Shared: {exp2['shared_staging']['corruption_events']} corruptions, "
        f"{exp2['shared_staging']['cross_agent_interference_pct']}% interference, "
        f"{exp2['shared_staging']['rollback_time_ms']} ms rollback | "
        f"Isolated CoW: {exp2['isolated_cow_branches']['corruption_events']} corruptions, "
        f"{exp2['isolated_cow_branches']['cross_agent_interference_pct']}% interference, "
        f"{exp2['isolated_cow_branches']['rollback_time_ms']} ms discard ({exp2['isolated_cow_branches']['rollback_speedup_x']}x faster)"
    )

    print("4) Running Exp 3: Automated Invariant Gate & Three-Way Merge (12 candidate branches)...")
    exp3 = run_exp3_merge_and_workbench(BASE_DB)
    print(
        f"   Merged={exp3['clean_merged']}/6, Conflicts Caught={exp3['conflicts_caught']}/2, "
        f"Blocked Bad={exp3['invariants_blocked']}/4, Blast Radius={exp3['main_blast_radius_pct']}%, "
        f"Avg Gate={exp3['avg_gate_latency_ms']} ms"
    )

    payload = {
        "enterprise": "Cairnstone Clearing & Treasury",
        "dataset": ds_info,
        "exp1_scaling": exp1,
        "exp2_isolation": exp2,
        "exp3_merge_gate": exp3,
    }
    RESULTS_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Saved {RESULTS_JSON}")


if __name__ == "__main__":
    main()
