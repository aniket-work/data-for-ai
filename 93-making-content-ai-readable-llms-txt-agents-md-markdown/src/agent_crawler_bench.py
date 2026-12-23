"""3-Experiment Local CPU Benchmark for Lesson 93: Making Your Content AI-Readable."""
from __future__ import annotations

import json
import math
import re
import time
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

from bs4 import BeautifulSoup

from ci_validator import estimate_tokens, run_ci_gate_comparison
from publisher_portal import (
    DATA_DIR,
    DocPage,
    build_docs_catalog,
    materialize_portal,
    render_html,
    render_llms_full_txt,
    render_llms_txt,
    render_markdown,
)


def heuristic_scrape_html(raw_html: str) -> str:
    """Typical naive BeautifulSoup scraper (strips script/style, flattens DOM text)."""
    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["script", "style", "svg"]):
        tag.decompose()
    # Notice: real naive scrapers often extract the full body (cookie banner, nav, sidebar, breadcrumbs, feedback, footer)
    text = soup.get_text(separator=" ", strip=True)
    return re.sub(r"\s+", " ", text)


def measure_structure_fidelity(page: DocPage, representation: str, mode: str) -> float:
    """Score 0..100 how cleanly code fences, parameter tables, and exact config tokens survive."""
    checks = []
    # 1. Exact endpoint preserved
    checks.append(page.endpoint in representation)
    # 2. Exact default value preserved
    checks.append(page.default_value.split("=")[1] in representation)
    # 3. Code fence / syntax language preserved
    if mode == "markdown":
        checks.append(f"```{page.code_lang}" in representation)
    elif mode == "raw_html":
        checks.append(f'language-{page.code_lang}' in representation)
    else:
        # Heuristic text scraper destroys code fences and flattens indentation
        checks.append(False)
    # 4. Structured table delimiters preserved (Markdown pipes or intact <table>)
    if mode == "markdown":
        checks.append("| Parameter | Type | Default | Description |" in representation)
    elif mode == "raw_html":
        checks.append("<table>" in representation and "<th>Parameter</th>" in representation)
    else:
        # Heuristic get_text flattens table cells into a single stream
        checks.append(False)
    # 5. Zero cookie/nav boilerplate pollution
    boilerplate_markers = ["Accept All Cookies", "Was this page helpful?", "Filter sidebar topics"]
    checks.append(not any(m in representation for m in boilerplate_markers))
    return round(100.0 * sum(checks) / len(checks), 1)


