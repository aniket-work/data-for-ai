"""Build warehouse.duckdb for Alderbrook Industrial Supply (fictional B2B MRO distributor).

Five normalized tables with SQL COMMENT ON TABLE / COLUMN metadata, the kind of descriptions a
Text-to-SQL agent is usually given. The data is synthetic and deterministic (no randomness).

Usage: python setup_data.py
"""
import os
import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "warehouse.duckdb")
if os.path.exists(DB):
    os.remove(DB)
con = duckdb.connect(DB)

con.execute("""
CREATE TABLE accounts (
  account_id INTEGER PRIMARY KEY, account_name VARCHAR, account_type VARCHAR,
  is_internal BOOLEAN, is_strategic BOOLEAN, region VARCHAR, industry VARCHAR);
CREATE TABLE subscriptions (
  subscription_id INTEGER PRIMARY KEY, account_id INTEGER, plan_name VARCHAR,
  status VARCHAR, start_date DATE, end_date DATE, monthly_fee DECIMAL(12,2));
CREATE TABLE invoices (
  invoice_id INTEGER PRIMARY KEY, account_id INTEGER, subscription_id INTEGER,
  invoice_date DATE, amount DECIMAL(12,2), status VARCHAR);
CREATE TABLE credit_memos (
  credit_memo_id INTEGER PRIMARY KEY, invoice_id INTEGER, account_id INTEGER,
  credit_date DATE, amount DECIMAL(12,2), status VARCHAR, reason VARCHAR);
CREATE TABLE corporate_hierarchy (
  account_id INTEGER PRIMARY KEY, parent_account_id INTEGER, ownership_pct DECIMAL(5,2), relationship VARCHAR);
""")

accounts = [
    (1, "Northstar Holding", "holding", False, True, "National", "Holding company"),
    (2, "Northstar Mining", "operating", False, False, "West", "Mining"),
    (3, "Northstar Logistics", "operating", False, False, "West", "Logistics"),
    (4, "Northstar Energy Services", "operating", False, False, "West", "Energy services"),
    (5, "Bluewater Fabrication", "operating", False, False, "East", "Manufacturing"),
    (6, "Bluewater Marine Parts", "operating", False, False, "East", "Marine"),
    (7, "Redfern Foods", "operating", False, False, "Central", "Food processing"),
    (8, "Harbor & Pine Contractors", "operating", False, False, "Central", "Construction"),
    (9, "Alderbrook Sandbox Test Co", "test", True, False, "National", "Internal test"),
    (10, "Alderbrook Internal Training Lab", "internal", True, False, "National", "Internal training"),
    (11, "Sable Ridge Utilities", "operating", False, False, "East", "Utilities"),
    (12, "Copperline Rail Maintenance", "operating", False, True, "West", "Rail"),
]
con.executemany("INSERT INTO accounts VALUES (?,?,?,?,?,?,?)", accounts)

hierarchy = [
    (1, None, None, "group parent"),
    (2, 1, 100.0, "wholly owned subsidiary"),
    (3, 1, 100.0, "wholly owned subsidiary"),
    (4, 2, 80.0, "majority owned subsidiary"),
    (5, None, None, "independent"),
    (6, 5, 100.0, "wholly owned subsidiary"),
    (7, None, None, "independent"),
    (8, None, None, "independent"),
    (9, None, None, "internal"),
    (10, None, None, "internal"),
    (11, None, None, "independent"),
    (12, None, None, "independent"),
]
con.executemany("INSERT INTO corporate_hierarchy VALUES (?,?,?,?)", hierarchy)

# (account, plan, status, start, end, monthly fee)
subs = [
    (2, "Vending Standard", "active", "2025-03-01", None, 1200),
    (3, "Managed Inventory Pro", "cancelled", "2025-01-15", "2026-11-10", 2500),   # in grace on 2026-11-30
    (4, "Vending Standard", "cancelled", "2025-06-01", "2026-09-15", 900),        # grace over
    (4, "Managed Inventory Pro", "active", "2026-04-01", None, 1800),
    (5, "Parts Hub Basic", "active", "2025-02-01", None, 600),
    (6, "Vending Standard", "cancelled", "2025-05-01", "2026-08-01", 1100),      # grace over
    (7, "Managed Inventory Pro", "active", "2025-07-01", None, 2200),
    (8, "Parts Hub Basic", "cancelled", "2025-09-01", "2026-11-25", 450),        # in grace on 2026-11-30
    (1, "Managed Inventory Pro", "active", "2026-01-01", None, 3000),
    (11, "Vending Standard", "active", "2025-10-01", None, 1000),
    (12, "Managed Inventory Pro", "active", "2025-04-01", None, 2700),
    (9, "Vending Standard", "active", "2026-01-01", None, 5000),
    (10, "Vending Standard", "active", "2026-01-01", None, 3000),
    (2, "Vending Standard", "expired", "2024-01-01", "2025-02-28", 1000),
    (7, "Parts Hub Basic", "expired", "2024-03-01", "2025-06-30", 400),
    (11, "Parts Hub Basic", "cancelled", "2025-01-01", "2026-10-05", 500),       # grace over
]
subs = [(i + 1,) + s for i, s in enumerate(subs)]
con.executemany("INSERT INTO subscriptions VALUES (?,?,?,?,?,?,?)", subs)
sub_of = {}
for s in subs:
    sub_of.setdefault(s[1], []).append(s[0])

