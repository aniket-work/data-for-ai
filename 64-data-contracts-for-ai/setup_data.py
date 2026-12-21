"""Build the Harborline Payments demo database and the eight incident batches (fictional fintech, synthetic data).

  python setup_data.py

Creates harborline.db (baseline transactions, feature store, dead-letter quarantine table) and writes the versioned
contracts to contracts/. Each incident batch is derived deterministically from the clean baseline batch.
"""
from __future__ import annotations
import json
import random
import sqlite3

from contracts import DB_PATH, build_contracts, init_db

CATEGORIES = ["grocery", "fuel", "restaurant", "electronics", "travel", "pharmacy"]
CHANNELS = ["card_present", "ecommerce", "mobile_wallet"]
TIERS = ["standard", "silver", "gold", "platinum"]
N_ROWS = 200
STORY_INDEX = 7          # the $150.00 purchase from the opening story


def baseline_rows(seed: int = 64) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for i in range(N_ROWS):
        amount = round(rng.uniform(8.0, 140.0), 2)
        if i == STORY_INDEX:
            amount = 150.00
        minute = 20 + (i * 35) // N_ROWS          # events between 14:20 and 14:55
        rows.append({
            "txn_id": f"TX-{100001 + i}",
            "event_ts": f"2026-12-18T14:{minute:02d}:{(i * 17) % 60:02d}",
            "customer_id": f"CU-{rng.randint(1000, 1999)}",
            "merchant_id": f"ME-{rng.randint(100, 399)}",
            "amount_usd": amount,
            "merchant_category": CATEGORIES[i % len(CATEGORIES)] if i % 25 else "grocery",
            "channel": CHANNELS[rng.randrange(3)],
            "risk_score": round(rng.uniform(0.02, 0.80), 2),
        })
    for j in (23, 91, 150):                         # a few genuinely risky transactions
        rows[j]["risk_score"] = round(rng.uniform(0.91, 0.98), 2)
    return rows


def build_all() -> dict:
    build_contracts()
    init_db(reset=True)
    rows = baseline_rows()
    c = sqlite3.connect(DB_PATH)
    c.execute("DROP TABLE IF EXISTS baseline_transactions")
    c.execute("""CREATE TABLE baseline_transactions (txn_id TEXT PRIMARY KEY, event_ts TEXT, customer_id TEXT,
                 merchant_id TEXT, amount_usd REAL, merchant_category TEXT, channel TEXT, risk_score REAL)""")
    c.executemany("INSERT INTO baseline_transactions VALUES (:txn_id,:event_ts,:customer_id,:merchant_id,:amount_usd,"
                  ":merchant_category,:channel,:risk_score)", rows)
    c.commit()
    counts = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("baseline_transactions", "feature_store", "quarantine_rows")}
    c.close()
    return counts


if __name__ == "__main__":
    counts = build_all()
    print("Built harborline.db (Harborline Payments, fictional fintech, synthetic data)")
    for t, n in counts.items():
        print(f"  {t:<22} {n:>4} rows")
    print("Contracts written: contracts/transactions_v1.0.json, v1.1.json, v2.0.json (+ CI proposals)")