def run_exp1_token_efficiency(pages: List[DocPage]) -> Dict:
    """Exp 1: Raw HTML vs Heuristic HTML Scraper vs Direct .md Endpoint + llms.txt v2 across 25 pages."""
    per_page = []
    tot_html_tok = 0
    tot_scrape_tok = 0
    tot_md_tok = 0
    tot_html_bytes = 0
    tot_md_bytes = 0
    fid_html, fid_scrape, fid_md = [], [], []

    for p in pages:
        h = render_html(p, pages)
        s = heuristic_scrape_html(h)
        m = render_markdown(p)

        ht = estimate_tokens(h)
        st = estimate_tokens(s)
        mt = estimate_tokens(m)

        tot_html_tok += ht
        tot_scrape_tok += st
        tot_md_tok += mt
        tot_html_bytes += len(h.encode("utf-8"))
        tot_md_bytes += len(m.encode("utf-8"))

        fh = measure_structure_fidelity(p, h, "raw_html")
        fs = measure_structure_fidelity(p, s, "scraped")
        fm = measure_structure_fidelity(p, m, "markdown")
        fid_html.append(fh)
        fid_scrape.append(fs)
        fid_md.append(fm)

        waste_html_pct = round(100.0 * (ht - mt) / ht, 2)
        waste_scrape_pct = round(100.0 * (st - mt) / st, 2)
        per_page.append({
            "slug": p.slug,
            "title": p.title,
            "category": p.category,
            "raw_html_tokens": ht,
            "scraped_html_tokens": st,
            "markdown_tokens": mt,
            "html_waste_pct": waste_html_pct,
            "scraped_waste_pct": waste_scrape_pct,
            "token_reduction_vs_html_x": round(ht / max(1, mt), 2),
        })

    llms_txt = render_llms_txt(pages)
    llms_tokens = estimate_tokens(llms_txt)
    html_waste_pct = round(100.0 * (tot_html_tok - tot_md_tok) / tot_html_tok, 2)
    scrape_waste_pct = round(100.0 * (tot_scrape_tok - tot_md_tok) / tot_scrape_tok, 2)

    return {
        "num_pages": len(pages),
        "raw_html": {
            "total_tokens": tot_html_tok,
            "avg_tokens_per_page": round(tot_html_tok / len(pages), 1),
            "total_kb": round(tot_html_bytes / 1024.0, 1),
            "boilerplate_waste_pct": html_waste_pct,
            "structure_fidelity_pct": round(sum(fid_html) / len(fid_html), 1),
            "http_requests_to_find_page": 26,  # sitemap + 25 HTML crawls
        },
        "heuristic_scraper": {
            "total_tokens": tot_scrape_tok,
            "avg_tokens_per_page": round(tot_scrape_tok / len(pages), 1),
            "boilerplate_waste_pct": scrape_waste_pct,
            "structure_fidelity_pct": round(sum(fid_scrape) / len(fid_scrape), 1),
            "http_requests_to_find_page": 26,
        },
        "markdown_llms_v2": {
            "total_tokens": tot_md_tok,
            "avg_tokens_per_page": round(tot_md_tok / len(pages), 1),
            "total_kb": round(tot_md_bytes / 1024.0, 1),
            "llms_txt_index_tokens": llms_tokens,
            "boilerplate_waste_pct": 0.0,
            "structure_fidelity_pct": round(sum(fid_md) / len(fid_md), 1),
            "http_requests_to_find_page": 2,  # 1 GET /llms.txt + 1 GET /docs/<slug>.md
        },
        "reduction_vs_raw_html_pct": html_waste_pct,
        "reduction_vs_raw_html_x": round(tot_html_tok / tot_md_tok, 2),
        "reduction_vs_scraper_pct": scrape_waste_pct,
        "per_page": per_page,
    }


