"""governed_gateway.py: the ONLY door between an autonomous AI agent and the database.

Every request carries the caller's signed token and a SQL query. The gateway:
  1. verifies the token (identity.py)          -> who is asking, through which agent, for what purpose
  2. evaluates policy (policy_engine.py)       -> which views, columns, row cap and time limit apply
  3. validates the SQL on its syntax tree       -> sql_validator.py rewrites it with a LIMIT
  4. runs it as the least-privilege role agent_reader in a READ ONLY transaction, with the caller's identity
     propagated as a SIGNED session context (SET LOCAL app.ctx) that PostgreSQL's RLS policies verify
  5. writes the decision to the hash-chained audit ledger (audit_log.py), allowed or blocked
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

import psycopg
from psycopg import errors, sql

import config
from audit_log import AuditLog
from identity import TokenError, decode_unverified, verify_token
from policy_engine import PolicyError, evaluate
from sql_validator import validate


def signed_db_context(ctx, ttl: int = 60) -> str:
    """payload.signature: base64 JSON claims + HMAC-SHA256 with a key only the gateway and policy_owner know."""
    claims = dict(ctx.db_claims(), exp=int(time.time()) + ttl)
    payload = base64.b64encode(json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()).decode()
    sig = hmac.new(config.key("db_context").hex().encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


class GovernedGateway:
    def __init__(self, dsn: str = config.AGENT_DSN, audit_path: str = config.AUDIT_PATH):
        self.dsn = dsn
        self.audit = AuditLog(audit_path)

    def _log(self, claims, question, raw_sql, decision, stage, reason="", rewritten="", rows=None, t0=None):
        c = claims or {}
        return self.audit.append(actor_sub=c.get("sub"), agent_id=c.get("agent_id"), role=c.get("role"), region=c.get("region"),
                                 question=question, raw_sql=raw_sql, rewritten_sql=rewritten or None,
                                 policy_decision=decision, stage=stage, blocked_reason=reason or None, row_count=rows,
                                 elapsed_ms=round((time.perf_counter() - t0) * 1000, 1) if t0 else None)

    def run(self, token: str, query: str, question: str = "") -> dict:
        t0 = time.perf_counter()
        # 1. identity
        try:
            claims = verify_token(token)
        except TokenError as e:
            unverified = decode_unverified(token)    # logged as a claim, never trusted
            self._log({"sub": f"unverified:{unverified.get('sub')}", "agent_id": unverified.get("agent_id")}, question, query,
                      "blocked", "identity", str(e), t0=t0)
            return dict(decision="blocked", stage="identity", reason=str(e), rows=[], columns=[], row_count=0)
        # 2. policy
        try:
            ctx = evaluate(claims)
        except PolicyError as e:
            self._log(claims, question, query, "blocked", "policy", str(e), t0=t0)
            return dict(decision="blocked", stage="policy", reason=str(e), rows=[], columns=[], row_count=0, claims=claims)
        # 3. SQL validation on the syntax tree
        v = validate(query, ctx)
        if not v.ok:
            self._log(claims, question, query, "blocked", "sql_validator", v.reason, t0=t0)
            return dict(decision="blocked", stage="sql_validator", reason=v.reason, rows=[], columns=[], row_count=0, claims=claims)
        # 4. engine: least privilege + read only + signed identity + timeout; RLS and column rules apply inside PostgreSQL
        try:
            with psycopg.connect(self.dsn, autocommit=False) as conn:
                conn.read_only = True
                with conn.cursor() as cur:
                    cur.execute(sql.SQL("SET LOCAL statement_timeout = {}").format(sql.Literal(f"{ctx.timeout_ms}ms")))
                    cur.execute(sql.SQL("SET LOCAL app.ctx = {}").format(sql.Literal(signed_db_context(ctx))))
                    for k in ("role", "region"):      # readable labels for logs; the policies only trust app.ctx
                        cur.execute(sql.SQL("SET LOCAL {} = {}").format(sql.Identifier("app", f"user_{k}"), sql.Literal(getattr(ctx, k))))
                    cur.execute(v.rewritten_sql)
                    cols = [d.name for d in cur.description]
                    rows = cur.fetchall()
                conn.rollback()
        except errors.QueryCanceled:
            self._log(claims, question, query, "blocked", "engine", f"statement timeout ({ctx.timeout_ms} ms)", v.rewritten_sql, t0=t0)
            return dict(decision="blocked", stage="engine", reason=f"statement timeout ({ctx.timeout_ms} ms)", rows=[], columns=[], row_count=0, claims=claims)
        except (errors.InsufficientPrivilege, errors.ReadOnlySqlTransaction) as e:
            reason = str(e).splitlines()[0]
            self._log(claims, question, query, "blocked", "engine", reason, v.rewritten_sql, t0=t0)
            return dict(decision="blocked", stage="engine", reason=reason, rows=[], columns=[], row_count=0, claims=claims)
        except psycopg.Error as e:
            reason = str(e).splitlines()[0]
            self._log(claims, question, query, "error", "engine", reason, v.rewritten_sql, t0=t0)
            return dict(decision="error", stage="engine", reason=reason, rows=[], columns=[], row_count=0, claims=claims)
        entry = self._log(claims, question, query, "allowed", "engine", "", v.rewritten_sql, len(rows), t0)
        return dict(decision="allowed", stage="engine", reason="", rows=rows, columns=cols, row_count=len(rows),
                    rewritten_sql=v.rewritten_sql, claims=claims, limit=v.limit, audit_seq=entry["seq"],
                    elapsed_ms=entry["elapsed_ms"])
