"""Harborline Payments: eight schema-change and data-quality incidents through two AI pipelines.

  Unprotected AI Pipeline        loads every upstream batch straight into the AI feature store (no contract)
  Contract-Enforced AI Pipeline  CI compatibility gate -> runtime validation -> data quality -> quarantine -> AI

Both pipelines feed the same deterministic Fraud and Support AI scorer. No external language model is called.
"""
from __future__ import annotations
import copy
import json
from dataclasses import dataclass, field

from contracts import (NOW, check_compatibility, check_quality, connect, load_contract, quarantine, validate_batch)
from setup_data import TIERS, baseline_rows

FRAUD_AMOUNT_USD = 1000.0
FRAUD_RISK = 0.90
UNPROTECTED, ENFORCED = "Unprotected AI Pipeline", "Contract-Enforced AI Pipeline"


def money(v) -> str:
    try:
        return "$" + format(float(v), ",.2f")
    except (TypeError, ValueError):
        return str(v)


# --------------------------------------------------------------------------- deterministic AI app
def fraud_score(row: dict) -> int:
    """Fraud AI: flag large amounts or high risk scores. Reads amount_usd; falls back to amount_cents if renamed."""
    amt = row.get("amount_usd", row.get("amount_cents"))
    try:
        amt = float(amt)
    except (TypeError, ValueError):
        amt = 0.0
    try:
        risk = float(row.get("risk_score"))
    except (TypeError, ValueError):
        risk = 1.0 if str(row.get("risk_score")).lower() in ("high", "severe") else 0.0
    return int(amt >= FRAUD_AMOUNT_USD or risk >= FRAUD_RISK)


def support_reply(row: dict) -> str:
    """Support AI: drafts a reply that depends on the merchant category."""
    cat = row.get("merchant_category")
    amt_txt = money(row.get("amount_usd", row.get("amount_cents")))
    if cat is None or cat == "":
        return "BROKEN: cannot explain the " + amt_txt + " charge because merchant_category is missing"
    return "Your " + amt_txt + " " + str(cat) + " purchase was reviewed."


# --------------------------------------------------------------------------- incidents
@dataclass
class Incident:
    id: str
    title: str
    pillar: str
    rows: list
    produced_at: str
    proposed: str | None = None
    truth: list = field(default_factory=list)
    producer_version: str = "1.0"


def _copy(rows):
    return copy.deepcopy(rows)


def incidents() -> list[Incident]:
    base = baseline_rows()
    out = []
    fresh = "2026-12-18T14:55:00"

    t1 = _copy(base)
    for i, r in enumerate(t1):
        r["loyalty_tier"] = TIERS[i % 4]
    out.append(Incident("T1", "Safe additive evolution: optional loyalty_tier (v1.0 to v1.1)", "Schema evolution",
                        t1, fresh, proposed="additive_v1_1", truth=_copy(t1), producer_version="1.1"))

    t2 = _copy(base)
    for r in t2:
        r["amount_cents"] = int(round(r.pop("amount_usd") * 100))
    out.append(Incident("T2", "Silent rename: amount_usd to amount_cents", "Compatibility gate",
                        t2, fresh, proposed="rename_as_minor", truth=_copy(base), producer_version="1.2"))

    t3 = _copy(base)
    for r in t3:
        r["amount_usd"] = int(round(r["amount_usd"] * 100))
    out.append(Incident("T3", "Unit flip: cents sent under amount_usd", "Data quality",
                        t3, fresh, truth=_copy(base)))

    t4 = _copy(base)
    for i, r in enumerate(t4):
        lab = "high" if r["risk_score"] >= 0.9 else ("medium" if r["risk_score"] >= 0.5 else "low")
        r["risk_score"] = lab if i % 3 == 0 or lab == "high" else r["risk_score"]
    out.append(Incident("T4", "Breaking type change: risk_score number to string", "Compatibility + validation",
                        t4, fresh, proposed="risk_score_to_string", truth=_copy(base), producer_version="1.2"))

    t5 = _copy(base)
    for i in range(4, len(t5), 9):
        t5[i]["channel"] = "tap_to_pay"
    out.append(Incident("T5", "Enum drift: unannounced channel tap_to_pay", "Runtime validation",
                        t5, fresh, truth=_copy(base)))

    t6 = _copy(base)
    for i in range(0, len(t6), 4):
        t6[i]["merchant_category"] = None
    out.append(Incident("T6", "Null-rate spike: merchant_category missing on 25% of rows", "Data quality",
                        t6, fresh, truth=_copy(base)))

    out.append(Incident("T7", "Stale upstream feed: batch is 185 minutes old", "Data quality (freshness)",
                        _copy(base), "2026-12-18T11:55:00", truth=_copy(base)))

    t8 = _copy(base)
    for i in (30, 80, 120, 160):
        t8.insert(i + 1, _copy([t8[i]])[0])
    for i in (15, 55, 140):
        t8[i]["amount_usd"] = -abs(t8[i]["amount_usd"])
    out.append(Incident("T8", "Duplicate primary keys and negative amounts", "Validation + quality",
                        t8, fresh, truth=_copy(base)))
    return out


