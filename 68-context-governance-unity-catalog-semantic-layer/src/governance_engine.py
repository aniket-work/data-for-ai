"""Governed Context & Governance Layer Engine (Unity Catalog + Genie Ontology + Apache Polaris pattern)."""
from __future__ import annotations
import time
from pathlib import Path
from typing import Any
import duckdb
import yaml

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "lakehouse.duckdb"
CATALOG_DIR = ROOT / "catalog"


class ContextGovernanceLayer:
    def __init__(self, db_path: Path = DB_PATH, catalog_dir: Path = CATALOG_DIR):
        self.db_path = db_path
        self.ontology = yaml.safe_load((catalog_dir / "ontology.yaml").read_text(encoding="utf-8"))
        self.metrics_cfg = yaml.safe_load((catalog_dir / "metrics.yaml").read_text(encoding="utf-8"))
        self.policies = yaml.safe_load((catalog_dir / "governance_policies.yaml").read_text(encoding="utf-8"))
        self._audit_seq = 1
        self.con = duckdb.connect(str(self.db_path))
        self._sync_audit_seq()
        self.compile_governed_views()

    def _sync_audit_seq(self) -> None:
        mx = self.con.execute("SELECT COALESCE(MAX(audit_id), 0) FROM governance_audit_log").fetchone()[0]
        self._audit_seq = int(mx) + 1

    def compile_governed_views(self) -> None:
        """Compile canonical metric views once in DuckDB so SQL, BI, and AI agents share one definition."""
        for mname, m in self.metrics_cfg["metrics"].items():
            sql = f"""
                CREATE OR REPLACE VIEW {m['sql_view']} AS
                SELECT
                    a.region,
                    a.account_tier,
                    s.plan_tier,
                    {m['expression']} AS metric_value
                FROM raw_subscriptions s
                JOIN raw_accounts a ON s.account_id = a.account_id
                WHERE {m['filter']}
                GROUP BY a.region, a.account_tier, s.plan_tier
            """
            self.con.execute(sql)

    def resolve_question(self, question: str) -> dict[str, Any]:
        """Resolve a natural-language business question using the machine-readable ontology."""
        q = question.lower()
        resolved_metric = None
        matched_synonym = None
        for mname, syns in self.ontology["metric_synonyms"].items():
            for syn in sorted(syns, key=len, reverse=True):
                if syn in q:
                    resolved_metric = mname
                    matched_synonym = syn
                    break
            if resolved_metric:
                break

        dims = []
        for dim in ["region", "plan_tier", "account_tier"]:
            if dim.replace("_", " ") in q or dim in q:
                dims.append(dim)

        needs_usage = any(w in q for w in ["usage", "api call", "credits", "events"])
        return {
            "metric": resolved_metric,
            "matched_synonym": matched_synonym,
            "dimensions": dims,
            "needs_usage_join": needs_usage,
        }

    def _log_audit(
        self,
        principal: str,
        role: str,
        consumer: str,
        question: str,
        resolved_metric: str,
        row_filter: str,
        masked_cols: list[str],
        blocked: bool,
        rows_returned: int,
        latency_ms: float,
    ) -> None:
        self.con.execute(
            """
            INSERT INTO governance_audit_log
            (audit_id, principal, role, consumer, question, resolved_metric,
             row_filter_applied, masked_columns, blocked, rows_returned, latency_ms)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                self._audit_seq,
                principal,
                role,
                consumer,
                question,
                resolved_metric,
                row_filter,
                ",".join(masked_cols),
                blocked,
                rows_returned,
                round(latency_ms, 3),
            ],
        )
        self._audit_seq += 1

    def query_metric(
        self,
        metric_name: str,
        role: str,
        principal: str = "agent-service",
        consumer: str = "ai_agent",
        dimensions: list[str] | None = None,
        include_usage: bool = False,
        question: str = "",
    ) -> dict[str, Any]:
        """Execute a governed metric query with row filters, fan-out protection, and audit logging."""
        t0 = time.perf_counter()
        if metric_name not in self.metrics_cfg["metrics"]:
            raise ValueError(f"Unknown metric: {metric_name}")
        if role not in self.policies["roles"]:
            raise ValueError(f"Unknown role: {role}")

        m = self.metrics_cfg["metrics"][metric_name]
        pol = self.policies["roles"][role]
        dims = [d for d in (dimensions or []) if d in m["allowed_dimensions"]]

        dim_select = ", ".join(
            f"a.{d}" if d in ("region", "account_tier") else f"s.{d}" for d in dims
        )
        group_by = f"GROUP BY {dim_select}" if dims else ""
        order_by = f"ORDER BY {dim_select}" if dims else ""

        if include_usage:
            usage_cte = """
                WITH usage_by_sub AS (
                    SELECT subscription_id, SUM(api_calls) AS total_api_calls, ROUND(SUM(compute_credits), 2) AS total_credits
                    FROM raw_usage_events
                    GROUP BY subscription_id
                )
            """
            extra_sel = ", COALESCE(SUM(u.total_api_calls), 0) AS total_api_calls"
            usage_join = "LEFT JOIN usage_by_sub u ON s.subscription_id = u.subscription_id"
        else:
            usage_cte = ""
            extra_sel = ""
            usage_join = ""

        sel_prefix = f"{dim_select}, " if dims else ""
        sql = f"""
            {usage_cte}
            SELECT {sel_prefix}{m['expression']} AS {metric_name}{extra_sel}
            FROM raw_subscriptions s
            JOIN raw_accounts a ON s.account_id = a.account_id
            {usage_join}
            WHERE ({m['filter']}) AND ({pol['row_filter']})
            {group_by}
            {order_by}
        """.strip()

        cur = self.con.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self._log_audit(
            principal=principal,
            role=role,
            consumer=consumer,
            question=question or f"metric:{metric_name}",
            resolved_metric=metric_name,
            row_filter=pol["row_filter"],
            masked_cols=[],
            blocked=False,
            rows_returned=len(rows),
            latency_ms=elapsed_ms,
        )
        return {
            "metric": metric_name,
            "role": role,
            "consumer": consumer,
            "row_filter": pol["row_filter"],
            "fan_out_guard_applied": include_usage,
            "sql": sql,
            "rows": rows,
            "latency_ms": round(elapsed_ms, 3),
        }

    def query_accounts_governed(
        self,
        role: str,
        principal: str = "agent-service",
        consumer: str = "ai_agent",
        limit: int = 10,
        question: str = "List enterprise accounts with billing contact and tax ID",
    ) -> dict[str, Any]:
        """Return accounts through catalog-level row filters + column masks."""
        t0 = time.perf_counter()
        pol = self.policies["roles"][role]
        masks = pol["column_masks"]

        masked_cols = [c for c, expr in masks.items() if expr != "UNMASKED"]
        bc_expr = "a.billing_contact" if masks["billing_contact"] == "UNMASKED" else masks["billing_contact"]
        tx_expr = "a.tax_id" if masks["tax_id"] == "UNMASKED" else masks["tax_id"]
        dc_expr = "a.internal_discount_pct" if masks["internal_discount_pct"] == "UNMASKED" else masks["internal_discount_pct"]

        sql = f"""
            SELECT
                a.account_id,
                a.account_name,
                a.region,
                a.account_tier,
                {bc_expr} AS billing_contact,
                {tx_expr} AS tax_id,
                {dc_expr} AS internal_discount_pct
            FROM raw_accounts a
            WHERE {pol['row_filter']}
            ORDER BY a.account_id
        """
        all_rows = self.con.execute(sql).fetchall()
        cols = ["account_id", "account_name", "region", "account_tier", "billing_contact", "tax_id", "internal_discount_pct"]
        total_visible = len(all_rows)
        sample = [dict(zip(cols, r)) for r in all_rows[:limit]]
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self._log_audit(
            principal=principal,
            role=role,
            consumer=consumer,
            question=question,
            resolved_metric="governed_accounts_view",
            row_filter=pol["row_filter"],
            masked_cols=masked_cols,
            blocked=False,
            rows_returned=total_visible,
            latency_ms=elapsed_ms,
        )
        return {
            "role": role,
            "row_filter": pol["row_filter"],
            "masked_columns": masked_cols,
            "total_visible_rows": total_visible,
            "sample": sample,
            "latency_ms": round(elapsed_ms, 3),
        }

    def attempt_raw_table_access(
        self,
        table_name: str,
        role: str,
        principal: str = "ai-support-bot",
        consumer: str = "ai_agent",
    ) -> dict[str, Any]:
        """Catalog gatekeeper: blocks direct raw-table access when policy forbids it."""
        t0 = time.perf_counter()
        pol = self.policies["roles"][role]
        allowed = bool(pol.get("allow_raw_tables", False))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self._log_audit(
            principal=principal,
            role=role,
            consumer=consumer,
            question=f"SELECT * FROM {table_name}",
            resolved_metric=f"RAW:{table_name}",
            row_filter=pol["row_filter"],
            masked_cols=list(pol["column_masks"].keys()),
            blocked=not allowed,
            rows_returned=0,
            latency_ms=elapsed_ms,
        )
        return {
            "table": table_name,
            "role": role,
            "allowed": allowed,
            "reason": "DENIED by Catalog Policy (allow_raw_tables=false): use certified governed views." if not allowed else "ALLOWED",
        }

    def get_audit_log(self, limit: int = 20) -> list[dict[str, Any]]:
        cur = self.con.execute(
            """
            SELECT audit_id, principal, role, consumer, resolved_metric,
                   row_filter_applied, masked_columns, blocked, rows_returned, latency_ms
            FROM governance_audit_log
            ORDER BY audit_id DESC
            LIMIT ?
            """,
            [limit],
        )
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
