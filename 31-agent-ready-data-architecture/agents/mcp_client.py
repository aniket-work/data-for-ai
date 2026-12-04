"""Open an authenticated MCP session over Streamable HTTP. The runtime (not the model) sets the task purpose."""
import contextlib
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from common import MCP_URL

@contextlib.asynccontextmanager
async def connect(credential, purpose, url=MCP_URL):
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {credential}", "X-Task-Purpose": purpose}, timeout=180)
    async with http:
        async with Client(streamable_http_client(url, http_client=http)) as client:
            yield client
