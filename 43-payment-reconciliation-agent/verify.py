"""Independent check: recompute every reconciliation break from the RAW JSON Lines files in plain
Python (no DataSQRL, no agent) and compare with what the DataSQRL MCP tools return."""
import json, pathlib, sys
from collections import Counter, defaultdict
from agent import mcp_client

D = pathlib.Path(__file__).resolve().parent / "pipeline" / "connectors" / "testdata"
load = lambda f: [json.loads(l) for l in open(D / f)]
caps, sets, refs = load("captures.jsonl"), load("settlements.jsonl"), load("refunds.jsonl")
contract = {c["psp"]: c for c in load("psp_contracts.jsonl")}
fx = {f["currency"]: f["usdRate"] for f in load("fx_rates.jsonl")}
per_order = Counter(c["orderId"] for c in caps)
st = defaultdict(list); rf = defaultdict(float)
for s in sets: st[s["captureId"]].append(s)
for r in refs: rf[r["captureId"]] += r["amount"]
from datetime import datetime
P = lambda t: datetime.strptime(t, "%Y-%m-%dT%H:%M:%S.%fZ")
gold = {}
for c in caps:
    k = contract[c["psp"]]; exp_fee = round(c["amount"] * k["pctFee"] / 100 + k["fixedFee"], 2)
    rate = fx[c["currency"]]; s = st.get(c["captureId"])
    if per_order[c["orderId"]] > 1: b = "DUPLICATE_CAPTURE"
    elif not s: b = "MISSING_SETTLEMENT"
    elif sum(x["amountSettled"] for x in s) < c["amount"] - rf[c["captureId"]] - 0.01: b = "PARTIAL_SETTLEMENT"
    elif abs(sum(x["feeDeducted"] for x in s) - exp_fee) > 0.02: b = "FEE_MISMATCH"
    elif abs(max(x["fxRateApplied"] for x in s) - rate) > rate * 0.005: b = "FX_MISMATCH"
    elif max((P(x["settledTime"]) - P(c["captureTime"])).total_seconds() // 3600 for x in s) > 48: b = "DELAYED_PAYOUT"
    else: b = "MATCHED"
    gold[c["captureId"]] = b

ok = True
def check(name, a, b):
    global ok
    good = a == b; ok &= good
    print(("PASS" if good else "FAIL"), name, "" if good else f"gold={a} pipeline={b}")

g = Counter(gold.values())
summary = {r["breakType"]: r["captures"] for r in mcp_client.call_tool("GetBreakSummary", {"limit": 100})}
for bt in sorted(g): check(f"captures with {bt}", g[bt], summary.get(bt, 0))
recon = {r["captureId"]: r["breakType"] for r in mcp_client.call_tool("GetCaptureRecon", {"limit": 1000})}
missing = sorted(set(gold) - set(recon))
check("every capture reaches CaptureRecon", [], missing)
diff = [c for c in recon if recon[c] != gold[c]]
check("break type per capture", [], diff)
for oid in ["QM-10310", "QM-10020", "QM-10047"]:
    tr = mcp_client.call_tool("GetOrderTrace", {"orderId": oid})
    check(f"trace {oid}", sorted(gold[c["captureId"]] for c in caps if c["orderId"] == oid), sorted(r["breakType"] for r in tr))
fee_gold = Counter(c["psp"] for c in caps if gold[c["captureId"]] == "FEE_MISMATCH")
fee_pipe = {r["psp"]: r["captures"] for r in mcp_client.call_tool("GetPspBreakSummary", {"limit": 100}) if r["breakType"] == "FEE_MISMATCH"}
check("fee mismatches per provider", dict(fee_gold), fee_pipe)
miss_usd = round(sum((c["amount"] - round(c["amount"] * contract[c["psp"]]["pctFee"] / 100 + contract[c["psp"]]["fixedFee"], 2)) * fx[c["currency"]]
                     for c in caps if gold[c["captureId"]] == "MISSING_SETTLEMENT"), 2)
miss_pipe = round(sum(r["varianceUsd"] for r in mcp_client.call_tool("GetReconBreaks", {"breakType": "MISSING_SETTLEMENT", "limit": 50})), 2)
check("missing settlement USD", miss_usd, miss_pipe)
dup_usd = round(sum(c["amount"] * fx[c["currency"]] for c in caps if gold[c["captureId"]] == "DUPLICATE_CAPTURE") / 2, 2)
print(f"INFO duplicate overcharge (extra captures) USD {dup_usd:,.2f}; missing USD {miss_usd:,.2f}")
print("ALL CHECKS PASS" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
