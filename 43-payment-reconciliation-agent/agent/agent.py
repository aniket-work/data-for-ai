"""Payment reconciliation agent for Quaymark.
The local model only PLANS which DataSQRL MCP tools to call. Tool calls, root-cause checks,
totals and remediation text are deterministic code, so every number comes from the pipeline."""
import json, os, re, time, httpx
from . import mcp_client

LLM_URL = os.environ.get("RECON_LLM_URL", "http://127.0.0.1:8831/v1/chat/completions")
BREAKS = ["MISSING_SETTLEMENT", "PARTIAL_SETTLEMENT", "FEE_MISMATCH", "FX_MISMATCH",
          "DELAYED_PAYOUT", "DUPLICATE_CAPTURE"]
SYN = {"missing": "MISSING_SETTLEMENT", "unsettled": "MISSING_SETTLEMENT", "never settled": "MISSING_SETTLEMENT",
       "partial": "PARTIAL_SETTLEMENT", "short": "PARTIAL_SETTLEMENT", "fee": "FEE_MISMATCH",
       "fx": "FX_MISMATCH", "exchange": "FX_MISMATCH", "currency": "FX_MISMATCH", "delay": "DELAYED_PAYOUT",
       "late": "DELAYED_PAYOUT", "duplicate": "DUPLICATE_CAPTURE", "double": "DUPLICATE_CAPTURE",
       "twice": "DUPLICATE_CAPTURE"}
PLAYBOOK = {
    "MISSING_SETTLEMENT": "Open a payout trace with the provider for each capture, check the next payout batch, and hold the merchant payout for this amount until it lands.",
    "PARTIAL_SETTLEMENT": "File a shortfall claim with the provider and check for a rolling reserve or holdback on the merchant account.",
    "FEE_MISMATCH": "Raise a fee dispute that cites the contract rate (percent plus fixed fee) and the overcharge per capture.",
    "FX_MISMATCH": "Ask the provider to correct the applied exchange rate against the reference rate at capture time.",
    "DELAYED_PAYOUT": "Escalate the breach of the 48 hour payout service level and alert treasury about the cash timing gap.",
    "DUPLICATE_CAPTURE": "Refund the extra capture to the customer now, then add an idempotency key to the checkout capture call.",
}
PLAN_PROMPT = """You plan tool calls for a payment reconciliation agent. Tools (DataSQRL MCP server):
{tools}
Break types: {breaks}.
Reply with JSON only: {{"calls": [{{"tool": "<name>", "args": {{...}}}}]}}. Use 1 or 2 calls.
Rules: overview or money at risk -> GetBreakSummary. A list of one break type -> GetReconBreaks with breakType.
Why is one order off -> GetOrderTrace with orderId. Which provider -> GetPspBreakSummary. Customer charged twice -> GetReconBreaks with DUPLICATE_CAPTURE."""

def _llm_plan(question, tools):
    desc = "\n".join(f"- {t['name']}({', '.join(k for k in t['inputSchema'].get('properties', {}) if k not in ('limit','offset'))}): {t['description']}"
                     for t in tools if t["name"] in USE)
    body = {"messages": [{"role": "system", "content": PLAN_PROMPT.format(tools=desc, breaks=", ".join(BREAKS))},
                         {"role": "user", "content": question}],
            "temperature": 0, "max_tokens": 200, "response_format": {"type": "json_object"}}
    r = httpx.post(LLM_URL, json=body, timeout=120)
    return json.loads(r.json()["choices"][0]["message"]["content"])

USE = {"GetBreakSummary", "GetReconBreaks", "GetOrderTrace", "GetPspBreakSummary",
       "GetSettlementLines", "GetRefundLines"}

