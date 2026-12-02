"""Tiny helper: open an authenticated MCP session over Streamable HTTP."""
import contextlib
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

MCP_URL = "http://127.0.0.1:8728/mcp"


@contextlib.asynccontextmanager
async def connect(credential, url=MCP_URL):
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {credential}"}, timeout=120)
    async with http:
        async with Client(streamable_http_client(url, http_client=http)) as client:
            yield client