# November 2026 invoices: (account, amount, status)
nov = [
    (1, 18000, "posted"), (1, 12000, "posted"),
    (2, 42000, "posted"), (2, 38500, "posted"), (2, 15000, "posted"),
    (3, 31000, "posted"), (3, 27500, "posted"),
    (4, 22000, "posted"), (4, 19500, "posted"), (4, 8000, "void"),
    (5, 26000, "posted"), (5, 14000, "posted"),
    (6, 17500, "posted"), (6, 9000, "draft"),
    (7, 33000, "posted"), (7, 21000, "posted"), (7, 11000, "posted"),
    (8, 16000, "posted"), (8, 12500, "posted"),
    (11, 24000, "posted"), (11, 13000, "posted"),
    (12, 36000, "posted"), (12, 29000, "posted"), (12, 6000, "void"),
    (9, 55000, "posted"), (9, 48000, "posted"),
    (10, 20000, "posted"),
]
# October and December invoices (outside the reporting month)
other = [(2, "2026-10-14", 30000, "posted"), (3, "2026-10-20", 25000, "posted"), (7, "2026-10-09", 28000, "posted"),
         (5, "2026-12-03", 21000, "posted"), (12, "2026-12-05", 26000, "posted"), (1, "2026-10-02", 15000, "posted")]
invoices = []
days = [3, 6, 9, 12, 14, 17, 19, 21, 24, 26, 28]
for k, (a, amt, st) in enumerate(nov):
    invoices.append((a, sub_of[a][0], f"2026-11-{days[k % len(days)]:02d}", amt, st))
invoices += [(a, sub_of[a][0], d, amt, st) for a, d, amt, st in other]
invoices = [(i + 1,) + r for i, r in enumerate(invoices)]
con.executemany("INSERT INTO invoices VALUES (?,?,?,?,?,?)", invoices)

# credit memos against November invoices: (invoice_id, amount, status, reason)
inv_by = {}
for r in invoices:
    inv_by.setdefault(r[1], []).append(r)
def inv(acct, n):  # n-th November invoice of account
    return [r for r in inv_by[acct] if r[3].startswith("2026-11")][n][0]

memos = [
    (inv(2, 0), 2, 5000, "posted", "damaged goods"),
    (inv(2, 0), 2, 2500, "posted", "pricing adjustment"),
    (inv(2, 0), 2, 1500, "posted", "short shipment"),
    (inv(3, 0), 3, 4000, "posted", "returned stock"),
    (inv(3, 0), 3, 1000, "void", "duplicate claim"),
    (inv(7, 0), 7, 3000, "posted", "returned stock"),
    (inv(7, 0), 7, 2000, "posted", "pricing adjustment"),
    (inv(12, 1), 12, 6000, "posted", "damaged goods"),
    (inv(5, 0), 5, 1500, "posted", "short shipment"),
    (inv(9, 0), 9, 9000, "posted", "sandbox test refund"),
]
memos = [(i + 1, m[0], m[1], "2026-11-27", m[2], m[3], m[4]) for i, m in enumerate(memos)]
con.executemany("INSERT INTO credit_memos VALUES (?,?,?,?,?,?,?)", memos)

comments = {
 "accounts": ("Customer accounts of Alderbrook Industrial Supply.", {
    "account_id": "Unique account identifier.", "account_name": "Legal name of the account.",
    "account_type": "holding, operating, test or internal.", "is_internal": "True for internal, test and sandbox accounts that are not real customers.",
    "is_strategic": "True when the account is a strategic account.", "region": "Sales region.", "industry": "Industry of the account."}),
 "subscriptions": ("Supply program subscriptions (vending, managed inventory, parts hub).", {
    "subscription_id": "Unique subscription identifier.", "account_id": "Account that owns the subscription.",
    "plan_name": "Subscription plan.", "status": "active, cancelled or expired.", "start_date": "Start date.",
    "end_date": "Cancellation or expiry date, null while active.", "monthly_fee": "Monthly subscription fee."}),
 "invoices": ("Invoices issued to accounts.", {
    "invoice_id": "Unique invoice identifier.", "account_id": "Account billed.", "subscription_id": "Subscription billed.",
    "invoice_date": "Date the invoice was issued.", "amount": "Invoice amount before credits, in USD.",
    "status": "posted, draft or void."}),
 "credit_memos": ("Credit memos issued against invoices (refunds, returns, pricing adjustments).", {
    "credit_memo_id": "Unique credit memo identifier.", "invoice_id": "Invoice the credit memo refers to.",
    "account_id": "Account credited.", "credit_date": "Date of the credit memo.", "amount": "Credit amount in USD.",
    "status": "posted or void.", "reason": "Why the credit was issued."}),
 "corporate_hierarchy": ("Parent company of each account, for corporate groups.", {
    "account_id": "Account.", "parent_account_id": "Direct parent account, null if none.",
    "ownership_pct": "Share of the account owned by its parent.", "relationship": "Type of relationship to the parent."}),
}
for t, (tc, cols) in comments.items():
    con.execute(f"COMMENT ON TABLE {t} IS '{tc}'")
    for c, txt in cols.items():
        con.execute(f"COMMENT ON COLUMN {t}.{c} IS '{txt}'")

for t in comments:
    print(f"{t:20s} {con.execute(f'SELECT count(*) FROM {t}').fetchone()[0]:>4d} rows")
print("warehouse.duckdb ready")
con.close()