def normalise(call, question):
    tool, args = call.get("tool"), dict(call.get("args") or {})
    if tool not in USE:
        return None
    if tool == "GetReconBreaks":
        bt = str(args.get("breakType", "")).upper().replace(" ", "_")
        if bt not in BREAKS:
            q = question.lower()
            bt = next((v for k, v in SYN.items() if k in q), None)
        if not bt:
            return None
        args = {"breakType": bt, "limit": 50}
    if tool == "GetOrderTrace":
        m = re.search(r"QM-?\s?(\d{5})", str(args.get("orderId", "")) + " " + question, re.I)
        if not m:
            return None
        args = {"orderId": f"QM-{m.group(1)}"}
    if tool in ("GetBreakSummary", "GetPspBreakSummary"):
        args = {"limit": 100}
    return {"tool": tool, "args": args}

def money(x): return f"USD {x:,.2f}"

def diagnose(row):
    """Root cause of one CaptureRecon row, checked field by field."""
    bt = row["breakType"]
    if bt == "DUPLICATE_CAPTURE":
        return f"order {row['orderId']} was captured {row['captureCount']} times for {row['currency']} {row['amount']:,.2f} each"
    if bt == "MISSING_SETTLEMENT":
        return f"captured by {row['psp']}, no bank settlement line for {row['captureId']}"
    if bt == "PARTIAL_SETTLEMENT":
        exp = row["amount"] - row["refunded"]
        return f"bank settled {row['amountSettled']:,.2f} of {exp:,.2f} {row['currency']} expected"
    if bt == "FEE_MISMATCH":
        return f"{row['psp']} deducted fee {row['feeDeducted']:,.2f}, contract fee is {row['expectedFee']:,.2f} {row['currency']}"
    if bt == "FX_MISMATCH":
        return f"applied rate {row['fxRateApplied']:.4f}, reference rate {row['usdRate']:.4f} ({row['currency']} to USD)"
    if bt == "DELAYED_PAYOUT":
        return f"payout took {row['payoutHours']} hours (service level 48 hours), batch {row['payoutBatch']}"
    if row.get("refunded"):
        return f"matched: the short settlement is explained by a {str(row.get('refundKind','refund')).lower()} of {row['refunded']:,.2f}"
    return "matched: captured, settled, fee and rate agree"

def impact(row):
    if row["breakType"] == "DUPLICATE_CAPTURE":
        return row["amount"] * row["usdRate"] * (row["captureCount"] - 1) / row["captureCount"]  # the extra charge, shared over the captures
    return round(row["varianceUsd"], 2)

def run(question):
    t0 = time.time()
    tools = mcp_client.list_tools()
    yield {"step": "tools", "tools": [t["name"] for t in tools], "count": len(tools)}
    plan = _llm_plan(question, tools)
    calls = [c for c in (normalise(c, question) for c in plan.get("calls", [])) if c]
    if not calls:
        calls = [{"tool": "GetBreakSummary", "args": {"limit": 100}}]
    yield {"step": "plan", "raw": plan, "calls": calls, "secs": round(time.time() - t0, 1)}
    results = []
    for c in calls:
        t1 = time.time()
        rows = mcp_client.call_tool(c["tool"], c["args"])
        results.append((c, rows))
        yield {"step": "call", "tool": c["tool"], "args": c["args"], "rows": len(rows), "ms": int((time.time() - t1) * 1000)}
        if c["tool"] == "GetBreakSummary" and any(r["breakType"] == "DUPLICATE_CAPTURE" for r in rows):
            t2 = time.time()  # duplicates net to zero variance: fetch them to price the double charge
            dup = mcp_client.call_tool("GetReconBreaks", {"breakType": "DUPLICATE_CAPTURE", "limit": 50})
            for r in rows:
                if r["breakType"] == "DUPLICATE_CAPTURE":
                    r["overchargeUsd"] = sum(impact(d) for d in dup)
            yield {"step": "call", "tool": "GetReconBreaks", "args": {"breakType": "DUPLICATE_CAPTURE"}, "rows": len(dup), "ms": int((time.time() - t2) * 1000)}
        if c["tool"] == "GetOrderTrace":  # follow the order across the raw streams
            for r in rows:
                for follow in ("GetSettlementLines", "GetRefundLines"):
                    t2 = time.time()
                    sub = mcp_client.call_tool(follow, {"captureId": r["captureId"]})
                    r[follow] = sub
                    yield {"step": "call", "tool": follow, "args": {"captureId": r["captureId"]}, "rows": len(sub), "ms": int((time.time() - t2) * 1000)}
    yield {"step": "answer", **compose(results), "secs": round(time.time() - t0, 1)}

