"""List the governed MCP tools the knowledge fabric exposes (connects as the finance agent)."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agents.mcp_client import connect
from common import agent_tokens, MCP_URL

async def main():
    async with connect(agent_tokens()["finance-agent"], "financial_reporting") as c:
        tools = (await c.list_tools()).tools
        print(f"{c.server_info.title} at {MCP_URL}  ({len(tools)} tools, bearer auth, every data access checked by OPA)")
        for t in tools: print(f"  {t.name:<22} {t.title}")
asyncio.run(main())
