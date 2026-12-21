"""Rich CLI for the Harborline Payments data contract demo (fictional fintech, synthetic data).

Usage:
  python benchmark.py story        # The silent checkout change: amount_usd renamed, merchant_category missing
  python benchmark.py contract     # The v1.0 data contract: schema, units, enums, ranges, quality SLAs
  python benchmark.py evolve       # Schema evolution: v1.0, backward-compatible v1.1, breaking v2.0
  python benchmark.py compat       # Backward compatibility gate (CI diff) on four contract proposals
  python benchmark.py validate T5  # Runtime validation of one incident batch
  python benchmark.py quality T3   # Data quality checks: freshness, null rate, duplicates, distribution
  python benchmark.py incident T2  # Deep dive: both pipelines on one incident
  python benchmark.py quarantine   # The dead-letter quarantine table
  python benchmark.py scorecard    # Full 8-incident head-to-head scorecard
"""
from __future__ import annotations
import json
import sys

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from contracts import CONTRACT_DIR, check_compatibility, check_quality, connect, load_contract, validate_batch
from pipeline import ENFORCED, UNPROTECTED, fraud_score, incidents, run_all, support_reply
from setup_data import baseline_rows

console = Console(width=146, height=45)
CYAN = "#22D3EE"
CORAL = "#FB7185"
SLATE = "#94A3B8"
HDR = "bold #F8FAFC on #1E293B"


def _inc(tid):
    tid = (tid or "T1").upper()
    for i in incidents():
        if i.id == tid:
            return i
    console.print("Unknown incident " + tid + ". Use T1..T8.")
    sys.exit(1)


def show_story():
    base = baseline_rows()
    story = base[7]
    t2 = _inc("T2")
    renamed = next(r for r in t2.rows if r["txn_id"] == story["txn_id"])
    t6 = _inc("T6")
    nulls = sum(1 for r in t6.rows if r["merchant_category"] is None)
    t = Table(title="[bold " + CORAL + "]Opening Story: A Silent Checkout Change at Harborline Payments[/]",
              box=box.ROUNDED, border_style=CORAL, header_style=HDR, show_lines=True)
    t.add_column("Step", style="bold " + CORAL, width=26)
    t.add_column("What Happens", width=104)
    t.add_row("1 Upstream change", "The checkout service renames amount_usd to amount_cents and stops populating merchant_category.")
    t.add_row("2 No error raised", "The pipeline loads the batch normally. Nothing crashes, no alert fires.")
    t.add_row("3 Fraud AI misreads", story["txn_id"] + " was $" + format(story["amount_usd"], ",.2f") + ". The Fraud AI now reads amount_cents = "
              + format(renamed["amount_cents"], ",") + " as dollars: $" + format(renamed["amount_cents"], ",.2f") + " (100x).")
    t.add_row("4 Fraud storm", "Fraud flags jump from " + str(sum(fraud_score(r) for r in base)) + " to "
              + str(sum(fraud_score(r) for r in t2.rows)) + " of " + str(len(base)) + " transactions: a false positive storm.")
    t.add_row("5 Support AI breaks", str(nulls) + " of " + str(len(t6.rows)) + " rows (" + format(nulls / len(t6.rows), ".0%")
              + ") have no merchant_category. Example reply: " + support_reply(next(r for r in t6.rows if r["merchant_category"] is None)))
    console.print(t)


def show_contract():
    c = load_contract("1.0")
    t = Table(title="[bold " + CYAN + "]Data Contract " + c["contract"] + " v" + c["version"] + "  (producer: " + c["producer"]
              + ", consumers: " + ", ".join(c["consumers"]) + ")[/]", box=box.ROUNDED, border_style=CYAN, header_style=HDR)
    for h, w in (("Field", 20), ("Type", 10), ("Required", 9), ("Unit", 6), ("Allowed Values / Range", 44), ("Quality Rule", 30)):
        t.add_column(h, width=w)
    q = c["quality"]
    for name, s in c["fields"].items():
        allowed = ", ".join(s["enum"]) if "enum" in s else ""
        if "minimum" in s:
            allowed = (allowed + "  " if allowed else "") + "min " + str(s["minimum"]) + ", max " + format(s["maximum"], ",g")
        if s.get("nullable"):
            allowed += "  (nullable)"
        rule = ""
        if name == c["primary_key"]:
            rule = "primary key, unique"
        if name in q["null_rate_max"]:
            rule = "null rate <= " + format(q["null_rate_max"][name], ".0%")
        if name in q["distribution"]:
            rule = "median within " + str(q["distribution"][name]["median_ratio_max"]) + "x baseline (" + str(q["distribution"][name]["baseline_median"]) + ")"
        t.add_row(name, s["type"], "yes" if s["required"] else "no", s.get("unit", ""), allowed, rule)
    console.print(t)
    console.print("[" + CYAN + "]Batch rules:[/] freshness SLA " + str(q["freshness_sla_minutes"])
                  + " min   |   duplicate primary keys: quarantine the duplicate row   |   bad rows go to quarantine_rows (dead-letter table)")


