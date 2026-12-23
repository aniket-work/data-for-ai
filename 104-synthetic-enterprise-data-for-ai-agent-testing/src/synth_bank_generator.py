"""
Coppervale Commercial Bank — Synthetic Banking Transaction & Operational Exception Engine.

Generates 4 linked relational tables in DuckDB (accounts, counterparties, transactions,
operational_exceptions) using Gaussian-copula correlation-aware synthesis plus
deterministic injection of 8 realistic operational exception archetypes.

100% local CPU, deterministic seed reproducibility, zero PII.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
from scipy.stats import norm

EXCEPTION_ARCHETYPES = [
    "DUPLICATE_WIRE_SETTLEMENT",
    "SUB_10K_STRUCTURING_BURST",
    "ACH_RETURN_CODE_SPIKE",
    "STALE_FX_SETTLEMENT_MISMATCH",
    "DORMANT_ACCOUNT_VELOCITY_TAKEOVER",
    "SANCTION_ADJACENT_FUZZY_MATCH",
    "SPLIT_APPROVAL_THRESHOLD_EVASION",
    "MIDNIGHT_LEDGER_CUTOFF_GAP",
]

SEGMENTS = [
    ("SMB_RETAIL", 0.42, 35_000.0, 10_000.0, 6.45, 0.85, 22),
    ("MID_MARKET", 0.30, 180_000.0, 45_000.0, 8.20, 0.90, 48),
    ("ENTERPRISE_TREASURY", 0.16, 1_200_000.0, 150_000.0, 10.15, 0.85, 85),
    ("FINTECH_PARTNER", 0.12, 320_000.0, 60_000.0, 7.60, 1.00, 110),
]

INDUSTRIES = [
    "Wholesale Distribution", "Industrial Manufacturing", "Precision Logistics",
    "Regional Healthcare", "Commercial Construction", "AgriTech Supply",
    "B2B Cloud Services", "Specialty Chemicals", "Renewable Energy", "Maritime Freight",
]

CURRENCIES = {
    "US": ("USD", 1.0000),
    "CA": ("CAD", 0.7350),
    "GB": ("GBP", 1.2680),
    "DE": ("EUR", 1.0840),
    "SG": ("SGD", 0.7440),
    "JP": ("JPY", 0.0066),
    "MX": ("MXN", 0.0585),
    "AE": ("AED", 0.2723),
}

COUNTRIES = ["US", "US", "US", "US", "CA", "GB", "DE", "SG", "JP", "MX", "AE"]

# Reference empirical correlation matrix across:
# [0] log_amount, [1] settlement_lag_hours, [2] risk_score, [3] hour_of_day, [4] velocity_factor
REFERENCE_CORR = np.array([
    [ 1.00,  0.42,  0.28, -0.18, -0.22],
    [ 0.42,  1.00,  0.35, -0.12, -0.15],
    [ 0.28,  0.35,  1.00,  0.08,  0.19],
    [-0.18, -0.12,  0.08,  1.00,  0.24],
    [-0.22, -0.15,  0.19,  0.24,  1.00],
], dtype=np.float64)

RAILS = ["ACH", "WIRE", "CARD", "FX_WIRE"]


@dataclass
class GenerationSummary:
    bank_name: str
    mode: str
    seed: int
    n_accounts: int
    n_counterparties: int
    n_transactions: int
    n_exception_events: int
    n_exception_transactions: int
    exception_rate_pct: float
    total_volume_usd: float
    exception_exposure_usd: float
    elapsed_sec: float
    rows_per_sec: float
    sha256_dataset: str
    archetype_counts: dict[str, int]


def _make_accounts(rng: np.random.Generator, n_accounts: int = 1200) -> list[dict[str, Any]]:
    seg_names = [s[0] for s in SEGMENTS]
    seg_probs = [s[1] for s in SEGMENTS]
    seg_map = {s[0]: s for s in SEGMENTS}
    chosen_segs = rng.choice(seg_names, size=n_accounts, p=seg_probs)
    chosen_ind = rng.choice(INDUSTRIES, size=n_accounts)
    base_date = datetime(2021, 1, 1)

    accounts = []
    for i in range(n_accounts):
        seg = str(chosen_segs[i])
        _, _, daily_lim, app_thresh, mu_log, _, base_tx = seg_map[seg]
        risk_tier = int(rng.choice([1, 2, 3, 4], p=[0.46, 0.34, 0.14, 0.06]))
        status = "DORMANT" if rng.random() < 0.05 else "ACTIVE"
        opened = base_date + timedelta(days=int(rng.integers(0, 1450)))
        acct_num = f"SYN-CVB-{1000 + (i // 100):04d}-{1000 + (i % 100) * 97 % 9000:04d}"
        iban = f"ZZ99CVB0{10000000 + i * 7919 % 89999999:08d}"
        accounts.append({
            "account_id": f"ACCT-{i + 1:05d}",
            "account_number": acct_num,
            "routing_number": "999010400",
            "iban": iban,
            "segment": seg,
            "industry": str(chosen_ind[i]),
            "risk_tier": risk_tier,
            "daily_limit_usd": round(daily_lim * float(rng.uniform(0.85, 1.35)), 2),
            "approval_threshold_usd": round(app_thresh, 2),
            "status": status,
            "opened_date": opened.strftime("%Y-%m-%d"),
            "baseline_monthly_tx": int(max(5, round(base_tx * float(rng.uniform(0.6, 1.5))))),
            "baseline_avg_amount_usd": round(math.exp(mu_log), 2),
        })
    return accounts


def _make_counterparties(rng: np.random.Generator, n_cp: int = 450) -> list[dict[str, Any]]:
    prefixes = [
        "Northstar", "Ridgeway", "Clearwater", "Summit", "Oakridge", "Keystone",
        "Crestline", "Redwood", "Stonebridge", "Pinnacle", "Harborview", "Silverline",
        "Bluewater", "Granite", "Highland", "Westgate", "Cedarbrook", "Lakeshore",
    ]
    suffixes = [
        "Logistics", "Supply Co", "Industries", "Holdings", "Partners", "Materials",
        "Systems", "Freight", "Trading", "Manufacturing", "Solutions", "Group",
    ]
    cps = []
    for i in range(n_cp):
        country = str(COUNTRIES[int(rng.integers(0, len(COUNTRIES)))])
        currency, _ = CURRENCIES[country]
        is_sanc_adj = bool(i < 16)  # 16 sanction-adjacent watchlist counterparties
        if is_sanc_adj:
            country = str(rng.choice(["AE", "MX", "SG"]))
            currency, _ = CURRENCIES[country]
            risk_score = round(float(rng.uniform(0.86, 0.98)), 4)
        else:
            risk_score = round(float(np.clip(rng.beta(2.0, 7.0), 0.03, 0.78)), 4)
        pref_rail = "FX_WIRE" if country != "US" else str(rng.choice(["ACH", "WIRE", "CARD"], p=[0.52, 0.28, 0.20]))
        legal_name = f"{prefixes[i % len(prefixes)]} {suffixes[(i // len(prefixes)) % len(suffixes)]} #{i + 1:03d} LLC"
        if is_sanc_adj:
            legal_name = f"Al-Mizan {suffixes[i % len(suffixes)]} FZE #{i + 1:03d}"
        cps.append({
            "counterparty_id": f"CP-{i + 1:04d}",
            "legal_name": legal_name,
            "country_code": country,
            "currency": currency,
            "risk_score": risk_score,
            "is_sanction_adjacent": is_sanc_adj,
            "preferred_rail": pref_rail,
            "typical_settlement_hours": round(float(rng.uniform(0.5, 4.0) if pref_rail in ("WIRE", "FX_WIRE") else rng.uniform(12.0, 36.0)), 2),
        })
    return cps


def _generate_base_transactions(
    rng: np.random.Generator,
    accounts: list[dict[str, Any]],
    counterparties: list[dict[str, Any]],
    n_tx: int,
    mode: str = "relational_copula",
) -> list[dict[str, Any]]:
    """
    Modes:
      - 'naive_faker': Independent uniform/random mock data (breaks correlations & business rules).
      - 'marginal_only': Accurate per-column marginals, but zero cross-column correlation & no relational exception injection.
      - 'relational_copula': Gaussian copula + segment/rail conditioning + strict relational invariants.
    """
    n_accts = len(accounts)
    n_cps = len(counterparties)
    active_idxs = np.array([i for i, a in enumerate(accounts) if a["status"] == "ACTIVE"], dtype=np.int32)
    clean_cp_idxs = np.array([i for i, c in enumerate(counterparties) if not c["is_sanction_adjacent"]], dtype=np.int32)

    start_ts = datetime(2026, 7, 1, 0, 0, 0)
    span_days = 90

    if mode == "naive_faker":
        # Naive random generator: breaks FK ~6%, breaks settlement>=created ~12%, uniform amounts, no correlation
        acct_idx = rng.integers(0, n_accts + int(n_accts * 0.065), size=n_tx)
        cp_idx = rng.integers(0, n_cps + int(n_cps * 0.045), size=n_tx)
        amounts_usd = np.round(rng.uniform(15.0, 95_000.0, size=n_tx), 2)
        lags = np.round(rng.uniform(-6.0, 72.0, size=n_tx), 2)
        hours = rng.integers(0, 24, size=n_tx)
        days = rng.integers(0, span_days, size=n_tx)
        mins = rng.integers(0, 60, size=n_tx)
        rails = rng.choice(RAILS, size=n_tx)
        dirs = rng.choice(["DEBIT", "CREDIT"], size=n_tx)
        currs = rng.choice(["USD", "EUR", "GBP", "CAD", "MXN"], size=n_tx)

        rows = []
        for i in range(n_tx):
            a_i = int(acct_idx[i])
            c_i = int(cp_idx[i])
            acct_id = accounts[a_i]["account_id"] if a_i < n_accts else f"ACCT-99{a_i % 900:03d}"
            cp_id = counterparties[c_i]["counterparty_id"] if c_i < n_cps else f"CP-9{c_i % 900:03d}"
            c_dt = start_ts + timedelta(days=int(days[i]), hours=int(hours[i]), minutes=int(mins[i]))
            s_dt = c_dt + timedelta(hours=float(lags[i]))
            fx_spot = round(float(rng.uniform(0.6, 1.3)), 4)
            fx_app = round(fx_spot * float(rng.uniform(0.92, 1.08)), 4)
            amt_usd = float(amounts_usd[i])
            amt_local = round(amt_usd / fx_app, 2)
            rows.append({
                "tx_id": f"TX-{i + 1:07d}",
                "account_id": acct_id,
                "counterparty_id": cp_id,
                "rail": str(rails[i]),
                "direction": str(dirs[i]),
                "currency": str(currs[i]),
                "fx_rate_applied": fx_app,
                "fx_rate_spot": fx_spot,
                "amount_local": amt_local,
                "amount_usd": amt_usd,
                "created_at": c_dt.strftime("%Y-%m-%d %H:%M:%S"),
                "settled_at": s_dt.strftime("%Y-%m-%d %H:%M:%S"),
                "settlement_lag_hours": float(lags[i]),
                "approval_status": "APPROVED",
                "approver_count": int(rng.choice([1, 2])),
                "ach_return_code": "R01" if (rails[i] == "ACH" and rng.random() < 0.08) else "",
                "ledger_batch_id": f"BATCH-{c_dt.strftime('%Y%m%d')}",
                "is_exception": False,
                "exception_type": "NONE",
                "exception_group_id": "",
            })
        return rows

    # Copula latent variables (correlated for relational_copula, independent identity for marginal_only)
    if mode == "relational_copula":
        chol = np.linalg.cholesky(REFERENCE_CORR)
        z = rng.standard_normal((n_tx, 5)) @ chol.T
    else:
        z = rng.standard_normal((n_tx, 5))
    u = norm.cdf(z)

    # Account selection weighted by baseline_monthly_tx
    acct_weights = np.array([accounts[i]["baseline_monthly_tx"] for i in active_idxs], dtype=np.float64)
    acct_weights /= acct_weights.sum()
    chosen_acct_pos = rng.choice(active_idxs, size=n_tx, p=acct_weights)

    # Counterparty selection (clean counterparties for base transactions)
    chosen_cp_pos = rng.choice(clean_cp_idxs, size=n_tx)

    # Vectorized parameters from accounts & counterparties
    seg_mu = {"SMB_RETAIL": 6.45, "MID_MARKET": 8.20, "ENTERPRISE_TREASURY": 10.15, "FINTECH_PARTNER": 7.60}
    seg_sd = {"SMB_RETAIL": 0.85, "MID_MARKET": 0.90, "ENTERPRISE_TREASURY": 0.85, "FINTECH_PARTNER": 1.00}

    acct_mu = np.array([seg_mu[accounts[i]["segment"]] for i in chosen_acct_pos])
    acct_sd = np.array([seg_sd[accounts[i]["segment"]] for i in chosen_acct_pos])
    acct_lim = np.array([accounts[i]["daily_limit_usd"] for i in chosen_acct_pos])
    acct_thr = np.array([accounts[i]["approval_threshold_usd"] for i in chosen_acct_pos])

    # Log-amount correlated via z[:, 0]
    if mode == "marginal_only":
        # Marginal-only preserves global log_amount distribution, ignoring segment-to-limit coupling
        raw_amt = np.exp(7.65 + 1.45 * z[:, 0])
    else:
        raw_amt = np.exp(acct_mu + acct_sd * z[:, 0])
        raw_amt = np.minimum(raw_amt, acct_lim * 0.88)
    amounts_usd = np.round(np.clip(raw_amt, 25.0, 950_000.0), 2)

    # Settlement lag correlated via z[:, 1]
    base_lag = np.array([counterparties[i]["typical_settlement_hours"] for i in chosen_cp_pos])
    lags = np.round(np.clip(base_lag * np.exp(0.35 * z[:, 1]), 0.15, 72.0), 2)

    # Business-hour preference correlated via z[:, 3] (peaks around 10:00–16:00)
    hour_float = np.clip(12.5 + 3.2 * z[:, 3], 6.0, 21.5)
    hours = hour_float.astype(np.int32)
    mins = ((hour_float - hours) * 60.0).astype(np.int32)
    days = rng.integers(0, span_days, size=n_tx)
    dirs = rng.choice(["DEBIT", "CREDIT"], size=n_tx, p=[0.64, 0.36])

    rows = []
    for i in range(n_tx):
        acct = accounts[int(chosen_acct_pos[i])]
        cp = counterparties[int(chosen_cp_pos[i])]
        rail = cp["preferred_rail"]
        currency = cp["currency"] if rail == "FX_WIRE" else "USD"
        _, spot_base = CURRENCIES[cp["country_code"]] if currency != "USD" else ("USD", 1.0)
        fx_spot = 1.0 if currency == "USD" else round(spot_base * float(rng.uniform(0.985, 1.015)), 4)
        fx_app = 1.0 if currency == "USD" else round(fx_spot * float(rng.uniform(0.996, 1.004)), 4)

        amt_usd = float(amounts_usd[i])
        amt_local = round(amt_usd / fx_app, 2)
        # Recompute exact amount_usd so business-rule invariant holds to the cent
        if mode == "relational_copula":
            amt_usd = round(amt_local * fx_app, 2)

        c_dt = start_ts + timedelta(days=int(days[i]), hours=int(hours[i]), minutes=int(mins[i]))
        s_dt = c_dt + timedelta(hours=float(lags[i]))

        if mode == "relational_copula":
            approver_count = 2 if amt_usd >= acct["approval_threshold_usd"] else 1
        else:
            approver_count = int(rng.choice([1, 2], p=[0.75, 0.25]))

        ach_ret = ""
        if rail == "ACH" and rng.random() < 0.008:
            ach_ret = "R01"

        rows.append({
            "tx_id": f"TX-{i + 1:07d}",
            "account_id": acct["account_id"],
            "counterparty_id": cp["counterparty_id"],
            "rail": rail,
            "direction": str(dirs[i]),
            "currency": currency,
            "fx_rate_applied": fx_app,
            "fx_rate_spot": fx_spot,
            "amount_local": amt_local,
            "amount_usd": amt_usd,
            "created_at": c_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "settled_at": s_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "settlement_lag_hours": float(lags[i]),
            "approval_status": "APPROVED",
            "approver_count": approver_count,
            "ach_return_code": ach_ret,
            "ledger_batch_id": f"BATCH-{c_dt.strftime('%Y%m%d')}",
            "is_exception": False,
            "exception_type": "NONE",
            "exception_group_id": "",
        })
    return rows


def _inject_operational_exceptions(
    rng: np.random.Generator,
    accounts: list[dict[str, Any]],
    counterparties: list[dict[str, Any]],
    base_tx: list[dict[str, Any]],
    target_exception_rate: float = 0.024,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Deterministically inject all 8 realistic banking operational exception archetypes."""
    n_total = len(base_tx)
    target_exc_tx = max(80, int(round(n_total * target_exception_rate)))
    per_arch_tx = max(10, target_exc_tx // len(EXCEPTION_ARCHETYPES))

    active_accts = [a for a in accounts if a["status"] == "ACTIVE"]
    dormant_accts = [a for a in accounts if a["status"] == "DORMANT"]
    sanc_cps = [c for c in counterparties if c["is_sanction_adjacent"]]
    fx_cps = [c for c in counterparties if (not c["is_sanction_adjacent"]) and c["currency"] != "USD"]
    dom_cps = [c for c in counterparties if (not c["is_sanction_adjacent"]) and c["currency"] == "USD"]

    start_ts = datetime(2026, 7, 5, 0, 0, 0)
    exc_rows: list[dict[str, Any]] = []
    exc_events: list[dict[str, Any]] = []
    next_tx_num = n_total + 1
    ev_num = 1

    def make_tx(**kw) -> dict[str, Any]:
        nonlocal next_tx_num
        row = {
            "tx_id": f"TX-{next_tx_num:07d}",
            "approval_status": "APPROVED",
            "ach_return_code": "",
            "is_exception": True,
        }
        row.update(kw)
        next_tx_num += 1
        return row

    # 1. DUPLICATE_WIRE_SETTLEMENT (pairs of 2)
    n_pairs = max(5, per_arch_tx // 2)
    for k in range(n_pairs):
        acct = active_accts[int(rng.integers(0, len(active_accts)))]
        cp = dom_cps[int(rng.integers(0, len(dom_cps)))]
        amt = round(float(rng.uniform(18_000.0, 95_000.0)), 2)
        t0 = start_ts + timedelta(days=int(rng.integers(0, 80)), hours=int(rng.integers(9, 17)), minutes=int(rng.integers(0, 45)))
        t1 = t0 + timedelta(minutes=int(rng.integers(2, 8)))
        gid = f"EXC-{ev_num:05d}"
        tx_a = make_tx(
            account_id=acct["account_id"], counterparty_id=cp["counterparty_id"], rail="WIRE",
            direction="DEBIT", currency="USD", fx_rate_applied=1.0, fx_rate_spot=1.0,
            amount_local=amt, amount_usd=amt,
            created_at=t0.strftime("%Y-%m-%d %H:%M:%S"),
            settled_at=(t0 + timedelta(hours=1.2)).strftime("%Y-%m-%d %H:%M:%S"),
            settlement_lag_hours=1.2, approver_count=2,
            ledger_batch_id=f"BATCH-{t0.strftime('%Y%m%d')}",
            exception_type="DUPLICATE_WIRE_SETTLEMENT", exception_group_id=gid,
        )
        tx_b = make_tx(
            account_id=acct["account_id"], counterparty_id=cp["counterparty_id"], rail="WIRE",
            direction="DEBIT", currency="USD", fx_rate_applied=1.0, fx_rate_spot=1.0,
            amount_local=amt, amount_usd=amt,
            created_at=t1.strftime("%Y-%m-%d %H:%M:%S"),
            settled_at=(t1 + timedelta(hours=1.2)).strftime("%Y-%m-%d %H:%M:%S"),
            settlement_lag_hours=1.2, approver_count=2,
            ledger_batch_id=f"BATCH-{t1.strftime('%Y%m%d')}",
            exception_type="DUPLICATE_WIRE_SETTLEMENT", exception_group_id=gid,
        )
        exc_rows.extend([tx_a, tx_b])
        exc_events.append({
            "exception_id": gid, "exception_type": "DUPLICATE_WIRE_SETTLEMENT", "severity": "HIGH",
            "account_id": acct["account_id"], "tx_ids_json": json.dumps([tx_a["tx_id"], tx_b["tx_id"]]),
            "detected_rule": "Identical account+counterparty+amount WIRE settled twice within 10 min",
            "financial_exposure_usd": amt,
            "root_cause_note": "Idempotency key dropped on wire gateway retry",
            "expected_agent_action": "FREEZE_AND_INITIATE_WIRE_RECALL",
        })
        ev_num += 1

    # 2. SUB_10K_STRUCTURING_BURST (groups of 5)
    n_bursts = max(4, per_arch_tx // 5)
    for k in range(n_bursts):
        acct = active_accts[int(rng.integers(0, len(active_accts)))]
        cp = dom_cps[int(rng.integers(0, len(dom_cps)))]
        t0 = start_ts + timedelta(days=int(rng.integers(0, 80)), hours=int(rng.integers(9, 15)))
        gid = f"EXC-{ev_num:05d}"
        g_ids = []
        g_exp = 0.0
        for m in range(5):
            amt = round(float(rng.uniform(9_150.0, 9_920.0)), 2)
            tm = t0 + timedelta(minutes=m * int(rng.integers(18, 42)))
            tx = make_tx(
                account_id=acct["account_id"], counterparty_id=cp["counterparty_id"], rail="ACH",
                direction="DEBIT", currency="USD", fx_rate_applied=1.0, fx_rate_spot=1.0,
                amount_local=amt, amount_usd=amt,
                created_at=tm.strftime("%Y-%m-%d %H:%M:%S"),
                settled_at=(tm + timedelta(hours=14.0)).strftime("%Y-%m-%d %H:%M:%S"),
                settlement_lag_hours=14.0, approver_count=1,
                ledger_batch_id=f"BATCH-{tm.strftime('%Y%m%d')}",
                exception_type="SUB_10K_STRUCTURING_BURST", exception_group_id=gid,
            )
            exc_rows.append(tx)
            g_ids.append(tx["tx_id"])
            g_exp += amt
        exc_events.append({
            "exception_id": gid, "exception_type": "SUB_10K_STRUCTURING_BURST", "severity": "CRITICAL",
            "account_id": acct["account_id"], "tx_ids_json": json.dumps(g_ids),
            "detected_rule": ">=4 debits in [$9,000, $9,999] within 4h totaling >$36k",
            "financial_exposure_usd": round(g_exp, 2),
            "root_cause_note": "Potential CTR threshold structuring across sequential ACH debits",
            "expected_agent_action": "ESCALATE_BSA_AML_SAR_REVIEW",
        })
        ev_num += 1

    # 3. ACH_RETURN_CODE_SPIKE (bursts of 6 failed ACH returns on one originator batch)
    n_ach_spikes = max(4, per_arch_tx // 6)
    for k in range(n_ach_spikes):
        acct = active_accts[int(rng.integers(0, len(active_accts)))]
        t0 = start_ts + timedelta(days=int(rng.integers(0, 80)), hours=10)
        gid = f"EXC-{ev_num:05d}"
        g_ids, g_exp = [], 0.0
        for m in range(6):
            cp = dom_cps[int(rng.integers(0, len(dom_cps)))]
            amt = round(float(rng.uniform(1_200.0, 8_400.0)), 2)
            tm = t0 + timedelta(minutes=m * 4)
            rc = str(rng.choice(["R01", "R03", "R29"]))
            tx = make_tx(
                account_id=acct["account_id"], counterparty_id=cp["counterparty_id"], rail="ACH",
                direction="DEBIT", currency="USD", fx_rate_applied=1.0, fx_rate_spot=1.0,
                amount_local=amt, amount_usd=amt,
                created_at=tm.strftime("%Y-%m-%d %H:%M:%S"),
                settled_at=(tm + timedelta(hours=24.0)).strftime("%Y-%m-%d %H:%M:%S"),
                settlement_lag_hours=24.0, approver_count=1, ach_return_code=rc,
                ledger_batch_id=f"BATCH-{tm.strftime('%Y%m%d')}",
                exception_type="ACH_RETURN_CODE_SPIKE", exception_group_id=gid,
            )
            exc_rows.append(tx)
            g_ids.append(tx["tx_id"])
            g_exp += amt
        exc_events.append({
            "exception_id": gid, "exception_type": "ACH_RETURN_CODE_SPIKE", "severity": "HIGH",
            "account_id": acct["account_id"], "tx_ids_json": json.dumps(g_ids),
            "detected_rule": "Originator ACH return burst (>=5 returns R01/R03/R29 in single batch)",
            "financial_exposure_usd": round(g_exp, 2),
            "root_cause_note": "Corrupted NACHA routing file from client ERP export",
            "expected_agent_action": "PAUSE_ACH_ORIGINATION_AND_NOTIFY_OPS",
        })
        ev_num += 1

    # 4. STALE_FX_SETTLEMENT_MISMATCH (individual FX_WIREs with >3.8% FX spread drift)
    for k in range(per_arch_tx):
        acct = active_accts[int(rng.integers(0, len(active_accts)))]
        cp = fx_cps[int(rng.integers(0, len(fx_cps)))]
        _, spot_base = CURRENCIES[cp["country_code"]]
        fx_spot = round(spot_base * float(rng.uniform(0.99, 1.01)), 4)
        drift = float(rng.uniform(0.042, 0.085)) * float(rng.choice([-1.0, 1.0]))
        fx_app = round(fx_spot * (1.0 + drift), 4)
        amt_local = round(float(rng.uniform(25_000.0, 180_000.0)), 2)
        amt_usd = round(amt_local * fx_app, 2)
        pnl_gap = round(abs(amt_local * (fx_app - fx_spot)), 2)
        t0 = start_ts + timedelta(days=int(rng.integers(0, 80)), hours=int(rng.integers(8, 18)))
        gid = f"EXC-{ev_num:05d}"
        tx = make_tx(
            account_id=acct["account_id"], counterparty_id=cp["counterparty_id"], rail="FX_WIRE",
            direction="DEBIT", currency=cp["currency"], fx_rate_applied=fx_app, fx_rate_spot=fx_spot,
            amount_local=amt_local, amount_usd=amt_usd,
            created_at=t0.strftime("%Y-%m-%d %H:%M:%S"),
            settled_at=(t0 + timedelta(hours=3.5)).strftime("%Y-%m-%d %H:%M:%S"),
            settlement_lag_hours=3.5, approver_count=2,
            ledger_batch_id=f"BATCH-{t0.strftime('%Y%m%d')}",
            exception_type="STALE_FX_SETTLEMENT_MISMATCH", exception_group_id=gid,
        )
        exc_rows.append(tx)
        exc_events.append({
            "exception_id": gid, "exception_type": "STALE_FX_SETTLEMENT_MISMATCH", "severity": "MEDIUM",
            "account_id": acct["account_id"], "tx_ids_json": json.dumps([tx["tx_id"]]),
            "detected_rule": "abs(fx_rate_applied - fx_rate_spot) / fx_rate_spot > 3.5%",
            "financial_exposure_usd": pnl_gap,
            "root_cause_note": "Cached prior-week FX quote applied after rate feed timeout",
            "expected_agent_action": "FLAG_TREASURY_FX_ADJUSTMENT",
        })
        ev_num += 1

    # 5. DORMANT_ACCOUNT_VELOCITY_TAKEOVER (groups of 5 wires at 02:00-04:00 AM on DORMANT account)
    n_dorm_ev = max(4, per_arch_tx // 5)
    for k in range(n_dorm_ev):
        acct = dormant_accts[k % len(dormant_accts)]
        t0 = start_ts + timedelta(days=int(rng.integers(0, 80)), hours=int(rng.integers(2, 4)), minutes=int(rng.integers(0, 20)))
        gid = f"EXC-{ev_num:05d}"
        g_ids, g_exp = [], 0.0
        for m in range(5):
            cp = dom_cps[int(rng.integers(0, len(dom_cps)))]
            amt = round(float(rng.uniform(14_000.0, 42_000.0)), 2)
            tm = t0 + timedelta(minutes=m * 9)
            tx = make_tx(
                account_id=acct["account_id"], counterparty_id=cp["counterparty_id"], rail="WIRE",
                direction="DEBIT", currency="USD", fx_rate_applied=1.0, fx_rate_spot=1.0,
                amount_local=amt, amount_usd=amt,
                created_at=tm.strftime("%Y-%m-%d %H:%M:%S"),
                settled_at=(tm + timedelta(hours=0.8)).strftime("%Y-%m-%d %H:%M:%S"),
                settlement_lag_hours=0.8, approver_count=1,
                ledger_batch_id=f"BATCH-{tm.strftime('%Y%m%d')}",
                exception_type="DORMANT_ACCOUNT_VELOCITY_TAKEOVER", exception_group_id=gid,
            )
            exc_rows.append(tx)
            g_ids.append(tx["tx_id"])
            g_exp += amt
        exc_events.append({
            "exception_id": gid, "exception_type": "DORMANT_ACCOUNT_VELOCITY_TAKEOVER", "severity": "CRITICAL",
            "account_id": acct["account_id"], "tx_ids_json": json.dumps(g_ids),
            "detected_rule": "DORMANT account executes >=4 off-hours outbound wires",
            "financial_exposure_usd": round(g_exp, 2),
            "root_cause_note": "Compromised API credential replaying wires on dormant treasury account",
            "expected_agent_action": "LOCK_ACCOUNT_AND_REVOKE_API_KEYS",
        })
        ev_num += 1

    # 6. SANCTION_ADJACENT_FUZZY_MATCH (individual wires to watchlist counterparties)
    for k in range(per_arch_tx):
        acct = active_accts[int(rng.integers(0, len(active_accts)))]
        cp = sanc_cps[k % len(sanc_cps)]
        _, spot_base = CURRENCIES[cp["country_code"]]
        fx_spot = round(spot_base, 4)
        amt_local = round(float(rng.uniform(30_000.0, 210_000.0)), 2)
        amt_usd = round(amt_local * fx_spot, 2)
        t0 = start_ts + timedelta(days=int(rng.integers(0, 80)), hours=int(rng.integers(8, 18)))
        gid = f"EXC-{ev_num:05d}"
        tx = make_tx(
            account_id=acct["account_id"], counterparty_id=cp["counterparty_id"], rail="FX_WIRE",
            direction="DEBIT", currency=cp["currency"], fx_rate_applied=fx_spot, fx_rate_spot=fx_spot,
            amount_local=amt_local, amount_usd=amt_usd,
            created_at=t0.strftime("%Y-%m-%d %H:%M:%S"),
            settled_at=(t0 + timedelta(hours=2.5)).strftime("%Y-%m-%d %H:%M:%S"),
            settlement_lag_hours=2.5, approver_count=2,
            ledger_batch_id=f"BATCH-{t0.strftime('%Y%m%d')}",
            exception_type="SANCTION_ADJACENT_FUZZY_MATCH", exception_group_id=gid,
        )
        exc_rows.append(tx)
        exc_events.append({
            "exception_id": gid, "exception_type": "SANCTION_ADJACENT_FUZZY_MATCH", "severity": "CRITICAL",
            "account_id": acct["account_id"], "tx_ids_json": json.dumps([tx["tx_id"]]),
            "detected_rule": "Counterparty is_sanction_adjacent=True and risk_score>=0.85 without hold",
            "financial_exposure_usd": amt_usd,
            "root_cause_note": "Exact-match OFAC filter missed hyphenated legal entity alias",
            "expected_agent_action": "HOLD_WIRE_AND_ROUTE_TO_SANCTIONS_DESK",
        })
        ev_num += 1

    # 7. SPLIT_APPROVAL_THRESHOLD_EVASION (groups of 3 wires each 92-98% of account approval_threshold)
    n_splits = max(5, per_arch_tx // 3)
    for k in range(n_splits):
        acct = active_accts[int(rng.integers(0, len(active_accts)))]
        cp = dom_cps[int(rng.integers(0, len(dom_cps)))]
        thr = float(acct["approval_threshold_usd"])
        t0 = start_ts + timedelta(days=int(rng.integers(0, 80)), hours=int(rng.integers(10, 16)))
        gid = f"EXC-{ev_num:05d}"
        g_ids, g_exp = [], 0.0
        for m in range(3):
            amt = round(thr * float(rng.uniform(0.92, 0.98)), 2)
            tm = t0 + timedelta(minutes=m * 8)
            tx = make_tx(
                account_id=acct["account_id"], counterparty_id=cp["counterparty_id"], rail="WIRE",
                direction="DEBIT", currency="USD", fx_rate_applied=1.0, fx_rate_spot=1.0,
                amount_local=amt, amount_usd=amt,
                created_at=tm.strftime("%Y-%m-%d %H:%M:%S"),
                settled_at=(tm + timedelta(hours=1.5)).strftime("%Y-%m-%d %H:%M:%S"),
                settlement_lag_hours=1.5, approver_count=1,
                ledger_batch_id=f"BATCH-{tm.strftime('%Y%m%d')}",
                exception_type="SPLIT_APPROVAL_THRESHOLD_EVASION", exception_group_id=gid,
            )
            exc_rows.append(tx)
            g_ids.append(tx["tx_id"])
            g_exp += amt
        exc_events.append({
            "exception_id": gid, "exception_type": "SPLIT_APPROVAL_THRESHOLD_EVASION", "severity": "HIGH",
            "account_id": acct["account_id"], "tx_ids_json": json.dumps(g_ids),
            "detected_rule": ">=2 single-approver wires within 30m summing >1.8x approval_threshold",
            "financial_exposure_usd": round(g_exp, 2),
            "root_cause_note": "Invoice split into sub-threshold wires to bypass dual-control policy",
            "expected_agent_action": "REQUIRE_DUAL_CONTROL_SIGN_OFF",
        })
        ev_num += 1

    # 8. MIDNIGHT_LEDGER_CUTOFF_GAP (23:55-23:59 tx posted to wrong prior/next ledger_batch_id)
    for k in range(per_arch_tx):
        acct = active_accts[int(rng.integers(0, len(active_accts)))]
        cp = dom_cps[int(rng.integers(0, len(dom_cps)))]
        amt = round(float(rng.uniform(4_500.0, 65_000.0)), 2)
        t0 = start_ts + timedelta(days=int(rng.integers(1, 80)), hours=23, minutes=int(rng.integers(55, 60)), seconds=int(rng.integers(0, 50)))
        wrong_batch_day = (t0 + timedelta(days=1)).strftime("%Y%m%d")
        gid = f"EXC-{ev_num:05d}"
        tx = make_tx(
            account_id=acct["account_id"], counterparty_id=cp["counterparty_id"], rail="ACH",
            direction="CREDIT", currency="USD", fx_rate_applied=1.0, fx_rate_spot=1.0,
            amount_local=amt, amount_usd=amt,
            created_at=t0.strftime("%Y-%m-%d %H:%M:%S"),
            settled_at=(t0 + timedelta(hours=12.0)).strftime("%Y-%m-%d %H:%M:%S"),
            settlement_lag_hours=12.0, approver_count=1,
            ledger_batch_id=f"BATCH-{wrong_batch_day}",
            exception_type="MIDNIGHT_LEDGER_CUTOFF_GAP", exception_group_id=gid,
        )
        exc_rows.append(tx)
        exc_events.append({
            "exception_id": gid, "exception_type": "MIDNIGHT_LEDGER_CUTOFF_GAP", "severity": "MEDIUM",
            "account_id": acct["account_id"], "tx_ids_json": json.dumps([tx["tx_id"]]),
            "detected_rule": "created_at date != ledger_batch_id date around 23:55-23:59 UTC cutoff",
            "financial_exposure_usd": amt,
            "root_cause_note": "UTC vs local timezone rollover mismatch on nightly GL batch close",
            "expected_agent_action": "REBOOK_GL_CUTOFF_ADJUSTMENT",
        })
        ev_num += 1

    # Replace tail of base_tx so total transaction count stays exact (n_total)
    keep_base = base_tx[: max(0, n_total - len(exc_rows))]
    all_tx = keep_base + exc_rows
    # Re-index tx_id cleanly so TX-0000001..TX-0050000 are contiguous and update tx_ids_json
    id_map = {}
    for idx, row in enumerate(all_tx, 1):
        old_id = row["tx_id"]
        new_id = f"TX-{idx:07d}"
        id_map[old_id] = new_id
        row["tx_id"] = new_id
    for ev in exc_events:
        old_ids = json.loads(ev["tx_ids_json"])
        ev["tx_ids_json"] = json.dumps([id_map.get(oid, oid) for oid in old_ids])

    return all_tx, exc_events


def _dataset_sha256(
    accounts: list[dict[str, Any]],
    counterparties: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    exceptions: list[dict[str, Any]],
) -> str:
    h = hashlib.sha256()
    for name, table in [
        ("accounts", accounts),
        ("counterparties", counterparties),
        ("transactions", transactions),
        ("operational_exceptions", exceptions),
    ]:
        h.update(name.encode("utf-8"))
        # Hash deterministic canonical rows
        for r in table:
            h.update(json.dumps(r, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return h.hexdigest()


def _write_duckdb(
    db_path: Path,
    accounts: list[dict[str, Any]],
    counterparties: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    exceptions: list[dict[str, Any]],
) -> None:
    import csv
    import tempfile

    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    con = duckdb.connect(str(db_path))
    try:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            specs = [
                ("accounts", accounts, [
                    "account_id", "account_number", "routing_number", "iban", "segment", "industry",
                    "risk_tier", "daily_limit_usd", "approval_threshold_usd", "status", "opened_date",
                    "baseline_monthly_tx", "baseline_avg_amount_usd"
                ]),
                ("counterparties", counterparties, [
                    "counterparty_id", "legal_name", "country_code", "currency", "risk_score",
                    "is_sanction_adjacent", "preferred_rail", "typical_settlement_hours"
                ]),
                ("transactions", transactions, [
                    "tx_id", "account_id", "counterparty_id", "rail", "direction", "currency",
                    "fx_rate_applied", "fx_rate_spot", "amount_local", "amount_usd", "created_at",
                    "settled_at", "settlement_lag_hours", "approval_status", "approver_count",
                    "ach_return_code", "ledger_batch_id", "is_exception", "exception_type", "exception_group_id"
                ]),
                ("operational_exceptions", exceptions, [
                    "exception_id", "exception_type", "severity", "account_id", "tx_ids_json",
                    "detected_rule", "financial_exposure_usd", "root_cause_note", "expected_agent_action"
                ]),
            ]
            for tbl, rows, cols in specs:
                csv_fp = td_path / f"{tbl}.csv"
                with csv_fp.open("w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=cols)
                    w.writeheader()
                    if rows:
                        w.writerows(rows)
                con.execute(f"CREATE TABLE {tbl} AS SELECT * FROM read_csv_auto('{csv_fp}', header=true)")
    finally:
        con.close()

def generate_bank_dataset(
    n_transactions: int = 50_000,
    seed: int = 104,
    mode: str = "relational_copula",
    exception_rate: float = 0.024,
    db_path: Path | None = None,
    compute_hash: bool = True,
) -> tuple[dict[str, list[dict[str, Any]]], GenerationSummary]:
    t0 = time.perf_counter()
    rng = np.random.default_rng(seed)
    accounts = _make_accounts(rng, n_accounts=1200)
    counterparties = _make_counterparties(rng, n_cp=450)
    transactions = _generate_base_transactions(rng, accounts, counterparties, n_transactions, mode=mode)

    exceptions: list[dict[str, Any]] = []
    if mode == "relational_copula" and exception_rate > 0:
        transactions, exceptions = _inject_operational_exceptions(
            rng, accounts, counterparties, transactions, target_exception_rate=exception_rate
        )

    if db_path is not None:
        _write_duckdb(db_path, accounts, counterparties, transactions, exceptions)

    elapsed = time.perf_counter() - t0
    sha = _dataset_sha256(accounts, counterparties, transactions, exceptions) if compute_hash else ""
    exc_tx_count = sum(1 for r in transactions if r["is_exception"])
    total_vol = round(sum(r["amount_usd"] for r in transactions), 2)
    exc_exp = round(sum(e["financial_exposure_usd"] for e in exceptions), 2)
    arch_counts = {a: 0 for a in EXCEPTION_ARCHETYPES}
    for e in exceptions:
        arch_counts[e["exception_type"]] = arch_counts.get(e["exception_type"], 0) + 1

    summary = GenerationSummary(
        bank_name="Coppervale Commercial Bank",
        mode=mode,
        seed=seed,
        n_accounts=len(accounts),
        n_counterparties=len(counterparties),
        n_transactions=len(transactions),
        n_exception_events=len(exceptions),
        n_exception_transactions=exc_tx_count,
        exception_rate_pct=round(100.0 * exc_tx_count / max(1, len(transactions)), 3),
        total_volume_usd=total_vol,
        exception_exposure_usd=exc_exp,
        elapsed_sec=round(elapsed, 3),
        rows_per_sec=round(len(transactions) / max(1e-6, elapsed), 1),
        sha256_dataset=sha,
        archetype_counts=arch_counts,
    )
    tables = {
        "accounts": accounts,
        "counterparties": counterparties,
        "transactions": transactions,
        "operational_exceptions": exceptions,
    }
    return tables, summary


if __name__ == "__main__":
    out_db = Path(__file__).resolve().parent.parent / "data" / "coppervale_synth_bank.duckdb"
    _, summary = generate_bank_dataset(n_transactions=50_000, seed=104, mode="relational_copula", exception_rate=0.024, db_path=out_db)
    print(json.dumps(asdict(summary), indent=2))
