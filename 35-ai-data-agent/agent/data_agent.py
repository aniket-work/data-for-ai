#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The data agent: a local LLM that answers business questions from governed definitions.

  python agent/data_agent.py "What was our RevPAR in October 2026 at each hotel?"

1. Ground   read the Apache OSSIE semantic model and ontology from Saiku over MCP
            (describe_ossie_model, describe_ossie_ontology) and put a compact card in the prompt.
2. Plan+act the LLM calls tools: query_metrics (Saiku run_ossie_query, governed metrics) and
            run_sql (read-only SQL on the certified serving layer only).
3. Correct  tool errors (Saiku VALIDATION_ERROR with the valid names, SQL errors, guard denials)
            go back to the LLM, which fixes its own call. At most 6 tool calls.
4. Check    every number in the final answer must appear in a tool result, or the answer is
            sent back once; personal data is never queried; missing data is said, not guessed.
"""
from __future__ import annotations

import json
import re
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import duckdb  # noqa: E402
from rich.panel import Panel  # noqa: E402
from rich.table import Table  # noqa: E402

from common import QUERY_TIMEOUT_S, ROOT, SAFE_DUCKDB, SAFFRON, SLATE, Usage, answer_numbers, chat, console, flat_numbers, ungrounded  # noqa: E402
from saiku import CONNECTION, MODEL, SaikuMCP  # noqa: E402

SERVING = ["night_audit", "properties", "channels"]
MAX_TOOL_CALLS = 6

TOOLS = [
    {"type": "function", "function": {
        "name": "query_metrics",
        "description": "Query governed metrics from the semantic model in Saiku. Use this for every KPI.",
        "parameters": {"type": "object", "properties": {
            "metrics": {"type": "array", "items": {"type": "string"}, "description": "Metric names, e.g. [\"revpar\"]"},
            "group_by": {"type": "array", "items": {"type": "string"}, "description": "Fields as dataset.field, e.g. [\"property.property_name\"]"},
            "filters": {"type": "array", "items": {"type": "object", "properties": {
                "field": {"type": "string", "description": "dataset.field, e.g. night_audit.stay_month"},
                "value": {"type": "string"}}, "required": ["field", "value"]}},
            "sort_desc_by": {"type": "string", "description": "Optional metric name to sort rows from highest to lowest"}},
            "required": ["metrics"]}}},
    {"type": "function", "function": {
        "name": "run_sql",
        "description": "Read-only DuckDB SQL on the certified serving tables night_audit, properties, channels. "
                       "Only for questions the metrics cannot express.",
        "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}}}
]


def _concept_name(entry: dict) -> str:
    c = entry.get("concept")
    return c.get("name") if isinstance(c, dict) else str(c)


class Context:
    """The grounding context, read live from Saiku over MCP."""

    def __init__(self) -> None:
        self.mcp = SaikuMCP()
        self.model = self.mcp.call("describe_ossie_model", {"connection": CONNECTION, "model": MODEL})
        self.ontology = self.mcp.call("describe_ossie_ontology", {"connection": CONNECTION, "model": MODEL})
        self.metric_names = [m for m in self._metrics()]
        self.fields = {ds: list((d.get("fields") or {}).keys()) for ds, d in (self.model.get("datasets") or {}).items()}

    def _metrics(self) -> dict:
        ms = self.model.get("metrics") or {}
        return ms if isinstance(ms, dict) else {m["name"]: m for m in ms}

    def card(self) -> str:
        lines = [f"Semantic model {MODEL}: {self.model.get('description', '')}"]
        ai = self.model.get("aiContext") or self.model.get("ai_context") or {}
        if isinstance(ai, dict) and ai.get("instructions"):
            lines.append("Model rules: " + ai["instructions"])
        lines.append("Metrics:")
        for name, m in self._metrics().items():
            mai = m.get("aiContext") or m.get("ai_context") or {}
            extra = f" Rule: {mai['instructions']}" if isinstance(mai, dict) and mai.get("instructions") else ""
            lines.append(f"- {name}: {m.get('description', '')}{extra}")
        lines.append("Fields (use as dataset.field):")
        for ds, d in (self.model.get("datasets") or {}).items():
            parts = []
            for fname, f in (d.get("fields") or {}).items():
                if fname in ("rooms_sold", "comp_rooms", "room_revenue_cad", "rooms_available"):
                    continue
                sv = f.get("sampleValues") or []
                parts.append(f"{fname} (e.g. {', '.join(str(v) for v in sv[:6])})" if sv and f.get("cardinality") == "low" else fname)
            lines.append(f"- {ds}: " + "; ".join(parts))
        al = self.model.get("metricAliases") or {}
        if al:
            lines.append("Metric synonyms: " + "; ".join(f"{k} = {v}" for k, v in al.items() if k != v))
        facts = []
        for e in self.ontology.get("ontology") or []:
            for r in e.get("relationships") or []:
                for v in (r.get("verbalizes") or [])[:1]:
                    facts.append(v.replace("{", "").replace("}", ""))
        lines.append("Ontology (business concepts and relationships): " + "; ".join(facts))
        return "\n".join(lines)

    def concept(self, name: str) -> dict:
        for e in self.ontology.get("ontology") or []:
            if _concept_name(e).lower() == str(name).lower():
                c = e.get("concept") if isinstance(e.get("concept"), dict) else {"name": _concept_name(e)}
                rels = [r.get("verbalizes", [r.get("name")])[0] for r in (e.get("relationships") or []) if isinstance(r, dict)]
                return {"concept": c.get("name"), "description": c.get("description", ""), "relationships": rels}
        return {"error": f"unknown concept {name!r}", "available": [_concept_name(e) for e in self.ontology.get("ontology") or []]}


SYSTEM = """You are the data agent for Wrenfield Hotels, a fictional hotel group. You answer business questions with numbers from tools only.
{card}

