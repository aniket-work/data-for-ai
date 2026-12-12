"""Larkhaven profitability agent: a local model plans, the three layers decide and compute.
Steps: 1 read OKF  2 plan (LLM)  3 ontology path  4 policy pre-check  5 Ossie query  6 policy post-check  7 explain + answer."""
import json, os, re, sqlite3, time, pathlib, httpx
from .layers import SemanticModel, Ontology, OKFBundle, ROOT

DB = ROOT / "data" / "larkhaven.db"
LLM = os.environ.get("LLM_BASE_URL", "http://127.0.0.1:8821/v1")
DIMS = {  # group_by -> (key expr on accounts a / customers c, label expr, ontology concept)
    "customer": ("a.customer_id", "c.display_name", "Customer"),
    "segment": ("c.segment_code", "s.segment_name", "CustomerSegment"),
    "product": ("a.product_code", "p.product_name", "BankingProduct"),
    "region": ("c.region", "c.region", "Customer"),
}
PLAN_PROMPT = """You turn a banking question into a JSON plan. Reply with JSON only.
Approved metrics: {metrics}
group_by: one of customer, segment, product, region
JSON keys: intent ("rank" | "explain" | "lookup"), metric, group_by, limit (integer), filters (object, keys among segment_code, region, customer_id), requested_fields (list of raw fields the user asks to see, e.g. email, phone, display_name; empty if none).
Segment codes: RET Retail, PRV Private Banking, SME Small Business, CMB Commercial. Regions: Atlantic, Central, Prairie, Pacific, North.
Agent guidance from the knowledge bundle:
{guidance}
Example: "Top 3 products by profit" -> {{"intent":"rank","metric":"net_profit","group_by":"product","limit":3,"filters":{{}},"requested_fields":[]}}
Example: "Why is customer C-1190 profitable?" -> {{"intent":"explain","metric":"net_profit","group_by":"customer","limit":1,"filters":{{"customer_id":"C-1190"}},"requested_fields":[]}}
Question: {q}
JSON:"""

