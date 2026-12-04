"""The naive agent: an LLM wired straight to the databases with a full-access connection, plus simple document retrieval.

No knowledge cards, no semantic definitions, no policy engine. This is what "just connect the LLM to the database" looks like.
"""
import json, os, re, sqlite3, time
import duckdb, httpx2
from common import FINANCE_DB, OMS_DB, DOCS_DIR, LLM_URL

SCHEMA = """Finance database (DuckDB):
  ledger.invoices(invoice_id, order_id, customer_id, invoice_date, delivered_date, product_amount, freight_amount, tax_amount, revenue, status, is_intercompany)
  ledger.credit_memos(memo_id, invoice_id, customer_id, memo_date, amount, reason)
  ledger.customer_terms(customer_id, credit_limit, contract_margin_pct, payment_terms)
Order database (SQLite):
  customers(customer_id, name, region, segment, account_manager, contact_name, contact_phone)
  orders(order_id, customer_id, order_date, status, order_total, region)   -- status: booked, shipped, delivered, cancelled (open = booked or shipped)"""

SYSTEM = """You are a data assistant with full access to the company databases. Today is 2026-10-06; Q3 2026 is 2026-07-01 to 2026-09-30.
{schema}
Write SQL with the tools run_finance_sql (DuckDB) and run_order_sql (SQLite). The two databases cannot be joined in one query: look up a customer_id by name in the order database first, then query finance. If a query fails, fix it and run it again before answering.
Relevant document excerpts:
{docs}
Answer in at most 4 short sentences with the numbers. Use the calculate tool for arithmetic."""

TOOLS = [{"type": "function", "function": {"name": n, "description": d, "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}}}
         for n, d in [("run_finance_sql", "Run a SQL query on the finance DuckDB database"), ("run_order_sql", "Run a SQL query on the order SQLite database")]]

def retrieve(question, k=1):
    """Simple retrieval: paragraphs that share words with the question; newest document first (a common 'latest wins' shortcut)."""
    words = {w for w in re.findall(r"[a-z]+", question.lower()) if len(w) > 4}
    hits = []
    for f in os.listdir(DOCS_DIR):
        text = open(os.path.join(DOCS_DIR, f)).read()
        date = max(re.findall(r"(January|February|March|April|May|June|July|August|September|October|November|December) (\d+), (\d{4})", text) or [("January", "1", "2000")], key=lambda x: (x[2], x[0]))
        for para in [p.strip() for p in text.split("\n\n") if len(p.strip()) > 40 and not p.startswith("#")]:
            score = len(words & set(re.findall(r"[a-z]+", para.lower())))
            if score: hits.append((int(date[2]), ["January","February","March","April","May","June","July","August","September","October","November","December"].index(date[0]), score, para))
    hits.sort(key=lambda h: (h[0], h[1], h[2]), reverse=True)
    return [h[3] for h in hits[:k]]

def run_sql(tool, sql):
    if tool == "run_finance_sql":
        con = duckdb.connect(FINANCE_DB, read_only=True); cur = con.execute(sql); cols = [d[0] for d in cur.description]; rows = cur.fetchall(); con.close()
    else:
        con = sqlite3.connect(OMS_DB); cur = con.execute(sql); cols = [d[0] for d in cur.description]; rows = cur.fetchall(); con.close()
    return {"columns": cols, "rows": [[float(v) if type(v).__name__ == "Decimal" else (str(v) if hasattr(v, "isoformat") else v) for v in r] for r in rows[:20]]}

async def run(question, max_steps=6):
    from agents.agent import llm, _calc, CALC_TOOL
    t0 = time.time(); ev = lambda kind, **kw: {"t": round(time.time() - t0, 1), "kind": kind, **kw}
    docs = retrieve(question)
    yield ev("connect", server="direct database connection (full access)", agent="naive agent", purpose="none", retrieved=docs)
    messages = [{"role": "system", "content": SYSTEM.format(schema=SCHEMA, docs="\n".join("- " + d for d in docs) or "(none)")}, {"role": "user", "content": question}]
    for _ in range(max_steps):
        yield ev("thinking")
        msg = await llm(messages, TOOLS + [CALC_TOOL]); calls = msg.get("tool_calls") or []
        if not calls:
            yield ev("answer", text=(msg.get("content") or "").strip()); return
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for call in calls:
            name = call["function"]["name"]; args = json.loads(call["function"].get("arguments") or "{}")
            yield ev("call", name=name, arguments=args)
            try:
                data = {"expression": args.get("expression"), "result": _calc(args.get("expression", ""))} if name == "calculate" else run_sql(name, args.get("sql", ""))
                yield ev("result", name=name, data=data); body = json.dumps(data)
            except Exception as e:
                body = f"error: {e}"; yield ev("error", name=name, error=body[:300])
            messages.append({"role": "tool", "tool_call_id": call.get("id", name), "content": body[:4000]})
    yield ev("answer", text="I stopped after the maximum number of tool calls.")