def show_evolve():
    t = Table(title="[bold " + CYAN + "]Schema Evolution with Semantic Versions (MAJOR.MINOR)[/]", box=box.ROUNDED,
              border_style=CYAN, header_style=HDR, show_lines=True)
    for h, w in (("Version", 8), ("Change", 44), ("Compatibility", 22), ("Required Bump", 14), ("Migration", 36)):
        t.add_column(h, width=w)
    v10, v11, v20 = load_contract("1.0"), load_contract("1.1"), load_contract("2.0")
    g1 = check_compatibility(v10, v11)
    g2 = check_compatibility(v11, v20)
    t.add_row("v1.0", "Baseline contract: 8 fields, amount_usd in USD", "baseline", "none", "none")
    t.add_row("v1.1", "; ".join(c["detail"] for c in g1["changes"]), "[" + CYAN + "]backward compatible[/]", g1["required_bump"],
              "none: old producers omit it, default applies")
    t.add_row("v2.0", "; ".join(c["detail"] for c in g2["changes"]), "[" + CORAL + "]breaking[/]", g2["required_bump"],
              "dual-write for " + str(v20["migration"]["window_days"]) + " days")
    console.print(t)
    console.print(Panel(json.dumps(v20["migration"], indent=2), title="[bold " + CYAN + "]v2.0 migration plan[/]", border_style=CYAN))


def show_compat():
    props = [("1.0", "additive_v1_1", "Add optional loyalty_tier"),
             ("1.0", "rename_as_minor", "Rename amount_usd to amount_cents as v1.2"),
             ("1.0", "risk_score_to_string", "Change risk_score number to string as v1.2"),
             ("1.1", "breaking_v2_0_with_migration", "Rename to amount_cents as v2.0 + dual-write")]
    t = Table(title="[bold " + CYAN + "]Backward Compatibility Gate: check_compatibility(old, new) in CI[/]", box=box.ROUNDED,
              border_style=CYAN, header_style=HDR, show_lines=True)
    for h, w in (("Proposal", 42), ("Old", 5), ("New", 5), ("Diff Findings", 48), ("Verdict", 10)):
        t.add_column(h, width=w)
    for old, key, label in props:
        p = json.loads((CONTRACT_DIR / ("proposal_" + key + ".json")).read_text())
        g = check_compatibility(load_contract(old), p)
        det = "\n".join(c["detail"] + (" [breaking]" if c["breaking"] else " [compatible]") for c in g["changes"])
        if g["issues"]:
            det += "\n" + "\n".join(g["issues"])
        col = CYAN if g["allowed"] else CORAL
        t.add_row(label, "v" + old, "v" + p["version"], det, "[bold " + col + "]" + g["verdict"] + "[/]")
    console.print(t)


def show_validate(tid):
    inc = _inc(tid)
    c = load_contract("1.0")
    v = validate_batch(inc.rows, c)
    t = Table(title="[bold " + CYAN + "]Runtime Validation: validate_batch for " + inc.id + ": " + inc.title + "[/]",
              box=box.ROUNDED, border_style=CYAN, header_style=HDR, show_lines=True)
    for h, w in (("Check", 28), ("Result", 90)):
        t.add_column(h, width=w)
    t.add_row("Columns in batch", ", ".join(v["columns"]))
    t.add_row("Structure", "\n".join(s["detail"] for s in v["structural"]) or "[" + CYAN + "]all required columns present[/]")
    if v["unknown_columns"]:
        t.add_row("Unknown columns", ", ".join(v["unknown_columns"]))
    by_rule = {}
    for i, iss in v["row_issues"].items():
        for x in iss:
            by_rule.setdefault(x["rule"], []).append((inc.rows[i]["txn_id"], x["detail"]))
    if by_rule:
        for rule, items in by_rule.items():
            ex = "; ".join(d for _, d in items[:2])
            t.add_row("Row check: " + rule, "[" + CORAL + "]" + str(len(items)) + " rows[/]   e.g. " + ex)
    elif not v["structural"]:
        t.add_row("Row checks", "[" + CYAN + "]types, enums, ranges and required fields all valid[/]")
    console.print(t)


