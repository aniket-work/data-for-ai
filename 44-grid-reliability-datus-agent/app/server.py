"""Web UI for the Ferncastle reliability companion agent (FastAPI + server-sent events)."""
import json, pathlib, queue, threading
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel
import sys
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "agent"))
from companion import ask as run_ask

app = FastAPI()
STATIC = pathlib.Path(__file__).parent / "static"

class Ask(BaseModel):
    question: str

@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC / "index.html").read_text()

@app.post("/api/ask")
def ask(body: Ask):
    q = queue.Queue()
    def work():
        try:
            run_ask(body.question, emit=q.put)
        except Exception as e:
            q.put({"step": "error", "text": str(e)})
        q.put(None)
    threading.Thread(target=work, daemon=True).start()
    def stream():
        while (ev := q.get()) is not None:
            yield "data: " + json.dumps(ev, default=str) + "\n\n"
    return StreamingResponse(stream(), media_type="text/event-stream")
