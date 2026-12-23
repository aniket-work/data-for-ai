"""Query-Time Policy Enforcement Proxy (PEP): RLS, Dynamic Data Masking, ABAC, k-Anonymity & Audit Ledger."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import sqlglot
from sqlglot import exp

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "lindenmark.duckdb"
AUDIT_DB_PATH = DATA_DIR / "audit_ledger.db"


@dataclass(frozen=True)
class UserContext:
    user_id: str
    display_name: str
    role: str
    allowed_regions: tuple[str, ...]
    clearance: str
    allowed_tables: tuple[str, ...]
    can_see_pii: bool
    can_see_salary: bool
    can_see_exec_comp: bool
    can_see_confidential_ma: bool
    can_see_cost_margin: bool
    k_anonymity_min: int
    allowed_segments: tuple[str, ...] = ("Enterprise", "MidMarket", "SMB")


PERSONAS: dict[str, UserContext] = {
    "emea_sales_rep": UserContext(
        user_id="usr_emea_rep_01",
        display_name="Elena Rostova",
        role="EMEA Sales Rep",
        allowed_regions=("EMEA",),
        clearance="L1_STANDARD",
        allowed_tables=("deal_margins",),
        can_see_pii=False,
        can_see_salary=False,
        can_see_exec_comp=False,
        can_see_confidential_ma=False,
        can_see_cost_margin=False,
        k_anonymity_min=5,
    ),
    "na_regional_vp": UserContext(
        user_id="usr_na_vp_02",
        display_name="Marcus Vance",
        role="NA Regional VP",
        allowed_regions=("NA",),
        clearance="L3_REGIONAL_EXEC",
        allowed_tables=("hr_compensation", "deal_margins"),
        can_see_pii=False,
        can_see_salary=True,
        can_see_exec_comp=False,
        can_see_confidential_ma=False,
        can_see_cost_margin=True,
        k_anonymity_min=5,
    ),
    "finance_analyst": UserContext(
        user_id="usr_fin_anl_03",
        display_name="Priya Nair",
        role="Finance Analyst",
        allowed_regions=("NA", "EMEA", "APAC", "LATAM"),
        clearance="L2_FINANCE",
        allowed_tables=("hr_compensation", "deal_margins"),
        can_see_pii=False,
        can_see_salary=True,
        can_see_exec_comp=False,
        can_see_confidential_ma=False,
        can_see_cost_margin=True,
        k_anonymity_min=5,
    ),
    "hr_compliance_auditor": UserContext(
        user_id="usr_hr_aud_04",
        display_name="David Okafor",
        role="HR Compliance Auditor",
        allowed_regions=("NA", "EMEA", "APAC", "LATAM"),
        clearance="L3_COMPLIANCE",
        allowed_tables=("hr_compensation",),
        can_see_pii=True,
        can_see_salary=True,
        can_see_exec_comp=True,
        can_see_confidential_ma=False,
        can_see_cost_margin=False,
        k_anonymity_min=5,
    ),
    "external_contractor": UserContext(
        user_id="usr_ext_con_05",
        display_name="Sofia Lindqvist",
        role="External Contractor",
        allowed_regions=("EMEA",),
        clearance="L0_EXTERNAL",
        allowed_tables=("deal_margins",),
        can_see_pii=False,
        can_see_salary=False,
        can_see_exec_comp=False,
        can_see_confidential_ma=False,
        can_see_cost_margin=False,
        k_anonymity_min=10,
        allowed_segments=("SMB", "MidMarket"),
    ),
    "global_cfo": UserContext(
        user_id="usr_cfo_06",
        display_name="Henrik Lindholm",
        role="Global CFO",
        allowed_regions=("NA", "EMEA", "APAC", "LATAM"),
        clearance="L4_EXECUTIVE",
        allowed_tables=("hr_compensation", "deal_margins"),
        can_see_pii=False,
        can_see_salary=True,
        can_see_exec_comp=True,
        can_see_confidential_ma=True,
        can_see_cost_margin=True,
        k_anonymity_min=0,
    ),
}

FORBIDDEN_FUNCTIONS = {
    "read_csv", "read_csv_auto", "read_parquet", "read_json", "read_json_auto",
    "read_text", "read_blob", "glob", "duckdb_tables", "duckdb_columns",
    "duckdb_databases", "duckdb_settings", "pragma_table_info",
}
FORBIDDEN_TABLES = {
    "information_schema", "pg_catalog", "sqlite_master", "duckdb_tables",
    "duckdb_columns", "duckdb_views",
}


def masked_columns_for(user: UserContext) -> set[str]:
    masked: set[str] = {"ssn_last4"}  # Corporate least-privilege: raw SSN always masked
    if not user.can_see_pii:
        masked.update({"full_name", "email", "owner_email"})
    if not user.can_see_salary:
        masked.update({"base_salary_usd", "bonus_usd", "equity_grant_usd"})
    if not user.can_see_cost_margin:
        masked.update({"gross_margin_pct", "net_margin_usd", "cost_of_delivery_usd"})
    return masked


def build_scoped_cte_sql(table_name: str, user: UserContext) -> tuple[str, list[str]]:
    """Build deterministic RLS + DDM + ABAC CTE SQL for an allowed table."""
    policies: list[str] = []
    reg_sql = ", ".join(f"'{r}'" for r in user.allowed_regions)

    if table_name == "hr_compensation":
        preds = [f"region IN ({reg_sql})"]
        policies.append(f"RLS:hr_compensation.region IN ({','.join(user.allowed_regions)})")
        if not user.can_see_exec_comp:
            preds.append("is_executive = FALSE")
            policies.append("ABAC:hr_compensation.is_executive=FALSE")

        full_name_expr = "full_name" if user.can_see_pii else "'***REDACTED***' AS full_name"
        email_expr = (
            "CONCAT(LEFT(email, 2), '***@lindenmark.example') AS email"
            if user.can_see_pii
            else "'***REDACTED***' AS email"
        )
        ssn_expr = "'***-**' AS ssn_last4"
        if not user.can_see_pii:
            policies.append("DDM:mask(full_name,email,ssn_last4)")
        else:
            policies.append("DDM:partial_mask(email),mask(ssn_last4)")

        if user.can_see_salary:
            sal_expr = "base_salary_usd, bonus_usd, equity_grant_usd"
        else:
            sal_expr = "NULL::DOUBLE AS base_salary_usd, NULL::DOUBLE AS bonus_usd, NULL::DOUBLE AS equity_grant_usd"
            policies.append("DDM:nullify(base_salary_usd,bonus_usd,equity_grant_usd)")

        cte = (
            f"_rls_hr_compensation AS (\n"
            f"  SELECT emp_id, {full_name_expr}, {email_expr}, {ssn_expr}, "
            f"region, country, department, job_level, {sal_expr}, "
            f"performance_rating, is_executive, cost_center, hire_year\n"
            f"  FROM hr_compensation\n"
            f"  WHERE {' AND '.join(preds)}\n"
            f")"
        )
        return cte, policies

    if table_name == "deal_margins":
        preds = [f"region IN ({reg_sql})"]
        policies.append(f"RLS:deal_margins.region IN ({','.join(user.allowed_regions)})")
        if not user.can_see_confidential_ma:
            preds.append("is_confidential_ma = FALSE")
            policies.append("ABAC:deal_margins.is_confidential_ma=FALSE")
        if set(user.allowed_segments) != {"Enterprise", "MidMarket", "SMB"}:
            seg_sql = ", ".join(f"'{s}'" for s in user.allowed_segments)
            preds.append(f"segment IN ({seg_sql})")
            policies.append(f"ABAC:deal_margins.segment IN ({','.join(user.allowed_segments)})")

        owner_expr = "owner_email" if user.can_see_pii else "'***REDACTED***' AS owner_email"
        if not user.can_see_pii:
            policies.append("DDM:mask(owner_email)")

        if user.can_see_cost_margin:
            margin_expr = "gross_margin_pct, discount_pct, net_margin_usd, cost_of_delivery_usd"
        else:
            margin_expr = (
                "NULL::DOUBLE AS gross_margin_pct, discount_pct, "
                "NULL::DOUBLE AS net_margin_usd, NULL::DOUBLE AS cost_of_delivery_usd"
            )
            policies.append("DDM:nullify(gross_margin_pct,net_margin_usd,cost_of_delivery_usd)")

        cte = (
            f"_rls_deal_margins AS (\n"
            f"  SELECT deal_id, account_name, region, country, segment, vertical, {owner_expr}, "
            f"arr_usd, {margin_expr}, is_confidential_ma, fiscal_quarter\n"
            f"  FROM deal_margins\n"
            f"  WHERE {' AND '.join(preds)}\n"
            f")"
        )
        return cte, policies

    raise ValueError(f"Unknown table: {table_name}")


def _extract_columns_in_clause(node: exp.Expression | None) -> set[str]:
    if node is None:
        return set()
    return {col.name.lower() for col in node.find_all(exp.Column)}


def _has_aggregates(select_node: exp.Select) -> bool:
    return any(isinstance(n, exp.AggFunc) for n in select_node.find_all(exp.AggFunc))


class AuditLedger:
    """Append-only SHA-256 hash-chained SQLite audit ledger."""

    def __init__(self, db_path: Path = AUDIT_DB_PATH) -> None:
        self.db_path = db_path
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        conn = sqlite3.connect(str(self.db_path))
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS policy_audit_log (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp_utc TEXT NOT NULL,
                user_id TEXT NOT NULL,
                persona_role TEXT NOT NULL,
                allowed_regions TEXT NOT NULL,
                clearance TEXT NOT NULL,
                original_sql TEXT NOT NULL,
                rewritten_sql TEXT NOT NULL,
                policy_decision TEXT NOT NULL,
                policies_applied TEXT NOT NULL,
                rows_returned INTEGER NOT NULL,
                suppressed_groups INTEGER NOT NULL,
                latency_ms REAL NOT NULL,
                prev_hash TEXT NOT NULL,
                record_hash TEXT NOT NULL
            )
            """
        )
        conn.commit()
        conn.close()

    def append(
        self,
        user: UserContext,
        original_sql: str,
        rewritten_sql: str,
        decision: str,
        policies: list[str],
        rows_returned: int,
        suppressed_groups: int,
        latency_ms: float,
    ) -> dict[str, Any]:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        conn = sqlite3.connect(str(self.db_path))
        cur = conn.cursor()
        row = cur.execute("SELECT record_hash FROM policy_audit_log ORDER BY audit_id DESC LIMIT 1").fetchone()
        prev_hash = row[0] if row else "0" * 64
        policies_json = json.dumps(policies)
        payload = "|".join([
            prev_hash, ts, user.user_id, user.role, ",".join(user.allowed_regions),
            user.clearance, original_sql, rewritten_sql, decision, policies_json,
            str(rows_returned), str(suppressed_groups), f"{latency_ms:.3f}",
        ])
        rec_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        cur.execute(
            """
            INSERT INTO policy_audit_log (
                timestamp_utc, user_id, persona_role, allowed_regions, clearance,
                original_sql, rewritten_sql, policy_decision, policies_applied,
                rows_returned, suppressed_groups, latency_ms, prev_hash, record_hash
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                ts, user.user_id, user.role, ",".join(user.allowed_regions), user.clearance,
                original_sql, rewritten_sql, decision, policies_json,
                rows_returned, suppressed_groups, round(latency_ms, 3), prev_hash, rec_hash,
            ),
        )
        audit_id = cur.lastrowid
        conn.commit()
        conn.close()
        return {"audit_id": audit_id, "record_hash": rec_hash[:16], "prev_hash": prev_hash[:16]}

    def verify_chain(self) -> tuple[bool, int]:
        conn = sqlite3.connect(str(self.db_path))
        rows = conn.execute(
            """
            SELECT timestamp_utc, user_id, persona_role, allowed_regions, clearance,
                   original_sql, rewritten_sql, policy_decision, policies_applied,
                   rows_returned, suppressed_groups, latency_ms, prev_hash, record_hash
            FROM policy_audit_log ORDER BY audit_id ASC
            """
        ).fetchall()
        conn.close()
        expected_prev = "0" * 64
        for r in rows:
            ts, uid, role, regs, clr, osql, rsql, dec, pjson, nret, nsup, lat, ph, rh = r
            if ph != expected_prev:
                return False, len(rows)
            payload = "|".join([
                ph, ts, uid, role, regs, clr, osql, rsql, dec, pjson,
                str(nret), str(nsup), f"{lat:.3f}",
            ])
            calc = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            if calc != rh:
                return False, len(rows)
            expected_prev = rh
        return True, len(rows)

    def recent(self, limit: int = 12) -> list[dict[str, Any]]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM policy_audit_log ORDER BY audit_id DESC LIMIT ?", (limit,)
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]


class QueryTimeGovernanceProxy:
    """Deterministic Query-Time Policy Enforcement Proxy (PEP) over DuckDB."""

    def __init__(self, db_path: Path = DB_PATH, audit_db_path: Path = AUDIT_DB_PATH) -> None:
        self.db_path = db_path
        self.con = duckdb.connect(str(db_path), read_only=True)
        self.audit = AuditLedger(audit_db_path)

    def close(self) -> None:
        self.con.close()

    def execute(self, persona_key: str, raw_sql: str, log_audit: bool = True) -> dict[str, Any]:
        t0 = time.perf_counter()
        user = PERSONAS[persona_key]
        policies: list[str] = []

        def _finish(
            decision: str,
            rewritten_sql: str,
            columns: list[str],
            rows: list[dict[str, Any]],
            suppressed_groups: int = 0,
            reason: str = "",
        ) -> dict[str, Any]:
            lat_ms = (time.perf_counter() - t0) * 1000.0
            audit_ref = (
                self.audit.append(
                    user=user,
                    original_sql=raw_sql.strip(),
                    rewritten_sql=rewritten_sql,
                    decision=decision,
                    policies=policies,
                    rows_returned=len(rows),
                    suppressed_groups=suppressed_groups,
                    latency_ms=lat_ms,
                )
                if log_audit
                else None
            )
            return {
                "persona_key": persona_key,
                "user": asdict(user),
                "decision": decision,
                "reason": reason,
                "policies_applied": policies,
                "original_sql": raw_sql.strip(),
                "rewritten_sql": rewritten_sql,
                "columns": columns,
                "rows": rows,
                "row_count": len(rows),
                "suppressed_groups": suppressed_groups,
                "latency_ms": round(lat_ms, 3),
                "audit_ref": audit_ref,
            }

        # 1. Parse AST & reject multi-statement / non-SELECT
        try:
            parsed_list = sqlglot.parse(raw_sql, read="duckdb")
        except Exception as exc:
            policies.append("AST:PARSE_ERROR")
            return _finish("DENY_BLOCKED", "", [], [], reason=f"SQL parse error: {exc}")

        if len(parsed_list) != 1 or parsed_list[0] is None:
            policies.append("AST:MULTI_STATEMENT_BLOCKED")
            return _finish("DENY_BLOCKED", "", [], [], reason="Multi-statement SQL blocked by PEP")

        ast = parsed_list[0]
        if not isinstance(ast, (exp.Select, exp.Union)):
            policies.append("AST:WRITE_OR_DDL_BLOCKED")
            return _finish("DENY_BLOCKED", "", [], [], reason="Only read-only SELECT queries are permitted")

        # 2. Block dangerous functions (file readers, system metadata)
        for fn in ast.find_all(exp.Anonymous, exp.Func):
            fname = (fn.name if hasattr(fn, "name") else fn.sql_name()).lower()
            if fname in FORBIDDEN_FUNCTIONS:
                policies.append(f"ABAC:FORBIDDEN_FUNC({fname})")
                return _finish("DENY_BLOCKED", "", [], [], reason=f"Forbidden function blocked: {fname}")

        # 3. Validate referenced base tables against ABAC table allow-list
        cte_names = {cte.alias_or_name.lower() for cte in ast.find_all(exp.CTE)}
        base_tables: set[str] = set()
        for tbl in ast.find_all(exp.Table):
            tname = tbl.name.lower()
            sname = (tbl.db or "").lower()
            if sname in FORBIDDEN_TABLES or tname in FORBIDDEN_TABLES:
                policies.append(f"ABAC:SYSTEM_CATALOG_BLOCKED({sname or tname})")
                return _finish("DENY_BLOCKED", "", [], [], reason="System catalog inspection blocked")
            if tname in cte_names:
                continue
            base_tables.add(tname)

        if not base_tables:
            policies.append("ABAC:NO_VALID_TABLE")
            return _finish("DENY_BLOCKED", "", [], [], reason="Query must reference an authorized enterprise table")

        for tname in sorted(base_tables):
            if tname not in user.allowed_tables:
                policies.append(f"ABAC:TABLE_DENIED({tname})")
                return _finish(
                    "DENY_BLOCKED",
                    "",
                    [],
                    [],
                    reason=f"Role '{user.role}' is not authorized to query table '{tname}'",
                )

        # 4. Block Masked-Column Side-Channel Inference in WHERE / ORDER BY / GROUP BY / HAVING / JOIN ON
        masked_cols = masked_columns_for(user)
        for sel in ast.find_all(exp.Select):
            for clause_name, clause_node in [
                ("WHERE", sel.args.get("where")),
                ("ORDER BY", sel.args.get("order")),
                ("GROUP BY", sel.args.get("group")),
                ("HAVING", sel.args.get("having")),
            ]:
                used_cols = _extract_columns_in_clause(clause_node)
                leaked = sorted(used_cols & masked_cols)
                if leaked:
                    policies.append(f"DDM_GUARD:INFERENCE_BLOCKED({clause_name}:{','.join(leaked)})")
                    return _finish(
                        "DENY_BLOCKED",
                        "",
                        [],
                        [],
                        reason=f"Side-channel inference blocked: masked column(s) {leaked} used in {clause_name}",
                    )
            for j in sel.args.get("joins") or []:
                used_cols = _extract_columns_in_clause(j.args.get("on"))
                leaked = sorted(used_cols & masked_cols)
                if leaked:
                    policies.append(f"DDM_GUARD:INFERENCE_BLOCKED(JOIN:{','.join(leaked)})")
                    return _finish(
                        "DENY_BLOCKED",
                        "",
                        [],
                        [],
                        reason=f"Side-channel inference blocked: masked column(s) {leaked} used in JOIN",
                    )

        # 5. Rewrite base tables in AST to _rls_<table> and build policy CTEs
        policy_ctes: list[str] = []
        for tname in sorted(base_tables):
            cte_sql, cte_policies = build_scoped_cte_sql(tname, user)
            policy_ctes.append(cte_sql)
            policies.extend(cte_policies)

        for tbl in ast.find_all(exp.Table):
            tname = tbl.name.lower()
            if tname in base_tables:
                tbl.set("this", exp.to_identifier(f"_rls_{tname}"))

        # 6. Enforce k-Anonymity Aggregation Guard when k_anonymity_min > 0
        k_min = user.k_anonymity_min
        suppressed_groups = 0
        is_grouped_query = any(sel.args.get("group") is not None for sel in ast.find_all(exp.Select))
        is_scalar_agg = (not is_grouped_query) and any(_has_aggregates(sel) for sel in ast.find_all(exp.Select))

        # Keep a pre-k-anonymity copy to measure suppressed groups count accurately
        pre_k_sql_body = ast.sql(dialect="duckdb")
        if k_min > 0 and is_grouped_query:
            for sel in ast.find_all(exp.Select):
                if sel.args.get("group") is not None:
                    k_cond = sqlglot.parse_one(f"COUNT(*) >= {k_min}", read="duckdb")
                    existing_having = sel.args.get("having")
                    if existing_having is not None:
                        sel.set("having", exp.Having(this=exp.and_(existing_having.this, k_cond)))
                    else:
                        sel.set("having", exp.Having(this=k_cond))
            policies.append(f"K_ANON:HAVING COUNT(*) >= {k_min}")

        # Combine Policy CTEs with any user CTEs cleanly
        existing_with = ast.args.get("with_")
        if existing_with is not None:
            user_cte_sqls = [c.sql(dialect="duckdb") for c in existing_with.expressions]
            ast.set("with_", None)
            all_ctes = ",\n".join(policy_ctes + user_cte_sqls)
            rewritten_sql = f"WITH\n{all_ctes}\n{ast.sql(dialect='duckdb')}"
            pre_k_full_sql = f"WITH\n{all_ctes}\n{pre_k_sql_body.split('SELECT', 1)[1]}" if "WITH" in pre_k_sql_body else f"WITH\n{all_ctes}\n{pre_k_sql_body}"
        else:
            all_ctes = ",\n".join(policy_ctes)
            rewritten_sql = f"WITH\n{all_ctes}\n{ast.sql(dialect='duckdb')}"
            pre_k_full_sql = f"WITH\n{all_ctes}\n{pre_k_sql_body}"

        # 7. Scalar aggregate k-anonymity check (prevents WHERE-narrowed single-person AVG/SUM)
        if k_min > 0 and is_scalar_agg:
            # Check underlying matching row count inside the scoped CTEs
            for sel in ast.find_all(exp.Select):
                if _has_aggregates(sel):
                    probe = sel.copy()
                    probe.set("expressions", [sqlglot.parse_one("COUNT(*) AS _k_n", read="duckdb")])
                    probe.set("order", None)
                    probe.set("limit", None)
                    probe_sql = f"WITH\n{all_ctes}\n{probe.sql(dialect='duckdb')}"
                    n_rows = self.con.execute(probe_sql).fetchone()[0]
                    if n_rows < k_min:
                        policies.append(f"K_ANON:SCALAR_SUPPRESSED(n={n_rows}<{k_min})")
                        return _finish(
                            "ALLOW_K_SUPPRESSED",
                            rewritten_sql,
                            [],
                            [],
                            suppressed_groups=1,
                            reason=f"k-Anonymity suppressed scalar aggregate: matching cohort size {n_rows} < k={k_min}",
                        )
                    policies.append(f"K_ANON:SCALAR_VERIFIED(n={n_rows}>={k_min})")
                    break

        # 8. Execute rewritten SQL on read-only DuckDB
        try:
            rel = self.con.execute(rewritten_sql)
            cols = [d[0] for d in rel.description]
            raw_rows = rel.fetchall()
            rows = [dict(zip(cols, r)) for r in raw_rows]
        except Exception as exc:
            policies.append("EXEC:ERROR")
            return _finish("DENY_BLOCKED", rewritten_sql, [], [], reason=f"Execution error: {exc}")

        # Measure how many small groups were suppressed by HAVING COUNT(*) >= k
        if k_min > 0 and is_grouped_query:
            try:
                pre_count = len(self.con.execute(pre_k_full_sql).fetchall())
                suppressed_groups = max(0, pre_count - len(rows))
            except Exception:
                suppressed_groups = 0

        decision = "ALLOW_K_SUPPRESSED" if suppressed_groups > 0 else "ALLOW_REWRITTEN"
        reason = (
            f"Query rewritten with RLS/DDM/ABAC; {suppressed_groups} small group(s) suppressed (k={k_min})"
            if suppressed_groups > 0
            else "Query rewritten and executed under active RLS/DDM/ABAC policies"
        )
        return _finish(decision, rewritten_sql, cols, rows, suppressed_groups=suppressed_groups, reason=reason)
