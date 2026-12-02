"""Generate the fictional Halcyon Cloud B2B SaaS warehouse (DuckDB).

Everything here is synthetic. The data deliberately contains the traps that real
revenue warehouses have: trial lines carry a list price, upgrades open a new line
while the old one stays on the books until its end date, internal and sandbox
accounts look like customers, billing_status lags reality, and credit notes are
stored as positive amounts.
"""
import datetime as dt
import random
import sys
from pathlib import Path

import duckdb

SEED = 27
AS_OF = dt.date(2026, 9, 30)          # the data ends here: "this quarter" is Q3 2026
START = dt.date(2025, 1, 1)
SEGMENTS = {"Enterprise": (4200, 16000, 70), "Mid-Market": (900, 3800, 160), "SMB": (120, 700, 290)}
REGIONS = ["North America", "EMEA", "APAC", "LATAM"]
REGION_W = [0.46, 0.30, 0.16, 0.08]
PLANS = {"Enterprise": "Scale", "Mid-Market": "Growth", "SMB": "Starter"}
WORDS_A = ["Arbor", "Bluefin", "Cinder", "Delta", "Ember", "Fjord", "Granite", "Harbor", "Iris", "Juniper",
           "Keystone", "Lumen", "Maple", "Nimbus", "Orchid", "Pioneer", "Quarry", "Ridge", "Summit", "Tundra",
           "Umber", "Vale", "Willow", "Yarrow", "Zephyr", "Copper", "Meadow", "Beacon", "Cobalt", "Falcon"]
WORDS_B = ["Logistics", "Health", "Foods", "Analytics", "Robotics", "Energy", "Retail", "Labs", "Freight",
           "Studios", "Capital", "Systems", "Media", "Dental", "Outdoors", "Biotech", "Mobility", "Works"]


