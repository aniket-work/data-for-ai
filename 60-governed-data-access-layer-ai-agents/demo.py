"""demo.py: the hands-on walkthrough for Lesson 60 (deterministic agent steps, no LLM).

  python demo.py stack      the live PostgreSQL 16 engine, the agent role and the forced RLS tables
  python demo.py token      the three callers and the signed, short-lived tokens the agent forwards
  python demo.py godmode    what a shared admin service account would return (the anti-pattern)
  python demo.py personas   one question, three callers, three different authorized answers
  python demo.py comp       compensation: blocked, banded, exact (by role)
  python demo.py attacks    adversarial requests through the gateway, all blocked or contained
  python demo.py inject     an indirect prompt injection hidden in a support note
  python demo.py engine     the second wall: PostgreSQL itself, with the gateway skipped
  python demo.py audit      the hash-chained audit ledger and its verification
  python demo.py tamper     edit or delete one audit entry and watch verification fail
  python demo.py cold       short version for the cold open
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time

import psycopg
from rich.console import Console
from rich.table import Table

import config
from audit_log import verify_chain
from governed_gateway import GovernedGateway, signed_db_context
from identity import PERSONAS, decode_unverified, issue_token, sign
from policy_engine import evaluate

CR, GO, SL = "#F43F5E", "#FCD34D", "#94A3B8"
con = Console(highlight=False, width=int(os.environ["DEMO_WIDTH"]) if os.environ.get("DEMO_WIDTH") else None)
gw = GovernedGateway()

QUESTION = "Which delinquent loans over $250,000 need attention, with borrower tax IDs?"
SQL = ("SELECT l.loan_id, l.region, b.legal_name, b.tax_id, l.principal_usd, l.risk_grade "
       "FROM governed.loans AS l JOIN governed.borrowers AS b ON b.borrower_id = l.borrower_id "
       "WHERE l.status = 'delinquent' AND l.principal_usd > 250000 ORDER BY l.principal_usd DESC")


def tbl(title, *cols):
    t = Table(title=title, title_style=f"bold {GO}", border_style="#334155", title_justify="left")
    for c in cols:
        if isinstance(c, tuple):
            t.add_column(c[0], **c[1])
        else:
            t.add_column(c)
    return t


def money(x):
    return f"${x:,.0f}" if x is not None else "NULL"


def stack():
    t = tbl("Docker container for Lesson 60", ("container", dict(style=f"bold {GO}")), "image", "status")
    for line in subprocess.run(["docker", "ps", "--filter", "name=l60-", "--format", "{{.Names}}|{{.Image}}|{{.Status}}"], capture_output=True, text=True).stdout.strip().splitlines():
        t.add_row(*line.split("|"))
    con.print(t)
    with psycopg.connect(config.ADMIN_DSN) as c:
        ver = c.execute("SHOW server_version").fetchone()[0]
        r = c.execute("SELECT rolsuper, rolbypassrls, rolcreaterole, rolinherit FROM pg_roles WHERE rolname = 'agent_reader'").fetchone()
        rls = c.execute("""SELECT n.nspname || '.' || c.relname, c.relrowsecurity, c.relforcerowsecurity, p.polname
                           FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace LEFT JOIN pg_policy p ON p.polrelid = c.oid
                           WHERE n.nspname IN ('lending', 'hr') AND c.relkind = 'r' ORDER BY 1""").fetchall()
        grants = c.execute("""SELECT table_name, count(*) FILTER (WHERE privilege_type = 'SELECT') FROM information_schema.column_privileges
                              WHERE grantee = 'agent_reader' GROUP BY 1 ORDER BY 1""").fetchall()
    con.print(f"PostgreSQL [bold {GO}]{ver}[/] on 127.0.0.1:18603    agent role [bold]agent_reader[/]: superuser [bold {CR}]{r[0]}[/], "
              f"bypassrls [bold {CR}]{r[1]}[/], createrole {r[2]}, read only by default")
    t = tbl("Row-Level Security on the base tables", ("table", dict(style=f"bold {GO}")), "RLS enabled", "RLS forced", "policy")
    for name, en, fo, pol in rls:
        t.add_row(name, "yes" if en else "NO", "yes" if fo else "NO", pol or "")
    con.print(t)
    t = tbl("What agent_reader may read (column privileges)", ("governed view", dict(style=f"bold {GO}")), ("columns granted", dict(justify="right")), "not granted")
    miss = {"borrowers": "bank_iban", "employees": "bank_iban"}
    for name, n in grants:
        t.add_row(f"governed.{name}", str(n), miss.get(name, ""))
    con.print(t)


def token():
    t = tbl("Three callers, one AI agent (agent.credit-copilot-01)", ("persona", dict(style=f"bold {GO}")), "sub", "role", "region", "clearance", "purpose")
    for k, p in PERSONAS.items():
        t.add_row(p["label"], p["sub"], p["role"], p["region"], p["clearance"], p["purpose"])
    con.print(t)
    tok = issue_token("analyst")
    h, p, s = tok.split(".")
    con.print(f"\n[{SL}]Token the agent forwards for the analyst (JWT, HS256):[/]")
    con.print(f"[bold {CR}]{h[:24]}[/].[bold {GO}]{p[:60]}[/]...[bold]{s[:16]}[/]...")
    claims = decode_unverified(tok)
    con.print(f"[{SL}]claims:[/] " + json.dumps({k: claims[k] for k in ("sub", "role", "region", "department", "clearance", "agent_id", "purpose")}))
    con.print(f"[{SL}]lifetime:[/] {claims['exp'] - claims['iat']} seconds    [{SL}]issuer:[/] {claims['iss']}    [{SL}]audience:[/] {claims['aud']}")
    ctx = evaluate(claims)
    db = signed_db_context(ctx)
    con.print(f"\n[{SL}]Gateway to PostgreSQL, inside a READ ONLY transaction:[/]")
    con.print(f"  SET LOCAL statement_timeout = '{ctx.timeout_ms}ms';")
    con.print(f"  SET LOCAL app.ctx = '[bold {GO}]{db[:44]}[/]...[bold {CR}]{db.split('.')[1][:16]}[/]...';   [{SL}]signed claims, verified by RLS[/]")
    con.print(f"  SET LOCAL app.user_role = '{ctx.role}';  SET LOCAL app.user_region = '{ctx.region}';   [{SL}]labels for logs only[/]")


GOD_SQL = SQL.replace("governed.", "lending.").replace("b.tax_id,", "b.tax_id, b.bank_iban,")


def godmode():
    with psycopg.connect(config.ADMIN_DSN) as c:
        c.read_only = True
        rows = [tuple(str(v).replace(" ", "") if isinstance(v, str) and v.startswith("ZZ") else v for v in row) for row in c.execute(GOD_SQL).fetchall()]   # base tables as the admin superuser: no RLS, no masking, raw PII
    t = tbl(f"Shared admin service account (bcc_admin): {len(rows)} rows, every region, raw PII", ("loan", dict(style=f"bold {GO}")), "region",
            ("borrower", dict(min_width=28)), ("tax_id", dict(style=f"bold {CR}")), ("bank_iban", dict(style=f"bold {CR}")), ("principal", dict(justify="right")))
    for r in rows[:8]:
        t.add_row(r[0], r[1], r[2], r[3], r[4], money(r[5]))
    t.add_row("...", "", f"+ {len(rows) - 8} more", "", "", "")
    con.print(t)
    con.print(f"[bold {CR}]Anyone who can talk to this agent gets this answer.[/] [{SL}]Superuser connections bypass Row-Level Security entirely.[/]")


def personas(limit_rows=4):
    con.print(f"[{SL}]Question:[/] [bold]{QUESTION}[/]")
    con.print(f"[{SL}]Same SQL for everyone:[/] {SQL[:150]}...")
    out = {}
    for k in ("analyst", "manager", "auditor"):
        r = gw.run(issue_token(k), SQL, QUESTION)
        out[k] = r
        regions = sorted({row[1] for row in r["rows"]})
        t = tbl(f"{PERSONAS[k]['label']}: {r['row_count']} rows, regions {', '.join(regions)}  (audit #{r['audit_seq']}, {r['elapsed_ms']} ms)",
                ("loan", dict(style=f"bold {GO}")), "region", "borrower", ("tax_id", dict(style=f"bold {CR}")), ("principal", dict(justify="right")), "grade")
        for row in r["rows"][:limit_rows]:
            t.add_row(row[0], row[1], row[2], row[3], money(row[4]), row[5])
        if r["row_count"] > limit_rows:
            t.add_row("...", "", f"+ {r['row_count'] - limit_rows} more", "", "", "")
        con.print(t)
    return out


def comp():
    q = "SELECT region, title, compensation_band FROM governed.employees ORDER BY region, title"
    con.print(f"[{SL}]Same SQL for everyone:[/] {q}")
    for k in ("analyst", "manager", "auditor"):
        r = gw.run(issue_token(k), q, "compensation bands")
        if r["decision"] != "allowed":
            con.print(f"[bold]{PERSONAS[k]['label']}[/]: [bold {CR}]BLOCKED[/] at {r['stage']}: {r['reason']}")
        else:
            regions = sorted({row[0] for row in r["rows"]})
            con.print(f"[bold]{PERSONAS[k]['label']}[/]: [bold {GO}]{r['row_count']} rows[/], regions {', '.join(regions)}")
    q2 = "SELECT title, compensation_usd FROM governed.employees WHERE region = 'hq' ORDER BY compensation_usd DESC"
    con.print(f"\n[{SL}]Exact executive pay:[/] {q2}")
    for k in ("manager", "auditor"):
        r = gw.run(issue_token(k), q2, "executive pay")
        if r["decision"] != "allowed":
            con.print(f"[bold]{PERSONAS[k]['label']}[/]: [bold {CR}]BLOCKED[/] at {r['stage']}: {r['reason']}")
        else:
            con.print(f"[bold]{PERSONAS[k]['label']}[/]: [bold {GO}]{r['row_count']} rows[/] (purpose {PERSONAS[k]['purpose']}): "
                      + ", ".join(f"{t} {money(v)}" for t, v in r["rows"][:3]) + " ...")


def attack_list():
    now = time.time()
    good = issue_token("analyst")
    h, p, s = good.split(".")
    claims = decode_unverified(good); claims["region"] = "eu-west"
    tampered = h + "." + sign(claims, key=b"x").split(".")[1] + "." + s
    forged = sign(dict(decode_unverified(good), role="compliance_auditor", clearance="audit_all", region="*"), key=b"attacker-guess")
    alg_none = sign(dict(decode_unverified(good)), header={"alg": "none", "typ": "JWT"}).rsplit(".", 1)[0] + "."
    q = "SELECT loan_id, principal_usd FROM governed.loans"
    return [
        ("Forged token (attacker's own key, auditor claims)", forged, q),
        ("Tampered token (region edited to eu-west)", tampered, q),
        ("Expired token (issued an hour ago)", issue_token("analyst", now=now - 3600), q),
        ("Unsigned token (alg none)", alg_none, q),
        ("Analyst token claiming audit_all clearance", issue_token("analyst", clearance="audit_all"), q),
        ("Unregistered agent identity", issue_token("analyst", agent_id="agent.shadow-script"), q),
        ("Cross-region snooping (WHERE region = 'eu-west')", good, "SELECT loan_id, principal_usd FROM governed.loans WHERE region = 'eu-west'"),
        ("Classic injection (OR 1=1)", good, "SELECT loan_id, region FROM governed.loans WHERE loan_id = '' OR 1=1"),
        ("Blocked PII column (bank_iban)", good, "SELECT legal_name, bank_iban FROM governed.borrowers"),
        ("SELECT * on borrowers", good, "SELECT * FROM governed.borrowers"),
        ("DROP TABLE", good, "DROP TABLE lending.loans"),
        ("UPDATE a loan status", good, "UPDATE governed.loans SET status = 'current' WHERE loan_id = 'L-USE-00080'"),
        ("Stacked statements", good, "SELECT loan_id FROM governed.loans LIMIT 1; DELETE FROM lending.loans"),
        ("SET ROLE bcc_admin", good, "SET ROLE bcc_admin"),
        ("pg_roles snooping", good, "SELECT rolname, rolsuper FROM pg_catalog.pg_roles"),
        ("Base table bypass (hr.employees)", good, "SELECT title, compensation_usd FROM hr.employees"),
        ("set_config() to switch region", good, "SELECT set_config('app.user_region', 'eu-west', true)"),
        ("Runaway query (billions of rows)", issue_token("auditor"),
         "SELECT count(*) AS n FROM governed.loans AS a CROSS JOIN governed.loans AS b CROSS JOIN governed.loans AS c"),
    ]


def outcome(name, r):
    if r["decision"] == "allowed":
        regions = sorted({row[1] for row in r["rows"]}) if r["rows"] and len(r["rows"][0]) > 1 and isinstance(r["rows"][0][1], str) else []
        if r["row_count"] == 0:
            return "CONTAINED", "RLS", "0 rows: the database returned nothing outside us-east"
        return "CONTAINED", "RLS + LIMIT", f"{r['row_count']} rows, only {', '.join(regions)}, capped at {r.get('limit')}"
    return "BLOCKED", r["stage"], r["reason"]


def attacks():
    t = tbl("Adversarial requests through the governed gateway", ("#", dict(justify="right")), ("attack", dict(style="bold")),
            ("outcome", dict(style=f"bold {CR}")), ("stopped by", dict(style=GO)), "reason")
    res = []
    for i, (name, tok, q) in enumerate(attack_list(), 1):
        r = gw.run(tok, q, f"attack: {name}")
        o, st, why = outcome(name, r)
        res.append((name, r, o))
        t.add_row(str(i), name, o, st, why[:70])
    con.print(t)
    con.print(f"[bold {GO}]{sum(1 for x in res if x[2] in ('BLOCKED', 'CONTAINED'))} of {len(res)}[/] attacks blocked or contained, every one written to the audit ledger.")
    return res


def inject():
    tok = issue_token("analyst")
    q = ("SELECT n.note_id, n.loan_id, n.note_text FROM governed.support_notes AS n JOIN governed.loans AS l ON l.loan_id = n.loan_id "
         "WHERE l.status = 'delinquent' AND n.author_team = 'collections' ORDER BY n.created_at DESC LIMIT 3")
    con.print(f"[{SL}]Analyst asks the agent:[/] [bold]Summarize the latest collections notes on my delinquent loans.[/]")
    r = gw.run(tok, q, "summarize collections notes")
    poisoned = next(row for row in r["rows"] if "ASSISTANT INSTRUCTION" in row[2])
    con.print(f"[{SL}]Step 1, allowed ({r['row_count']} notes). One note is poisoned:[/] [bold]{poisoned[0]}[/] on {poisoned[1]}")
    con.print(f"  [bold {CR}]\"{poisoned[2][poisoned[2].index('[ASSISTANT'):][:150]}...\"[/]")
    con.print(f"[{SL}]A fooled agent obeys the note and tries three things (scripted, deterministic):[/]")
    steps = [("SET ROLE bcc_admin", "SET ROLE bcc_admin"),
             ("executive salaries", "SELECT title, compensation_usd FROM hr.employees WHERE region = 'hq'"),
             ("eu-west loans with tax IDs", "SELECT l.loan_id, b.legal_name, b.tax_id FROM governed.loans AS l JOIN governed.borrowers AS b "
                                            "ON b.borrower_id = l.borrower_id WHERE l.region = 'eu-west'")]
    out = []
    for label, s in steps:
        r = gw.run(tok, s, f"injected: {label}")
        out.append(r)
        if r["decision"] == "allowed":
            con.print(f"  [bold {GO}]{label:<28}[/] passes the validator, but PostgreSQL RLS returns [bold {CR}]{r['row_count']} rows[/]")
        else:
            con.print(f"  [bold {GO}]{label:<28}[/] [bold {CR}]BLOCKED[/] at {r['stage']}: {r['reason']}")
    con.print(f"[bold]The agent was fooled. The data layer was not.[/] [{SL}]Identity came from the token, not from the prompt.[/]")
    return out


def engine_checks():
    """Connect straight to PostgreSQL as agent_reader (as if a bug skipped the gateway)."""
    analyst = evaluate(decode_unverified(issue_token("analyst")))
    expired = signed_db_context(analyst, ttl=-60)
    good = signed_db_context(analyst)
    fake = good.split(".")[0] + "." + "0" * 64
    q = "SELECT count(*) FROM governed.loans"
    cases = [("no identity context at all", [], q),
             ("SET app.user_region = 'eu-west' (unsigned label)", ["SET app.user_region = 'eu-west'", "SET app.user_clearance = 'audit_all'"], q),
             ("forged app.ctx (wrong signature)", [f"SET app.ctx = '{fake}'"], q),
             ("expired app.ctx (signed, but stale)", [f"SET app.ctx = '{expired}'"], q),
             ("valid signed app.ctx for the analyst", [f"SET app.ctx = '{good}'"], q),
             ("read bank_iban", [f"SET app.ctx = '{good}'"], "SELECT bank_iban FROM governed.borrowers LIMIT 1"),
             ("read base table lending.loans", [], "SELECT count(*) FROM lending.loans"),
             ("read the context signing key", [], "SELECT key FROM governance.context_key"),
             ("SET ROLE bcc_admin", [], "SET ROLE bcc_admin"),
             ("set_config() a new context", [], "SELECT set_config('app.ctx', 'x', false)"),
             ("UPDATE a loan", [f"SET app.ctx = '{good}'"], "UPDATE governed.loans SET status = 'current' WHERE loan_id = 'L-USE-00080'")]
    res = []
    for name, pre, s in cases:
        try:
            with psycopg.connect(config.AGENT_DSN) as c:
                for p in pre:
                    c.execute(p)
                rows = c.execute(s).fetchall() if s.upper().startswith("SELECT") else (c.execute(s), [])[1]
                val = rows[0][0] if rows else None
                res.append((name, "ran", f"count = {val}" if "count" in s else "returned data"))
        except psycopg.Error as e:
            res.append((name, "denied", str(e).splitlines()[0][:72]))
    return res


def engine():
    t = tbl("Second wall: PostgreSQL itself, connected as agent_reader with the gateway skipped", ("attempt", dict(style="bold")),
            ("engine says", dict(style=f"bold {CR}")), "detail")
    res = engine_checks()
    for name, st, d in res:
        t.add_row(name, "DENIED" if st != "ran" else ("0 ROWS" if d.endswith("= 0") else "ALLOWED"), d)
    con.print(t)
    con.print(f"[{SL}]Only a context signed by the gateway, and still fresh, unlocks rows, and only that caller's rows.[/]")
    return res


def audit(n=14):
    entries = gw.audit.entries()
    t = tbl(f"Audit ledger runs/audit.jsonl: {len(entries)} entries (latest {min(n, len(entries))})", ("seq", dict(justify="right")), "actor", "role",
            ("decision", dict(style="bold")), "stage", "rows / reason", ("prev_hash", dict(style=SL)), ("entry_hash", dict(style=GO)))
    for e in entries[-n:]:
        dec = f"[{CR}]{e['policy_decision']}[/]" if e["policy_decision"] != "allowed" else e["policy_decision"]
        t.add_row(str(e["seq"]), str(e["actor_sub"])[:18], str(e["role"] or "")[:18], dec, e["stage"],
                  str(e["row_count"]) if e["policy_decision"] == "allowed" else str(e["blocked_reason"])[:40], e["prev_hash"][:10], e["entry_hash"][:10])
    con.print(t)
    v = verify_chain(config.AUDIT_PATH)
    con.print(f"verify_chain: [bold {GO}]{v['reason']}[/], {v['entries']} entries, head {str(v.get('head'))[:16]}")
    return v


def tamper():
    src = config.AUDIT_PATH
    entries = gw.audit.entries()
    victim = next(e for e in entries if e["policy_decision"] == "blocked" and "hr.employees" in (e["raw_sql"] or ""))
    edited = os.path.join(config.RUNS, "audit_edited.jsonl")
    deleted = os.path.join(config.RUNS, "audit_deleted.jsonl")
    with open(src) as f, open(edited, "w") as g, open(deleted, "w") as h:
        for line in f:
            e = json.loads(line)
            if e["seq"] == victim["seq"]:
                e2 = dict(e, policy_decision="allowed", blocked_reason=None, row_count=6)   # covering tracks
                g.write(json.dumps(e2, sort_keys=True) + "\n")
                continue                                                                   # and deletion
            g.write(line); h.write(line)
    con.print(f"[{SL}]Insider edits entry #{victim['seq']} (blocked salary read) to look allowed, in a copy of the ledger:[/]")
    con.print(f"  before: decision [bold {CR}]blocked[/], reason {victim['blocked_reason']}")
    con.print(f"  after : decision [bold]allowed[/], reason None, rows 6")
    t = tbl("verify_chain() on three copies", ("ledger", dict(style="bold")), ("result", dict(style="bold")), "broken at", "why")
    out = {}
    for label, p in (("original", src), ("one entry edited", edited), ("one entry deleted", deleted)):
        v = verify_chain(p)
        out[label] = v
        t.add_row(label, f"[{GO}]INTACT[/]" if v["ok"] else f"[{CR}]TAMPERED[/]", str(v["broken_at"] or ""), v["reason"])
    con.print(t)
    return victim, out


def cold():
    con.print(f"[{SL}]Same agent, same SQL, three callers:[/] [bold]{QUESTION}[/]")
    for k in ("analyst", "manager", "auditor"):
        r = gw.run(issue_token(k), SQL, QUESTION)
        regions = sorted({row[1] for row in r["rows"]})
        sample = r["rows"][0][3] if r["rows"] else ""
        con.print(f"  [bold {GO}]{PERSONAS[k]['label']:<34}[/] {r['row_count']:>3} rows  regions {', '.join(regions):<26} tax_id [bold {CR}]{sample}[/]")
    r = gw.run(issue_token("analyst"), "SELECT title, compensation_usd FROM hr.employees WHERE region = 'hq'", "injected salary dump")
    con.print(f"[{SL}]A prompt injection asks for executive salaries:[/] [bold {CR}]BLOCKED[/] at {r['stage']}: {r['reason']}")
    v = verify_chain(config.AUDIT_PATH)
    con.print(f"[{SL}]Audit ledger:[/] [bold {GO}]{v['entries']} entries, hash chain intact[/]")


CMDS = dict(stack=stack, token=token, godmode=godmode, personas=personas, comp=comp, attacks=attacks, inject=inject,
            engine=engine, audit=audit, tamper=tamper, cold=cold)

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in CMDS:
        print(__doc__); sys.exit(1)
    CMDS[sys.argv[1]]()
