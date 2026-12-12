"""Synthetic, reproducible payment data for Quaymark (fictional marketplace).
Writes four event streams plus two reference streams as JSON Lines into pipeline/connectors/testdata.
Planted reconciliation breaks: missing settlement, partial settlement, fee mismatch,
FX mismatch, delayed payout and duplicate capture. Refunds explain some short settlements."""
import json, random, datetime as dt, pathlib

R = random.Random(43)
OUT = pathlib.Path(__file__).resolve().parent.parent / "pipeline" / "connectors" / "testdata"
OUT.mkdir(parents=True, exist_ok=True)
T0 = dt.datetime(2026, 11, 2, 8, 0, 0)
def ts(t): return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")

PSPS = {"Stripe-like PSP A": None}
contracts = [
    {"psp": "NORTHPAY", "pctFee": 2.9, "fixedFee": 0.30, "updatedTime": ts(T0 - dt.timedelta(days=30))},
    {"psp": "BLUEGATE", "pctFee": 2.5, "fixedFee": 0.25, "updatedTime": ts(T0 - dt.timedelta(days=30))},
]
rates = {"USD": 1.0, "CAD": 0.7150, "EUR": 1.0820}
fx = [{"currency": c, "usdRate": r, "rateTime": ts(T0 - dt.timedelta(days=1))} for c, r in rates.items()]
merchants = ["M-01 Ashdown Ceramics", "M-02 Brightwater Outfitters", "M-03 Cinderpeak Audio",
             "M-04 Dovetail Toys", "M-05 Elmstead Pantry", "M-06 Foxglove Studio"]

orders, captures, settlements, refunds = [], [], [], []
plan = ["MATCHED"] * 330 + ["MISSING_SETTLEMENT"] * 9 + ["PARTIAL_SETTLEMENT"] * 7 + \
       ["FEE_MISMATCH"] * 8 + ["FX_MISMATCH"] * 6 + ["DELAYED_PAYOUT"] * 10 + \
       ["DUPLICATE_CAPTURE"] * 5 + ["REFUND_EXPLAINED"] * 12
R.shuffle(plan)
cap_no, set_no, ref_no = 50001, 70001, 90001
for i, kind in enumerate(plan):
    oid = f"QM-{10001 + i}"
    t = T0 + dt.timedelta(minutes=int(i * 25 + R.randint(0, 20)))
    cur = R.choices(["USD", "CAD", "EUR"], [6, 3, 2])[0]
    amt = round(R.uniform(18, 900), 2)
    psp = R.choice(["NORTHPAY", "BLUEGATE"])
    merch = R.choice(merchants)
    orders.append({"orderId": oid, "merchant": merch, "currency": cur, "amount": amt, "orderTime": ts(t)})
    k = next(c for c in contracts if c["psp"] == psp)
    fee = round(amt * k["pctFee"] / 100 + k["fixedFee"], 2)
    ncap = 2 if kind == "DUPLICATE_CAPTURE" else 1
    for n in range(ncap):
        ct = t + dt.timedelta(seconds=40 + n * 95)
        cid = f"CAP-{cap_no}"; cap_no += 1
        captures.append({"captureId": cid, "orderId": oid, "psp": psp, "currency": cur, "amount": amt,
                         "fee": fee, "captureTime": ts(ct)})
        if kind == "MISSING_SETTLEMENT":
            continue
        settle_amt, fee_ded, rate = amt, fee, rates[cur]
        delay_h = R.randint(20, 40)
        if kind == "PARTIAL_SETTLEMENT":
            settle_amt = round(amt * R.choice([0.5, 0.6, 0.75]), 2)
        if kind == "FEE_MISMATCH":
            fee_ded = round(fee + R.choice([1.5, 2.25, 3.4, 4.1]), 2)
        if kind == "FX_MISMATCH":
            cur = cur if cur != "USD" else "CAD"
            captures[-1]["currency"] = cur; orders[-1]["currency"] = cur
            rate = round(rates[cur] * R.choice([0.97, 0.975, 1.03]), 4)
        if kind == "DELAYED_PAYOUT":
            delay_h = R.randint(75, 140)
        if kind == "REFUND_EXPLAINED":
            ramt = round(amt * R.choice([0.2, 0.35, 0.5]), 2)
            rkind = "CHARGEBACK" if R.random() < 0.34 else "REFUND"
            refunds.append({"refundId": f"RF-{ref_no}", "captureId": cid, "kind": rkind, "amount": ramt,
                            "refundTime": ts(ct + dt.timedelta(hours=R.randint(2, 12)))}); ref_no += 1
            settle_amt = round(amt - ramt, 2)
        st = ct + dt.timedelta(hours=delay_h)
        settlements.append({"settlementId": f"STL-{set_no}", "captureId": cid,
                            "payoutBatch": "PB-" + st.strftime("%m%d"), "currency": cur,
                            "amountSettled": settle_amt, "feeDeducted": fee_ded, "fxRateApplied": rate,
                            "netPayoutUsd": round((settle_amt - fee_ded) * rate, 2), "settledTime": ts(st)})
        set_no += 1

def dump(name, rows, key):
    rows = sorted(rows, key=lambda r: r[key])
    with open(OUT / name, "w") as f:
        for r in rows: f.write(json.dumps(r) + "\n")
dump("orders.jsonl", orders, "orderTime"); dump("captures.jsonl", captures, "captureTime")
dump("settlements.jsonl", settlements, "settledTime"); dump("refunds.jsonl", refunds, "refundTime")
dump("psp_contracts.jsonl", contracts, "updatedTime"); dump("fx_rates.jsonl", fx, "rateTime")
print(f"synthetic, reproducible data: {len(orders)} orders, {len(captures)} captures, "
      f"{len(settlements)} settlements, {len(refunds)} refunds/chargebacks")
