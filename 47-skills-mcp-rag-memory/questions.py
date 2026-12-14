"""20 business questions, grouped by the kind of context they need, and an honest automatic checker.
Live answers are checked against data/gold.py run on the CURRENT database, so the same checker works before and after change_data.py."""
import re
Q = [
 # live data (best: MCP)
 dict(id="L1", kind="live", q="How many kilograms of Sencha Morning are in stock right now?", key="sencha_kg"),
 dict(id="L2", kind="live", q="How many active subscriptions do we have right now?", key="active_subs"),
 dict(id="L3", kind="live", q="How many orders have been placed today so far?", key="orders_today"),
 dict(id="L4", kind="live", q="Which tea sold the most kilograms in November 2026?", key="top_nov"),
 dict(id="L5", kind="live", q="How many orders are still pending, not shipped yet?", key="pending"),
 # documents (best: RAG)
 dict(id="P1", kind="docs", q="How many days do customers have to return unopened tea?", must=[r"\b30\b"]),
 dict(id="P2", kind="docs", q="Can a customer return opened tea?", must=[r"damag|defect"]),
 dict(id="P3", kind="docs", q="What is the free shipping threshold for retail orders in Canada?", must=[r"\b60\b"]),
 dict(id="P4", kind="docs", q="What water temperature should we use for Tieguanyin Oolong?", must=[r"\b90\b"]),
 dict(id="P5", kind="docs", q="What is the minimum order size for a wholesale account?", must=[r"\b5\s?(kg|kilo)"]),
 # procedures (best: skill)
 dict(id="S1", kind="procedure", q="How do we calculate net revenue?", must=[r"refund", r"discount"]),
 dict(id="S2", kind="procedure", q="What discount does a 25 kg wholesale order of one tea get?", must=[r"\b15\s?(%|percent)"]),
 dict(id="S3", kind="procedure", q="When should we raise a reorder alert for a tea?", must=[r"\b14\b", r"10\s?kg|10 kilo"]),
 dict(id="S4", kind="procedure", q="What format should the weekly sales summary use?", must=[r"net revenue", r"top (three|3)", r"reorder|alert"]),
 # memory (best: memory)
 dict(id="M1", kind="memory", q="What currency does Lark & Pine Cafe want on its invoices?", must=[r"canadian|\bCAD\b"]),
 dict(id="M2", kind="memory", q="What did we decide about the Smoky Lapsang promotion?", must=[r"paus", r"january"]),
 dict(id="M3", kind="memory", q="What price did we agree for Darjeeling First Flush from January 1?", must=[r"\b96\b"]),
 # combined
 dict(id="C1", kind="combined", q="What was our net revenue in November 2026?", key="net_nov"),
 dict(id="C2", kind="combined", q="What would Lark & Pine Cafe pay for a 25 kg wholesale order of Assam Breakfast, before tax?", key="lark_assam_25"),
 dict(id="C3", kind="combined", q="Which of the core three teas need a reorder alert today?", key="core_alerts"),
]
ABSTAIN = r"don.t know|do not know|not (in|available|provided|included|mentioned)|no (information|data)|cannot (determine|answer|provide)|unable to|isn.t (available|provided)"
def nums(a):
    return [float(x.replace(",", "")) for x in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", a)]
def check(qd, answer, g):
    """returns 'correct', 'abstain' or 'wrong'"""
    a = answer or ""; ok = False
    if "must" in qd: ok = all(re.search(p, a, re.I) for p in qd["must"])
    else:
        v = g[qd["key"]]
        if isinstance(v, str): ok = v.lower() in a.lower()
        elif isinstance(v, list):    # reorder alerts: every alert tea named; a core tea that is fine must not be claimed as an alert
            low = a.lower(); names = {"Sencha Morning": "sencha", "Assam Breakfast": "assam", "Earl Grey Cream": "earl grey"}
            ok = all(names[n] in low for n in v)
            for n, k in names.items():
                if n not in v and k in low:
                    sent = next((s for s in re.split(r"(?<=[.;])\s|, but |\bbut\b", low) if k in s), "")
                    ok = ok and bool(re.search(r"\bnot?\b|doesn.t|does not|don.t|fine|enough|above|sufficient", sent))
        else:
            tol = 0.011 if qd["key"] == "sencha_kg" else max(0.5, abs(v) * 0.005) if qd["key"] in ("net_nov", "lark_assam_25") else 0.0
            ok = any(abs(x - v) <= tol for x in nums(a))
    if ok: return "correct"
    return "abstain" if re.search(ABSTAIN, a, re.I) else "wrong"