def build_30_developer_questions() -> List[Dict[str, str]]:
    """30 realistic developer questions mapped to exact canonical QuillGrid doc slugs and expected tokens."""
    return [
        {"id": "Q01", "q": "What is the default HTTP response timeout in milliseconds for webhook endpoints?", "slug": "webhooks-overview", "fact": "8000"},
        {"id": "Q02", "q": "Does QuillGrid follow 3xx redirects when delivering webhooks?", "slug": "webhooks-overview", "fact": "3xx redirects are not followed"},
        {"id": "Q03", "q": "What replay tolerance window in seconds is used for HMAC-SHA256 webhook verification?", "slug": "webhook-signing-hmac", "fact": "300"},
        {"id": "Q04", "q": "Which header carries the HMAC-SHA256 webhook signature?", "slug": "webhook-signing-hmac", "fact": "X-QuillGrid-Signature"},
        {"id": "Q05", "q": "How many retry attempts does the default exponential backoff policy make before DLQ?", "slug": "retry-backoff-policy", "fact": "12"},
        {"id": "Q06", "q": "Which HTTP 4xx status codes are terminal and never retried?", "slug": "retry-backoff-policy", "fact": "400, 401, 403, and 404"},
        {"id": "Q07", "q": "How many days are exhausted deliveries kept in the dead-letter queue before purge?", "slug": "dead-letter-queues", "fact": "14"},
        {"id": "Q08", "q": "What header is attached when replaying dead-letter queue events?", "slug": "dead-letter-queues", "fact": "X-QuillGrid-Replay"},
        {"id": "Q09", "q": "What HTTP status code is returned if an Idempotency-Key is reused with a different payload?", "slug": "idempotency-keys", "fact": "409"},
        {"id": "Q10", "q": "How long is an Idempotency-Key response lock cached by default?", "slug": "idempotency-keys", "fact": "24"},
        {"id": "Q11", "q": "Are regex predicates allowed inside declarative edge routing rules?", "slug": "routing-rules-syntax", "fact": "disallowed"},
        {"id": "Q12", "q": "What is the maximum payload size in KB for in-flight JSONPath payload transforms?", "slug": "jsonpath-transforms", "fact": "256"},
        {"id": "Q13", "q": "Do JSONPath transforms run before or after HMAC webhook signing?", "slug": "jsonpath-transforms", "fact": "before HMAC signing"},
        {"id": "Q14", "q": "What HTTP status code does strict JSON Schema validation return on invalid events?", "slug": "schema-validation", "fact": "422"},
        {"id": "Q15", "q": "How many independent fanout destinations can be attached to one topic?", "slug": "fanout-destinations", "fact": "16"},
        {"id": "Q16", "q": "What failure percentage trips an automatic endpoint circuit breaker by default?", "slug": "circuit-breakers", "fact": "60"},
        {"id": "Q17", "q": "How long does an open circuit breaker stay in cooldown before half-open probes?", "slug": "circuit-breakers", "fact": "180"},
        {"id": "Q18", "q": "What is the sustained requests-per-second limit on the Growth rate-limit tier?", "slug": "rate-limit-tiers", "fact": "250"},
        {"id": "Q19", "q": "What sync_mode keeps distributed edge token-bucket latency under 2 ms?", "slug": "token-bucket-algorithm", "fact": "crdt_delta"},
        {"id": "Q20", "q": "What peak multiplier do accrued burst credits allow over baseline RPS?", "slug": "burst-quotas", "fact": "3.0"},
        {"id": "Q21", "q": "How many days advance notice is given before rotating static egress CIDR blocks?", "slug": "ip-allowlisting", "fact": "30"},
        {"id": "Q22", "q": "What header should custom HTTP 429 throttle responses include for backoff hints?", "slug": "custom-throttle-headers", "fact": "Retry-After"},
        {"id": "Q23", "q": "What environment variable configures the API key in the Python SDK v3.4?", "slug": "python-sdk-quickstart", "fact": "QG_API_KEY"},
        {"id": "Q24", "q": "Why does the TypeScript SDK run unchanged on Cloudflare Workers and Edge runtimes?", "slug": "typescript-sdk-quickstart", "fact": "SubtleCrypto"},
        {"id": "Q25", "q": "What command forwards live webhooks to localhost port 3000 via the CLI tunnel?", "slug": "cli-local-tunnel", "fact": "qg listen"},
        {"id": "Q26", "q": "Which HTTP header requests clean Markdown directly via content negotiation?", "slug": "openapi-spec-reference", "fact": "Accept: text/markdown"},
        {"id": "Q27", "q": "What is the default access token TTL in seconds for OAuth 2.0 client_credentials?", "slug": "oauth2-scopes", "fact": "3600"},
        {"id": "Q28", "q": "How many days are Enterprise control-plane audit logs retained?", "slug": "audit-log-exports", "fact": "365"},
        {"id": "Q29", "q": "What is the target recovery point objective in seconds for multi-region failover?", "slug": "multi-region-failover", "fact": "5"},
        {"id": "Q30", "q": "How many monthly event deliveries are included free before metered overage?", "slug": "usage-based-billing", "fact": "100000"},
    ]


STOPWORDS = {
    "the", "is", "are", "was", "were", "for", "and", "with", "that", "this",
    "from", "what", "which", "when", "how", "does", "per", "before", "after",
    "into", "over", "under", "many", "long", "used", "default", "can", "all",
    "any", "not", "why", "one", "your", "our", "via", "in", "on", "to", "of", "an", "by", "or", "if", "be",
}

