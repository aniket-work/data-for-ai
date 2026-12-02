"""Compare an agent's result table with Finance's verified close numbers."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent.agents import run_sql  # noqa: E402

QUESTIONS = {
    "arr": "What was our active Enterprise ARR at the end of Q3?",
    "nrr": "What was our Q3 Net Revenue Retention and active Enterprise ARR?",
    "churn": "Which customer segment has the highest logo churn rate this quarter?",
    "revenue": "Show net revenue by region excluding internal test accounts.",
}


def verified():
    text = (Path(__file__).parent / "cfo_verified.sql").read_text()
    blocks = {b.split("\n", 1)[0].strip(): b.split("\n", 1)[1] for b in text.split("-- name: ")[1:]}
    v = {k: run_sql(sql)[1] for k, sql in blocks.items()}
    return {
        "arr": {"Enterprise ARR": float(v["q3_enterprise_arr"][0][0])},
        "nrr": {"Q3 NRR": float(v["q3_nrr"][0][0]), "Enterprise ARR": float(v["q3_enterprise_arr"][0][0])},
        "churn": {r[0]: float(r[1]) for r in v["q3_logo_churn_by_segment"]},
        "revenue": {r[0]: float(r[1]) for r in v["q3_net_revenue_by_region"]},
    }


def _nums(rows):
    out = []
    for r in rows:
        for x in r:
            if isinstance(x, (int, float)) and not isinstance(x, bool):
                out.append(float(x))
    return out


def _close(a, b, rel=0.0005):
    return abs(a - b) <= max(abs(b) * rel, 1e-6)


def _rate_close(a, b):
    return _close(a, b) or _close(a / 100.0, b)


def compare(qid, tables, truth):
    """tables: list of {columns, rows}. Returns status + human text."""
    if not tables:
        return {"status": "error", "text": "No result"}
    rows = [r for t in tables for r in t["rows"]]
    nums = _nums(rows)
    if qid == "arr":
        t = truth["Enterprise ARR"]
        if any(_close(n, t) for n in nums):
            return {"status": "match", "text": "Matches the CFO-verified Q3 close"}
        g = max(nums) if nums else 0
        d = g - t
        return {"status": "mismatch", "text": f"Off by {'+' if d > 0 else '-'}${abs(d):,.0f} ({d / t:+.1%}) vs the CFO-verified close"}
    if qid == "nrr":
        t_nrr, t_arr = truth["Q3 NRR"], truth["Enterprise ARR"]
        ok_nrr = any(_rate_close(n, t_nrr) for n in nums)
        ok_arr = any(_close(n, t_arr) for n in nums)
        if ok_nrr and ok_arr:
            return {"status": "match", "text": "Matches the CFO-verified Q3 close"}
        arr_guess = max(nums) if nums else None
        if arr_guess and not ok_arr and arr_guess > 1000:
            d = arr_guess - t_arr
            return {"status": "mismatch", "text": f"Enterprise ARR off by {'+' if d > 0 else '-'}${abs(d):,.0f} ({d / t_arr:+.1%})"}
        return {"status": "mismatch", "text": "Does not match the CFO-verified Q3 close"}
    if qid == "churn":
        best = max(truth, key=truth.get)
        named = [r for r in rows if any(isinstance(x, str) and x in truth for x in r)]
        top = None
        if named:
            top = max(named, key=lambda r: max(_nums([r]) or [0]))
        top_seg = next((x for x in top if isinstance(x, str) and x in truth), None) if top else None
        rate = max(_nums([top]) or [0]) if top else None
        if top_seg == best and rate is not None and _rate_close(rate, truth[best]):
            return {"status": "match", "text": f"{best} at {truth[best]:.2%}, matches the canonical churn definition"}
        shown = f"{top_seg} at {rate:.2%}" if top_seg and rate is not None and rate <= 1 else (f"{top_seg} at {rate:.2f}%" if top_seg else "no segment")
        return {"status": "mismatch", "text": f"Said {shown}; verified: {best} at {truth[best]:.2%}"}
    if qid == "revenue":
        got = {}
        for r in rows:
            lab = next((x for x in r if isinstance(x, str) and x in truth), None)
            if lab:
                got[lab] = max(_nums([r]) or [0])
        if got and all(lab in got and _close(got[lab], v) for lab, v in truth.items()):
            return {"status": "match", "text": "Every region matches the CFO-verified close"}
        tot_t = sum(truth.values()); tot_g = sum(got.values())
        d = tot_g - tot_t
        return {"status": "mismatch", "text": f"Total off by {'+' if d > 0 else '-'}${abs(d):,.0f} ({d / tot_t:+.1%}) vs the verified close"}
    return {"status": "unknown", "text": ""}


if __name__ == "__main__":
    import json
    print(json.dumps(verified(), indent=2))
