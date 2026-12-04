#!/usr/bin/env python3
"""Foundation zone: freshness, quality and reliability checks on both sources. Semantics cannot fix a broken source."""
import os, sys, json, datetime as dt
import duckdb, httpx, yaml
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from common import FINANCE_DB, OMS_URL, OKF_DIR, NOW

def card(path):
    t = open(os.path.join(OKF_DIR, path)).read(); return yaml.safe_load(t.split("---")[1])

def run():
    out = []
    con = duckdb.connect(FINANCE_DB, read_only=True)
    loaded = con.execute("SELECT max(loaded_at) FROM ledger.load_audit").fetchone()[0].replace(tzinfo=dt.timezone.utc)
    stale_after = dt.datetime.fromisoformat(card("datasets/finance-invoices.md")["stale_after"].replace("Z", "+00:00"))
    out.append(dict(source="finance-ledger", check="freshness", status="PASS" if NOW < stale_after else "FAIL",
                    detail=f"last load {loaded:%Y-%m-%d %H:%M} UTC, stale after {stale_after:%Y-%m-%d %H:%M} UTC (OKF stale_after)"))
    bad = con.execute("SELECT count(*) FROM ledger.invoices WHERE abs(revenue - (product_amount + freight_amount + tax_amount)) > 0.01").fetchone()[0]
    out.append(dict(source="finance-ledger", check="arithmetic", status="PASS" if bad == 0 else "FAIL", detail=f"{bad} invoices where gross total != goods + freight + tax"))
    orphans = con.execute("SELECT count(*) FROM ledger.credit_memos m LEFT JOIN ledger.invoices i USING (invoice_id) WHERE i.invoice_id IS NULL").fetchone()[0]
    out.append(dict(source="finance-ledger", check="referential", status="PASS" if orphans == 0 else "FAIL", detail=f"{orphans} credit memos without an invoice"))
    h = httpx.get(f"{OMS_URL}/health", timeout=5).json()
    lag = (NOW - dt.datetime.fromisoformat(h["last_event_at"]).replace(tzinfo=dt.timezone.utc)).total_seconds() / 60
    out.append(dict(source="order-management", check="freshness", status="PASS" if lag <= 5 else "FAIL", detail=f"API up, last event {lag:.0f} min ago (limit 5 min)"))
    delivered = {o["order_id"] for o in httpx.get(f"{OMS_URL}/orders", params={"status": "delivered"}, timeout=10).json()}
    rows = con.execute("SELECT order_id FROM ledger.invoices WHERE delivered_date IS NULL").fetchall()
    gap = sorted(r[0] for r in rows if r[0] in delivered)
    out.append(dict(source="cross-source", check="reconciliation", status="WARN" if gap else "PASS",
                    detail=f"{len(gap)} orders delivered in the order system but not yet confirmed in the ledger ({', '.join(gap)}); excluded from net revenue until confirmed"))
    con.close(); return out

if __name__ == "__main__":
    for r in run(): print(f"{r['status']:<5} {r['source']:<17} {r['check']:<15} {r['detail']}")
