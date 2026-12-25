# Lesson 93 — Making Your Content AI-Readable (`llms.txt`, `AGENTS.md`, and Markdown Endpoints)

> **Video:** [Watch Lesson 93 on YouTube](https://youtu.be/V3063GIhz8A)

> **Data for AI — From the Publisher's Side.** Instead of forcing downstream AI agents to scrape bloated browser HTML, publish clean Markdown (`.md`) endpoints, RFC 8288 `Link: rel="alternate"; type="text/markdown"` headers, `Accept: text/markdown` content negotiation, a curated `/llms.txt` v2 index, and a concise repository-level `AGENTS.md`.

---

## Why This Matters (and the Honest Caveat)

- **Browser-first HTML wastes tokens:** Modern docs portals repeat mega-navbars, 25-link sidebars, cookie consent banners, interactive tabs, SVGs, and JSON hydration blobs on every URL. Heuristic scrapers (e.g., BeautifulSoup `get_text()`) still carry nav/cookie noise while flattening parameter tables and stripping code-fence languages.
- **`llms.txt` v2 (2026):** After thousands of sites adopted `llms.txt`, **version 2** added explicit **link relations** (`<link rel="alternate" type="text/markdown" href="...">` and HTTP `Link: </docs/page.md>; rel="alternate"; type="text/markdown"`) plus `Accept: text/markdown` content negotiation (always paired with `Vary: Accept` for CDN cache safety).
- **Honest caveat:** `llms.txt` is still a **community proposal, not a formal web standard**, and crawler/lab adoption remains **mixed and actively debated**. Treat it as a low-cost progressive enhancement layered on top of clean semantic HTML and real `.md` endpoints — never as magic AI SEO.
- **`AGENTS.md`:** Adopted by **more than 20,000 repositories** as a concise, vendor-neutral root guide giving coding agents exact build/test/lint commands, repository architecture boundaries, and safety guardrails.

---

## Local CPU Benchmarks (QuillGrid Cloud — 25 Technical Docs Pages)

All experiments run 100% locally on CPU using pure Python, BeautifulSoup, and FastAPI on a realistic 25-page developer documentation portal (**QuillGrid Cloud**).

### Experiment 1: Token Efficiency & Structure Fidelity (25 Pages)

| Representation | Total Tokens (25 Pages) | Avg Tokens / Page | Boilerplate Waste | Code & Table Fidelity | HTTP Requests to Find Page |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Raw HTML** | 213,267 | 8,530.7 | 94.93% | 80.0% | 26 |
| **Heuristic HTML Scraper (BeautifulSoup)** | 22,274 | 891.0 | 51.46% | 40.0% | 26 |
| **Direct `.md` Endpoints + `llms.txt` v2** | **10,812** | **432.5** | **0.0%** | **100.0%** | **2** |

- **19.73× fewer tokens** than Raw HTML (**94.93% reduction**) and **51.46% fewer tokens** than heuristic scraping, with a curated `/llms.txt` index of just **2,420 tokens**.

![Experiment 1 — Token Efficiency & Structure Fidelity](charts/exp1_token_efficiency.png)

---

### Experiment 2: Agent Retrieval & Grounding (30 Developer Questions)

| Retrieval Strategy | Top-1 Precision & Grounded | Avg Context Tokens / Query | Total Context Tokens (30 Qs) | Avg Latency (CPU) |
| --- | ---: | ---: | ---: | ---: |
| **Sitemap + HTML Crawl (Top-2 scraped)** | 93.3% (28/30) | 1,777.8 | 53,334 | 4.06 ms |
| **`llms-full.txt` Context Stuffing** | 100.0% (30/30) | 10,906.0 | 327,180 | 0.13 ms |
| **`llms.txt` v2 Routing + Direct `.md`** | **93.3% (28/30)** | **435.4** | **13,062** | **0.37 ms** |

- **4.08× fewer context tokens** than HTML crawling and **25.0× fewer** than `llms-full.txt` stuffing, at **11.0× lower latency** than HTML crawling.
- *Honest finding:* 2 deep edge-case queries missed the 1-line `llms.txt` summaries — demonstrating why keyword-rich summaries or a Top-2 `.md` fallback matter in production.

![Experiment 2 — Agent Retrieval & Grounding](charts/exp2_retrieval_grounding.png)

---

### Experiment 3: Automated 8-Rule Publisher CI Gate

`src/ci_validator.py` deterministically checks:
1. `LLMS-01`: `llms.txt` v2 link-relation metadata
2. `LLMS-02`: Zero broken `.md` links in `llms.txt`
3. `LLMS-03`: `llms.txt` token budget (< 4,000 tokens, zero raw HTML)
4. `HTTP-01`: HTML `<link rel="alternate" type="text/markdown">` on every page
5. `HTTP-02`: RFC 8288 HTTP `Link` header + `Vary: Accept` on every endpoint
6. `HTTP-03`: Live `Accept: text/markdown` content negotiation
7. `AGNT-01`: `AGENTS.md` verification commands & token budget (< 2,500 tokens)
8. `AGNT-02`: `AGENTS.md` architecture map & secret-safety guardrails

- **Clean PR #204:** **8/8 `PASS_BUILD`** in **0.93 ms** (`llms.txt`: 2,420 tok; `AGENTS.md`: 681 tok)
- **Broken PR #205:** **1/8 `BLOCK_BUILD`** in **0.60 ms** (catches broken `.md` link, bloated `llms.txt`, missing link headers, broken negotiation, and empty `AGENTS.md`)

![Experiment 3 — Automated Publisher CI Gate](charts/exp3_ci_gate.png)

---

## Interactive FastAPI Publisher & Inspector UI (Port 8595)

![HTML vs .md Live Token Diff Inspector](screenshots/ui_diff_inspector.png)

![llms.txt v2 Link-Relation Checker & AGENTS.md CI Gate](screenshots/ui_ci_linter.png)

---

## Run Everything Locally

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt

# 1. Generate the 25-page portal, llms.txt, llms-full.txt, AGENTS.md, and run all 3 benchmarks
./venv/bin/python src/agent_crawler_bench.py

# 2. Regenerate charts
./venv/bin/python src/make_charts.py

# 3. Launch the interactive Publisher & Inspector UI (serves live /llms.txt, /AGENTS.md, /docs/<slug>.md, and Accept: text/markdown)
PYTHONPATH=src ./venv/bin/uvicorn app:app --host 127.0.0.1 --port 8595

# 4. Test live HTTP content negotiation
curl -sI http://127.0.0.1:8595/docs/webhook-signing-hmac
curl -sH "Accept: text/markdown" http://127.0.0.1:8595/docs/webhook-signing-hmac | head -n 20
```

---

## Folder Contents

| Path | Description |
| --- | --- |
| `src/publisher_portal.py` | 25-page QuillGrid Cloud docs catalog, HTML & Markdown renderers, `llms.txt` v2, `llms-full.txt`, `AGENTS.md` |
| `src/agent_crawler_bench.py` | 3-experiment local CPU benchmark suite |
| `src/ci_validator.py` | Automated 8-rule publisher CI gate |
| `src/app.py` | FastAPI server with `Accept: text/markdown` negotiation & Inspector UI |
| `src/make_charts.py` | Dark-theme matplotlib chart generator |
| `data/llms.txt`, `data/llms-full.txt`, `data/AGENTS.md` | Generated publisher artifacts |
| `data/benchmark_results.json`, `data/ci_gate_report.json` | Reproducible benchmark outputs |
| `charts/`, `screenshots/` | High-resolution charts & FastAPI UI screenshots |