def tokenize_bm25(text: str) -> List[str]:
    return [w for w in re.findall(r"[a-z0-9_.-]+", text.lower()) if len(w) > 1 and w not in STOPWORDS]


def bm25_rank(query: str, docs: List[Tuple[str, str]], k1: float = 1.5, b: float = 0.75) -> List[Tuple[str, float]]:
    """Pure-Python BM25 ranker over (doc_id, text) pairs."""
    tokenized = [(doc_id, tokenize_bm25(txt)) for doc_id, txt in docs]
    n_docs = len(tokenized)
    avgdl = sum(len(toks) for _, toks in tokenized) / max(1, n_docs)
    df: Counter = Counter()
    for _, toks in tokenized:
        for term in set(toks):
            df[term] += 1

    q_terms = tokenize_bm25(query)
    scores = []
    for doc_id, toks in tokenized:
        tf = Counter(toks)
        dl = len(toks)
        score = 0.0
        for qt in q_terms:
            if qt not in tf:
                continue
            idf = math.log(1.0 + (n_docs - df[qt] + 0.5) / (df[qt] + 0.5))
            num = tf[qt] * (k1 + 1.0)
            den = tf[qt] + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
            score += idf * (num / den)
        scores.append((doc_id, score))
    scores.sort(key=lambda x: x[1], reverse=True)
    return scores


def run_exp2_retrieval_grounding(pages: List[DocPage]) -> Dict:
    """Exp 2: Compare Sitemap/HTML Crawl vs llms-full.txt Stuffing vs llms.txt v2 Routing + .md Endpoints."""
    questions = build_30_developer_questions()
    scraped_docs = [(p.slug, heuristic_scrape_html(render_html(p, pages))) for p in pages]
    md_map = {p.slug: render_markdown(p) for p in pages}
    scraped_map = dict(scraped_docs)

    # Parse llms.txt v2 entries (slug -> curated line with title, summary, endpoint, default)
    llms_txt = render_llms_txt(pages)
    llms_entries = []
    for line in llms_txt.splitlines():
        m = re.match(r"^- \[([^\]]+)\]\(/docs/([a-z0-9-]+)\.md\): (.+)$", line)
        if m:
            llms_entries.append((m.group(2), f"{m.group(1)} {m.group(3)}"))

    llms_full_txt = render_llms_full_txt(pages)
    llms_full_tokens = estimate_tokens(llms_full_txt)
    llms_index_tokens = estimate_tokens(llms_txt)

    # Mode A: Sitemap + HTML Crawl (BM25 over noisy scraped HTML pages — sidebar repeats all 25 titles on every page!)
    t0 = time.perf_counter()
    html_top1_hits = 0
    html_grounded = 0
    html_ctx_tokens = 0
    for q in questions:
        ranked = bm25_rank(q["q"], scraped_docs)
        top1_slug = ranked[0][0]
        if top1_slug == q["slug"]:
            html_top1_hits += 1
        # Agent loads top-2 scraped HTML pages into context window
        ctx = scraped_map[ranked[0][0]] + "\n" + scraped_map[ranked[1][0]]
        html_ctx_tokens += estimate_tokens(ctx)
        if q["fact"].lower() in ctx.lower() and top1_slug == q["slug"]:
            html_grounded += 1
    html_ms = (time.perf_counter() - t0) * 1000.0

    # Mode B: llms-full.txt Context Stuffing (load entire bundle per query)
    t1 = time.perf_counter()
    full_grounded = 0
    for q in questions:
        if q["fact"].lower() in llms_full_txt.lower():
            full_grounded += 1
    full_ms = (time.perf_counter() - t1) * 1000.0

    # Mode C: llms.txt v2 Link-Relation Routing + Direct .md Endpoint
    t2 = time.perf_counter()
    v2_top1_hits = 0
    v2_grounded = 0
    v2_ctx_tokens = 0
    for q in questions:
        # Route via concise llms.txt v2 index -> fetch top-1 clean .md endpoint directly
        ranked_idx = bm25_rank(q["q"], llms_entries)
        best_slug = ranked_idx[0][0]
        if best_slug == q["slug"]:
            v2_top1_hits += 1
        ctx = md_map[best_slug]
        v2_ctx_tokens += estimate_tokens(ctx)
        if q["fact"].lower() in ctx.lower() and best_slug == q["slug"]:
            v2_grounded += 1
    v2_ms = (time.perf_counter() - t2) * 1000.0

    n_q = len(questions)
    return {
        "num_questions": n_q,
        "sitemap_html_crawl": {
            "top1_precision_pct": round(100.0 * html_top1_hits / n_q, 1),
            "grounded_answer_pct": round(100.0 * html_grounded / n_q, 1),
            "avg_context_tokens_per_query": round(html_ctx_tokens / n_q, 1),
            "total_context_tokens_30q": html_ctx_tokens,
            "avg_latency_ms": round(html_ms / n_q, 2),
        },
        "llms_full_stuffing": {
            "top1_precision_pct": 100.0,
            "grounded_answer_pct": round(100.0 * full_grounded / n_q, 1),
            "avg_context_tokens_per_query": llms_full_tokens,
            "total_context_tokens_30q": llms_full_tokens * n_q,
            "avg_latency_ms": round(full_ms / n_q, 2),
        },
        "llms_txt_v2_md": {
            "top1_precision_pct": round(100.0 * v2_top1_hits / n_q, 1),
            "grounded_answer_pct": round(100.0 * v2_grounded / n_q, 1),
            "llms_txt_index_tokens": llms_index_tokens,
            "avg_context_tokens_per_query": round(v2_ctx_tokens / n_q, 1),
            "total_context_tokens_30q": v2_ctx_tokens,
            "avg_latency_ms": round(v2_ms / n_q, 2),
        },
    }


