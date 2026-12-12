"""Web UI for the Quaymark payment reconciliation agent (FastAPI + server-sent events)."""
import json, pathlib
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel
from agent.agent import run

app = FastAPI()
STATIC = pathlib.Path(__file__).parent / "static"

class Ask(BaseModel):
    question: str

@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC / "index.html").read_text()

@app.post("/api/ask")
def ask(body: Ask):
    def stream():
        try:
            for ev in run(body.question):
                yield "data: " + json.dumps(ev) + "\n\n"
        except Exception as e:  # show errors in the UI instead of hanging
            yield "data: " + json.dumps({"step": "error", "text": str(e)}) + "\n\n"
    return StreamingResponse(stream(), media_type="text/event-stream")
