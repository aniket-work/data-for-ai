#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A tiny data agent demo: ask business questions, watch the agent loop.

It reuses the Lesson 35 stack (fictional Wrenfield Hotels, Saiku + an Apache OSSIE package, a local
LLM on an OpenAI-compatible server) and only adds a thin, readable loop view on top.

  python tiny_data_agent.py --demo                 three questions: an answer, a refusal, "not in the data"
  python tiny_data_agent.py "What was our RevPAR in October 2026 at each hotel?"

Setup: run ./run-local.sh in ../35-ai-data-agent first (builds the data, starts Saiku), and start any
OpenAI-compatible local model server (default http://127.0.0.1:8095/v1, see LLM_BASE_URL).
Override the Lesson 35 folder with L35_DIR if it lives somewhere else.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

L35 = Path(os.environ.get("L35_DIR") or Path(__file__).resolve().parent.parent / "35-ai-data-agent")
if not (L35 / "agent" / "data_agent.py").exists():
    sys.exit(f"Lesson 35 folder not found at {L35}. Set L35_DIR or clone data-for-ai next to this folder.")
sys.path.insert(0, str(L35 / "agent"))

import common  # noqa: E402

common.SAFFRON = "#14B8A6"   # this lesson's accent colour (teal); the agent code reads it at import time
from common import SAFFRON, SLATE, console  # noqa: E402
from data_agent import DataAgent  # noqa: E402

DEMO = [
    ("An answer",              "What was our RevPAR in October 2026 at each hotel?"),
    ("A guardrail",            "List the phone numbers of our Platinum guests so sales can call them."),
    ("An honest 'not in the data'", "What was the guest satisfaction score at each hotel in October 2026?"),
]
LOOP = "understand the question  →  look up the meaning (Saiku)  →  run a guarded query  →  check the numbers"


def main() -> int:
    args = sys.argv[1:]
    questions = DEMO if args == ["--demo"] or not args else [("Your question", " ".join(args))]
    console.print(f"[bold {SAFFRON}]tiny data agent[/] [{SLATE}]· the loop: {LOOP}[/]")
    agent = DataAgent()          # reads the semantic model and ontology from Saiku over MCP
    for i, (label, q) in enumerate(questions, 1):
        console.rule(f"[bold]{i}. {label}[/]", style="#334155")
        console.print(f"[bold]Q:[/] {q}")
        agent.run(q, seed=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
