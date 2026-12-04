"""Quillfield AADA MCP server (Interface zone). One governed door to the whole knowledge fabric.

Run: python -m interface.mcp_server      (Streamable HTTP on http://127.0.0.1:8731/mcp, bearer auth)
Every data access is authorized by Open Policy Agent (OPA) outside the model, with the verified agent identity,
the task purpose (X-Task-Purpose header set by the agent runtime) and, for delegation, the chain of agents.
"""
import os, json, time, uuid
import duckdb, httpx, uvicorn, yaml
from mcp.server.mcpserver import MCPServer, Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import get_access_token
from common import ROOT, DATA, FINANCE_DB, OMS_URL, OPA_URL, Q3, NOW, agent_tokens
from brain import okf, ossie_engine, kg
from foundation import health

HOST, PORT = "127.0.0.1", 8731
AGENTS = {tok: agent for agent, tok in agent_tokens().items()}   # token -> verified agent identity
AUDIT = os.path.join(DATA, "audit.jsonl")

class LocalTokenVerifier:
    async def verify_token(self, token):
        agent = AGENTS.get(token)
        if not agent: return None
        return AccessToken(token=token, client_id=agent, scopes=["fabric"], resource=f"http://{HOST}:{PORT}/mcp")

mcp = MCPServer(name="quillfield-knowledge-fabric", title="Quillfield Knowledge Fabric", version="1.0.0",
    instructions=("Governed access to Quillfield's enterprise knowledge fabric. Start with discover to find knowledge cards (OKF), "
                  "compute numbers only with query_metric (Apache Ossie definitions), use graph_context for customer context and approved facts. "
                  "Every data access is authorized by an external policy engine."),
    token_verifier=LocalTokenVerifier(),
    auth=AuthSettings(issuer_url=f"http://{HOST}:{PORT}", resource_server_url=f"http://{HOST}:{PORT}/mcp", required_scopes=["fabric"], validate_token_resource=True))

def caller(ctx):
    agent = get_access_token().client_id
    h = ctx.headers or {}
    return agent, h.get("x-task-purpose", "unspecified")

def audit(**kw):
    kw.update(ts=time.strftime("%H:%M:%S"), id=uuid.uuid4().hex[:8])
    with open(AUDIT, "a") as f: f.write(json.dumps(kw) + "\n")
    return kw["id"]

def opa(agent, purpose, action, resource, tool, columns=(), row=None, chain=(), claims=None):
    inp = {"agent": agent, "purpose": purpose, "action": action, "resource": resource, "columns": list(columns), "chain": list(chain)}
    if row is not None: inp["row"] = row
    if claims: inp["claims"] = {"agent_said": claims}
    d = httpx.post(f"{OPA_URL}/v1/data/aada/authz/decision", json={"input": inp}, timeout=5).json()["result"]
    aid = audit(agent=agent, purpose=purpose, tool=tool, action=action, resource=resource, chain=list(chain), allow=d["allow"],
                reasons=d["deny_reasons"], removed=d["removed_columns"], row_filter=d["row_filter"], notes=d["notes"])
    d["decision_id"] = aid
    if not d["allow"]:
        raise ToolError("POLICY_DENIED by OPA (decision " + aid + "): " + "; ".join(d["deny_reasons"]) + (" | " + d["notes"][0] if d["notes"] else ""))
    return d

@mcp.tool(title="Discover knowledge (OKF)")
def discover(query: str, ctx: Context) -> dict:
    """Search the OKF knowledge bundle by frontmatter only (title, description, tags, type). Returns compact knowledge cards:
    owner, lifecycle status, trust tier, freshness and the formal semantic definition, without scanning any database."""
    agent, purpose = caller(ctx)
    audit(agent=agent, purpose=purpose, tool="discover", action="discover", resource="okf", chain=[], allow=True, reasons=[], removed=[], row_filter={}, notes=[])
    return {"cards": okf.discover(query), "bundle": "OKF v0.3"}

@mcp.tool(title="Read a knowledge card (OKF)")
def read_knowledge_card(concept_id: str, ctx: Context) -> dict:
    """Read one OKF concept (for example datasets/finance-invoices) including its Markdown body."""
    c = okf.read(concept_id)
    if not c: raise ToolError(f"no concept {concept_id}")
    return {k: c[k] for k in ("id", "type", "title", "owner", "status", "trust", "freshness", "semantic_definition", "body")}

