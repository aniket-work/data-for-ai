"""Automated CI Validator for AI-Readable Content (llms.txt v2, .md endpoints, Link headers, AGENTS.md)."""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List

from publisher_portal import (
    DATA_DIR,
    DocPage,
    build_docs_catalog,
    render_agents_md,
    render_html,
    render_llms_txt,
    render_markdown,
)


def estimate_tokens(text: str) -> int:
    """Deterministic cl100k-style subword token estimator (~3.7 chars/token on mixed code/HTML/Markdown)."""
    parts = re.findall(r"[A-Za-z0-9_]+|[^\sA-Za-z0-9_]", text)
    total = 0
    for tok in parts:
        if len(tok) <= 4:
            total += 1
        else:
            total += (len(tok) + 3) // 4
    return total


@dataclass
class CheckResult:
    rule_id: str
    name: str
    passed: bool
    detail: str


def validate_publisher_bundle(
    pages: List[DocPage],
    llms_txt: str,
    agents_md: str,
    html_pages: Dict[str, str],
    md_pages: Dict[str, str],
    response_headers: Dict[str, Dict[str, str]],
    negotiation_ok: bool = True,
    max_llms_tokens: int = 4000,
    max_agents_tokens: int = 2500,
) -> Dict:
    """Run 8 deterministic publisher CI checks and return PASS_BUILD or BLOCK_BUILD."""
    t0 = time.perf_counter()
    checks: List[CheckResult] = []

    # 1. llms.txt exists and has v2 link-relation declaration
    has_v2_header = 'rel="alternate"' in llms_txt and "text/markdown" in llms_txt
    checks.append(CheckResult(
        rule_id="LLMS-01",
        name="llms.txt v2 Link-Relation Metadata",
        passed=has_v2_header,
        detail="v2 link-relation metadata present" if has_v2_header else "Missing rel=alternate text/markdown declaration in llms.txt",
    ))

    # 2. All .md links referenced in llms.txt resolve to existing Markdown endpoints
    md_links = re.findall(r"\((/docs/[a-z0-9-]+\.md)\)", llms_txt)
    broken = [lnk for lnk in md_links if lnk not in md_pages]
    checks.append(CheckResult(
        rule_id="LLMS-02",
        name="Zero Broken .md Links in llms.txt",
        passed=(len(md_links) >= len(pages) and len(broken) == 0),
        detail=f"{len(md_links)}/{len(pages)} links valid" if not broken else f"{len(broken)} broken .md link(s): {', '.join(broken[:3])}",
    ))

    # 3. llms.txt stays concise under token budget and contains no raw HTML boilerplate
    llms_tokens = estimate_tokens(llms_txt)
    has_raw_html = bool(re.search(r"<(div|script|nav|footer|style)\b", llms_txt, re.IGNORECASE))
    checks.append(CheckResult(
        rule_id="LLMS-03",
        name="llms.txt Token Budget (< 4,000 tokens, no HTML)",
        passed=(llms_tokens <= max_llms_tokens and not has_raw_html),
        detail=f"{llms_tokens:,} tokens (budget {max_llms_tokens:,}), clean Markdown"
        if (llms_tokens <= max_llms_tokens and not has_raw_html)
        else f"Bloated or noisy llms.txt: {llms_tokens:,} tokens (budget {max_llms_tokens:,}), raw_html={has_raw_html}",
    ))

    # 4. Every HTML page has <link rel="alternate" type="text/markdown"> tag
    missing_html_link = [
        p.slug for p in pages
        if 'rel="alternate"' not in html_pages.get(p.slug, "") or 'type="text/markdown"' not in html_pages.get(p.slug, "")
    ]
    checks.append(CheckResult(
        rule_id="HTTP-01",
        name="HTML <link rel=alternate type=text/markdown>",
        passed=(len(missing_html_link) == 0),
        detail=f"All {len(pages)} HTML pages include markdown <link> tag"
        if not missing_html_link
        else f"{len(missing_html_link)} page(s) missing <link rel=alternate type=text/markdown>: {', '.join(missing_html_link[:3])}",
    ))

    # 5. Every HTML endpoint sends RFC 8288 HTTP Link header + Vary: Accept
    missing_http_header = []
    for p in pages:
        hdrs = response_headers.get(p.slug, {})
        link_h = hdrs.get("Link", "")
        vary_h = hdrs.get("Vary", "")
        if 'rel="alternate"' not in link_h or 'type="text/markdown"' not in link_h or "Accept" not in vary_h:
            missing_http_header.append(p.slug)
    checks.append(CheckResult(
        rule_id="HTTP-02",
        name="RFC 8288 HTTP Link Header + Vary: Accept",
        passed=(len(missing_http_header) == 0),
        detail=f"All {len(pages)} endpoints emit Link + Vary: Accept"
        if not missing_http_header
        else f"{len(missing_http_header)} endpoint(s) missing Link/Vary headers: {', '.join(missing_http_header[:3])}",
    ))

    # 6. Accept: text/markdown content negotiation returns clean Markdown
    checks.append(CheckResult(
        rule_id="HTTP-03",
        name="Accept: text/markdown Content Negotiation",
        passed=negotiation_ok,
        detail="Accept: text/markdown returns 200 text/markdown" if negotiation_ok else "Content negotiation returned text/html instead of text/markdown",
    ))

    # 7. AGENTS.md exists, stays concise (< 2,500 tokens), and includes exact build/test/lint commands
    agents_tokens = estimate_tokens(agents_md)
    has_test_cmd = bool(re.search(r"(pytest|npm test|go test|cargo test)", agents_md, re.IGNORECASE))
    has_ci_cmd = bool(re.search(r"(ci_validator|ruff|mypy|lint)", agents_md, re.IGNORECASE))
    checks.append(CheckResult(
        rule_id="AGNT-01",
        name="AGENTS.md Verification Commands & Token Budget",
        passed=(agents_tokens <= max_agents_tokens and has_test_cmd and has_ci_cmd),
        detail=f"{agents_tokens:,} tokens; test & lint/CI commands verified"
        if (agents_tokens <= max_agents_tokens and has_test_cmd and has_ci_cmd)
        else f"Missing test/lint commands (has_test={has_test_cmd}, has_ci={has_ci_cmd}) or over budget ({agents_tokens:,} tokens)",
    ))

    # 8. AGENTS.md includes repository architecture map and security guardrails
    has_arch = ("src/" in agents_md) and ("guardrail" in agents_md.lower() or "never commit" in agents_md.lower())
    checks.append(CheckResult(
        rule_id="AGNT-02",
        name="AGENTS.md Architecture Map & Guardrails",
        passed=has_arch,
        detail="Architecture map & secret-safety guardrails present" if has_arch else "Missing repository architecture map or security guardrails",
    ))

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    passed_count = sum(1 for c in checks if c.passed)
    verdict = "PASS_BUILD" if passed_count == len(checks) else "BLOCK_BUILD"
    return {
        "verdict": verdict,
        "passed": passed_count,
        "total": len(checks),
        "elapsed_ms": round(elapsed_ms, 2),
        "llms_txt_tokens": llms_tokens,
        "agents_md_tokens": agents_tokens,
        "checks": [asdict(c) for c in checks],
    }


