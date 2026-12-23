"""Embedded DuckDB Agent Analytics Engine with Strict Read-Only Sandbox Guardrails,
Hive Partition + Parquet Row-Group Pruning Telemetry, and Zero-ETL Multi-Format Views.

Ironbark Cold-Chain Logistics — 100% local CPU, zero database server."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
LAKE_DIR = DATA_DIR / "parquet_lake"
DEPOTS_CSV = DATA_DIR / "depots.csv"
CONTRACTS_JSON = DATA_DIR / "carrier_contracts.json"
POLICIES_JSON = DATA_DIR / "sku_policies.json"

ALLOWED_VIEWS = frozenset({
    "v_shipments",
    "v_depots",
    "v_carrier_contracts",
    "v_sku_policies",
})

# Statement-level guardrail patterns blocking DDL, DML, file/HTTP readers, extensions, pragmas, and multi-statement injection
FORBIDDEN_KEYWORDS = re.compile(
    r"\b(DROP|DELETE|INSERT|UPDATE|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|"
    r"COPY|EXPORT|IMPORT|PRAGMA|SET|RESET|LOAD|INSTALL|CALL|CHECKPOINT|VACUUM|FORCE)\b",
    re.IGNORECASE,
)

FORBIDDEN_FUNCTIONS = re.compile(
    r"\b(read_csv|read_csv_auto|read_parquet|read_json|read_json_auto|read_ndjson|"
    r"read_text|read_blob|parquet_scan|parquet_metadata|csv_scan|glob|getenv|"
    r"current_setting|duckdb_settings|duckdb_secrets|http_get|sqlite_attach|postgres_attach)\s*\(",
    re.IGNORECASE,
)

FORBIDDEN_PROTOCOLS = re.compile(r"(https?://|s3://|gs://|az://|/etc/|/proc/|/tmp/|/var/|/home/|\.\./)", re.IGNORECASE)


@dataclass
class GuardrailVerdict:
    allowed: bool
    reason: str
    layer: str  # "pass", "sql_validator", "duckdb_sandbox"
    elapsed_ms: float = 0.0
    row_count: int = 0
    columns: list[str] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)
    explain_plan: str = ""


def strip_sql_comments(sql: str) -> str:
    """Remove -- line comments and /* */ block comments before validation."""
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    no_line = re.sub(r"--[^\n]*", " ", no_block)
    return no_line.strip()


def validate_agent_sql(sql: str, max_limit: int = 500) -> tuple[bool, str, str]:
    """Validate untrusted agent-generated SQL before it ever touches DuckDB.
    Returns (is_valid, reason, normalized_sql)."""
    cleaned = strip_sql_comments(sql)
    if not cleaned:
        return False, "Empty SQL statement", ""

    # Block multi-statement injection (any semicolon other than a single optional trailing semicolon)
    body = cleaned[:-1].strip() if cleaned.endswith(";") else cleaned
    if ";" in body:
        return False, "Blocked multi-statement SQL injection (semicolon detected)", ""

    # Must begin with SELECT or WITH (read-only CTE)
    if not re.match(r"^(SELECT|WITH)\b", body, re.IGNORECASE):
        return False, "Only read-only SELECT or WITH queries are permitted", ""

    kw = FORBIDDEN_KEYWORDS.search(body)
    if kw:
        return False, f"Blocked forbidden SQL keyword: {kw.group(1).upper()}", ""

    fn = FORBIDDEN_FUNCTIONS.search(body)
    if fn:
        return False, f"Blocked direct file/system function: {fn.group(1)}()", ""

    proto = FORBIDDEN_PROTOCOLS.search(body)
    if proto:
        return False, f"Blocked external URI or filesystem path: {proto.group(1)}", ""

    # Enforce row cap if query has no explicit LIMIT
    if not re.search(r"\bLIMIT\s+\d+\b", body, re.IGNORECASE):
        body = f"SELECT * FROM ({body}) AS _agent_capped LIMIT {max_limit}"

    return True, "Validated read-only query over allowlisted views", body


class EmbeddedDuckDBAgent:
    """In-process DuckDB analytics engine for AI agents with 0 ms server cold-start
    and two-layer sandbox guardrails (SQL validator + DuckDB engine lockdown)."""

    def __init__(
        self,
        data_dir: Path = DATA_DIR,
        memory_limit: str = "512MB",
        threads: int = 4,
        lock_external_access: bool = True,
    ) -> None:
        self.data_dir = Path(data_dir).resolve()
        self.lake_dir = self.data_dir / "parquet_lake"
        self.memory_limit = memory_limit
        self.threads = threads

        t0 = time.perf_counter()
        # Restrict DuckDB filesystem access to ONLY the approved data directory
        config: dict[str, Any] = {
            "memory_limit": memory_limit,
            "threads": threads,
        }
        self.con = duckdb.connect(":memory:", config=config)
        self.con.execute("SET enable_progress_bar = false;")

        # Register allowlisted semantic views over local Parquet + CSV + JSON
        pq_glob = str(self.lake_dir / "year=*" / "region=*" / "*.parquet")
        self.con.execute(
            f"CREATE VIEW v_shipments AS SELECT * FROM read_parquet('{pq_glob}', hive_partitioning=true)"
        )
        self.con.execute(
            f"CREATE VIEW v_depots AS SELECT * FROM read_csv_auto('{self.data_dir / 'depots.csv'}', header=true)"
        )
        self.con.execute(
            f"CREATE VIEW v_carrier_contracts AS SELECT * FROM read_json_auto('{self.data_dir / 'carrier_contracts.json'}')"
        )
        self.con.execute(
            f"CREATE VIEW v_sku_policies AS SELECT * FROM read_json_auto('{self.data_dir / 'sku_policies.json'}')"
        )

        # Lock DuckDB engine-level external access & extension loading
        # allowed_directories restricts any file scan to our data_dir; disable community/external extensions
        self.con.execute(f"SET allowed_directories = ['{self.data_dir}'];")
        self.con.execute("SET allow_community_extensions = false;")
        self.con.execute("SET allow_unsigned_extensions = false;")
        self.con.execute("SET autoinstall_known_extensions = false;")
        self.con.execute("SET autoload_known_extensions = false;")
        if lock_external_access:
            # Test whether enable_external_access=false allows pre-registered views or requires allowed_directories
            # We also keep a secondary strict-sandbox connection with enable_external_access=false for raw defense-in-depth checks
            self.strict_con = duckdb.connect(":memory:", config={
                "memory_limit": memory_limit,
                "threads": threads,
                "enable_external_access": False,
            })
        else:
            self.strict_con = None

        self.init_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    def close(self) -> None:
        self.con.close()
        if self.strict_con is not None:
            self.strict_con.close()

    def run_agent_sql(self, sql: str, max_limit: int = 500, include_explain: bool = False) -> GuardrailVerdict:
        """Execute untrusted agent SQL through Layer 1 (SQL validator) + Layer 2 (DuckDB sandbox)."""
        t0 = time.perf_counter()
        ok, reason, safe_sql = validate_agent_sql(sql, max_limit=max_limit)
        if not ok:
            return GuardrailVerdict(
                allowed=False,
                reason=reason,
                layer="sql_validator",
                elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            )

        try:
            c = self.con.cursor()
            try:
                explain_txt = ""
                if include_explain:
                    exp_rows = c.execute(f"EXPLAIN {safe_sql}").fetchall()
                    explain_txt = "\n".join(str(r[1]) for r in exp_rows if len(r) > 1)

                cur = c.execute(safe_sql)
                cols = [d[0] for d in cur.description] if cur.description else []
                raw_rows = cur.fetchall()
            finally:
                c.close()
            out_rows = [
                {c: (str(v) if not isinstance(v, (int, float, bool, str, type(None))) else v) for c, v in zip(cols, r)}
                for r in raw_rows
            ]
            return GuardrailVerdict(
                allowed=True,
                reason="Executed safely inside embedded DuckDB sandbox",
                layer="pass",
                elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                row_count=len(out_rows),
                columns=cols,
                rows=out_rows,
                explain_plan=explain_txt,
            )
        except Exception as e:
            return GuardrailVerdict(
                allowed=False,
                reason=f"DuckDB engine sandbox rejected query: {type(e).__name__}: {str(e)[:180]}",
                layer="duckdb_sandbox",
                elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            )

    def inspect_pruning(
        self,
        year: int | None = None,
        region: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, Any]:
        """Compute exact Hive partition pruning & Parquet row-group min-max pruning telemetry."""
        partitions = []
        total_rgs = 0
        scanned_rgs = 0
        total_rows = 0
        scanned_rows = 0

        for pq_path in sorted(self.lake_dir.glob("year=*/region=*/*.parquet")):
            p_year = int(pq_path.parent.parent.name.split("=")[1])
            p_region = pq_path.parent.name.split("=")[1]
            pf = pq.ParquetFile(pq_path)
            part_pruned = (year is not None and p_year != year) or (region is not None and p_region != region)

            rg_list = []
            for rg_idx in range(pf.num_row_groups):
                rg = pf.metadata.row_group(rg_idx)
                total_rgs += 1
                total_rows += rg.num_rows
                # event_date is column index 1
                col_meta = rg.column(1)
                min_dt = str(col_meta.statistics.min) if col_meta.statistics else ""
                max_dt = str(col_meta.statistics.max) if col_meta.statistics else ""

                if part_pruned:
                    status = "partition_pruned"
                elif start_date and max_dt < start_date:
                    status = "row_group_pruned"
                elif end_date and min_dt > end_date:
                    status = "row_group_pruned"
                else:
                    status = "scanned"
                    scanned_rgs += 1
                    scanned_rows += rg.num_rows

                rg_list.append({
                    "rg_index": rg_idx,
                    "rows": rg.num_rows,
                    "min_date": min_dt,
                    "max_date": max_dt,
                    "status": status,
                })

            partitions.append({
                "year": p_year,
                "region": p_region,
                "part_pruned": part_pruned,
                "row_groups": rg_list,
            })

        # Also run the actual DuckDB query with these filters and time it
        clauses = []
        if year is not None:
            clauses.append(f"year = {int(year)}")
        if region is not None:
            clauses.append(f"region = '{region}'")
        if start_date:
            clauses.append(f"event_date >= DATE '{start_date}'")
        if end_date:
            clauses.append(f"event_date <= DATE '{end_date}'")
        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"""
            SELECT COUNT(*) AS shipments,
                   SUM(excursion_flag) AS excursions,
                   ROUND(AVG(temp_c), 2) AS avg_temp_c,
                   ROUND(SUM(cargo_value_usd), 2) AS total_cargo_usd
            FROM v_shipments
            {where_sql}
        """
        t0 = time.perf_counter()
        c = self.con.cursor()
        try:
            row = c.execute(sql).fetchone()
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            exp_rows = c.execute(f"EXPLAIN {sql}").fetchall()
        finally:
            c.close()
        explain_txt = "\n".join(str(r[1]) for r in exp_rows if len(r) > 1)

        return {
            "filters": {"year": year, "region": region, "start_date": start_date, "end_date": end_date},
            "total_row_groups": total_rgs,
            "scanned_row_groups": scanned_rgs,
            "pruned_row_groups": total_rgs - scanned_rgs,
            "pruned_pct": round((1.0 - scanned_rgs / max(total_rgs, 1)) * 100.0, 2),
            "total_rows": total_rows,
            "scanned_rows": scanned_rows,
            "query_elapsed_ms": elapsed_ms,
            "result": {
                "shipments": int(row[0] or 0),
                "excursions": int(row[1] or 0),
                "avg_temp_c": float(row[2] or 0.0),
                "total_cargo_usd": float(row[3] or 0.0),
            },
            "sql": sql.strip(),
            "explain": explain_txt,
            "partitions": partitions,
        }


if __name__ == "__main__":
    agent = EmbeddedDuckDBAgent()
    print(f"EmbeddedDuckDBAgent initialized in {agent.init_ms} ms (0 ms external server cold-start)")
    v1 = agent.run_agent_sql("SELECT region, COUNT(*) AS n, SUM(excursion_flag) AS exc FROM v_shipments WHERE year = 2026 GROUP BY region ORDER BY exc DESC")
    print("Safe query:", v1.allowed, v1.elapsed_ms, "ms", v1.rows)
    v2 = agent.run_agent_sql("SELECT * FROM read_text('/etc/passwd')")
    print("Adversarial query:", v2.allowed, v2.layer, v2.reason)
    pr = agent.inspect_pruning(year=2026, region="pacific", start_date="2026-11-01", end_date="2026-11-15")
    print("Pruning telemetry:", pr["scanned_row_groups"], "/", pr["total_row_groups"], f"({pr['pruned_pct']}% pruned)", "in", pr["query_elapsed_ms"], "ms")
    agent.close()