# --------------------------------------------------------------------------- pipelines
def _store(conn, pipeline, inc, rows):
    for r in rows:
        amt = r.get("amount_usd", r.get("amount_cents"))
        conn.execute("INSERT INTO feature_store VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (pipeline, inc, r.get("txn_id"), amt if isinstance(amt, (int, float)) else None,
                      r.get("merchant_category"), r.get("channel"), str(r.get("risk_score")), r.get("loyalty_tier"),
                      fraud_score(r), support_reply(r)))


def run_unprotected(conn, inc: Incident) -> dict:
    rows = _copy(inc.rows)
    _store(conn, UNPROTECTED, inc.id, rows)
    conn.execute("INSERT INTO batch_log VALUES (?,?,?,?,?)", (UNPROTECTED, inc.id, "B-" + inc.id, "LOADED", "no contract checks"))
    return {"decision": "LOADED", "served": rows, "quarantined": 0, "findings": [], "fallback": False}


def run_enforced(conn, inc: Incident, current: dict) -> dict:
    from contracts import CONTRACT_DIR
    findings, decision = [], "ACCEPT"
    contract = current
    if inc.proposed:
        proposal = json.loads((CONTRACT_DIR / ("proposal_" + inc.proposed + ".json")).read_text())
        for col, d in proposal["quality"].get("distribution", {}).items():
            if d.get("baseline_median") is None:
                d["baseline_median"] = current["quality"]["distribution"]["amount_usd"]["baseline_median"]
        gate = check_compatibility(current, proposal)
        for ch in gate["changes"]:
            findings.append("CI diff: " + ch["detail"] + (" [breaking]" if ch["breaking"] else " [compatible]"))
        if not gate["allowed"]:
            findings += ["CI gate: " + x for x in gate["issues"]]
            decision = "BLOCK DEPLOY"
            vb = validate_batch(inc.rows, current)
            nb = sum(len(x) for x in vb["row_issues"].values())
            if vb["structural"] or nb:
                det = "; ".join(x["detail"] for x in vb["structural"]) or (str(nb) + " rows fail type, enum or range checks")
                findings.append("runtime validation (second line of defence): " + det)
        elif gate["changes"]:
            contract = proposal
            findings.append("CI gate: ALLOW, contract evolves to v" + proposal["version"] + " without downtime")
            v0 = validate_batch(inc.rows, proposal)
            bad0 = sum(len(x) for x in v0["row_issues"].values())
            if not v0["structural"] and not bad0:
                findings.append("validation: all " + str(len(inc.rows)) + " rows valid against v" + proposal["version"] + " (loyalty_tier present)")
    served, quarantined = [], []
    if decision != "BLOCK DEPLOY":
        v = validate_batch(inc.rows, contract)
        if v["structural"]:
            findings += ["validation: " + s["detail"] for s in v["structural"]]
            decision = "REJECT BATCH"
            quarantined = [(r, "validation", v["structural"]) for r in inc.rows]
        else:
            if v["unknown_columns"] and contract is current:
                findings.append("validation: new optional columns accepted: " + ", ".join(v["unknown_columns"]))
            q = check_quality(v["rows"], contract, inc.produced_at)
            if q["batch_issues"]:
                findings += ["quality: " + b["detail"] for b in q["batch_issues"]]
                decision = "QUARANTINE BATCH"
                quarantined = [(r, "quality", q["batch_issues"]) for r in inc.rows]
            else:
                for i, r in enumerate(v["rows"]):
                    issues = v["row_issues"].get(i, []) + q["row_flags"].get(i, [])
                    if issues:
                        quarantined.append((inc.rows[i], "row", issues))
                    else:
                        served.append(r)
                if quarantined:
                    decision = "PARTIAL QUARANTINE"
                    rules = sorted({x["rule"] for _, _, iss in quarantined for x in iss})
                    findings.append("quarantined " + str(len(quarantined)) + " bad rows (" + ", ".join(rules) + "); "
                                    + str(len(served)) + " good rows flow")
    fallback = False
    if not served:
        served = _copy(baseline_rows())
        fallback = True
        findings.append("AI keeps serving the last good snapshot (no broken outputs)")
    quarantine(conn, inc.id, ENFORCED, "B-" + inc.id, quarantined)
    _store(conn, ENFORCED, inc.id, served)
    conn.execute("INSERT INTO batch_log VALUES (?,?,?,?,?)", (ENFORCED, inc.id, "B-" + inc.id, decision, "; ".join(findings)))
    return {"decision": decision, "served": served, "quarantined": len(quarantined),
            "findings": findings, "fallback": fallback}


