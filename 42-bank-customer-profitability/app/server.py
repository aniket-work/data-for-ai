"""Larkhaven profitability console: FastAPI + one HTML page. Run: uvicorn app.server:app --port 8822"""
import json, asyncio, pathlib, threading, queue
from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from agent.agent import Agent

app = FastAPI(); AG = Agent(); ST = pathlib.Path(__file__).with_name("static")
app.mount("/static", StaticFiles(directory=ST), name="static")

@app.get("/")
def index(): return FileResponse(ST / "index.html")

@app.get("/api/layers")
def layers():
    return JSONResponse(dict(semantic=AG.sm.describe(), ontology=AG.onto.graph(), okf=dict(meta=AG.okf.meta,
        policies=[dict(id=k, title=v["title"], kind=v["kind"]) for k, v in AG.rules.items()])))

@app.get("/api/ask")
def ask(q: str):
    qq = queue.Queue()
    def work():
        try: AG.ask(q, emit=qq.put)
        except Exception as e: qq.put(dict(step="error", text=str(e)))
        qq.put(None)
    threading.Thread(target=work, daemon=True).start()
    async def gen():
        while True:
            e = await asyncio.to_thread(qq.get)
            if e is None: break
            yield f"data: {json.dumps(e)}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")
