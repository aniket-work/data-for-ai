# AGENTS.md — QuillGrid Cloud SDK & Docs Repository

This file gives coding agents exact commands, architecture boundaries, and guardrails for working in this repository. Keep edits minimal, verified, and free of secrets.

## Setup & Verification Commands

- **Install dependencies:** `python3 -m venv venv && ./venv/bin/pip install -r requirements.txt`
- **Run unit tests:** `./venv/bin/pytest -q tests/`
- **Run publisher CI validator:** `./venv/bin/python src/ci_validator.py --check`
- **Run local docs & inspector portal:** `./venv/bin/uvicorn src.app:app --host 127.0.0.1 --port 8595`
- **Lint & typecheck:** `./venv/bin/ruff check src/ tests/ && ./venv/bin/mypy src/`

## Repository Architecture Map

- `src/publisher_portal.py` — Canonical 25-page documentation catalog, HTML/Markdown renderers, `/llms.txt` v2, and `/llms-full.txt` generator.
- `src/agent_crawler_bench.py` — Local CPU benchmark suite (Token Efficiency, Retrieval Precision, and CI Gate).
- `src/ci_validator.py` — Automated CI gate validating `.md` endpoints, `rel="alternate" type="text/markdown"` headers, `llms.txt` token budgets, and `AGENTS.md` completeness.
- `src/app.py` — FastAPI documentation server with `Accept: text/markdown` negotiation and interactive Inspector UI.
- `data/` — Generated docs artifacts (`llms.txt`, `llms-full.txt`, `AGENTS.md`, sample pages, benchmark JSON).

## Non-Negotiable Guardrails

1. Every HTML page under `/docs/<slug>` MUST advertise `Link: </docs/<slug>.md>; rel="alternate"; type="text/markdown"` and `Vary: Accept`.
2. Keep `/llms.txt` concise (under 4,000 tokens) and free of raw HTML or navigation boilerplate.
3. Never commit real API keys, webhook secrets, personal emails, or local absolute paths.
4. Before opening a PR, run `./venv/bin/python src/ci_validator.py --check` and confirm `PASS_BUILD`.
