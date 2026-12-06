# SPDX-License-Identifier: MIT
"""The tools the DataOps agent can call. All of them read; none of them changes production.

get_failed_run    the latest failed Dagster run: which check failed and what was skipped (Dagster run log)
get_lineage       upstream and downstream of an asset (Dagster asset graph) + the Saiku metrics that depend on it
get_ontology      business and DataOps context from Saiku MCP describe_ossie_ontology
profile_source    the new vendor file vs the data contract and 30 days of published history
test_fix          apply a candidate column adapter in a SANDBOX copy of the warehouse and run every check
"""
from __future__ import annotations

import copy
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("DAGSTER_HOME", str(ROOT / ".runtime" / "dagster_home"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import duckdb  # noqa: E402
from dagster import DagsterInstance, DagsterRunStatus, RunsFilter  # noqa: E402

from pipeline import steps  # noqa: E402
from pipeline.definitions import defs  # noqa: E402
from saiku_mcp import CONNECTION, MODEL, SaikuMCP  # noqa: E402

SCHEMAS = {
    "get_failed_run": {"type": "function", "function": {
        "name": "get_failed_run",
        "description": "Read the latest failed pipeline run from the Dagster run log: failed check, its details, skipped assets.",
        "parameters": {"type": "object", "properties": {}}}},
    "get_lineage": {"type": "function", "function": {
        "name": "get_lineage",
        "description": "Upstream and downstream assets of a pipeline asset, and the semantic-layer metrics that depend on it.",
        "parameters": {"type": "object", "properties": {"asset": {"type": "string", "description": "e.g. raw_fare_taps"}},
                       "required": ["asset"]}}},
    "get_ontology": {"type": "function", "function": {
        "name": "get_ontology",
        "description": "Business and DataOps context from the ontology (Saiku MCP describe_ossie_ontology): what a fare tap, "
                       "data contract, quality check or human approval is, and how they relate.",
        "parameters": {"type": "object", "properties": {}}}},
    "profile_source": {"type": "function", "function": {
        "name": "profile_source",
        "description": "Compare the vendor file for a service date with the data contract and the last 30 days of history.",
        "parameters": {"type": "object", "properties": {"service_date": {"type": "string", "description": "YYYY-MM-DD"}},
                       "required": ["service_date"]}}},
    "test_fix": {"type": "function", "function": {
        "name": "test_fix",
        "description": "Test a column adapter in a sandbox copy of the warehouse (never production): read source_column into "
                       "the contract column target_column, multiplied by multiply_by. Returns every check result.",
        "parameters": {"type": "object", "properties": {
            "service_date": {"type": "string"}, "source_column": {"type": "string"}, "target_column": {"type": "string"},
            "multiply_by": {"type": "number"}}, "required": ["service_date", "source_column", "target_column", "multiply_by"]}}},
}


class Tools:
    def __init__(self) -> None:
        self.env = steps.Env()
        self._mcp: SaikuMCP | None = None
        self.last_passing_fix: dict | None = None

    @property
    def mcp(self) -> SaikuMCP:
        if self._mcp is None:
            self._mcp = SaikuMCP()
        return self._mcp

    # ------------------------------------------------------------ Dagster run log
    def get_failed_run(self) -> dict:
        inst = DagsterInstance.get()
        runs = inst.get_runs(filters=RunsFilter(statuses=[DagsterRunStatus.FAILURE]), limit=1)
        if not runs:
            return {"error": "no failed runs"}
        run = runs[0]
        failed, ran = [], set()
        for e in inst.all_logs(run.run_id):
            de = e.dagster_event
            if not de:
                continue
            if de.event_type_value == "ASSET_CHECK_EVALUATION" and not de.event_specific_data.passed:
                md = de.event_specific_data.metadata or {}
                failed.append({"asset": de.event_specific_data.asset_key.to_user_string(),
                               "check": de.event_specific_data.check_name,
                               **{k: v.value for k, v in md.items()}})
            if de.event_type_value == "STEP_START":
                ran.add(de.step_key)
        order = ["routes", "raw_fare_taps", "stg_fare_taps", "fct_ridership_daily", "published_ridership"]
        day = run.tags.get("service_date")
        published = sorted(p.stem for p in (self.env.serving / "ridership_daily").glob("*.parquet"))
        return {"run_id": run.run_id[:8], "service_date": day, "status": "FAILURE", "failed_checks": failed,
                "not_executed": [a for a in order if a not in ran], "file": f"landing/fare_taps/{day}.csv",
                "last_published_day": published[-1] if published else None}

    # ------------------------------------------------------------ lineage
    def get_lineage(self, asset: str) -> dict:
        ag = defs.resolve_asset_graph()
        keys = {k.to_user_string(): k for k in ag.get_all_asset_keys()}
        if asset not in keys:
            return {"error": f"unknown asset {asset}", "assets": sorted(keys)}

        def walk(k, attr):
            out, todo = [], [k]
            while todo:
                for n in getattr(ag.get(todo.pop()), attr):
                    s = n.to_user_string()
                    if s not in out:
                        out.append(s)
                        todo.append(n)
            return out
        down = walk(keys[asset], "child_keys")
        metrics = []
        if "published_ridership" in down or asset == "published_ridership":
            model = self.mcp.call("describe_ossie_model", {"connection": CONNECTION, "model": MODEL})
            for name, m in (model.get("metrics") or {}).items():
                desc = m.get("description", "") if isinstance(m, dict) else ""
                metrics.append(f"{name}: {desc}")
        return {"asset": asset, "upstream": walk(keys[asset], "parent_keys"),
                "downstream": down, "checks": [c.name for c in ag.get(keys[asset]).check_keys],
                "source": "landing/fare_taps/<date>.csv (fare vendor export)" if asset == "raw_fare_taps" else None,
                "semantic_layer": {"model": f"Saiku OSSIE model {MODEL}", "metrics": metrics} if metrics else None}

    # ------------------------------------------------------------ ontology
    def get_ontology(self) -> dict:
        res = self.mcp.call("describe_ossie_ontology", {"connection": CONNECTION, "model": MODEL})
        links = []
        for entry in res.get("ontology") or []:
            for rel in entry.get("relationships") or []:
                for v in rel.get("verbalizes") or []:
                    if "{String}" not in v:
                        links.append(v.replace("{", "").replace("}", ""))
        return {"source": "Saiku MCP describe_ossie_ontology", "concepts": len(res.get("ontology") or []), "links": links}

    # ------------------------------------------------------------ source profile
    def profile_source(self, service_date: str) -> dict:
        c = self.env.load_contract()
        raw = self.env.raw_dir / f"{service_date}.parquet"
        if not raw.exists():
            return {"error": f"no raw file for {service_date}"}
        con = duckdb.connect()
        cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{raw}')").fetchall()]
        missing = [k for k in c["columns"] if k not in cols and c["columns"][k].get("required")]
        new = [x for x in cols if x not in c["columns"]]
        wh = duckdb.connect(str(self.env.warehouse), read_only=True)
        out = {"service_date": service_date, "export_version": steps.manifest(self.env, service_date).get("export_version"),
               "missing_contract_columns": {}, "new_columns": {}}
        for m in missing:
            spec = c["columns"][m]
            hist = {}
            if m == "fare_cents":
                med, vals = wh.execute("SELECT median(fare_cents) FILTER (WHERE fare_cents > 0), list(DISTINCT fare_cents ORDER BY fare_cents) "
                                       "FROM staging.fare_taps WHERE service_date >= CAST(? AS DATE) - INTERVAL 30 DAY",
                                       [service_date]).fetchone()
                hist = {"median_paid_last_30_days": float(med), "distinct_values_last_30_days": vals}
            out["missing_contract_columns"][m] = {"type": spec["type"], "unit": spec.get("unit"), **hist}
        hist_vals = set(out["missing_contract_columns"].get("fare_cents", {}).get("distinct_values_last_30_days") or [])
        for n in new:
            num = con.execute(f"SELECT count(*) FILTER (WHERE TRY_CAST({n} AS DOUBLE) IS NULL), count(*) FROM read_parquet('{raw}')").fetchone()
            if num[0] == 0:
                med, lo, hi, vals = con.execute(f"SELECT median(CAST({n} AS DOUBLE)), min(CAST({n} AS DOUBLE)), max(CAST({n} AS DOUBLE)), "
                                                f"list(DISTINCT CAST({n} AS DOUBLE) ORDER BY 1) FROM read_parquet('{raw}')").fetchone()
                info = {"numeric": True, "median": med, "min": lo, "max": hi, "distinct_values": vals[:8]}
                if hist_vals:
                    info["values_x100_match_fare_cents_history"] = {round(v * 100) for v in vals} <= hist_vals
                    info["values_x1_match_fare_cents_history"] = {round(v) for v in vals} <= hist_vals
            else:
                vals = [r[0] for r in con.execute(f"SELECT DISTINCT {n} FROM read_parquet('{raw}') LIMIT 5").fetchall()]
                info = {"numeric": False, "sample_values": vals}
            out["new_columns"][n] = info
        wh.close()
        return out

    # ------------------------------------------------------------ sandbox test
    def test_fix(self, service_date: str, source_column: str, target_column: str, multiply_by: float) -> dict:
        cand = copy.deepcopy(self.env.load_contract())
        mult = int(multiply_by) if float(multiply_by).is_integer() else float(multiply_by)
        cand["adapters"] = [a for a in cand.get("adapters") or [] if a["target"] != target_column] + [
            {"target": target_column, "source": source_column, "multiply_by": mult}]
        box = steps.sandbox(self.env, cand)
        res = steps.dry_run(box, service_date)
        checks = [{"check": "schema_contract", "passed": res["schema_contract"]["passed"],
                   "detail": f"missing {res['schema_contract']['missing']}"}] + res["checks"]
        ok = all(c["passed"] for c in checks)
        out = {"sandbox": True, "adapter": {"source": source_column, "target": target_column, "multiply_by": mult},
               "all_checks_passed": ok, "checks": [f"{'PASS' if c['passed'] else 'FAIL'} {c['check']}: {c['detail']}" for c in checks]}
        if "fact" in res:
            out["sandbox_result"] = {"boardings": res["fact"]["boardings"], "fare_revenue": round(res["fact"]["fare_revenue"], 2)}
        if ok:
            self.last_passing_fix = {"service_date": service_date, **out["adapter"], "checks": out["checks"]}
        return out

    def run(self, name: str, args: dict) -> dict:
        try:
            return getattr(self, name)(**args)
        except TypeError as exc:
            return {"error": f"bad arguments: {exc}"}
