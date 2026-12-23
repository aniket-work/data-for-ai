"""FastAPI Local UI for Lesson 98: Agent Sandbox Cloner & Side-Effect Interceptor (Port 8600)."""
from __future__ import annotations

import json
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

BASE = Path(__file__).resolve().parent.parent
SNAPSHOT = json.loads((BASE / "data/ui_snapshot.json").read_text(encoding="utf-8"))
HTML_PAGE = (BASE / "src/workbench.html").read_text(encoding="utf-8")

app = FastAPI(title="Vespera Agent Sandbox Cloner & Side-Effect Interceptor")


@app.get("/", response_class=HTMLResponse)
def index():
    return HTML_PAGE


@app.get("/api/snapshot")
def snapshot():
    return JSONResponse(SNAPSHOT)