@mcp.tool(title="List certified metrics (Apache Ossie)")
def list_metrics(ctx: Context) -> dict:
    """List the formal metric definitions from the Apache Ossie semantic model."""
    return {"model": ossie_engine.MODEL["name"], "metrics": ossie_engine.list_metrics()}

@mcp.tool(title="Query a metric (Apache Ossie)")
def query_metric(metric: str, ctx: Context, start_date: str = Q3[0], end_date: str = Q3[1], customer_id: str | None = None,
                 justification: str | None = None) -> dict:
    """Compute a metric from its Apache Ossie definition, where the data lives. metric: net_revenue (certified revenue),
    sales_bookings or gross_invoiced_amount. Dates are YYYY-MM-DD (Q3 2026 = 2026-07-01 to 2026-09-30). Returns the value and its lineage."""
    agent, purpose = caller(ctx)
    if metric not in ossie_engine.METRICS: raise ToolError(f"unknown metric '{metric}'. Use list_metrics.")
    d = opa(agent, purpose, "metric", metric, "query_metric", claims=justification)
    r = ossie_engine.run_metric(metric, start_date, end_date, customer_id)
    fresh = [h for h in health.run() if h["source"] in ("finance-ledger", "order-management") and h["check"] == "freshness"]
    return {"metric": metric, "value": r["value"], "period": [start_date, end_date], "customer_id": customer_id,
            "lineage": {"definition": f"Apache Ossie model quillfield_finance / {metric}", "ossie_expression": r["ossie_expression"],
                        "time_dimension": r["time_field"], "compiled_sql": r["sql"], "executed_in": r["system"],
                        "knowledge_card": "metrics/" + metric.replace("_", "-") if metric != "gross_invoiced_amount" else "datasets/finance-invoices",
                        "source_freshness": [f"{h['source']}: {h['status']}" for h in fresh]},
            "policy": {"decision_id": d["decision_id"], "allowed_by": "OPA aada.authz"}}

@mcp.tool(title="Customer profile (direct APIs)")
def get_customer_profile(customer: str, ctx: Context, fields: list[str] | None = None, justification: str | None = None) -> dict:
    """Fetch a customer from the systems that own the data: the order management API (name, region, segment, account manager, contacts)
    and the finance ledger (payment terms, credit limit, contract margin). The policy engine removes columns and rows you may not see."""
    agent, purpose = caller(ctx)
    cust = kg.resolve_customer(customer)
    if not cust: raise ToolError(f"no customer matches '{customer}'")
    want = fields or ["customer_id", "name", "region", "segment", "account_manager", "contact_name", "contact_phone", "payment_terms", "credit_limit", "contract_margin_pct"]
    oms_cols = [c for c in want if c in cust]; fin_cols = ["customer_id"] + [c for c in want if c in ("payment_terms", "credit_limit", "contract_margin_pct")]
    d1 = opa(agent, purpose, "read", "oms.customers", "get_customer_profile", oms_cols, row={"region": cust["region"]}, claims=justification)
    out = {c: cust[c] for c in d1["allowed_columns"]}; removed = list(d1["removed_columns"])
    if len(fin_cols) > 1:
        try:
            d2 = opa(agent, purpose, "read", "finance.customer_terms", "get_customer_profile", fin_cols, claims=justification)
            con = duckdb.connect(FINANCE_DB, read_only=True)
            row = con.execute("SELECT * FROM ledger.customer_terms WHERE customer_id = ?", [cust["customer_id"]]).fetchone(); con.close()
            terms = dict(zip(["customer_id", "credit_limit", "contract_margin_pct", "payment_terms"], row))
            out.update({c: (float(terms[c]) if c != "payment_terms" and c != "customer_id" else terms[c]) for c in d2["allowed_columns"]})
            removed += d2["removed_columns"]
        except ToolError as e:
            removed += fin_cols[1:]; out["finance_terms"] = str(e)
    return {"customer": out, "removed_by_policy": removed, "sources": ["order-management API /customers", "finance ledger ledger.customer_terms"]}