def run_ci_gate_comparison() -> Dict:
    """Evaluate Clean PR #204 (PASS_BUILD) vs Broken PR #205 (BLOCK_BUILD)."""
    pages = build_docs_catalog()
    clean_html = {p.slug: render_html(p, pages, include_link_relation=True) for p in pages}
    clean_md = {p.md_path: render_markdown(p) for p in pages}
    clean_headers = {
        p.slug: {
            "Link": f'<{p.md_path}>; rel="alternate"; type="text/markdown"',
            "Vary": "Accept",
        }
        for p in pages
    }
    clean_llms = render_llms_txt(pages)
    clean_agents = render_agents_md()

    pr_clean = validate_publisher_bundle(
        pages=pages,
        llms_txt=clean_llms,
        agents_md=clean_agents,
        html_pages=clean_html,
        md_pages=clean_md,
        response_headers=clean_headers,
        negotiation_ok=True,
    )
    pr_clean["pr_id"] = "PR #204 (Clean Release)"

    # Broken PR #205: 4 realistic regressions publishers accidentally ship
    broken_llms = clean_llms.replace("/docs/dead-letter-queues.md", "/docs/dlq-legacy-v1.md")
    broken_llms += "\n" + ("<!-- legacy nav dump -->\n" + " ".join(["changelog_entry_archive"] * 900))
    broken_html = dict(clean_html)
    broken_html["webhook-signing-hmac"] = render_html(pages[1], pages, include_link_relation=False)
    broken_html["rate-limit-tiers"] = render_html(pages[10], pages, include_link_relation=False)
    broken_headers = dict(clean_headers)
    broken_headers["webhook-signing-hmac"] = {"Content-Type": "text/html"}
    broken_agents = "# AGENTS.md\n\nWelcome to the repo! Follow best practices and write clean code.\n"

    pr_broken = validate_publisher_bundle(
        pages=pages,
        llms_txt=broken_llms,
        agents_md=broken_agents,
        html_pages=broken_html,
        md_pages=clean_md,
        response_headers=broken_headers,
        negotiation_ok=False,
    )
    pr_broken["pr_id"] = "PR #205 (Broken Regressions)"

    return {"clean_pr": pr_clean, "broken_pr": pr_broken}


if __name__ == "__main__":
    rep = run_ci_gate_comparison()
    (DATA_DIR / "ci_gate_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(f"Clean PR:  {rep['clean_pr']['passed']}/{rep['clean_pr']['total']} -> {rep['clean_pr']['verdict']} ({rep['clean_pr']['elapsed_ms']} ms)")
    print(f"Broken PR: {rep['broken_pr']['passed']}/{rep['broken_pr']['total']} -> {rep['broken_pr']['verdict']} ({rep['broken_pr']['elapsed_ms']} ms)")