def show_quality(tid):
    inc = _inc(tid)
    c = load_contract("1.0")
    q = check_quality(inc.rows, c, inc.produced_at)
    t = Table(title="[bold " + CYAN + "]Data Quality: check_quality for " + inc.id + ": " + inc.title + "[/]",
              box=box.ROUNDED, border_style=CYAN, header_style=HDR, show_lines=True)
    for h, w in (("Quality Check", 32), ("Measured", 50), ("Status", 24)):
        t.add_column(h, width=w)
    rules = {b["rule"]: b["detail"] for b in q["batch_issues"]}
    ok = "[" + CYAN + "]OK[/]"
    bad = "[" + CORAL + "]BREACH[/]"
    t.add_row("Freshness SLA (60 min)", "batch age " + format(q["age_minutes"], ".0f") + " min (produced " + inc.produced_at[11:16] + ", now 15:00)",
              bad if "freshness_sla" in rules else ok)
    for col, rate in q["null_rates"].items():
        t.add_row("Null rate: " + col, format(rate, ".0%") + " null (SLA 5%)", bad if "null_rate_sla" in rules else ok)
    for col, s in q["stats"].items():
        t.add_row("Distribution: " + col, "median " + format(s["median"], ",.2f") + " vs baseline " + format(s["baseline_median"], ",.2f")
                  + " = " + format(s["ratio"], ".1f") + "x (limit 3.0x)", bad if "distribution_shift" in rules else ok)
    dups = sum(1 for fl in q["row_flags"].values() for x in fl if x["rule"] == "duplicate_primary_key")
    t.add_row("Duplicate primary keys", str(dups) + " duplicate rows", "[" + CORAL + "]" + str(dups) + " QUARANTINED[/]" if dups else ok)
    console.print(t)
    for b in q["batch_issues"]:
        console.print("[" + CORAL + "]Batch isolated:[/] " + b["detail"])


def show_incident(tid):
    inc = _inc(tid)
    res = run_all()
    console.print(Panel("[bold #F8FAFC]" + inc.id + ": " + inc.title + "[/]\n[" + SLATE + "]Pillar:[/] " + inc.pillar
                        + "    [" + SLATE + "]Rows in batch:[/] " + str(len(inc.rows)) + "    [" + SLATE + "]Produced:[/] " + inc.produced_at.replace("T", " "),
                        border_style=CORAL, title="[bold #F8FAFC]Incident Deep Dive[/]"))
    t = Table(box=box.ROUNDED, border_style=CYAN, header_style=HDR, show_lines=True)
    for h, w in (("Pipeline", 30), ("Decision", 19), ("Fraud Flags", 11), ("Downstream AI Impact", 62)):
        t.add_column(h, width=w)
    for name in (UNPROTECTED, ENFORCED):
        x = next(r for r in res[name] if r["incident"].id == inc.id)
        e, rr = x["eval"], x["result"]
        v = "[bold " + (CYAN if e["passed"] else CORAL) + "]" + ("PASS" if e["passed"] else "FAIL") + "[/]"
        impact = []
        if e["wrong_fraud"]:
            impact.append(str(e["wrong_fraud"]) + " rows with corrupted fraud inputs")
        if e["broken_support"]:
            impact.append(str(e["broken_support"]) + " broken support replies")
        if e["duplicates"]:
            impact.append(str(e["duplicates"]) + " duplicate rows served")
        if e["stale_served"]:
            impact.append("stale features served to the AI")
        if not impact:
            impact.append("0 broken AI outputs" + (" (last good snapshot served)" if rr["fallback"] else ""))
        body = "; ".join(impact)
        if rr["findings"]:
            body += "\n[" + SLATE + "]" + "\n".join(rr["findings"]) + "[/]"
        ex = rr["served"][:0]
        t.add_row(name + "\n" + v, rr["decision"], str(e["fraud_flags"]) + " / " + str(e["served_rows"]), body)
    console.print(t)
    if inc.id in ("T2", "T3"):
        sid = baseline_rows()[7]["txn_id"]
        u = next(r for r in res[UNPROTECTED] if r["incident"].id == inc.id)["result"]["served"]
        row = next(r for r in u if r["txn_id"] == sid)
        console.print("[" + CORAL + "]Story transaction " + sid + " in the unprotected feature store:[/] fraud_flag="
                      + str(fraud_score(row)) + "   support reply: " + support_reply(row))