def main():
    materialize_portal(DATA_DIR)
    pages = build_docs_catalog()
    exp1 = run_exp1_token_efficiency(pages)
    exp2 = run_exp2_retrieval_grounding(pages)
    exp3 = run_ci_gate_comparison()

    results = {
        "company": "QuillGrid Cloud",
        "exp1_token_efficiency": exp1,
        "exp2_retrieval_grounding": exp2,
        "exp3_ci_gate": exp3,
    }
    (DATA_DIR / "benchmark_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (DATA_DIR / "ci_gate_report.json").write_text(json.dumps(exp3, indent=2), encoding="utf-8")

    print("=== EXP 1: TOKEN EFFICIENCY (25 PAGES) ===")
    print("Raw HTML:          ", exp1["raw_html"])
    print("Heuristic Scraper: ", exp1["heuristic_scraper"])
    print("Direct .md + v2:   ", exp1["markdown_llms_v2"])
    print(f"Savings vs Raw HTML: {exp1['reduction_vs_raw_html_pct']}% ({exp1['reduction_vs_raw_html_x']}x fewer tokens)")
    print(f"Savings vs Scraper:  {exp1['reduction_vs_scraper_pct']}%")
    print("\n=== EXP 2: RETRIEVAL & GROUNDING (30 QUESTIONS) ===")
    print("Sitemap/HTML Crawl:", exp2["sitemap_html_crawl"])
    print("llms-full.txt:     ", exp2["llms_full_stuffing"])
    print("llms.txt v2 + .md: ", exp2["llms_txt_v2_md"])
    print("\n=== EXP 3: PUBLISHER CI GATE ===")
    print("Clean PR #204: ", exp3["clean_pr"]["passed"], "/", exp3["clean_pr"]["total"], exp3["clean_pr"]["verdict"], exp3["clean_pr"]["elapsed_ms"], "ms")
    print("Broken PR #205:", exp3["broken_pr"]["passed"], "/", exp3["broken_pr"]["total"], exp3["broken_pr"]["verdict"], exp3["broken_pr"]["elapsed_ms"], "ms")


if __name__ == "__main__":
    main()
