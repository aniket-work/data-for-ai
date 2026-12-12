"""List the MCP tools that DataSQRL generated from the SQRL script."""
from agent import mcp_client
tools = mcp_client.list_tools()
print(f"{len(tools)} MCP tools at {mcp_client.MCP_URL}\n")
for t in sorted(tools, key=lambda t: t["name"]):
    args = [k for k in t["inputSchema"].get("properties", {}) if k not in ("limit", "offset")]
    print(f"  {t['name']:<22} ({', '.join(args)})  {t['description'][:70]}")