def compose(results):
    c, rows = results[0]
    if c["tool"] == "GetBreakSummary":
        brk = sorted([r for r in rows if r["breakType"] != "MATCHED"], key=lambda r: -abs(r["varianceUsd"]))
        total = sum(r["captures"] for r in rows)
        at_risk = sum(r["varianceUsd"] for r in brk if r["varianceUsd"] > 0)
        nb = sum(r["captures"] for r in brk)
        def imp(r):
            if r["breakType"] == "DUPLICATE_CAPTURE": return money(r.get("overchargeUsd", 0)) + " charged twice"
            if r["breakType"] == "DELAYED_PAYOUT": return "timing only"
            return money(r["varianceUsd"])
        table = [[r["breakType"], r["captures"], imp(r)] for r in brk]
        dup = sum(r.get("overchargeUsd", 0) for r in brk)
        text = (f"{nb} of {total} captures are breaks. Unsettled or short money: {money(at_risk)}. "
                f"Customers charged twice: {money(dup)}. Largest: {brk[0]['breakType']} ({brk[0]['captures']} captures, {money(brk[0]['varianceUsd'])}).")
        return {"text": text, "columns": ["Break type", "Captures", "Impact"], "table": table,
                "fix": [f"{b}: {PLAYBOOK[b]}" for b in ["MISSING_SETTLEMENT", "DUPLICATE_CAPTURE", "PARTIAL_SETTLEMENT"]]}
    if c["tool"] == "GetReconBreaks":
        bt = c["args"]["breakType"]
        tot = sum(impact(r) for r in rows)
        table = [[r["orderId"], r["captureId"], r["psp"], diagnose(r), money(impact(r))] for r in rows[:8]]
        text = f"{len(rows)} captures with {bt}, total impact {money(tot)}."
        return {"text": text, "columns": ["Order", "Capture", "Provider", "Root cause", "Impact"], "table": table,
                "fix": [PLAYBOOK[bt]]}
    if c["tool"] == "GetOrderTrace":
        if not rows:
            return {"text": "No capture found for that order.", "columns": [], "table": [], "fix": []}
        table = []
        for r in rows:
            s = r.get("GetSettlementLines", [])
            rf = r.get("GetRefundLines", [])
            table.append([r["captureId"], f"{r['currency']} {r['amount']:,.2f}",
                          ", ".join(f"{x['settlementId']} {x['amountSettled']:,.2f}" for x in s) or "none",
                          ", ".join(f"{x['kind'].lower()} {x['amount']:,.2f}" for x in rf) or "none",
                          r["breakType"]])
        r = rows[0]
        text = f"Order {r['orderId']}: {r['breakType']}. Root cause: {diagnose(r)}. Impact {money(impact(r))}."
        return {"text": text, "columns": ["Capture", "Captured", "Settlement lines", "Refunds", "Status"],
                "table": table, "fix": [PLAYBOOK[r["breakType"]]] if r["breakType"] in PLAYBOOK else []}
    if c["tool"] == "GetPspBreakSummary":
        rows = sorted([r for r in rows if r["breakType"] == "FEE_MISMATCH"], key=lambda r: -r["captures"])
        table = [[r["psp"], r["breakType"], r["captures"], money(r["varianceUsd"])] for r in rows]
        fee = [r for r in rows if r["breakType"] == "FEE_MISMATCH"]
        lead = max(fee, key=lambda r: r["captures"]) if fee else None
        text = (f"Fee mismatches by provider: " + ", ".join(f"{r['psp']} {r['captures']} ({money(r['varianceUsd'])})" for r in fee)
                + (f". {lead['psp']} has the most." if lead else "."))
        return {"text": text, "columns": ["Provider", "Break type", "Captures", "Variance"], "table": table,
                "fix": [PLAYBOOK["FEE_MISMATCH"]]}
    return {"text": json.dumps(rows)[:400], "columns": [], "table": [], "fix": []}
