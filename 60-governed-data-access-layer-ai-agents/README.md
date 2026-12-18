# Lesson 60: How to Build a Governed Data Access Layer for Autonomous AI Agents

> **Video:** https://youtu.be/9VGG-98U1JY

An autonomous AI agent should never hold a shared "god mode" database account. In this lesson we build a small,
real **governed data access layer** for a fictional multi-region commercial lender, **Brampton Commercial Credit**
(all data is synthetic), and then attack it.

~~~
Caller identity (signed, short-lived token)
   -> Autonomous AI agent (forwards the token, never holds database credentials)
      -> Governed access gateway: identity verifier -> policy engine -> SQL AST validator
         -> PostgreSQL 16 as least-privilege agent_reader: FORCE ROW LEVEL SECURITY + column masking + column privileges
      -> Hash-chained audit ledger (every decision, allowed or blocked)
~~~

## What you will see

1. **Row-level and column-level security inside the engine.** PostgreSQL policies (`ENABLE` + `FORCE ROW LEVEL SECURITY`)
   filter rows by region; security-barrier views mask `tax_id` by clearance; `bank_iban` is never granted to the agent role.
2. **Identity propagation.** The caller's JWT (HS256, 5 minutes) carries `sub`, `role`, `region`, `department`,
   `clearance`, `agent_id` and `purpose`. The gateway verifies it, then passes the identity to PostgreSQL as a **signed**
   session context (`SET LOCAL app.ctx`) inside a read-only transaction. RLS policies verify that HMAC with a key the agent role
   cannot read, so setting `app.user_region` by hand does nothing.
3. **Query validation and audit trails.** `sqlglot` parses every query: one statement, SELECT only, governed views only,
   no system catalogs, no dangerous functions, no `SELECT *`, no blocked columns, and a LIMIT added or clamped. Every decision
   lands in an append-only SHA-256 hash-chained ledger; editing or deleting one line is detected.
4. **Preventing unauthorized access.** Forged, tampered, expired and unsigned tokens, cross-region snooping, `OR 1=1`,
   `DROP`/`UPDATE`, stacked statements, `SET ROLE`, `pg_catalog` snooping, `set_config()`, a runaway query, and an
   indirect prompt injection hidden in a support note. All blocked or contained.

The agent steps in `demo.py` are scripted and deterministic (no LLM), so every run is reproducible. The controls are the point:
they do not depend on the model behaving.

## Run it

Requirements: Docker, Python 3.11+.

```bash
docker compose up -d                    # PostgreSQL 16 on 127.0.0.1:18603 (container l60-postgres)
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python setup_data.py                    # synthetic data, roles, RLS policies, masking views
python demo.py stack                    # the engine, the agent role, forced RLS, column grants
python demo.py token                    # three callers and their signed tokens
python demo.py godmode                  # the anti-pattern: a shared admin account
python demo.py personas                 # one question, three callers, three answers
python demo.py comp                     # compensation: blocked, banded, exact
python demo.py attacks                  # 18 adversarial requests
python demo.py inject                   # indirect prompt injection
python demo.py engine                   # the second wall, gateway skipped
python demo.py audit && python demo.py tamper
python verify.py                        # 105 checks against the live database
```

Keys for the demo identity provider and the database context are generated on first run in `.keys/` (git-ignored).
Passwords in `config.py` and `docker-compose.yml` are local demo defaults; override them with environment variables.

## Files

| File | What it does |
|---|---|
| `docker-compose.yml` | PostgreSQL 16 (postgres:16-alpine), host network, port 18603 |
| `config.py` | Connection settings and local key files |
| `setup_data.py` | Synthetic data (360 borrowers, 1,840 loans, 308 notes, 126 employees), `agent_reader` role, forced RLS, masking views, column grants |
| `identity.py` | Issue and verify short-lived HS256 tokens for three personas |
| `policy_engine.py` | Roles, purposes, clearances, views, blocked columns, row caps (deny by default) |
| `sql_validator.py` | sqlglot syntax-tree validation and LIMIT rewriting |
| `governed_gateway.py` | The only door: verify, evaluate, validate, run read only with signed identity, audit |
| `audit_log.py` | Append-only SHA-256 hash-chained ledger and `verify_chain()` |
| `demo.py` | The walkthrough shown in the video |
| `show_code.py` | Code excerpts shown in the video |
| `verify.py` | End-to-end checks against the live database |

## Live numbers from this build

- Same question ("delinquent loans over $250,000 with borrower tax IDs"): Regional Analyst us-east **5 rows**, tax ID `REDACTED`;
  Regional Manager eu-west **6 rows**, tax ID masked to the last 4 digits; Compliance Auditor **14 rows** across all regions, full tax ID.
- A shared admin account returns all 14 rows with raw tax IDs and bank IBANs to anyone who asks.
- 18 of 18 adversarial requests blocked or contained; the poisoned support note's three injected actions: blocked, blocked, 0 rows.
- `verify.py`: 105 / 105 checks pass.

## Honest limits

- `app.ctx` is only trustworthy because it is signed and short-lived and the agent never holds the database password.
  In production, use your identity provider's tokens (OIDC), a secrets manager, and per-user or per-tenant roles where you can.
- The JSON audit ledger is tamper-evident, not tamper-proof: anchor its head hash somewhere the gateway cannot write
  (a WORM bucket or a separate log service).
- The SQL validator is a first wall, not the only one. The engine rules still hold when it is skipped (`python demo.py engine`).