def month_starts(a, b):
    d = dt.date(a.year, a.month, 1)
    while d <= b:
        yield d
        d = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def main(path="halcyon.duckdb"):
    rnd = random.Random(SEED)
    accounts, lines, invoices, tickets = [], [], [], []
    names = set()
    aid = 1000

    def new_name():
        while True:
            n = f"{rnd.choice(WORDS_A)} {rnd.choice(WORDS_B)}"
            if n not in names:
                names.add(n)
                return n

    def add_line(acc, mrr, start, end, trial, reason):
        lines.append(dict(subscription_line_id=len(lines) + 1, account_id=acc, plan=None, mrr_usd=round(mrr, 2),
                          is_trial=trial, valid_from=start, valid_to=end, change_reason=reason))
        return lines[-1]

    for seg, (lo, hi, n) in SEGMENTS.items():
        for _ in range(n):
            aid += 1
            region = rnd.choices(REGIONS, REGION_W)[0]
            created = START + dt.timedelta(days=rnd.randint(0, 560))
            if created > AS_OF - dt.timedelta(days=10):
                created = AS_OF - dt.timedelta(days=rnd.randint(10, 60))
            status = "active"
            # 1) a trial line at the list price (is_trial = true)
            trial_days = rnd.choice([14, 21, 30])
            t_end = created + dt.timedelta(days=trial_days)
            mrr = round(rnd.uniform(lo, hi) / 10) * 10
            add_line(aid, mrr, created, t_end, True, "trial")
            if rnd.random() < 0.10 or t_end > AS_OF:   # never converted / still trialing
                status = "trial" if t_end > AS_OF - dt.timedelta(days=30) else "canceled"
                accounts.append(dict(account_id=aid, account_name=new_name(), segment=seg, region=region,
                                     account_type="customer", billing_status=status, created_at=created))
                continue
            # 2) paid life: expansions / contractions / churn, evaluated monthly
            cur_start, cur_mrr, reason = t_end, mrr, "new"
            d = t_end
            churned = None
            churn_p = {"Enterprise": 0.010, "Mid-Market": 0.020, "SMB": 0.034}[seg]
            while True:
                d = d + dt.timedelta(days=rnd.randint(25, 70))
                if d > AS_OF:
                    break
                r = rnd.random()
                in_q3 = d >= dt.date(2026, 7, 1)
                if r < churn_p * (1.6 if in_q3 and seg == "SMB" else 1.0):
                    churned = d
                    break
                if r < churn_p + 0.10:      # expansion: a NEW line opens; the old one ends the same day
                    add_line(aid, cur_mrr, cur_start, d, False, reason)
                    cur_start, cur_mrr, reason = d, round(cur_mrr * rnd.uniform(1.12, 1.45) / 10) * 10, "expansion"
                elif r < churn_p + 0.13:    # contraction
                    add_line(aid, cur_mrr, cur_start, d, False, reason)
                    cur_start, cur_mrr, reason = d, round(cur_mrr * rnd.uniform(0.62, 0.88) / 10) * 10, "contraction"
            if churned:
                add_line(aid, cur_mrr, cur_start, churned, False, reason)
                # billing_status lags: some churned accounts sit in collections as past_due
                status = "past_due" if rnd.random() < 0.35 else "canceled"
            else:
                last = add_line(aid, cur_mrr, cur_start, None, False, reason)
                if reason == "expansion" and rnd.random() < 0.55:
                    # mid-quarter upgrade booked by sales: the old line keeps its contracted end date
                    prev = lines[-2] if len(lines) > 1 and lines[-2]["account_id"] == aid else None
                    if prev and prev["valid_to"] and prev["valid_to"] >= dt.date(2026, 7, 1):
                        prev["valid_to"] = min(AS_OF + dt.timedelta(days=rnd.randint(60, 200)),
                                               dt.date(2027, 3, 31))
                        prev["change_reason"] = prev["change_reason"]
                        prev["_overlap"] = True
                status = "past_due" if rnd.random() < 0.04 else "active"
            accounts.append(dict(account_id=aid, account_name=new_name(), segment=seg, region=region,
                                 account_type="customer", billing_status=status, created_at=created))

    # internal and sandbox accounts that look exactly like customers
    for nm, typ, seg, reg, mrr in [("Halcyon Sales Demo", "internal", "Enterprise", "North America", 14800),
                                   ("Halcyon Partner Sandbox", "sandbox", "Enterprise", "EMEA", 12600),
                                   ("QA Load Org 03", "sandbox", "Enterprise", "North America", 15900),
                                   ("Halcyon Support Training", "internal", "Mid-Market", "APAC", 3400),
                                   ("Staging Billing Org", "sandbox", "Mid-Market", "North America", 2900),
                                   ("Halcyon Marketing Workspace", "internal", "SMB", "EMEA", 650)]:
        aid += 1
        accounts.append(dict(account_id=aid, account_name=nm, segment=seg, region=reg, account_type=typ,
                             billing_status="active", created_at=dt.date(2025, 2, 3)))
        add_line(aid, mrr, dt.date(2025, 2, 3), None, False, "new")

    # assign plans
    seg_of = {a["account_id"]: a["segment"] for a in accounts}
    for ln in lines:
        ln["plan"] = PLANS[seg_of[ln["account_id"]]] + (" Trial" if ln["is_trial"] else "")

    # invoices: one per paid line per month, plus credit notes, refunds and voids
    inv = 0
    for ln in lines:
        if ln["is_trial"] or ln.get("_overlap"):
            # trials are not invoiced; the overlapping old line stopped billing at the upgrade
            if ln.get("_overlap"):
                pass
            continue
        end = min(ln["valid_to"] or AS_OF, AS_OF)
        for m in month_starts(ln["valid_from"], end):
            day = m if m >= ln["valid_from"] else ln["valid_from"]
            if day > end:
                continue
            inv += 1
            st = "void" if rnd.random() < 0.012 else ("open" if m >= dt.date(2026, 9, 1) and rnd.random() < 0.3 else "paid")
            invoices.append(dict(invoice_id=f"INV-{inv:06d}", account_id=ln["account_id"], invoice_date=day,
                                 doc_type="invoice", amount_usd=ln["mrr_usd"], status=st))
            if rnd.random() < 0.045:
                inv += 1
                invoices.append(dict(invoice_id=f"CN-{inv:06d}", account_id=ln["account_id"],
                                     invoice_date=day + dt.timedelta(days=rnd.randint(3, 20)), doc_type="credit_note",
                                     amount_usd=round(ln["mrr_usd"] * rnd.choice([0.1, 0.25, 0.5, 1.0]), 2), status="paid"))
            elif rnd.random() < 0.012:
                inv += 1
                invoices.append(dict(invoice_id=f"RF-{inv:06d}", account_id=ln["account_id"],
                                     invoice_date=day + dt.timedelta(days=rnd.randint(5, 25)), doc_type="refund",
                                     amount_usd=ln["mrr_usd"], status="paid"))
    # the overlapping old lines billed until the upgrade date (already covered above as a separate period)
    for ln in lines:
        if ln.get("_overlap"):
            for m in month_starts(ln["valid_from"], dt.date(2026, 6, 30)):
                inv += 1
                invoices.append(dict(invoice_id=f"INV-{inv:06d}", account_id=ln["account_id"],
                                     invoice_date=max(m, ln["valid_from"]), doc_type="invoice",
                                     amount_usd=ln["mrr_usd"], status="paid"))
    invoices = [i for i in invoices if i["invoice_date"] <= AS_OF]

    # support tickets (context, not revenue)
    tid = 0
    for a in accounts:
        k = {"Enterprise": 9, "Mid-Market": 5, "SMB": 2}[a["segment"]]
        for _ in range(rnd.randint(0, k)):
            tid += 1
            tickets.append(dict(ticket_id=f"T-{tid:05d}", account_id=a["account_id"],
                                opened_at=a["created_at"] + dt.timedelta(days=rnd.randint(1, 400)),
                                priority=rnd.choice(["low", "normal", "normal", "high", "urgent"]),
                                category=rnd.choice(["billing", "sso", "api", "data export", "performance"])))
    tickets = [t for t in tickets if t["opened_at"] <= AS_OF]

    Path(path).unlink(missing_ok=True)
    con = duckdb.connect(path)
    con.execute("""CREATE TABLE accounts (account_id INTEGER PRIMARY KEY, account_name VARCHAR, segment VARCHAR,
                   region VARCHAR, account_type VARCHAR, billing_status VARCHAR, created_at DATE)""")
    con.execute("""CREATE TABLE subscription_lines (subscription_line_id INTEGER PRIMARY KEY, account_id INTEGER,
                   plan VARCHAR, mrr_usd DECIMAL(12,2), is_trial BOOLEAN, valid_from DATE, valid_to DATE,
                   change_reason VARCHAR)""")
    con.execute("""CREATE TABLE invoices (invoice_id VARCHAR PRIMARY KEY, account_id INTEGER, invoice_date DATE,
                   doc_type VARCHAR, amount_usd DECIMAL(12,2), status VARCHAR)""")
    con.execute("""CREATE TABLE support_tickets (ticket_id VARCHAR PRIMARY KEY, account_id INTEGER, opened_at DATE,
                   priority VARCHAR, category VARCHAR)""")
    con.executemany("INSERT INTO accounts VALUES (?,?,?,?,?,?,?)",
                    [tuple(a[k] for k in ["account_id", "account_name", "segment", "region", "account_type",
                                          "billing_status", "created_at"]) for a in accounts])
    con.executemany("INSERT INTO subscription_lines VALUES (?,?,?,?,?,?,?,?)",
                    [tuple(l[k] for k in ["subscription_line_id", "account_id", "plan", "mrr_usd", "is_trial",
                                          "valid_from", "valid_to", "change_reason"]) for l in lines])
    con.executemany("INSERT INTO invoices VALUES (?,?,?,?,?,?)",
                    [tuple(i[k] for k in ["invoice_id", "account_id", "invoice_date", "doc_type", "amount_usd",
                                          "status"]) for i in invoices])
    con.executemany("INSERT INTO support_tickets VALUES (?,?,?,?,?)",
                    [tuple(t[k] for k in ["ticket_id", "account_id", "opened_at", "priority", "category"])
                     for t in tickets])
    for t in ["accounts", "subscription_lines", "invoices", "support_tickets"]:
        print(f"{t:<20} {con.execute(f'SELECT count(*) FROM {t}').fetchone()[0]:>6} rows")
    con.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "halcyon.duckdb")