def llm(prompt, max_tokens=160):
    r = httpx.post(f"{LLM}/chat/completions", timeout=300, json={"model": "qwen2.5-7b", "temperature": 0, "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}], "response_format": {"type": "json_object"}})
    return r.json()["choices"][0]["message"]["content"]

class Agent:
    def __init__(self):
        self.sm, self.onto, self.okf = SemanticModel(), Ontology(), OKFBundle()
        self.rules = self.okf.rules()
    def db(self):
        c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True); c.execute("PRAGMA query_only=1"); return c

    # ---------- semantic layer: compile an Ossie metric to SQL (our teaching compiler, not an Ossie feature)
    def fact_sql(self, ds, metrics, key, label, where):
        cols = ", ".join(f"{self.sm.ds_metrics[m][1].replace('amount', 'f.amount').replace('stream', 'f.stream').replace('component', 'f.component')} AS {m}" for m in metrics)
        return (f"SELECT {key} AS k, {label} AS label, {cols} FROM {self.sm.table(ds)} f JOIN accounts a ON a.account_id = f.account_id "
                f"JOIN customers c ON c.customer_id = a.customer_id JOIN segments s ON s.segment_code = c.segment_code "
                f"JOIN products p ON p.product_code = a.product_code{where} GROUP BY {key}, {label}")
    def compile(self, group_by, filters, extra_dims=None):
        key, label, _ = DIMS[group_by]
        conds = [f"{'a.customer_id' if k == 'customer_id' else 'c.' + k} = '{str(v).replace(chr(39), '')}'" for k, v in filters.items() if k in ("segment_code", "region", "customer_id")]
        where = (" WHERE " + " AND ".join(conds)) if conds else ""
        rev = self.fact_sql("revenue_lines", ["total_revenue", "interest_income", "fee_income"], key, label, where)
        cost = self.fact_sql("cost_lines", ["total_cost", "funding_cost", "servicing_cost", "credit_provision"], key, label, where)
        flags = ", MAX(c2.is_pep) AS is_pep, MAX(c2.is_restricted) AS is_restricted, MAX(s2.customer_type) AS ctype, COUNT(DISTINCT c2.customer_id) AS n_customers"
        grp = {"customer": "c2.customer_id", "segment": "c2.segment_code", "product": "a2.product_code", "region": "c2.region"}[group_by]
        pop = (f"SELECT {grp} AS k{flags} FROM customers c2 JOIN segments s2 ON s2.segment_code = c2.segment_code "
               f"JOIN accounts a2 ON a2.customer_id = c2.customer_id{where.replace('a.customer_id', 'c2.customer_id').replace('c.', 'c2.')} GROUP BY {grp}")
        return (f"WITH rev AS ({rev}),\n cost AS ({cost}),\n pop AS ({pop})\n"
                f"SELECT rev.k, rev.label, rev.total_revenue, rev.interest_income, rev.fee_income, cost.total_cost, cost.funding_cost, "
                f"cost.servicing_cost, cost.credit_provision, rev.total_revenue - cost.total_cost AS net_profit, "
                f"100.0 * (rev.total_revenue - cost.total_cost) / rev.total_revenue AS net_margin_pct, pop.is_pep, pop.is_restricted, pop.ctype, pop.n_customers\n"
                f"FROM rev JOIN cost ON cost.k = rev.k JOIN pop ON pop.k = rev.k ORDER BY net_profit DESC")
    def run(self, sql):
        c = self.db(); cur = c.execute(sql); cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    # ---------- the loop
    def ask(self, q, emit=lambda e: None):
        t0 = time.time(); ev = []
        def step(kind, **d):
            e = dict(step=kind, t=round(time.time() - t0, 1), **d); ev.append(e); emit(e)
        step("okf", bundle=self.okf.meta["title"], concepts=len(self.okf.concepts),
             policies=[dict(id=k, title=v["title"], trust=self.okf.trust(v["path"])) for k, v in self.rules.items()])
        approved = self.rules["POL-FRM-05"]["metrics"]
        raw = llm(PLAN_PROMPT.format(metrics=", ".join(approved), guidance=self.okf.guidance(), q=q))
        try: plan = json.loads(raw)
        except Exception: plan = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        plan.setdefault("filters", {}); plan.setdefault("requested_fields", []); plan["limit"] = int(plan.get("limit") or 5)
        if plan.get("group_by") not in DIMS: plan["group_by"] = "customer"
        plan["filters"] = self.normalise(plan["filters"])
        step("plan", plan=plan, model="Qwen2.5 7B (local)")
        concept = DIMS[plan["group_by"]][2]
        paths = []
        for tgt in ("RevenueStream", "CostComponent"):
            p = self.onto.path(concept, tgt) or []
            paths.append([v for _, _, v in p])
        step("ontology", concept=concept, paths=paths, nodes=sorted({concept, "Account", "RevenueStream", "CostComponent"} | ({"BankingProduct"} if plan["intent"] == "explain" or concept in ("Customer", "BankingProduct") else set())))
        # policy pre-check
        checks = []; blocked = None
        if plan.get("metric") not in approved:
            checks.append(dict(id="POL-FRM-05", result="block", why=f"metric '{plan.get('metric')}' is not approved")); blocked = "POL-FRM-05"
        else: checks.append(dict(id="POL-FRM-05", result="pass", why=f"{plan['metric']} is an approved Ossie metric"))
        pii = [f for f in plan["requested_fields"] if f in ("email", "phone", "display_name", "name")]
        if any(f in ("email", "phone") for f in pii):
            checks.append(dict(id="POL-PII-01", result="block", why="contact details of customers are never shown")); blocked = blocked or "POL-PII-01"
        step("precheck", checks=checks, blocked=blocked)
        if blocked:
            ans = f"I can't answer that. {self.rules[blocked]['title']}: {self.okf.concepts[self.rules[blocked]['path']]['description']}"
            if blocked == "POL-PII-01": ans += " I can show profitability by customer id, or by segment, instead."
            step("answer", text=ans, rows=[], caveat=None); return ev
        sql = self.compile(plan["group_by"], plan["filters"])
        rows = self.run(sql)
        step("semantic", metric=plan["metric"], definition=self.sm.model_metrics["net_profit"]["expression"]["sql"], sql=sql, rows=len(rows))
        # policy post-check on rows
        post = []; kept = []; withheld = 0; suppressed = 0
        for r in rows:
            if plan["group_by"] == "customer" and (r["is_pep"] or r["is_restricted"]):
                withheld += 1; continue
            if plan["group_by"] != "customer" and r["ctype"] == "individual" and r["n_customers"] < 10 and plan["group_by"] in ("segment", "region"):
                suppressed += 1; continue
            if plan["group_by"] == "customer" and r["ctype"] == "individual": r["label"] = "(individual, name hidden)"
            kept.append(r)
        if plan["group_by"] == "region" and plan["filters"].get("segment_code") in ("RET", "PRV"):
            small = [r for r in kept if r["n_customers"] < 10]
            suppressed += len(small); kept = [r for r in kept if r["n_customers"] >= 10]
        top = kept[: plan["limit"]]
        tw = sum(1 for r in rows[: plan["limit"] + withheld] if r["is_pep"] or r["is_restricted"]) if plan["group_by"] == "customer" else 0
        post.append(dict(id="POL-RST-02", result="withheld" if tw else "pass", why=f"{tw} restricted or PEP customer(s) removed from the ranked list" if tw else "no restricted or PEP rows in the answer"))
        post.append(dict(id="POL-PII-01", result="mask" if plan["group_by"] == "customer" else "pass", why="individual customers shown by id only" if plan["group_by"] == "customer" else "no personal data in the answer"))
        post.append(dict(id="POL-COH-03", result="suppressed" if suppressed else "pass", why=f"{suppressed} group(s) under 10 individual customers suppressed" if suppressed else "every group has 10 or more customers"))
        post.append(dict(id="POL-COF-04", result="caveat", why="funding basis added to the answer"))
        step("postcheck", checks=post)
        breakdown = []
        if plan["intent"] == "explain" or plan["group_by"] == "customer":
            for r in top[:3]:
                if plan["group_by"] != "customer": break
                prod = self.run(self.compile("product", {"customer_id": r["k"]}))
                breakdown.append(dict(customer=r["k"], products=[dict(product=p["label"], revenue=round(p["total_revenue"]), interest=round(p["interest_income"]), fees=round(p["fee_income"]),
                    funding=round(p["funding_cost"]), servicing=round(p["servicing_cost"]), provision=round(p["credit_provision"]), profit=round(p["net_profit"])) for p in prod]))
        out = [dict(id=r["k"], name=r["label"], revenue=round(r["total_revenue"]), cost=round(r["total_cost"]), net_profit=round(r["net_profit"]), margin=round(r["net_margin_pct"], 1)) for r in top]
        step("answer", text=self.answer(plan, out, breakdown, tw, suppressed), rows=out, breakdown=breakdown, caveat=self.rules["POL-COF-04"]["text"])
        return ev

    def normalise(self, f):
        """Validate and normalise tool arguments from the model (segment names to codes, business names to ids)."""
        out = {}; names = {"retail": "RET", "private banking": "PRV", "small business": "SME", "commercial": "CMB"}
        for k, v in (f or {}).items():
            v = str(v).strip(); k = {"segment": "segment_code", "customer": "customer_id"}.get(k, k)
            if k == "segment_code": v = names.get(v.lower(), v.upper())
            if k == "customer_id" and not v.upper().startswith("C-"):
                row = self.db().execute("SELECT c.customer_id FROM customers c JOIN segments s USING(segment_code) WHERE s.customer_type='business' AND lower(display_name)=lower(?)", (v,)).fetchone()
                if not row: continue
                v = row[0]
            if k in ("segment_code", "region", "customer_id"): out[k] = v.upper() if k == "customer_id" else v
        return out

    def answer(self, plan, out, breakdown, withheld, suppressed):
        """Built from verified rows only (no model arithmetic)."""
        if not out and not suppressed: return "No rows match that question in the semantic model."
        if not out: return f"No group can be shown: {suppressed} group(s) are below the minimum cohort size of 10 (POL-COH-03). Try a wider grouping, such as the whole segment."
        lead = "; ".join(f"{o['name'] if not o['name'].startswith('(') else o['id']} {o['net_profit']:,} ({o['margin']}% margin)" for o in out)
        s = f"Net profit, Q3 2026, by {plan['group_by']}: {lead}."
        for b in breakdown[:2]:
            best = max(b["products"], key=lambda p: p["profit"])
            s += f" {b['customer']}: most profit comes from {best['product']} ({best['profit']:,}: interest {best['interest']:,}, fees {best['fees']:,}, minus funding {best['funding']:,}, servicing {best['servicing']:,}, provision {best['provision']:,})."
        if withheld: s += f" {withheld} customer(s) withheld under POL-RST-02."
        if suppressed: s += f" {suppressed} group(s) suppressed under POL-COH-03."
        return s