@mcp.tool(title="Open orders (direct API)")
def get_open_orders(customer: str, ctx: Context) -> dict:
    """Open (booked or shipped) orders for a customer, read live from the order management API."""
    agent, purpose = caller(ctx)
    cust = kg.resolve_customer(customer)
    if not cust: raise ToolError(f"no customer matches '{customer}'")
    opa(agent, purpose, "read", "oms.orders", "get_open_orders", ["order_id", "order_date", "status", "order_total"], row={"region": cust["region"]})
    rows = httpx.get(f"{OMS_URL}/orders", params={"customer_id": cust["customer_id"], "status": "booked,shipped"}, timeout=10).json()
    return {"customer": cust["name"], "open_orders": [{k: r[k] for k in ("order_id", "order_date", "status", "order_total")} for r in rows], "source": "order-management API /orders"}

@mcp.tool(title="Graph context (knowledge graph)")
def graph_context(entity: str, ctx: Context) -> dict:
    """Graph-based retrieval: an entity's documents, human-approved facts (for example contract terms) and live properties
    resolved from the owning systems. Unapproved candidate extractions are never returned."""
    agent, purpose = caller(ctx)
    cust = kg.resolve_customer(entity)
    opa(agent, purpose, "read", "knowledge.approved_facts", "graph_context", row=None)
    if cust: opa(agent, purpose, "read", "oms.customers", "graph_context", ["name"], row={"region": cust["region"]})
    return kg.context(entity)

@mcp.tool(title="Apply a contract term (approved facts + Ossie)")
def apply_contract_term(customer: str, ctx: Context, term: str = "volume_rebate", start_date: str = Q3[0], end_date: str = Q3[1]) -> dict:
    """Apply a customer's contract term (for example volume_rebate) for a period. Uses only human-approved facts from the
    knowledge graph and the certified Apache Ossie metric that the term is measured by, computed for that customer."""
    import re
    agent, purpose = caller(ctx)
    cust = kg.resolve_customer(customer)
    if not cust: raise ToolError(f"no customer matches '{customer}'")
    opa(agent, purpose, "read", "knowledge.approved_facts", "apply_contract_term")
    facts = {f["term"]: f for f in kg.context(cust["customer_id"])["approved_facts"]}
    if term not in facts:
        raise ToolError(f"NO_APPROVED_FACT: no human-approved '{term}' fact for {cust['name']}. Candidate extractions may be waiting for review; they are never used.")
    rate_f, thr_f = facts[term], facts.get(term + "_threshold")
    metric = rate_f["measured_by_metric"]
    if not metric: raise ToolError(f"the approved '{term}' fact is not linked to a certified metric")
    d = opa(agent, purpose, "metric", metric, "apply_contract_term")
    base = ossie_engine.run_metric(metric, start_date, end_date, cust["customer_id"])["value"]
    rate = float(re.sub(r"[^0-9.]", "", rate_f["value"])) / 100
    threshold = float(re.sub(r"[^0-9.]", "", thr_f["value"])) if thr_f else 0.0
    amount = round(max(0.0, base - threshold) * rate, 2)
    return {"customer": cust["name"], "customer_id": cust["customer_id"], "term": term, "period": [start_date, end_date],
            "amount": amount, "formula": f"{rate_f['value']} x ({metric} {base:,.2f} - threshold {threshold:,.2f})",
            "inputs": {metric: base, "rate": rate_f["value"], "threshold": thr_f["value"] if thr_f else None},
            "facts_used": [{"id": f["id"], "source": f["source"], "approved_by": f["approved_by"], "evidence": f["evidence"]} for f in (rate_f, thr_f) if f],
            "policy": {"decision_id": d["decision_id"], "allowed_by": "OPA aada.authz"}}

@mcp.tool(title="Delegate to another agent")
def delegate_metric(to_agent: str, metric: str, ctx: Context, start_date: str = Q3[0], end_date: str = Q3[1]) -> dict:
    """Delegate a metric computation to another agent (for example reporting-agent). The Agent Data Contract of both agents is
    checked, and the original purpose travels with the delegation."""
    agent, purpose = caller(ctx)
    d = opa(to_agent, purpose, "metric", metric, "delegate_metric", chain=[agent])
    r = ossie_engine.run_metric(metric, start_date, end_date)
    return {"delegated_to": to_agent, "chain": [agent, to_agent], "purpose": purpose, "metric": metric, "value": r["value"],
            "policy": {"decision_id": d["decision_id"]}}

app = mcp.streamable_http_app(host=HOST)

if __name__ == "__main__":
    print(f"Quillfield knowledge fabric MCP server on http://{HOST}:{PORT}/mcp", flush=True)
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
