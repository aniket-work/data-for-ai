"""MCP Agent Playground: pick a role, ask a question, watch the agent talk MCP to the Tidewind server.

    python -m app.server      # then open http://127.0.0.1:8729   (the MCP server must be running on :8728)
"""
import json
import pathlib
import uvicorn
from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.routing import Route

from agent.agent import run, CREDENTIALS
from server.governance import AUDIT, TOKENS

STATIC = pathlib.Path(__file__).parent / "static"


async def index(request):
    return FileResponse(STATIC / "index.html")


async def roles(request):
    return JSONResponse({r: TOKENS[c]["client_id"] for r, c in CREDENTIALS.items()})


async def audit(request):
    lines = AUDIT.read_text().splitlines()[-12:] if AUDIT.exists() else []
    return JSONResponse([json.loads(x) for x in lines][::-1])


async def ask(request):
    body = await request.json()
    async def stream():
        try:
            async for e in run(body["question"], body.get("role", "analyst")):
                yield json.dumps(e, default=str) + "\n"
        except Exception as e:  # surface errors in the UI instead of a silent hang
            yield json.dumps({"kind": "error", "text": str(e)}) + "\n"
    return StreamingResponse(stream(), media_type="application/x-ndjson")


app = Starlette(routes=[Route("/", index), Route("/api/roles", roles), Route("/api/audit", audit),
                        Route("/api/ask", ask, methods=["POST"])])

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8729, log_level="warning")