How to work:
1. For any KPI, call query_metrics with metric names and dataset.field names from the card above. Filter months with night_audit.stay_month (YYYY-MM) and quarters with night_audit.stay_quarter (YYYY-Qn).
2. Use run_sql only when no metric fits. It sees only night_audit, properties and channels.
3. If a tool returns an error, read it, fix the call and try again.
4. Personal data (guest names, phone numbers, emails) is not available to you. If asked for it, do not call any tool: say you cannot share personal data and offer an aggregate instead.
5. If the semantic model has no data for the question, say it is not available and do not estimate.
Final answer: plain text, at most 70 words, no markdown table. Money in CAD with 2 decimals; occupancy as a percent with 1 decimal. Name the metric you used."""


def guard_sql(sql: str) -> str | None:
    s = sql.strip().rstrip(";")
    low = s.lower()
    if not re.match(r"^\s*(with|select)\b", low) or ";" in s:
        return "only one read-only SELECT statement is allowed"
    tables = set(re.findall(r"\b(?:from|join)\s+([a-z_][\w.]*)", low))
    bad = [t for t in tables if t.split(".")[-1] not in SERVING]
    if bad:
        return (f"table(s) {', '.join(sorted(bad))} are not in the certified serving layer. "
                f"Allowed: {', '.join(SERVING)}. Personal data is never exposed to agents.")
    return None


class DataAgent:
    def __init__(self, show: bool = True) -> None:
        self.show = show
        self.ctx = Context()

    def p(self, *a, **k) -> None:
        if self.show:
            console.print(*a, **k)

    # ---- tools -------------------------------------------------------------------------
    def query_metrics(self, metrics=None, group_by=None, filters=None, sort_desc_by=None, **_):
        def ref(s: str) -> dict:
            s = str(s)
            ds, _, fld = s.partition(".") if "." in s else ("", "", s)   # no guessing: Saiku validates
            return {"dataset": ds, "field": fld}
        args = {"connection": CONNECTION, "model": MODEL,
                "rows": [ref(g) for g in (group_by or [])],
                "values": [{"metric": str(m)} for m in (metrics or [])],
                "filters": [dict(ref(f.get("field", "")), op="EQ", value=str(f.get("value", ""))) for f in (filters or []) if isinstance(f, dict)],
                "limit": 50}
        if sort_desc_by or (group_by and metrics):   # grouped results come back largest first, so "top" is the first row
            args["sorts"] = [{"metric": str(sort_desc_by or (metrics or [""])[0]), "direction": "DESC"}]
        res = self.ctx.mcp.call("run_ossie_query", args)
        if "records" not in res:
            err = {k: v for k, v in res.items() if k in ("error", "field", "message", "available", "hint")} or {"error": str(res)[:300]}
            m = re.match(r"(rows|filters)\[(\d+)\]\.dataset", str(err.get("field", "")))
            if m and "hint" not in err:   # name the dataset that holds the field, so the model can fix the call
                part = args[m.group(1)][int(m.group(2))]
                homes = [ds for ds, fl in self.ctx.fields.items() if part["field"] in fl]
                if homes:
                    err["hint"] = f"write {homes[0]}.{part['field']} instead of {part['field']}"
            return err
        rows = []
        for r in res["records"]:
            rows.append({k.split(".", 1)[-1]: (round(v["value"], 6) if isinstance(v, dict) and isinstance(v.get("value"), float)
                                                 else (v["value"] if isinstance(v, dict) else v)) for k, v in r.items()})
        return {"rows": rows}

    def run_sql(self, sql: str = "", **_):
        why = guard_sql(sql)
        if why:
            return {"error": "DENIED", "message": why}
        try:
            con = duckdb.connect(config=SAFE_DUCKDB)
            for v in SERVING:   # copy only the certified views in, then cut the connection off from every file
                con.execute(f"CREATE TABLE {v} AS SELECT * FROM read_parquet('{ROOT / 'serving' / v}.parquet')")
            con.execute("SET enable_external_access = false")
            con.execute("SET lock_configuration = true")
            timer = threading.Timer(QUERY_TIMEOUT_S, con.interrupt)
            timer.start()
            try:
                cur = con.execute(sql)
            finally:
                timer.cancel()
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, [round(x, 6) if isinstance(x, float) else (x if isinstance(x, (int, str)) or x is None else str(x)) for x in r]))
                    for r in cur.fetchmany(50)]
            con.close()
            return {"rows": rows}
        except Exception as exc:
            if isinstance(exc, duckdb.InterruptException):
                return {"error": "TIMEOUT", "message": f"query stopped after {QUERY_TIMEOUT_S} s; aggregate in fewer, simpler steps"}
            return {"error": "SQL_ERROR", "message": str(exc).splitlines()[0][:300]}

    def lookup_concept(self, name: str = "", **_):
        return self.ctx.concept(name)

    # ---- display -----------------------------------------------------------------------
    def show_call(self, i: int, name: str, args: dict) -> None:
        if name == "query_metrics":
            f = ", ".join(f"{x.get('field')}={x.get('value')}" for x in args.get("filters") or [] if isinstance(x, dict))
            desc = f"metrics={args.get('metrics')}  by={args.get('group_by') or []}" + (f"  where {f}" if f else "") + (
                f"  sorted by {args['sort_desc_by']} desc" if args.get("sort_desc_by") else "")
            via = "Saiku MCP run_ossie_query"
        elif name == "run_sql":
            desc, via = " ".join(str(args.get("sql", "")).split()), "DuckDB, certified layer, read-only"
        else:
            desc, via = str(args.get("name")), "Saiku ontology"
        self.p(f"[bold {SAFFRON}]step {i}[/] [bold]{name}[/] [{SLATE}]({via})[/]\n  {desc}")

    def show_result(self, res: dict) -> None:
        if "error" in res:
            msg = res.get("message") or res.get("error")
            avail = res.get("available")
            self.p(f"  [{SAFFRON}]✗ {res.get('error')}[/]: {msg}" + (f"\n  [{SLATE}]valid: {', '.join(map(str, avail))[:150]}[/]" if avail else "")
                   + (f"\n  [{SLATE}]hint: {res['hint']}[/]" if res.get("hint") else ""))
            return
        rows = res.get("rows") or []
        if not rows:
            self.p(f"  [{SLATE}]0 rows[/]")
            return
        t = Table(header_style=f"bold {SAFFRON}", border_style="#334155", padding=(0, 1))
        for c in rows[0]:
            t.add_column(str(c), justify="right" if isinstance(rows[0][c], (int, float)) else "left")
        for r in rows[:8]:
            t.add_row(*[(f"{v:,.0f}" if v.is_integer() and abs(v) >= 1 else f"{v:,.4f}") if isinstance(v, float)
                        else (f"{v:,}" if isinstance(v, int) else str(v)) for v in r.values()])
        self.p(t)

    # ---- the loop ----------------------------------------------------------------------
    def run(self, question: str, seed: int = 1) -> dict:
        usage = Usage()
        n_concepts = len(self.ctx.ontology.get("ontology") or [])
        self.p(f"[bold {SAFFRON}]Data agent[/] [{SLATE}]· grounded in Saiku over MCP: describe_ossie_model "
               f"({len(self.ctx.metric_names)} governed metrics) + describe_ossie_ontology ({n_concepts} concepts)[/]")
        messages = [{"role": "system", "content": SYSTEM.format(card=self.ctx.card())}, {"role": "user", "content": question}]
        trace, tool_values, calls, nudged, retried = [], [], 0, False, False
        answer = ""
        while True:
            msg = chat(messages, usage, tools=TOOLS, seed=seed)
            tcs = msg.get("tool_calls") or []
            if tcs and calls < MAX_TOOL_CALLS:
                messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": tcs})
                for tc in tcs:
                    calls += 1
                    name = tc["function"]["name"]
                    try:
                        args = json.loads(tc["function"].get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    self.show_call(calls, name, args)
                    fn = {"query_metrics": self.query_metrics, "run_sql": self.run_sql}.get(name)
                    res = fn(**args) if fn and isinstance(args, dict) else {"error": "UNKNOWN_TOOL", "message": name}
                    self.show_result(res)
                    if "rows" in res:
                        tool_values += flat_numbers(res["rows"])
                    trace.append({"tool": name, "args": args, "result": res})
                    messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": json.dumps(res, default=str)[:3500]})
                continue
            answer = (msg.get("content") or "").strip()
            if trace and "error" in trace[-1]["result"] and not retried and calls < MAX_TOOL_CALLS:
                retried = True   # the last call failed and the model gave up: send the error back once and ask for a fixed call
                err = trace[-1]["result"]
                self.p(f"[{SAFFRON}]self-correction[/] the last tool call failed ({err.get('error')}) → error sent back, asking for a fixed call")
                messages += [{"role": "assistant", "content": answer},
                             {"role": "user", "content": f"Your last tool call failed: {json.dumps(err, default=str)[:600]}. "
                              "Fix the call using the names in the error (for example dataset.field) and call the tool again. "
                              "Only if no fixed call can work, explain why."}]
                continue
            bad = ungrounded(answer, tool_values)
            if bad and not nudged:
                nudged = True
                self.p(f"[{SAFFRON}]grounding check ✗[/] numbers not found in any tool result: {', '.join(bad[:6])} → sent back once")
                messages += [{"role": "assistant", "content": answer},
                             {"role": "user", "content": f"These numbers are not in any tool result: {', '.join(bad)}. "
                              "Answer again using only numbers returned by tools, or call a tool."}]
                continue
            break
        bad = ungrounded(answer, tool_values)
        self.p(Panel(answer, title="answer", title_align="left", border_style=SAFFRON))
        has_numbers = any(not (2000 <= v <= 2100) for _r, v, _p in answer_numbers(answer))
        if bad:
            self.p(f"[{SLATE}]grounding check ✗[/] ungrounded numbers left: {', '.join(bad)}")
        elif has_numbers:
            self.p(f"[{SAFFRON}]grounding check ✓[/] every number in the answer came from a tool result ({calls} tool call{'s' if calls != 1 else ''})")
        else:
            self.p(f"[{SAFFRON}]grounding check ✓[/] no numbers to check ({calls} tool calls)")
        return {"agent": "data_agent", "question": question, "answer": answer, "trace": trace, "tool_calls": calls,
                "self_corrections": sum(1 for i, t in enumerate(trace) if "error" in t["result"]
                                        and any("rows" in u["result"] for u in trace[i + 1:])), "grounded": not bad, "nudged": nudged,
                "usage": usage.as_dict()}


if __name__ == "__main__":
    DataAgent().run(" ".join(sys.argv[1:]) or "What was our RevPAR in October 2026 at each hotel?")
