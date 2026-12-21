"""Standalone automated verification for Lesson 64 (Harborline Payments, fictional fintech, synthetic data).

  python setup_data.py && python verify.py
"""
from __future__ import annotations
import copy
import json
import sqlite3
from pathlib import Path

from setup_data import DB_PATH, baseline_rows, build_all
import contracts as ct
from pipeline import ENFORCED, UNPROTECTED, fraud_score, incidents, run_all, support_reply

HERE = Path(__file__).resolve().parent
checks = 0


def check(cond: bool, msg: str):
    global checks
    if not cond:
        raise AssertionError("FAILED: " + msg)
    checks += 1


def q(sql, *a):
    conn = sqlite3.connect(DB_PATH)
    try:
        return conn.execute(sql, a).fetchall()
    finally:
        conn.close()


def proposal(key):
    return json.loads((ct.CONTRACT_DIR / ("proposal_" + key + ".json")).read_text())


def main():
    counts = build_all()
    check(DB_PATH.exists(), "harborline.db exists")
    check(counts["baseline_transactions"] == 200, "200 baseline transactions")
    base = baseline_rows()
    check(len(base) == 200, "baseline generator returns 200 rows")
    check(base == baseline_rows(), "baseline generator is deterministic")
    check(base[7]["amount_usd"] == 150.00, "story transaction TX-100008 is $150.00")
    check(base[7]["txn_id"] == "TX-100008", "story transaction id")
    check(len({r["txn_id"] for r in base}) == 200, "baseline primary keys unique")
    check(all(r["amount_usd"] > 0 for r in base), "baseline amounts positive")
    check(all(r["merchant_category"] for r in base), "baseline merchant_category always populated")
    check(all(r["channel"] in ("card_present", "ecommerce", "mobile_wallet") for r in base), "baseline channels in enum")
    check(sum(fraud_score(r) for r in base) == 3, "baseline has 3 true fraud flags")

    # ---- contract versions (pillar 1: schema evolution)
    for v in ("1.0", "1.1", "2.0"):
        check((ct.CONTRACT_DIR / ("transactions_v" + v + ".json")).exists(), "contract file v" + v + " exists")
    v10, v11, v20 = ct.load_contract("1.0"), ct.load_contract("1.1"), ct.load_contract("2.0")
    check(v10["version"] == "1.0" and v11["version"] == "1.1" and v20["version"] == "2.0", "versions labelled correctly")
    check(len(v10["fields"]) == 8, "v1.0 has 8 fields")
    check(v10["primary_key"] == "txn_id", "primary key is txn_id")
    check(v10["fields"]["amount_usd"]["unit"] == "USD", "amount_usd unit is USD")
    check(v10["fields"]["amount_usd"]["minimum"] == 0.01 and v10["fields"]["amount_usd"]["maximum"] == 5000.0, "amount_usd range")
    check(v10["fields"]["risk_score"]["type"] == "number", "risk_score is numeric in v1.0")
    check(len(v10["fields"]["channel"]["enum"]) == 3, "channel enum has 3 values")
    check(len(v10["fields"]["merchant_category"]["enum"]) == 6, "merchant_category enum has 6 values")
    check(v10["quality"]["freshness_sla_minutes"] == 60, "freshness SLA is 60 minutes")
    check(v10["quality"]["null_rate_max"]["merchant_category"] == 0.05, "merchant_category null-rate SLA is 5%")
    bm = v10["quality"]["distribution"]["amount_usd"]["baseline_median"]
    check(isinstance(bm, float) and 50 < bm < 100, "distribution baseline computed from clean batch")
    check("loyalty_tier" not in v10["fields"], "v1.0 has no loyalty_tier")
    check("loyalty_tier" in v11["fields"], "v1.1 adds loyalty_tier")
    check(v11["fields"]["loyalty_tier"]["required"] is False, "loyalty_tier is optional")
    check(v11["fields"]["loyalty_tier"]["default"] == "standard", "loyalty_tier has default standard")
    check(all(v11["fields"][k] == v10["fields"][k] for k in v10["fields"]), "v1.1 keeps every v1.0 field unchanged")
    check("amount_usd" not in v20["fields"] and "amount_cents" in v20["fields"], "v2.0 renames amount_usd to amount_cents")
    check(v20["fields"]["amount_cents"]["unit"] == "USD_cents", "v2.0 amount unit is cents")
    check(v20["fields"]["amount_cents"]["renamed_from"] == "amount_usd", "v2.0 records renamed_from")
    check(v20["migration"]["strategy"] == "dual_write" and v20["migration"]["window_days"] == 30, "v2.0 declares 30 day dual-write window")
    check(ct.parse_version("2.0") == (2, 0) and ct.parse_version("1.1") == (1, 1), "semantic version parsing")

    # ---- pillar 2: backward compatibility gate
    g = ct.check_compatibility(v10, v11)
    check(g["allowed"] and g["verdict"] == "ALLOW", "v1.0 -> v1.1 allowed")
    check(not g["breaking"] and g["required_bump"] == "MINOR", "v1.1 is a compatible MINOR change")
    check([c["kind"] for c in g["changes"]] == ["added_optional_field"], "v1.1 diff is one added optional field")
    g = ct.check_compatibility(v10, proposal("rename_as_minor"))
    check(not g["allowed"] and g["verdict"] == "BLOCK", "rename shipped as v1.2 is blocked")
    check(any(c["kind"] == "rename" for c in g["changes"]), "rename detected")
    check(any(c["kind"] == "unit_change" for c in g["changes"]), "unit change USD -> cents detected")
    check(any("MAJOR" in i for i in g["issues"]), "rename requires MAJOR bump")
    check(any("dual-write" in i for i in g["issues"]), "rename requires dual-write window")
    g = ct.check_compatibility(v10, proposal("risk_score_to_string"))
    check(not g["allowed"], "risk_score number -> string blocked")
    check(any(c["kind"] == "type_change" and c["field"] == "risk_score" for c in g["changes"]), "type change detected")
    g = ct.check_compatibility(v11, v20)
    check(g["allowed"] and g["breaking"] and g["required_bump"] == "MAJOR", "v2.0 breaking change allowed with major bump + migration")
    # synthetic diffs for every rule
    def mod(fn, version="1.1"):
        c = copy.deepcopy(v10)
        fn(c)
        c["version"] = version
        return c
    cases = [
        ("removed required column", lambda c: c["fields"].pop("merchant_id"), "removed_field"),
        ("removed optional column", lambda c: c["fields"].pop("merchant_category"), "removed_field"),
        ("type narrowing number -> integer", lambda c: c["fields"]["amount_usd"].update(type="integer"), "type_narrowing"),
        ("unit change in place", lambda c: c["fields"]["amount_usd"].update(unit="USD_cents"), "unit_change"),
        ("removed enum value", lambda c: c["fields"]["channel"].update(enum=["card_present", "ecommerce"]), "enum_values_removed"),
        ("new required field without default", lambda c: c["fields"].update(device_id={"type": "string", "required": True}), "new_required_field"),
        ("new optional field without default", lambda c: c["fields"].update(device_id={"type": "string", "required": False}), "new_field_without_default"),
        ("range narrowed", lambda c: c["fields"]["amount_usd"].update(maximum=1000.0), "range_narrowed"),
        ("nullable removed", lambda c: c["fields"]["merchant_category"].update(nullable=False), "nullable_removed"),
        ("quality weakened", lambda c: c["quality"]["null_rate_max"].update(merchant_category=0.5), "quality_weakened"),
    ]
    for label, fn, kind in cases:
        gg = ct.check_compatibility(v10, mod(fn, "2.0"))
        check(any(c["kind"] == kind for c in gg["changes"]), "diff detects " + label)
        check(gg["breaking"], label + " classified breaking")
        gm = ct.check_compatibility(v10, mod(fn, "1.1"))
        check(not gm["allowed"], label + " as minor bump is blocked")
    gw = ct.check_compatibility(v10, mod(lambda c: c["fields"]["risk_score"].update(type="integer")))
    check(any(c["kind"] == "type_narrowing" for c in gw["changes"]), "number -> integer is narrowing")
    ge = ct.check_compatibility(v10, mod(lambda c: c["fields"]["channel"]["enum"].append("tap_to_pay")))
    check(ge["allowed"] and any(c["kind"] == "enum_values_added" for c in ge["changes"]), "adding an enum value is compatible")
    gd = ct.check_compatibility(v10, mod(lambda c: c["fields"].update(device_id={"type": "string", "required": False, "default": "unknown"})))
    check(gd["allowed"], "new optional field with default is compatible")
    gn = ct.check_compatibility(v10, mod(lambda c: c["fields"]["amount_usd"].update(type="integer"), "1.1"))
    check(not gn["allowed"], "narrowing without major bump blocked")

    # ---- pillar 3: runtime validation
    vv = ct.validate_batch(base, v10)
    check(not vv["structural"] and not vv["row_issues"], "clean baseline passes validation")
    incs = {i.id: i for i in incidents()}
    check(len(incs) == 8, "exactly 8 incidents")
    check([i.id for i in incidents()] == ["T%d" % k for k in range(1, 9)], "incident ids T1..T8")
    vv = ct.validate_batch(incs["T1"].rows, v11)
    check(not vv["structural"] and not vv["row_issues"], "T1 rows valid against v1.1")
    check(all(r["loyalty_tier"] in ("standard", "silver", "gold", "platinum") for r in incs["T1"].rows), "T1 loyalty_tier values valid")
    old_rows = copy.deepcopy(base)
    vv = ct.validate_batch(old_rows, v11)
    check(all(r["loyalty_tier"] == "standard" for r in vv["rows"]), "v1.1 default fills loyalty_tier for old producers")
    check("loyalty_tier" not in old_rows[0], "validation does not mutate input rows")
    vv = ct.validate_batch(incs["T2"].rows, v10)
    check(any(s["field"] == "amount_usd" for s in vv["structural"]), "T2 missing amount_usd detected")
    check(any("amount_cents" in s["detail"] for s in vv["structural"]), "T2 rename hint reported")
    check("amount_cents" in vv["unknown_columns"], "T2 amount_cents reported as unknown column")
    vv = ct.validate_batch(incs["T4"].rows, v10)
    n4 = sum(1 for iss in vv["row_issues"].values() for x in iss if x["rule"] == "type_mismatch")
    check(n4 == 69, "T4 has 69 risk_score type mismatches")
    vv = ct.validate_batch(incs["T5"].rows, v10)
    n5 = sum(1 for iss in vv["row_issues"].values() for x in iss if x["rule"] == "enum_violation")
    check(n5 == 22, "T5 has 22 enum violations")
    check(sum(r["channel"] == "tap_to_pay" for r in incs["T5"].rows) == 22, "T5 injected 22 tap_to_pay rows")
    vv = ct.validate_batch(incs["T8"].rows, v10)
    n8 = sum(1 for iss in vv["row_issues"].values() for x in iss if x["rule"] == "range_violation")
    check(n8 == 3, "T8 has 3 negative amounts below minimum")
    bad = copy.deepcopy(base[:3])
    bad[0]["amount_usd"] = 9000.0
    bad[1]["risk_score"] = 1.7
    bad[2]["txn_id"] = None
    vv = ct.validate_batch(bad, v10)
    rules = sorted(x["rule"] for iss in vv["row_issues"].values() for x in iss)
    check(rules == ["null_required_field", "range_violation", "range_violation"], "maximum and null required checks fire")
    bt = copy.deepcopy(base[:1])
    bt[0]["event_ts"] = "not a time"
    check(any(x["rule"] == "type_mismatch" for x in ct.validate_batch(bt, v10)["row_issues"][0]), "invalid timestamp rejected")
    bs = copy.deepcopy(base[:1])
    bs[0]["merchant_id"] = 42
    check(any(x["rule"] == "type_mismatch" for x in ct.validate_batch(bs, v10)["row_issues"][0]), "numeric merchant_id rejected")

    # ---- pillar 4: data quality and quarantine
    qq = ct.check_quality(base, v10, "2026-12-18T14:55:00")
    check(not qq["batch_issues"] and not qq["row_flags"], "clean baseline passes quality checks")
    check(qq["age_minutes"] == 5, "fresh batch is 5 minutes old")
    q3 = ct.check_quality(incs["T3"].rows, v10, incs["T3"].produced_at)
    check(any(b["rule"] == "distribution_shift" for b in q3["batch_issues"]), "T3 distribution shift detected")
    check(round(q3["stats"]["amount_usd"]["ratio"], 1) == 100.0, "T3 median is 100.0x the baseline")
    q6 = ct.check_quality(incs["T6"].rows, v10, incs["T6"].produced_at)
    check(q6["null_rates"]["merchant_category"] == 0.25, "T6 merchant_category null rate is 25%")
    check(any(b["rule"] == "null_rate_sla" for b in q6["batch_issues"]), "T6 null-rate SLA breach detected")
    edge = copy.deepcopy(base)
    for i in range(0, 200, 20):
        edge[i]["merchant_category"] = None       # 5% exactly: within SLA
    check(not ct.check_quality(edge, v10, "2026-12-18T14:55:00")["batch_issues"], "null rate of exactly 5% passes")
    q7 = ct.check_quality(incs["T7"].rows, v10, incs["T7"].produced_at)
    check(q7["age_minutes"] == 185, "T7 batch is 185 minutes old")
    check(any(b["rule"] == "freshness_sla" for b in q7["batch_issues"]), "T7 freshness SLA breach detected")
    check(not ct.check_quality(base, v10, "2026-12-18T14:00:00")["batch_issues"], "batch exactly 60 minutes old passes")
    check(ct.check_quality(base, v10, "2026-12-18T13:59:00")["batch_issues"], "batch 61 minutes old breaches")
    q8 = ct.check_quality(incs["T8"].rows, v10, incs["T8"].produced_at)
    check(sum(1 for fl in q8["row_flags"].values() for x in fl if x["rule"] == "duplicate_primary_key") == 4, "T8 has 4 duplicate primary keys")
    check(not q8["batch_issues"], "T8 is not a batch-level failure")
    check(len(incs["T8"].rows) == 204, "T8 batch has 204 rows")

    # ---- AI scorer
    story = dict(base[7])
    check(fraud_score(story) == 0, "story $150 purchase is not fraud")
    story_c = {"amount_cents": 15000, "risk_score": story["risk_score"]}
    check(fraud_score(story_c) == 1, "story purchase read as 15,000 is flagged fraud")
    check(fraud_score({"amount_usd": 20.0, "risk_score": 0.95}) == 1, "high risk score flags fraud")
    check(fraud_score({"amount_usd": 20.0, "risk_score": "high"}) == 1, "string risk label high treated as risky")
    check(support_reply(story).startswith("Your $150.00"), "support reply uses dollar amount")
    check(support_reply({"amount_usd": 5.0, "merchant_category": None}).startswith("BROKEN"), "missing category breaks support reply")

    # ---- benchmark
    res = run_all()
    U, E = res[UNPROTECTED], res[ENFORCED]
    check(sum(x["eval"]["passed"] for x in U) == 1, "Unprotected AI Pipeline handles 1/8 safely")
    check([x["incident"].id for x in U if x["eval"]["passed"]] == ["T1"], "unprotected passes only the safe evolution T1")
    check(sum(not x["eval"]["passed"] for x in U) == 7, "unprotected has 7 silent corruptions or failures")
    check(sum(x["eval"]["passed"] for x in E) == 8, "Contract-Enforced AI Pipeline handles 8/8 safely")
    exp = {"T1": "ACCEPT", "T2": "BLOCK DEPLOY", "T3": "QUARANTINE BATCH", "T4": "BLOCK DEPLOY",
           "T5": "PARTIAL QUARANTINE", "T6": "QUARANTINE BATCH", "T7": "QUARANTINE BATCH", "T8": "PARTIAL QUARANTINE"}
    for x in E:
        tid = x["incident"].id
        check(x["result"]["decision"] == exp[tid], tid + " contract decision is " + exp[tid])
        check(x["eval"]["wrong_fraud"] == 0, tid + " contract: 0 corrupted fraud inputs")
        check(x["eval"]["broken_support"] == 0, tid + " contract: 0 broken support replies")
        check(x["eval"]["duplicates"] == 0, tid + " contract: 0 duplicates served")
        check(x["eval"]["fraud_flags"] == 3, tid + " contract: fraud flags stay at the true 3")
        check(x["result"]["findings"], tid + " contract: decision is explained by findings")
    for x in U:
        check(x["result"]["decision"] == "LOADED", x["incident"].id + " unprotected loads the batch unchecked")
    ux = {x["incident"].id: x for x in U}
    check(ux["T2"]["eval"]["fraud_flags"] == 198, "T2 unprotected fraud flags explode to 198")
    check(ux["T3"]["eval"]["fraud_flags"] == 198, "T3 unprotected fraud flags explode to 198")
    check(ux["T2"]["eval"]["wrong_fraud"] == 200 and ux["T2"]["eval"]["broken_support"] == 200, "T2 unprotected corrupts all 200 rows")
    check(ux["T6"]["eval"]["broken_support"] == 50, "T6 unprotected breaks 50 support replies")
    check(ux["T7"]["eval"]["stale_served"] is True, "T7 unprotected serves stale features")
    check(ux["T8"]["eval"]["duplicates"] == 4, "T8 unprotected serves 4 duplicate rows")
    check(ux["T5"]["eval"]["wrong_fraud"] == 22, "T5 unprotected serves 22 rows with unknown channel")
    check(ux["T4"]["eval"]["wrong_fraud"] == 69, "T4 unprotected serves 69 rows with string risk scores")
    ex = {x["incident"].id: x for x in E}
    check(ex["T5"]["result"]["quarantined"] == 22 and ex["T5"]["eval"]["served_rows"] == 178, "T5 quarantines 22, serves 178")
    check(ex["T8"]["result"]["quarantined"] == 7 and ex["T8"]["eval"]["served_rows"] == 197, "T8 quarantines 7, serves 197")
    check(ex["T3"]["result"]["quarantined"] == 200 and ex["T6"]["result"]["quarantined"] == 200, "T3 and T6 isolate the whole batch")
    check(all(ex[t]["result"]["fallback"] for t in ("T2", "T3", "T4", "T6", "T7")), "blocked batches fall back to last good snapshot")
    check(any("without downtime" in f for f in ex["T1"]["result"]["findings"]), "T1 evolution allowed without downtime")
    check(any("second line of defence" in f for f in ex["T4"]["result"]["findings"]), "T4 runtime validation is the second line of defence")

    # ---- SQLite tables
    check(q("SELECT COUNT(*) FROM quarantine_rows WHERE pipeline=?", UNPROTECTED)[0][0] == 0, "unprotected quarantines nothing")
    check(q("SELECT COUNT(*) FROM quarantine_rows WHERE pipeline=?", ENFORCED)[0][0] == 629, "629 quarantine entries")
    for tid, rule in (("T3", "distribution_shift"), ("T5", "enum_violation"), ("T6", "null_rate_sla"), ("T7", "freshness_sla"),
                      ("T8", "duplicate_primary_key"), ("T8", "range_violation")):
        check(q("SELECT COUNT(*) FROM quarantine_rows WHERE incident=? AND rule=?", tid, rule)[0][0] > 0, tid + " quarantine has " + rule)
    check(q("SELECT COUNT(DISTINCT incident) FROM quarantine_rows")[0][0] == 5, "5 incidents wrote to quarantine")
    check(q("SELECT COUNT(*) FROM feature_store WHERE pipeline=? AND channel='tap_to_pay'", ENFORCED)[0][0] == 0, "no tap_to_pay rows in enforced feature store")
    check(q("SELECT COUNT(*) FROM feature_store WHERE pipeline=? AND amount_usd < 0", ENFORCED)[0][0] == 0, "no negative amounts in enforced feature store")
    check(q("SELECT COUNT(*) FROM feature_store WHERE pipeline=? AND risk_score IN ('low','medium','high')", ENFORCED)[0][0] == 0, "no string risk scores in enforced feature store")
    check(q("SELECT COUNT(*) FROM feature_store WHERE pipeline=? AND support_reply LIKE 'BROKEN%'", ENFORCED)[0][0] == 0, "no broken support replies in enforced feature store")
    check(q("SELECT COUNT(*) FROM feature_store WHERE pipeline=? AND fraud_flag=1", ENFORCED)[0][0] == 24, "enforced fraud flags: 3 per incident x 8")
    check(q("SELECT COUNT(*) FROM feature_store WHERE pipeline=? AND channel='tap_to_pay'", UNPROTECTED)[0][0] == 22, "unprotected feature store holds 22 tap_to_pay rows")
    check(q("SELECT COUNT(*) FROM feature_store WHERE pipeline=? AND support_reply LIKE 'BROKEN%'", UNPROTECTED)[0][0] == 50, "unprotected feature store holds 50 broken replies")
    check(q("SELECT MAX(amount_usd) FROM feature_store WHERE pipeline=? AND incident='T3'", UNPROTECTED)[0][0] > 5000, "unprotected T3 stored cent values as dollars")
    check(q("SELECT COUNT(*) FROM feature_store WHERE pipeline=? AND incident='T1' AND loyalty_tier IS NOT NULL", ENFORCED)[0][0] == 200, "T1 loyalty_tier reaches the enforced feature store")
    check(q("SELECT COUNT(*) FROM batch_log")[0][0] == 16, "batch log has 16 decisions")

    # ---- determinism
    res2 = run_all()
    check([x["result"]["decision"] for x in res2[ENFORCED]] == [x["result"]["decision"] for x in E], "benchmark deterministic")

    # ---- clean public files: no private names or local paths (patterns built by concatenation so this scan never matches itself)
    forbidden = ["auto-" + "ontology-and-ossie", "tt-" + "a1i", "/work" + "space", "/ho" + "me/", "arch" + "ify"]
    files = [p for p in sorted(HERE.rglob("*")) if p.suffix in (".py", ".md", ".json", ".txt") and "__pycache__" not in p.parts]
    check(len(files) >= 6, "public files present")
    for p in files:
        txt = p.read_text(encoding="utf-8")
        for badstr in forbidden:
            check(badstr not in txt, "no forbidden string in " + p.name)

    print("ALL CHECKS PASSED: %d/%d" % (checks, checks))


if __name__ == "__main__":
    main()
