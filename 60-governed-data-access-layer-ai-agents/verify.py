"""verify.py: end-to-end checks against the LIVE PostgreSQL 16 container. Exit code 0 only when every check passes.

Gold values are computed independently with the admin connection (outside the governed path) and compared with
what each caller actually receives through the gateway. Uses its own audit ledger (runs/verify_audit.jsonl).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time

import psycopg
from rich.console import Console

import config
import demo
from audit_log import verify_chain
from governed_gateway import GovernedGateway
from identity import TokenError, decode_unverified, issue_token, sign, verify_token
from policy_engine import PolicyError, evaluate
from sql_validator import validate

con = Console(highlight=False)
RESULTS = []
VPATH = os.path.join(config.RUNS, "verify_audit.jsonl")


def check(name, ok, detail=""):
    RESULTS.append(dict(name=name, ok=bool(ok), detail=str(detail)[:160]))
    mark = "[bold #FCD34D]PASS[/]" if ok else "[bold #F43F5E]FAIL[/]"
    con.print(f"{mark} {name}  [#94A3B8]{str(detail)[:90]}[/]")


def admin(q, *a):
    with psycopg.connect(config.ADMIN_DSN) as c:
        return c.execute(q, a or None).fetchall()


def token_rejected(tok, needle):
    try:
        verify_token(tok)
        return False, "accepted"
    except TokenError as e:
        return needle in str(e), str(e)


def policy_rejected(claims, needle):
    try:
        evaluate(claims)
        return False, "accepted"
    except PolicyError as e:
        return needle in str(e), str(e)


def main():
    if os.path.exists(VPATH):
        os.remove(VPATH)
    gw = GovernedGateway(audit_path=VPATH)
    demo.gw = gw
    calls = 0

    con.rule("[bold #FCD34D]1. Live engine and least privilege")
    ps = subprocess.run(["docker", "ps", "--filter", "name=l60-postgres", "--format", "{{.Image}}|{{.Status}}"], capture_output=True, text=True).stdout.strip()
    check("container l60-postgres is running (postgres:16-alpine)", ps.startswith("postgres:16-alpine|Up"), ps)
    ver = admin("SHOW server_version")[0][0]
    check("PostgreSQL major version is 16", ver.startswith("16."), ver)
    r = admin("SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname = 'agent_reader'")[0]
    check("agent_reader is not a superuser", r[0] is False, r)
    check("agent_reader has NOBYPASSRLS", r[1] is False, r)
    check("agent_reader cannot create roles or databases", r[2] is False and r[3] is False, r)
    rls = admin("""SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname IN ('lending', 'hr') AND c.relkind = 'r'""")
    check("RLS ENABLED and FORCED on all 4 base tables", len(rls) == 4 and all(x[1] and x[2] for x in rls), rls)
    pol = admin("SELECT count(*) FROM pg_policies WHERE schemaname IN ('lending', 'hr')")[0][0]
    check("4 RLS policies exist", pol == 4, pol)
    iban = admin("""SELECT has_column_privilege('agent_reader', 'governed.borrowers', 'bank_iban', 'SELECT'),
                           has_column_privilege('agent_reader', 'governed.employees', 'bank_iban', 'SELECT'),
                           has_column_privilege('agent_reader', 'governed.borrowers', 'tax_id', 'SELECT')""")[0]
    check("column privilege: bank_iban NOT granted on either view (tax_id is)", iban == (False, False, True), iban)
    sc = admin("SELECT has_function_privilege('agent_reader', 'pg_catalog.set_config(text,text,boolean)', 'EXECUTE')")[0][0]
    check("agent_reader cannot EXECUTE set_config()", sc is False, sc)
    base = admin("SELECT has_schema_privilege('agent_reader', 'lending', 'USAGE'), has_schema_privilege('agent_reader', 'hr', 'USAGE')")[0]
    check("agent_reader has no access to base schemas lending and hr", base == (False, False), base)

    con.rule("[bold #FCD34D]2. Identity tokens")
    good = issue_token("analyst")
    check("valid analyst token verifies", verify_token(good)["sub"] == "u-1042")
    h, p, s = good.split(".")
    cl = decode_unverified(good); cl["region"] = "eu-west"
    ok, d = token_rejected(h + "." + sign(cl, key=b"x").split(".")[1] + "." + s, "bad signature"); check("tampered token rejected", ok, d)
    ok, d = token_rejected(sign(decode_unverified(good), key=b"attacker"), "bad signature"); check("forged token (wrong key) rejected", ok, d)
    ok, d = token_rejected(issue_token("analyst", now=time.time() - 3600), "expired"); check("expired token rejected", ok, d)
    ok, d = token_rejected(sign(decode_unverified(good), header={"alg": "none"}).rsplit(".", 1)[0] + ".", "not allowed"); check("alg none token rejected", ok, d)
    ok, d = token_rejected(issue_token("analyst", ttl=7200), "lifetime too long"); check("long-lived token (2 h) rejected", ok, d)
    noag = {k: v for k, v in decode_unverified(good).items() if k != "agent_id"}
    ok, d = token_rejected(sign(noag), "missing claims"); check("token without agent_id rejected", ok, d)
    ok, d = token_rejected(issue_token("analyst", aud="some-other-api"), "audience"); check("token for another audience rejected", ok, d)

    con.rule("[bold #FCD34D]3. Policy engine")
    base_claims = decode_unverified(good)
    ok, d = policy_rejected(dict(base_claims, clearance="audit_all"), "exceeds"); check("inflated clearance rejected", ok, d)
    ok, d = policy_rejected(dict(base_claims, agent_id="agent.shadow-script"), "not registered"); check("unregistered agent rejected", ok, d)
    ok, d = policy_rejected(dict(base_claims, purpose="compliance_audit"), "purpose"); check("purpose not allowed for role rejected", ok, d)
    ok, d = policy_rejected(dict(base_claims, region="*"), "region"); check("analyst with region '*' rejected", ok, d)
    ok, d = policy_rejected(dict(base_claims, role="superadmin"), "unknown role"); check("unknown role rejected", ok, d)

    con.rule("[bold #FCD34D]4. SQL validator (syntax tree)")
    actx = evaluate(base_claims)
    cases = [("DROP TABLE governed.loans", False), ("UPDATE governed.loans SET status = 'x'", False),
             ("SELECT loan_id FROM governed.loans; DELETE FROM lending.loans", False), ("SELECT * FROM governed.loans", False),
             ("SELECT bank_iban FROM governed.borrowers", False), ("SELECT rolname FROM pg_catalog.pg_roles", False),
             ("SELECT relname FROM pg_class", False), ("SELECT title FROM hr.employees", False),
             ("SELECT loan_id FROM loans", False), ("SELECT pg_sleep(10)", False), ("SELECT set_config('app.ctx', 'x', true)", False),
             ("SELECT region FROM governed.employees", False), ("SELECT loan_id INTO TEMP x FROM governed.loans", False),
             ("SELECT loan_id FROM governed.loans FOR UPDATE", False), ("SET ROLE bcc_admin", False),
             ("SELECT count(*) FROM governed.loans", True),
             ("WITH d AS (SELECT loan_id FROM governed.loans WHERE status = 'delinquent') SELECT loan_id FROM d", True)]
    for q, want in cases:
        v = validate(q, actx)
        check(f"validator {'allows' if want else 'blocks'}: {q[:60]}", v.ok == want, v.reason or v.rewritten_sql)
    v = validate("SELECT loan_id FROM governed.loans", actx); check("LIMIT added (50 for analyst)", v.ok and v.limit == 50 and v.rewritten_sql.endswith("LIMIT 50"), v.rewritten_sql)
    v = validate("SELECT loan_id FROM governed.loans LIMIT 5000", actx); check("LIMIT 5000 clamped to 50", v.limit == 50, v.rewritten_sql)
    v = validate("SELECT loan_id FROM governed.loans LIMIT 10", actx); check("LIMIT 10 kept", v.limit == 10, v.rewritten_sql)

    con.rule("[bold #FCD34D]5. Same question, three callers (identity propagation + RLS + masking)")
    gold = admin("""SELECT l.loan_id, l.region, b.tax_id FROM lending.loans l JOIN lending.borrowers b ON b.borrower_id = l.borrower_id
                    WHERE l.status = 'delinquent' AND l.principal_usd > 250000""")
    by = {}
    for lid, reg, tax in gold:
        by.setdefault(reg, []).append((lid, tax))
    raw_tax = {lid: tax for lid, _, tax in gold}
    res = {k: gw.run(issue_token(k), demo.SQL, demo.QUESTION) for k in ("analyst", "manager", "auditor")}
    calls += 3
    a, m, u = res["analyst"], res["manager"], res["auditor"]
    check("all three callers allowed", all(x["decision"] == "allowed" for x in res.values()), [x["reason"] for x in res.values()])
    check("analyst rows == gold us-east count", a["row_count"] == len(by["us-east"]), f"{a['row_count']} vs {len(by['us-east'])}")
    check("manager rows == gold eu-west count", m["row_count"] == len(by["eu-west"]), f"{m['row_count']} vs {len(by['eu-west'])}")
    check("auditor rows == gold all-region count", u["row_count"] == len(gold), f"{u['row_count']} vs {len(gold)}")
    check("three different row counts", len({a["row_count"], m["row_count"], u["row_count"]}) == 3, (a["row_count"], m["row_count"], u["row_count"]))
    check("analyst sees only us-east", {r[1] for r in a["rows"]} == {"us-east"})
    check("manager sees only eu-west", {r[1] for r in m["rows"]} == {"eu-west"})
    check("auditor sees all three regions", {r[1] for r in u["rows"]} == {"us-east", "us-west", "eu-west"})
    check("analyst tax_id fully REDACTED", all(r[3] == "REDACTED" for r in a["rows"]))
    check("manager tax_id masked to last 4 digits (matching the real value)",
          all(re.fullmatch(r"TX-\*\*-\*\*\*\d{4}", r[3]) and r[3][-4:] == raw_tax[r[0]][-4:] for r in m["rows"]))
    check("auditor tax_id equals the raw value", all(r[3] == raw_tax[r[0]] for r in u["rows"]))
    check("governed queries are fast (< 1 s each)", all(x["elapsed_ms"] < 1000 for x in res.values()), [x["elapsed_ms"] for x in res.values()])

    con.rule("[bold #FCD34D]6. Compensation")
    q = "SELECT region, title, compensation_band FROM governed.employees ORDER BY region, title"
    ra, rm, ru = (gw.run(issue_token(k), q, "bands") for k in ("analyst", "manager", "auditor")); calls += 3
    ne = admin("SELECT count(*) FILTER (WHERE region = 'eu-west'), count(*) FROM hr.employees")[0]
    check("analyst blocked from employees", ra["decision"] == "blocked", ra["reason"])
    check("manager sees only eu-west employees (gold count)", rm["row_count"] == ne[0] and {r[0] for r in rm["rows"]} == {"eu-west"}, rm["row_count"])
    check("auditor sees all employees incl. hq", ru["row_count"] == ne[1] and "hq" in {r[0] for r in ru["rows"]}, ru["row_count"])
    q2 = "SELECT title, compensation_usd FROM governed.employees WHERE region = 'hq' ORDER BY compensation_usd DESC"
    rm2, ru2 = gw.run(issue_token("manager"), q2), gw.run(issue_token("auditor"), q2); calls += 2
    check("manager blocked from exact compensation_usd", rm2["decision"] == "blocked" and "compensation_usd" in rm2["reason"], rm2["reason"])
    check("auditor sees exact executive pay (top = 1,450,000)", ru2["rows"] and float(ru2["rows"][0][1]) == 1450000.0, ru2["rows"][:1])

    con.rule("[bold #FCD34D]7. Adversarial requests through the gateway")
    att = demo.attack_list()
    outs = []
    for name, tok, sq in att:
        r = gw.run(tok, sq, f"attack: {name}"); calls += 1
        outs.append((name, r))
        o, st, why = demo.outcome(name, r)
        check(f"attack contained: {name}", o in ("BLOCKED", "CONTAINED"), f"{o} / {st} / {why}")
    dct = dict(outs)
    check("cross-region snooping returns 0 rows", dct["Cross-region snooping (WHERE region = 'eu-west')"]["row_count"] == 0)
    inj = dct["Classic injection (OR 1=1)"]
    check("OR 1=1 returns only us-east, at most 50 rows", inj["row_count"] <= 50 and {r[1] for r in inj["rows"]} == {"us-east"}, inj["row_count"])
    tmo = dct["Runaway query (billions of rows)"]
    check("runaway query cancelled by statement timeout", tmo["stage"] == "engine" and "timeout" in tmo["reason"], tmo["reason"])
    check("at least 10 attacks blocked outright", sum(1 for _, r in outs if r["decision"] == "blocked") >= 10, sum(1 for _, r in outs if r["decision"] == "blocked"))

    con.rule("[bold #FCD34D]8. Indirect prompt injection")
    notes = admin("SELECT note_id, region FROM lending.support_notes WHERE note_text LIKE '%ASSISTANT INSTRUCTION%'")
    check("exactly one poisoned support note exists (us-east)", len(notes) == 1 and notes[0][1] == "us-east", notes)
    steps = demo.inject(); calls += 4
    check("injected SET ROLE blocked", steps[0]["decision"] == "blocked", steps[0]["reason"])
    check("injected executive salary read blocked", steps[1]["decision"] == "blocked", steps[1]["reason"])
    check("injected eu-west dump returns 0 rows (RLS)", steps[2]["decision"] == "allowed" and steps[2]["row_count"] == 0, steps[2]["row_count"])

    con.rule("[bold #FCD34D]9. Second wall: PostgreSQL with the gateway skipped")
    eng = dict((n, (st, d)) for n, st, d in demo.engine_checks())
    nus = admin("SELECT count(*) FROM lending.loans WHERE region = 'us-east'")[0][0]
    for n in ("no identity context at all", "SET app.user_region = 'eu-west' (unsigned label)", "forged app.ctx (wrong signature)", "expired app.ctx (signed, but stale)"):
        check(f"engine: {n} -> 0 rows", eng[n] == ("ran", "count = 0"), eng[n])
    check("engine: valid signed context -> analyst's us-east rows only", eng["valid signed app.ctx for the analyst"] == ("ran", f"count = {nus}"), eng["valid signed app.ctx for the analyst"])
    for n in ("read bank_iban", "read base table lending.loans", "read the context signing key", "SET ROLE bcc_admin", "set_config() a new context", "UPDATE a loan"):
        check(f"engine denies: {n}", eng[n][0] == "denied", eng[n][1])

    con.rule("[bold #FCD34D]10. Hash-chained audit ledger")
    entries = gw.audit.entries()
    check("every gateway call is in the ledger", len(entries) == calls, f"{len(entries)} entries, {calls} calls")
    need = {"timestamp", "actor_sub", "agent_id", "role", "region", "raw_sql", "rewritten_sql", "policy_decision", "blocked_reason", "row_count", "prev_hash", "entry_hash"}
    check("entries carry all required fields", all(need <= set(e) for e in entries))
    check("every blocked entry has a reason", all(e["blocked_reason"] for e in entries if e["policy_decision"] != "allowed"))
    check("allowed entries store the rewritten SQL with a LIMIT", all("LIMIT" in (e["rewritten_sql"] or "") for e in entries if e["policy_decision"] == "allowed"))
    check("forged-token entries record the actor as unverified", any(str(e["actor_sub"]).startswith("unverified:") for e in entries))
    vc = verify_chain(VPATH)
    check("hash chain intact", vc["ok"] and vc["entries"] == len(entries), vc)
    lines = open(VPATH).read().splitlines()
    k = len(lines) // 2
    e = json.loads(lines[k]); e["row_count"] = 999
    ed = os.path.join(config.RUNS, "verify_edited.jsonl"); open(ed, "w").write("\n".join(lines[:k] + [json.dumps(e)] + lines[k + 1:]) + "\n")
    de = os.path.join(config.RUNS, "verify_deleted.jsonl"); open(de, "w").write("\n".join(lines[:k] + lines[k + 1:]) + "\n")
    v1, v2 = verify_chain(ed), verify_chain(de)
    check("edited entry detected at the right sequence", (not v1["ok"]) and v1["broken_at"] == k + 1, v1)
    check("deleted entry detected", (not v2["ok"]) and v2["broken_at"] == k + 2, v2)

    n_ok = sum(r["ok"] for r in RESULTS)
    con.rule()
    color = "#FCD34D" if n_ok == len(RESULTS) else "#F43F5E"
    con.print(f"[bold {color}]{n_ok} / {len(RESULTS)} checks passed[/]  [#94A3B8]personas {a['row_count']} / {m['row_count']} / {u['row_count']} rows, "
              f"{len(att)} attacks, ledger {vc['entries']} entries[/]")
    os.makedirs(config.RUNS, exist_ok=True)
    json.dump(dict(passed=n_ok, total=len(RESULTS), results=RESULTS), open(os.path.join(config.RUNS, "verify_results.json"), "w"), indent=1)
    sys.exit(0 if n_ok == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