# --------------------------------------------------------------------------- evaluation
def evaluate(inc: Incident, res: dict) -> dict:
    truth = {r["txn_id"]: r for r in inc.truth}
    wrong_fraud = broken_support = dup = 0
    seen = set()
    fraud_flags = 0
    for r in res["served"]:
        f = fraud_score(r)
        fraud_flags += f
        t = truth.get(r.get("txn_id"))
        amt_bad = ("amount_cents" in r and "amount_usd" not in r) or \
                  (t is not None and isinstance(r.get("amount_usd"), (int, float)) and abs(r["amount_usd"] - t["amount_usd"]) > 1e-9)
        type_bad = any(not isinstance(r.get(k), (int, float)) for k in ("risk_score",))
        enum_bad = r.get("channel") not in ("card_present", "ecommerce", "mobile_wallet")
        if t is None or f != fraud_score(t) or amt_bad or type_bad or enum_bad:
            wrong_fraud += 1
        s = support_reply(r)
        if t is None or s.startswith("BROKEN") or amt_bad or r.get("merchant_category") != t.get("merchant_category"):
            broken_support += 1
        if r.get("txn_id") in seen:
            dup += 1
        seen.add(r.get("txn_id"))
    stale = inc.id == "T7" and res["decision"] == "LOADED"
    corrupted = wrong_fraud + broken_support + dup
    if inc.id == "T1":
        passed = res["decision"] in ("LOADED", "ACCEPT") and corrupted == 0
    else:
        passed = corrupted == 0 and not stale and res["decision"] != "LOADED"
    return {"passed": passed, "wrong_fraud": wrong_fraud, "broken_support": broken_support, "duplicates": dup,
            "stale_served": stale, "fraud_flags": fraud_flags, "served_rows": len(res["served"]),
            "true_fraud": sum(fraud_score(r) for r in inc.truth)}


def run_all() -> dict:
    from contracts import init_db
    init_db(reset=True)
    conn = connect()
    current = load_contract("1.0")
    results = {UNPROTECTED: [], ENFORCED: []}
    for inc in incidents():
        u = run_unprotected(conn, inc)
        e = run_enforced(conn, inc, current)
        results[UNPROTECTED].append({"incident": inc, "result": u, "eval": evaluate(inc, u)})
        results[ENFORCED].append({"incident": inc, "result": e, "eval": evaluate(inc, e)})
    conn.commit()
    conn.close()
    return results
