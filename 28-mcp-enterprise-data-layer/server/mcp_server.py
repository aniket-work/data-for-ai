"""Tidewind Fleet MCP server: one DuckDB warehouse + one governed semantic catalog, exposed to AI agents.

Run:  python -m server.mcp_server     (Streamable HTTP on http://127.0.0.1:8728/mcp)
Every request needs  Authorization: Bearer <credential>; the role decides what the agent may see.
"""
import json
import uvicorn
import yaml
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import get_access_token

from . import governance as gov

HOST, PORT = "127.0.0.1", 8728


class LocalTokenVerifier:
    """Maps a bearer credential to a client and its role scopes. Swap for your IdP's JWT check in production."""
    async def verify_token(self, token):
        entry = gov.TOKENS.get(token)
        if not entry:
            return None
        scopes = gov.role_policy(entry["role"])["scopes"]
        return AccessToken(token=token, client_id=entry["client_id"], scopes=scopes, claims={"role": entry["role"]},
                           resource=f"http://{HOST}:{PORT}/mcp")


mcp = MCPServer(
    name="tidewind-fleet",
    title="Tidewind Fleet Data",
    version="1.0.0",
    instructions="Governed access to the Tidewind Renewables fleet warehouse. Read catalog://metrics first, "
                 "prefer query_governed_metric over raw SQL, and never ask for personal data.",
    token_verifier=LocalTokenVerifier(),
    auth=AuthSettings(issuer_url=f"http://{HOST}:{PORT}", resource_server_url=f"http://{HOST}:{PORT}/mcp",
                      required_scopes=["catalog:read"], validate_token_resource=True),
)


def who():
    tok = get_access_token()
    return tok.client_id, tok.claims["role"]


def guarded(kind, name, args, fn):
    """Run fn(role) with audit logging; turn policy violations into clear MCP tool errors."""
    client, role = who()
    try:
        result, rows = fn(role)
    except gov.PermissionDenied as e:
        gov.audit(client, role, kind, name, args, "DENY", str(e))
        raise ToolError(f"PERMISSION_DENIED: {e}") from None
    gov.audit(client, role, kind, name, args, "ALLOW", rows=rows)
    return result


# ---------------------------------------------------------------- resources (read-only context)
@mcp.resource("catalog://metrics", name="metrics", title="Governed metrics", mime_type="application/json",
              description="Metric definitions, synonyms, dimensions and which roles may query each one")
def metrics_resource() -> str:
    def body(role):
        out = {}
        for k, m in gov.CATALOG["metrics"].items():
            out[k] = {"label": m["label"], "description": m["description"], "synonyms": m["synonyms"],
                      "format": m["format"], "allowed_for_you": k in gov.role_policy(role)["metrics"]}
        return json.dumps({"catalog_version": gov.CATALOG["catalog"]["version"], "metrics": out,
                           "dimensions": {k: v["description"] for k, v in gov.CATALOG["dimensions"].items()},
                           "months_available": ["2026-08", "2026-09", "2026-10"]}, indent=1), len(out)
    return guarded("resource", "catalog://metrics", {}, body)


@mcp.resource("catalog://tables", name="tables", title="Tables and columns", mime_type="application/json",
              description="Tables, their source system, classification, columns and PII flags")
def tables_resource() -> str:
    def body(role):
        con = gov.connect()
        allowed = set(gov.role_policy(role)["tables"])
        out = {t: {**meta, "columns": gov.table_columns(con, t), "readable_by_you": t in allowed} for t, meta in gov.TABLES.items()}
        return json.dumps(out, indent=1), len(out)
    return guarded("resource", "catalog://tables", {}, body)


@mcp.resource("catalog://policies", name="policies", title="Access policies", mime_type="application/yaml",
              description="Roles, scopes and data rules enforced by this server")
def policies_resource() -> str:
    return guarded("resource", "catalog://policies", {}, lambda role: (yaml.safe_dump(gov.POLICIES, sort_keys=False), 1))


# ---------------------------------------------------------------- tools (actions)
@mcp.tool(title="List governed metrics")
def list_metrics() -> dict:
    """List the governed metrics this role may query, with descriptions."""
    def body(role):
        ms = {k: gov.CATALOG["metrics"][k]["description"] for k in gov.role_policy(role)["metrics"]}
        return {"role": role, "metrics": ms}, len(ms)
    return guarded("tool", "list_metrics", {}, body)


