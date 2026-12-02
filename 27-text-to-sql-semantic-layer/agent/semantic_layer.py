"""Compile a small, validated query plan into SQL using the governed YAML.

The language model only produces the plan (which metrics, dimensions, filters and
period). Every number comes from SQL that this compiler writes from Finance's
definitions, so the same question always gets the same answer.
"""
from pathlib import Path
import datetime as dt
import json

import yaml

HERE = Path(__file__).resolve().parent.parent
LAYER = yaml.safe_load((HERE / "semantic" / "halcyon_revenue.yaml").read_text())


class PlanError(ValueError):
    pass


def day_before(d):
    return (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat()


def validate(plan):
    """A plan is {"metrics": [{"name", "group_by", "filters"}], "period"}. Reject anything not governed."""
    items = plan.get("metrics") or []
    if not items:
        raise PlanError("No governed metric matches this question. Ask Finance to define it first.")
    period = plan.get("period") or LAYER["fiscal_calendar"]["current_quarter"]
    if period not in LAYER["periods"]:
        raise PlanError(f"Unknown period '{period}'.")
    clean = []
    for it in items:
        it = {"name": it} if isinstance(it, str) else dict(it)
        m = it.get("name")
        if m not in LAYER["metrics"]:
            raise PlanError(f"'{m}' is not a governed metric. Ask Finance to define it first.")
        gb = [d for d in (it.get("group_by") or []) if d]
        for d in gb:
            if d not in LAYER["dimensions"]:
                raise PlanError(f"'{d}' is not a governed dimension.")
        flt = {}
        guard_words = ("internal", "test", "sandbox", "trial", "account_type", "exclude", "filters", "is_trial")
        for d, v in (it.get("filters") or {}).items():
            if any(w in str(d).lower() for w in guard_words) or isinstance(v, (dict, list, bool)):
                continue  # already enforced by an always-on guardrail
            dim = LAYER["dimensions"].get(d)
            if not dim:
                raise PlanError(f"'{d}' is not a governed dimension.")
            if v in (None, "", "all", "All"):
                continue
            if "values" in dim and v not in dim["values"]:
                raise PlanError(f"'{v}' is not a valid {d}.")
            flt[d] = v
        clean.append({"name": m, "group_by": gb, "filters": flt})
    return {"metrics": clean, "period": period}


def _where(item):
    w = [g["sql"] for g in LAYER["guardrails"] if "sql" in g]
    for d, v in item["filters"].items():
        w.append(f"{LAYER['dimensions'][d]['sql']} = '{v}'")
    return " AND ".join(w)


def compile_metric(item, period):
    metric = item["name"]
    start, end = LAYER["periods"][period]
    snap = LAYER["entities"]["arr_snapshot"]["sql"]
    dims = [LAYER["dimensions"][d]["sql"] for d in item["group_by"]]
    sel = "".join(f"{d} AS {n}, " for d, n in zip(dims, item["group_by"]))
    grp = f"\nGROUP BY {', '.join(dims)}\nORDER BY 1" if dims else ""
    where = _where(item)
    open_snap = snap.format(date=day_before(start)).strip()
    close_snap = snap.format(date=end).strip()
    ind = lambda s: s.replace("\n", "\n  ")
    if metric == "arr":
        return (f"WITH close AS (\n  {ind(close_snap)}\n)\n"
                f"SELECT {sel}SUM(c.arr_usd) AS arr\nFROM close c JOIN accounts a USING (account_id)\n"
                f"WHERE {where}{grp}")
    if metric in ("nrr", "logo_churn_rate"):
        val = ("SUM(COALESCE(c.arr_usd, 0)) / SUM(o.arr_usd) AS nrr" if metric == "nrr" else
               "COUNT(*) FILTER (WHERE c.account_id IS NULL) * 1.0 / COUNT(*) AS logo_churn_rate")
        return (f"WITH open AS (\n  {ind(open_snap)}\n),\nclose AS (\n  {ind(close_snap)}\n)\n"
                f"SELECT {sel}{val}\nFROM open o\nLEFT JOIN close c USING (account_id)\n"
                f"JOIN accounts a USING (account_id)\nWHERE {where}{grp}")
    if metric == "net_revenue":
        return (f"SELECT {sel}SUM(CASE WHEN i.doc_type = 'invoice' THEN i.amount_usd ELSE -i.amount_usd END)"
                f" AS net_revenue\nFROM invoices i JOIN accounts a USING (account_id)\n"
                f"WHERE i.status <> 'void'\n  AND i.invoice_date BETWEEN DATE '{start}' AND DATE '{end}'\n"
                f"  AND {where}\nGROUP BY {', '.join(dims)}\nORDER BY net_revenue DESC" if dims else
                f"SELECT SUM(CASE WHEN i.doc_type = 'invoice' THEN i.amount_usd ELSE -i.amount_usd END)"
                f" AS net_revenue\nFROM invoices i JOIN accounts a USING (account_id)\n"
                f"WHERE i.status <> 'void'\n  AND i.invoice_date BETWEEN DATE '{start}' AND DATE '{end}'\n  AND {where}")
    raise PlanError(metric)


def lineage(plan):
    out = []
    for it in plan["metrics"]:
        md = LAYER["metrics"][it["name"]]
        out.append({"metric": it["name"], "label": md["label"], "definition": " ".join(md["description"].split()),
                    "filters": it["filters"], "group_by": it["group_by"]})
    return {"metrics": out, "owner": LAYER["owner"], "certified": LAYER["certified"], "version": LAYER["version"],
            "guardrails": [g["id"] for g in LAYER["guardrails"]],
            "grain": "one ARR row per account; latest line wins on overlap", "period": plan["period"]}


def catalog_text():
    lines = ["Governed metrics:"]
    for k, m in LAYER["metrics"].items():
        lines.append(f"- {k}: {m['label']}. {' '.join(m['description'].split())} Synonyms: {', '.join(m['synonyms'])}.")
    lines.append("Governed dimensions:")
    for k, d in LAYER["dimensions"].items():
        if k == "plan":
            continue
        lines.append(f"- {k}: values {', '.join(d.get('values', []))}. Synonyms: {', '.join(d.get('synonyms', []))}.")
    lines.append("Periods: " + ", ".join(LAYER["periods"]) + f". 'This quarter' means {LAYER['fiscal_calendar']['current_quarter']}.")
    lines.append("Reviewed example plans:")
    for ex in LAYER.get("example_plans", []):
        lines.append(f"Q: {ex['question']}\nJSON plan: {json.dumps(ex['plan'])}")
    lines.append("Always-on guardrails (you do not need to add them): internal/sandbox accounts and trials are excluded.")
    return "\n".join(lines)