def show_quarantine():
    run_all()
    c = connect()
    t = Table(title="[bold " + CYAN + "]Dead-Letter Quarantine: quarantine_rows (Contract-Enforced AI Pipeline)[/]",
              box=box.ROUNDED, border_style=CYAN, header_style=HDR)
    for h, w in (("Incident", 9), ("Stage", 11), ("Rule", 22), ("Rows", 6), ("Example Detail", 72)):
        t.add_column(h, width=w)
    for r in c.execute("SELECT incident, stage, rule, COUNT(DISTINCT txn_id || row_json) n, MIN(detail) d FROM quarantine_rows GROUP BY incident, stage, rule ORDER BY incident, rule"):
        t.add_row(r["incident"], r["stage"], r["rule"], str(r["n"]), r["d"])
    console.print(t)
    tot = c.execute("SELECT COUNT(*) FROM quarantine_rows").fetchone()[0]
    leaks = c.execute("SELECT COUNT(*) FROM feature_store WHERE pipeline=? AND (channel='tap_to_pay' OR amount_usd < 0 OR risk_score IN ('low','medium','high'))", (ENFORCED,)).fetchone()[0]
    console.print("[" + CYAN + "]Quarantine entries:[/] " + str(tot) + "    [" + CYAN + "]Bad rows that reached the contract-enforced feature store:[/] " + str(leaks))
    c.close()


def show_scorecard():
    res = run_all()
    t = Table(title="[bold " + CORAL + "]Head-to-Head Scorecard: 8 Schema-Change and Data-Quality Incidents (Harborline Payments)[/]",
              box=box.ROUNDED, border_style=CORAL, header_style=HDR, show_lines=True)
    t.add_column("Incident", style="bold", width=62)
    t.add_column(UNPROTECTED, justify="center", width=30)
    t.add_column(ENFORCED, justify="center", width=32)
    for i, inc in enumerate(incidents()):
        cells = []
        for name in (UNPROTECTED, ENFORCED):
            x = res[name][i]
            if x["eval"]["passed"]:
                lab = "PASS" if name == UNPROTECTED else "PASS (" + x["result"]["decision"] + ")"
                cells.append("[bold " + CYAN + "]" + lab + "[/]")
            else:
                cells.append("[bold " + CORAL + "]FAIL (silent corruption)[/]" if inc.id != "T7" else "[bold " + CORAL + "]FAIL (stale features)[/]")
        t.add_row(inc.id + ": " + inc.title, *cells)
    console.print(t)
    s = Table(title="[bold " + CYAN + "]Summary Metrics (Local Python + SQLite + Deterministic Fraud and Support AI, No External LLM)[/]",
              box=box.ROUNDED, border_style=CYAN, header_style=HDR)
    s.add_column("Pipeline", style="bold", width=32)
    for h in ("Handled Safely", "Silent Corruptions", "Corrupted Fraud Inputs", "Broken Support Replies", "Duplicates Served", "Quarantined Rows"):
        s.add_column(h, justify="center", width=15)
    for name in (UNPROTECTED, ENFORCED):
        rs = res[name]
        style = CYAN if name == ENFORCED else CORAL
        s.add_row("[" + style + "]" + name + "[/]", "[" + style + "]" + str(sum(x["eval"]["passed"] for x in rs)) + " / " + str(len(rs)) + "[/]",
                  str(sum(not x["eval"]["passed"] for x in rs)), str(sum(x["eval"]["wrong_fraud"] for x in rs)),
                  str(sum(x["eval"]["broken_support"] for x in rs)), str(sum(x["eval"]["duplicates"] for x in rs)),
                  str(sum(x["result"]["quarantined"] for x in rs)))
    console.print(s)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "scorecard"
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    fn = {"story": show_story, "contract": show_contract, "evolve": show_evolve, "compat": show_compat,
          "quarantine": show_quarantine, "scorecard": show_scorecard}.get(cmd)
    if fn:
        fn()
    elif cmd == "validate":
        show_validate(arg)
    elif cmd == "quality":
        show_quality(arg)
    elif cmd == "incident":
        show_incident(arg)
    else:
        print(__doc__)
        sys.exit(1)