@mcp.tool(title="Query a governed metric")
def query_governed_metric(metric: str, group_by: list[str] | None = None, month: str | None = None) -> dict:
    """Compute a governed metric from the semantic catalog. The server writes the SQL from the catalog definition.

    Args:
        metric: metric id from catalog://metrics, e.g. fleet_availability_pct
        group_by: optional dimensions: region, site_name, technology, month
        month: optional month filter like 2026-10
    """
    args = {"metric": metric, "group_by": group_by, "month": month}
    def body(role):
        gov.require_scope(role, "metrics:query")
        m, sql = gov.compile_metric(role, metric, group_by, month)
        rows = gov.rows_of(gov.connect().execute(sql), 200)
        return {"metric": metric, "label": m["label"], "definition": m["description"], "guardrails": m["guardrails"],
                "catalog_version": gov.CATALOG["catalog"]["version"], "compiled_sql": sql, "rows": rows}, len(rows)
    return guarded("tool", "query_governed_metric", args, body)


@mcp.tool(title="Run read-only SQL")
def run_readonly_sql(sql: str) -> dict:
    """Run one read-only SELECT over tables your role may read. PII columns and writes are always blocked.

    Args:
        sql: a single DuckDB SELECT using schema-qualified tables such as ref.sites
    """
    def body(role):
        gov.require_scope(role, "sql:read")
        con = gov.connect()
        used = gov.check_sql(role, sql, con)
        rows = gov.rows_of(con.execute(sql), gov.POLICIES["max_rows"])
        return {"tables": used, "rows": rows, "row_limit": gov.POLICIES["max_rows"]}, len(rows)
    return guarded("tool", "run_readonly_sql", {"sql": sql}, body)


@mcp.tool(title="Get an incident brief")
def get_incident_brief(incident_id: str | None = None) -> dict:
    """Operational brief for one incident: asset, site, work order, lost energy and customer contract exposure.
    Leave incident_id empty to get the most severe open incident. Needs the ops:detail scope.

    Args:
        incident_id: e.g. INC-2618, or empty for the most severe open incident
    """
    def body(role):
        gov.require_scope(role, "ops:detail")
        con = gov.connect()
        where = "i.incident_id = ?" if incident_id else "i.status = 'open'"
        q = f"""SELECT i.incident_id, i.severity, i.status, i.category, i.opened_at, i.lost_mwh, a.asset_id, a.model,
                       s.site_name, s.region, w.work_order_id, w.status AS work_order_status, w.cost_usd, w.technician_id
                FROM ops.incidents i JOIN ref.assets a USING (asset_id) JOIN ref.sites s USING (site_id)
                LEFT JOIN ops.work_orders w USING (incident_id)
                WHERE {where} ORDER BY i.severity, i.lost_mwh DESC LIMIT 1"""
        rows = gov.rows_of(con.execute(q, [incident_id] if incident_id else []), 1)
        if not rows:
            raise gov.PermissionDenied(f"no incident '{incident_id}'")
        inc = rows[0]
        _, sql = gov.compile_metric(role, "fleet_availability_pct", ["site_name"], "2026-10")
        avail = {r["site_name"]: r["fleet_availability_pct"] for r in gov.rows_of(con.execute(sql), 50)}
        cust = gov.rows_of(con.execute("SELECT customer_name, tier, min_availability_pct FROM crm.offtakers WHERE region = ?",
                                       [inc["region"]]), 20)
        site_av = avail.get(inc["site_name"])
        for c in cust:
            c["site_availability_oct_pct"] = site_av
            c["at_risk"] = site_av is not None and site_av < c["min_availability_pct"]
        return {"incident": inc, "customers_in_region": cust,
                "note": "Technician contact details are PII and are not exposed through MCP."}, 1
    return guarded("tool", "get_incident_brief", {"incident_id": incident_id}, body)


app = mcp.streamable_http_app(host=HOST)

if __name__ == "__main__":
    print(f"Tidewind MCP server listening on http://{HOST}:{PORT}/mcp  (Streamable HTTP, bearer auth)", flush=True)
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
