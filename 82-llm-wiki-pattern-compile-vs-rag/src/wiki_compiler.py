"""LLM Wiki Compiler, Query Engine & Linter for Vespera Maritime Systems.

Implements Andrej Karpathy's April 3, 2026 3-folder LLM Wiki pattern:
  vault/raw/     -> immutable raw markdown sources (96 curated articles)
  vault/wiki/    -> LLM-compiled interlinked markdown pages + index.md + log.md
  vault/outputs/ -> saved synthesis memos & lint_report.md
  vault/SCHEMA.md -> agent operating instructions (Ingest / Query / Lint rules)
  vault/.obsidian/ -> Obsidian graph & app settings

Supports two modes:
  --mode local (default): 100% deterministic CPU compiler/synthesizer/linter (zero paid keys)
  --mode llm: calls any local OpenAI-compatible endpoint (oMLX on :8998/v1 or Ollama on :11434/v1)
"""
from __future__ import annotations
import argparse
import json
import os
import re
import time
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
VAULT = BASE / "vault"
RAW_DIR = VAULT / "raw"
WIKI_DIR = VAULT / "wiki"
OUT_DIR = VAULT / "outputs"
OBS_DIR = VAULT / ".obsidian"
DATA_DIR = BASE / "data"

COMPILE_DATE = "2026-04-05"


def parse_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    meta = {}
    for line in parts[1].strip().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"')
    return meta, parts[2].strip()


def call_local_llm(prompt: str, base_url: str, model: str) -> str | None:
    """Optional local OpenAI-compatible LLM call (oMLX / Ollama / vLLM)."""
    try:
        import httpx
        resp = httpx.post(
            f"{base_url.rstrip('/')}/chat/completions",
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": "You are an engineering wiki compiler maintaining an Obsidian markdown vault. Use [[wikilinks]] and reconcile superseding bulletins."},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.1,
                "max_tokens": 512,
            },
            timeout=15.0,
        )
        if resp.status_code == 200:
            return resp.json()["choices"][0]["message"]["content"]
    except Exception:
        pass
    return None


def write_obsidian_config():
    OBS_DIR.mkdir(parents=True, exist_ok=True)
    (OBS_DIR / "app.json").write_text(json.dumps({
        "alwaysUpdateLinks": True,
        "useMarkdownLinks": False,
        "newLinkFormat": "shortest",
        "attachmentFolderPath": "raw",
    }, indent=2), encoding="utf-8")
    (OBS_DIR / "graph.json").write_text(json.dumps({
        "collapse-filter": False,
        "showTags": True,
        "showAttachments": False,
        "hideUnresolved": False,
        "showOrphans": True,
        "colorGroups": [
            {"query": "path:wiki/vehicle", "color": {"a": 1, "rgb": 16096779}},
            {"query": "path:wiki/protocol", "color": {"a": 1, "rgb": 10980346}},
            {"query": "path:wiki/incident", "color": {"a": 1, "rgb": 16478597}},
            {"query": "path:wiki/compliance", "color": {"a": 1, "rgb": 1096065}},
        ],
    }, indent=2), encoding="utf-8")

    schema_md = """# SCHEMA.md — Vespera Maritime Systems LLM Wiki Operating Manual

This Obsidian vault implements the **3-folder LLM Wiki pattern** (compile knowledge once, maintain via ingest + lint, query without a vector database).

## Folder Contract
1. `raw/` — **Immutable source articles** (specs, engineering bulletins, incidents, calibration logs). The LLM never edits `raw/`.
2. `wiki/` — **LLM-compiled interlinked markdown pages** (`index.md`, `log.md`, and entity/concept pages linked with `[[wikilinks]]`).
3. `outputs/` — **Filed query answers and lint reports** (`lint_report.md`, saved synthesis memos).

## Three Core Operations
- **Ingest:** Read new `raw/` articles, update impacted entity/concept pages in `wiki/`, reconcile superseding advisories (marking older 2025 specs as superseded), refresh `wiki/index.md`, and append an entry to `wiki/log.md`.
- **Query:** Read `wiki/index.md` first, select 1 to 3 relevant compiled wiki pages, follow `[[wikilinks]]` for multi-hop context, synthesize an answer with citations, and optionally save high-value answers to `outputs/`.
- **Lint:** Audit `wiki/` against `raw/` to flag: (1) contradictory numeric specs across sources, (2) unindexed orphan `raw/` notes, (3) broken `[[wikilinks]]`, and (4) stale compiled pages whose `raw/` sources are newer than `last_compiled`.
"""
    (VAULT / "SCHEMA.md").write_text(schema_md.strip() + "\n", encoding="utf-8")


def ingest_compile(mode: str = "local", base_url: str = "", model: str = "") -> dict:
    """Compile the 96 raw articles into structured, interlinked Obsidian wiki pages."""
    t0 = time.perf_counter()
    manifest = json.loads((DATA_DIR / "corpus_manifest.json").read_text(encoding="utf-8"))
    WIKI_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in WIKI_DIR.glob("*.md"):
        old.unlink()

    write_obsidian_config()

    raw_docs = []
    for p in sorted(RAW_DIR.glob("*.md")):
        txt = p.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(txt)
        raw_docs.append({"file": p.name, "meta": meta, "body": body, "chars": len(txt)})

    by_entity: dict[str, list[dict]] = defaultdict(list)
    for d in raw_docs:
        by_entity[d["meta"].get("entity", "misc")].append(d)

    wiki_pages: list[dict] = []
    llm_calls = 0

    def save_wiki(slug: str, title: str, category: str, sources: list[str], body: str, summary: str, contradictions: list[str] | None = None):
        contradictions = contradictions or []
        fm = [
            "---",
            f"slug: {slug}",
            f'title: "{title}"',
            f"category: {category}",
            f"last_compiled: {COMPILE_DATE}",
            f"sources_count: {len(sources)}",
            f"contradictions_reconciled: {len(contradictions)}",
            "---",
        ]
        src_block = "\n".join(f"- `raw/{s}`" for s in sources[:12])
        if len(sources) > 12:
            src_block += f"\n- *(+{len(sources) - 12} additional operational logs in `raw/`)*"
        full = "\n".join(fm) + f"\n\n# {title}\n\n{body.strip()}\n\n## Compiled Sources ({len(sources)})\n{src_block}\n"
        (WIKI_DIR / f"{slug}.md").write_text(full, encoding="utf-8")
        links = sorted(set(re.findall(r"\[\[([^\]|]+)", full)))
        wiki_pages.append({
            "slug": slug,
            "title": title,
            "category": category,
            "summary": summary,
            "sources": sources,
            "links": links,
            "contradictions": contradictions,
            "chars": len(full),
        })

    # 1. Vehicle Compiled Wiki Pages (4 pages)
    for v in manifest["vehicles"]:
        docs = by_entity[v["id"]]
        sources = [d["file"] for d in docs]
        proto_slug = f"protocol-{v['protocol'].lower()}"
        comp_slug = f"compliance-{v['compliance'].lower()}"
        vend_slug = f"vendor-{v['vendor'].lower().replace(' ', '-')}"
        inc_slugs = [f"incident-{d['meta']['incident']}" for d in docs if "incident" in d["meta"]]

        contradictions = []
        if v["old_depth_m"] != v["new_depth_m"]:
            contradictions.append(
                f"Depth rating superseded: {v['old_depth_m']}m ({v['old_depth_date']}) -> **{v['new_depth_m']}m** ({v['new_depth_date']}). Reason: {v['depth_reason']}."
            )
        if v["old_thermal_c"] != v["new_thermal_c"]:
            contradictions.append(
                f"Thermal ceiling superseded: {v['old_thermal_c']}C ({v['old_thermal_date']}) -> **{v['new_thermal_c']}C** ({v['new_thermal_date']}). Reason: {v['thermal_reason']}."
            )

        contra_md = "\n".join(f"> [!warning] Reconciled Superseding Change\n> {c}\n" for c in contradictions)
        inc_links = ", ".join(f"[[{s}]]" for s in inc_slugs) if inc_slugs else "None"

        llm_note = ""
        if mode == "llm" and base_url:
            out = call_local_llm(
                f"Summarize operational readiness for {v['name']} ({v['role']}) with current depth {v['new_depth_m']}m and thermal ceiling {v['new_thermal_c']}C in 2 crisp sentences.",
                base_url, model,
            )
            if out:
                llm_note = f"\n## Local LLM Synthesis\n{out.strip()}\n"
                llm_calls += 1

        body = f"""
**{v['name']}** is Vespera Maritime Systems' {v['role']}. See also [[fleet-overview]] and [[superseding-advisories]].

## Current Authoritative Specifications (2026)
| Parameter | Authoritative 2026 Value | Superseded 2025 Baseline |
|---|---|---|
| Maximum Dive Depth | **{v['new_depth_m']} meters** ({v['new_depth_date']}) | {v['old_depth_m']} meters |
| Continuous Thermal Ceiling | **{v['new_thermal_c']} C** ({v['new_thermal_date']}) | {v['old_thermal_c']} C |
| Mission Endurance | **{v['endurance_h']} hours** | {v['endurance_h']} hours |
| Pressure Hull | {v['hull']} | Same |
| Battery Pack | **{v['battery']}** | Same |

## Linked Subsystems & Dependencies
- **Telemetry Protocol:** [[{proto_slug}|{v['protocol']}]]
- **Governing Compliance:** [[{comp_slug}|{v['compliance']}]]
- **Tier-1 Hull/Optics Supplier:** [[{vend_slug}|{v['vendor']}]]
- **Field Incidents:** {inc_links}

## Contradictions Reconciled During Compile
{contra_md}
{llm_note}
## Operational Calibration Coverage
Synthesized from {len(sources)} raw records including 16 subsystem calibration & proof-test logs (sonar, ballast, battery cycling, pressure seal, INS alignment, acoustic multipath, watchdog failsafe, and deck recovery).
"""
        save_wiki(
            f"vehicle-{v['id']}", f"{v['name']} — Compiled Platform Page", "vehicle", sources, body,
            f"{v['role']}; current depth {v['new_depth_m']}m (was {v['old_depth_m']}m), thermal {v['new_thermal_c']}C (was {v['old_thermal_c']}C), uses {v['protocol']}, {v['battery']}, {v['compliance']}, {v['vendor']}.",
            contradictions,
        )

    # 2. Protocol Compiled Wiki Pages (3 pages)
    for p in manifest["protocols"]:
        docs = by_entity[p["id"]]
        sources = [d["file"] for d in docs]
        v_links = ", ".join(f"[[vehicle-{v.lower()}|{v}]]" for v in p["vehicles"])
        contra = [f"Throughput superseded: {p['old_rate']} ({p['old_date']}) -> **{p['new_rate']}** ({p['new_date']}). Reason: {p['reason']}."]
        body = f"""
**{p['name']}** is a subsea telemetry protocol operating over {p['medium']}.

## Authoritative 2026 Parameters
- **Current operational throughput:** **{p['new_rate']}** (effective {p['new_date']}; supersedes 2025 baseline of {p['old_rate']}).
- **Operational range:** **{p['range_km']} km**.
- **Security:** {p['encryption']}.
- **Fleet vehicles using {p['name']}:** {v_links}.

> [!warning] Reconciled Superseding Change
> {contra[0]}

Cross-references: [[fleet-overview]], [[superseding-advisories]].
"""
        save_wiki(
            f"protocol-{p['id']}", f"{p['name']} — Telemetry Protocol", "protocol", sources, body,
            f"{p['medium']}; revised 2026 throughput {p['new_rate']} (was {p['old_rate']}), range {p['range_km']} km, used by {', '.join(p['vehicles'])}.",
            contra,
        )

    # 3. Compliance Compiled Wiki Pages (3 pages)
    for s in manifest["standards"]:
        docs = by_entity[s["id"]]
        sources = [d["file"] for d in docs]
        v_links = ", ".join(f"[[vehicle-{v.lower()}|{v}]]" for v in s["vehicles"])
        body = f"""
**{s['name']}** governs: {s['scope']}.

- **Audit cadence:** every **{s['audit_interval_days']} days**.
- **Mandatory engineering rule:** {s['key_rule']}.
- **Applicable Vespera vehicles:** {v_links}.

See [[fleet-overview]] and [[knowledge-governance]].
"""
        save_wiki(
            f"compliance-{s['id']}", f"{s['name']} — Compliance Standard", "compliance", sources, body,
            f"Audit every {s['audit_interval_days']} days; covers {', '.join(s['vehicles'])}; rule: {s['key_rule']}.",
        )

    # 4. Vendor Compiled Wiki Pages (4 pages)
    for vn in manifest["vendors"]:
        docs = by_entity[vn["id"]]
        sources = [d["file"] for d in docs]
        v_slug = f"vehicle-{vn['vehicle'].lower()}"
        body = f"""
**{vn['name']}** supplies **{vn['part']}** for [[{v_slug}|{vn['vehicle']}]].

- **Manufacturing lead time:** **{vn['lead_days']} calendar days**.
- **Quality SLA:** maximum **{vn['sla_defect_ppm']} PPM** defect rate.
- **Cross-links:** [[{v_slug}]], [[fleet-overview]].
"""
        save_wiki(
            f"vendor-{vn['id']}", f"{vn['name']} — Tier-1 Supplier", "vendor", sources, body,
            f"Supplies {vn['part']} for {vn['vehicle']}; lead time {vn['lead_days']} days, SLA {vn['sla_defect_ppm']} PPM.",
        )

    # 5. Incident Compiled Wiki Pages (4 pages)
    inc_docs = [d for d in raw_docs if d["meta"].get("domain") == "incidents"]
    for d in inc_docs:
        ent = d["meta"]["entity"]
        inc_id = d["meta"]["incident"]
        v_link = f"[[vehicle-{ent}]]"
        extra_links = "[[fleet-overview]], [[superseding-advisories]]"
        if "trenchrunner" in inc_id:
            extra_links += ", [[vehicle-nautilus-iv]], [[vendor-kuroshio-precision-ceramics]], [[compliance-imo-subsea-2025]]"
        elif "pelagos" in inc_id:
            extra_links += ", [[protocol-hydropulse-2]], [[vendor-nordic-buoyancy-works]]"
        elif "siren" in inc_id:
            extra_links += ", [[protocol-lumenpipe-400g]], [[vendor-solstice-photonics-lab]]"
        elif "nautilus" in inc_id:
            extra_links += ", [[protocol-abysslink-v3]]"
        body = f"""
## Field Incident Synthesis
{d['body'].split(chr(10), 2)[-1].strip()}

## Connected Wiki Entities
- Primary vehicle: {v_link}
- Related pages: {extra_links}
"""
        save_wiki(
            f"incident-{inc_id}", d["meta"]["title"], "incident", [d["file"]], body,
            f"Field incident on {ent}; linked to superseding 2026 advisories and vendor root-cause.",
        )

    # 6. Cross-Cutting Synthesis Pages (3 pages)
    fleet_sources = [d["file"] for d in by_entity["fleet-overview"]]
    fleet_body = """
**Vespera Maritime Systems** operates four autonomous subsea vehicles compiled from 96 raw engineering sources.

## Authoritative 2026 Fleet Comparison
| Vehicle | Role | 2026 Depth | 2026 Thermal | Endurance | Protocol | Battery | Compliance | Vendor |
|---|---|---|---|---|---|---|---|---|
| [[vehicle-nautilus-iv|Nautilus-IV]] | Deep-trench bathymetry | **5,400 m** | **52 C** | 72 h | [[protocol-abysslink-v3|AbyssLink-v3]] | LFP-Subsea-900 | [[compliance-dnv-auv-class-b|DNV-AUV-Class-B]] | [[vendor-boreal-subsea-forge|Boreal Subsea Forge]] |
| [[vehicle-pelagos-7|Pelagos-7]] | Shelf cable inspection | **2,800 m** | **54 C** | 48 h | [[protocol-hydropulse-2|HydroPulse-2]] | NMC-Marine-650 | [[compliance-icpc-rec-14|ICPC-Rec-14]] | [[vendor-nordic-buoyancy-works|Nordic Buoyancy Works]] |
| [[vehicle-trenchrunner-x|TrenchRunner-X]] | Hadal cable repair | **8,800 m** | **49 C** | 96 h | [[protocol-abysslink-v3|AbyssLink-v3]] | LFP-Subsea-900 | [[compliance-imo-subsea-2025|IMO-Subsea-2025]] | [[vendor-kuroshio-precision-ceramics|Kuroshio Precision Ceramics]] |
| [[vehicle-siren-2|Siren-2]] | Optical relay glider | **1,800 m** | **56 C** | 120 h | [[protocol-lumenpipe-400g|LumenPipe-400G]] | SolidState-Ocean-420 | [[compliance-icpc-rec-14|ICPC-Rec-14]] | [[vendor-solstice-photonics-lab|Solstice Photonics Lab]] |

## Shared Component Cross-References
- **LFP-Subsea-900 Battery Pack:** shared by [[vehicle-nautilus-iv|Nautilus-IV]] and [[vehicle-trenchrunner-x|TrenchRunner-X]].
- **[[protocol-abysslink-v3|AbyssLink-v3]] Protocol (3.6 kbps):** shared by [[vehicle-nautilus-iv|Nautilus-IV]] and [[vehicle-trenchrunner-x|TrenchRunner-X]].
- **[[compliance-icpc-rec-14|ICPC-Rec-14]] Compliance:** shared by [[vehicle-pelagos-7|Pelagos-7]] and [[vehicle-siren-2|Siren-2]].
- **Endurance Ranking:** [[vehicle-siren-2|Siren-2]] (120h) > [[vehicle-trenchrunner-x|TrenchRunner-X]] (96h) > [[vehicle-nautilus-iv|Nautilus-IV]] (72h) > [[vehicle-pelagos-7|Pelagos-7]] (48h).
"""
    save_wiki(
        "fleet-overview", "Vespera Fleet Overview & Cross-Reference Matrix", "synthesis", fleet_sources, fleet_body,
        "Master cross-reference of all 4 AUVs, shared batteries (LFP-Subsea-900), shared protocols (AbyssLink-v3), compliance, and endurance rankings.",
    )

    adv_rows = []
    for v in manifest["vehicles"]:
        if v["old_depth_m"] != v["new_depth_m"]:
            adv_rows.append(f"| [[vehicle-{v['id']}|{v['name']}]] | Dive Depth | {v['old_depth_m']}m | **{v['new_depth_m']}m** | {v['new_depth_date']} | {v['depth_reason']} |")
        adv_rows.append(f"| [[vehicle-{v['id']}|{v['name']}]] | Thermal Ceiling | {v['old_thermal_c']}C | **{v['new_thermal_c']}C** | {v['new_thermal_date']} | {v['thermal_reason']} |")
    for p in manifest["protocols"]:
        adv_rows.append(f"| [[protocol-{p['id']}|{p['name']}]] | Throughput | {p['old_rate']} | **{p['new_rate']}** | {p['new_date']} | {p['reason']} |")

    adv_body = f"""
This compiled ledger reconciles all **10 superseding 2026 engineering bulletins** that override older 2025 raw baseline specifications.

| Entity | Metric | Superseded 2025 | Authoritative 2026 | Effective | Engineering Rationale |
|---|---|---|---|---|---|
{chr(10).join(adv_rows)}

Related: [[fleet-overview]], [[incident-inc_19_trenchrunner]], [[incident-inc_20_pelagos_foam]], [[incident-inc_21_siren_laser]], [[incident-inc_22_nautilus_fec]].
"""
    adv_sources = [d["file"] for d in raw_docs if "superseding" in d["meta"].get("tags", "")]
    save_wiki(
        "superseding-advisories", "2026 Superseding Engineering Advisories Ledger", "synthesis", adv_sources, adv_body,
        "Complete ledger of all 10 reconciled 2026 depth, thermal, and protocol throughput changes superseding 2025 raw baselines.",
    )

    gov_sources = [d["file"] for d in by_entity["knowledge-ops"]]
    gov_body = """
Vespera Engineering Knowledge Management Policy mandates the 3-folder Obsidian LLM Wiki workflow:
1. Immutable `raw/` archival for every field report, spec, and calibration log.
2. Compiled `wiki/` pages with explicit `[[wikilinks]]` and superseding change callouts (see [[superseding-advisories]] and [[fleet-overview]]).
3. Weekly `lint` audits outputting `outputs/lint_report.md` to catch contradictions, orphan raw files, and stale claims.
"""
    save_wiki(
        "knowledge-governance", "Engineering Knowledge Ops & Lint Policy", "governance", gov_sources, gov_body,
        "Defines the immutable raw/, compiled wiki/, and weekly lint governance policy.",
    )

    # 7. Compile wiki/index.md
    index_lines = [
        "---",
        "title: Vespera Maritime Systems — LLM Wiki Master Index",
        f"last_compiled: {COMPILE_DATE}",
        f"compiled_pages: {len(wiki_pages)}",
        f"raw_sources_indexed: {len(raw_docs) - 1}",
        "---",
        "",
        "# Vespera Maritime Systems — Wiki Index",
        "",
        "> **Query Entry Point:** Read this index first (zero vector database required), pick 1–3 relevant `[[pages]]`, and follow their `[[wikilinks]]`.",
        "",
    ]
    for cat in ["synthesis", "vehicle", "protocol", "incident", "compliance", "vendor", "governance"]:
        cat_pages = [p for p in wiki_pages if p["category"] == cat]
        if not cat_pages:
            continue
        index_lines.append(f"## {cat.title()}")
        for p in cat_pages:
            index_lines.append(f"- [[{p['slug']}|{p['title']}]] — {p['summary']}")
        index_lines.append("")

    index_text = "\n".join(index_lines)
    (WIKI_DIR / "index.md").write_text(index_text, encoding="utf-8")

    # 8. Append wiki/log.md
    log_text = f"""# Wiki Operations Log

## [{COMPILE_DATE}] ingest | Initial 96-source compilation
- Mode: `{mode}` (local LLM calls: {llm_calls})
- Raw sources scanned: {len(raw_docs)} (`vault/raw/001_*.md` .. `096_*.md`)
- Compiled wiki pages written: {len(wiki_pages)} + `index.md`
- Contradictions reconciled during compile: 10 (3 depth deratings, 4 thermal ceilings, 3 protocol throughput revisions)
- Deliberate lint test cases preserved: 1 unindexed orphan (`096_orphan_field_memo_arctic_drift.md`) + 1 newer post-compile raw update (`090_*.md` dated `2026-04-12`)
"""
    (WIKI_DIR / "log.md").write_text(log_text, encoding="utf-8")

    compile_ms = (time.perf_counter() - t0) * 1000.0
    stats = {
        "mode": mode,
        "compile_ms": round(compile_ms, 2),
        "raw_docs_total": len(raw_docs),
        "wiki_pages_count": len(wiki_pages),
        "index_chars": len(index_text),
        "index_tokens_est": len(index_text) // 4,
        "total_wiki_chars": sum(p["chars"] for p in wiki_pages) + len(index_text),
        "total_raw_chars": sum(d["chars"] for d in raw_docs),
        "pages": wiki_pages,
    }
    (DATA_DIR / "wiki_compile_stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    return stats


def run_lint() -> dict:
    """Run Karpathy-style LLM Wiki lint pass: contradictions, orphans, broken links, stale pages."""
    raw_docs = {}
    for p in sorted(RAW_DIR.glob("*.md")):
        meta, body = parse_frontmatter(p.read_text(encoding="utf-8"))
        raw_docs[p.name] = {"file": p.name, "meta": meta, "body": body}

    wiki_files = {p.stem: p.read_text(encoding="utf-8") for p in sorted(WIKI_DIR.glob("*.md"))}
    inbound_links: dict[str, set[str]] = defaultdict(set)
    broken_links = []
    stale_pages = []
    reconciled_contradictions = []

    for slug, text in wiki_files.items():
        clean_txt = re.sub(r"`[^`]+`", "", text)
        for target in re.findall(r"\[\[([^\]|]+)", clean_txt):
            if target not in wiki_files:
                broken_links.append({"from": slug, "missing_target": target})
            else:
                inbound_links[target].add(slug)

        for m in re.findall(r"> \[!warning\] Reconciled Superseding Change\n> (.+)", text):
            reconciled_contradictions.append({"wiki_page": slug, "detail": m})

    stats = json.loads((DATA_DIR / "wiki_compile_stats.json").read_text(encoding="utf-8"))
    all_indexed_raw = set()
    for p in stats["pages"]:
        for s in p["sources"]:
            all_indexed_raw.add(s)
            if s in raw_docs:
                rdate = raw_docs[s]["meta"].get("date", "2025-01-01")
                if rdate > COMPILE_DATE and not any(st["newer_raw_source"] == s for st in stale_pages):
                    stale_pages.append({
                        "wiki_page": p["slug"],
                        "last_compiled": COMPILE_DATE,
                        "newer_raw_source": s,
                        "raw_date": rdate,
                        "recommendation": f"Re-ingest raw/{s} into wiki/{p['slug']}.md",
                    })

    orphan_raw = []
    for fname, info in sorted(raw_docs.items()):
        if fname not in all_indexed_raw:
            orphan_raw.append({
                "raw_file": fname,
                "title": info["meta"].get("title", fname),
                "date": info["meta"].get("date", ""),
                "recommendation": f"Run ingest on raw/{fname} and link from wiki/index.md",
            })

    orphan_wiki = [
        slug for slug in sorted(wiki_files)
        if slug not in ("index", "log") and len(inbound_links[slug]) == 0
    ]

    report = {
        "lint_date": "2026-04-15",
        "raw_sources_checked": len(raw_docs),
        "wiki_pages_checked": len(wiki_files) - 2,
        "reconciled_contradictions_count": len(reconciled_contradictions),
        "reconciled_contradictions": reconciled_contradictions,
        "orphan_raw_sources_count": len(orphan_raw),
        "orphan_raw_sources": orphan_raw,
        "orphan_wiki_pages_count": len(orphan_wiki),
        "orphan_wiki_pages": orphan_wiki,
        "broken_wikilinks_count": len(broken_links),
        "broken_wikilinks": broken_links,
        "stale_pages_count": len(stale_pages),
        "stale_pages": stale_pages,
    }

    (DATA_DIR / "lint_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    md = [
        "# LLM Wiki Lint Report (2026-04-15)",
        "",
        f"- **Raw sources audited:** {report['raw_sources_checked']}",
        f"- **Compiled wiki pages audited:** {report['wiki_pages_checked']}",
        f"- **Contradictions detected & reconciled:** {report['reconciled_contradictions_count']}",
        f"- **Unindexed orphan raw files:** {report['orphan_raw_sources_count']}",
        f"- **Stale wiki pages (newer raw source):** {report['stale_pages_count']}",
        f"- **Broken `[[wikilinks]]`:** {report['broken_wikilinks_count']}",
        "",
        "## Action Items Flagged by Lint",
    ]
    for o in orphan_raw:
        md.append(f"- **[ORPHAN RAW]** `{o['raw_file']}` ({o['date']}): {o['title']} -> {o['recommendation']}")
    for s in stale_pages:
        md.append(f"- **[STALE PAGE]** `wiki/{s['wiki_page']}.md` (compiled {s['last_compiled']}) is older than `raw/{s['newer_raw_source']}` ({s['raw_date']})")
    md.append("\n## Reconciled Contradictions (Superseded 2025 vs 2026)")
    for c in reconciled_contradictions:
        md.append(f"- `[[{c['wiki_page']}]]`: {c['detail']}")

    (OUT_DIR / "lint_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return report


def query_wiki(question: str, max_pages: int = 3) -> dict:
    """Query the compiled LLM Wiki by reading index.md + traversing [[wikilinks]] (no vector DB)."""
    t0 = time.perf_counter()
    index_text = (WIKI_DIR / "index.md").read_text(encoding="utf-8")
    q_tokens = set(re.findall(r"[a-z0-9\-]+", question.lower()))
    stop = {"what", "is", "the", "are", "for", "and", "of", "to", "in", "on", "which", "how", "does", "current", "latest", "with", "both", "all", "after", "why", "who", "did", "when"}
    q_terms = {t for t in q_tokens if len(t) > 1 and t not in stop}

    candidates = []
    for line in index_text.splitlines():
        m = re.match(r"^- \[\[([^\]|]+)\|([^\]]+)\]\] — (.+)$", line.strip())
        if not m:
            continue
        slug, title, summary = m.group(1), m.group(2), m.group(3)
        hay = (slug + " " + title + " " + summary).lower()
        score = 0.0
        for t in q_terms:
            if t in slug:
                score += 4.0
            elif t in hay:
                score += 1.5
        if any(w in q_terms for w in ("shared", "compare", "endurance", "fleet", "vehicles", "ranking", "all")):
            if slug == "fleet-overview":
                score += 5.0
        if any(w in q_terms for w in ("superseded", "changed", "revised", "derated", "contradiction", "2025", "2026", "advisory", "bulletin", "ceiling", "depth", "thermal", "throughput")):
            if slug == "superseding-advisories":
                score += 4.5
        candidates.append((score, slug, title))

    candidates.sort(key=lambda x: x[0], reverse=True)
    selected_slugs = [c[1] for c in candidates[:max_pages] if c[0] > 0]
    if not selected_slugs:
        selected_slugs = ["fleet-overview"]

    pages_loaded = {}
    for slug in selected_slugs:
        p = WIKI_DIR / f"{slug}.md"
        if p.exists():
            pages_loaded[slug] = p.read_text(encoding="utf-8")

    extra_slugs = []
    for slug, txt in list(pages_loaded.items()):
        for link in re.findall(r"\[\[([^\]|]+)", txt):
            if link not in pages_loaded and link not in extra_slugs:
                if any(t in link for t in q_terms):
                    extra_slugs.append(link)
    for slug in extra_slugs[:2]:
        p = WIKI_DIR / f"{slug}.md"
        if p.exists():
            pages_loaded[slug] = p.read_text(encoding="utf-8")

    combined_context = "\n\n---\n\n".join(pages_loaded.values())
    latency_ms = (time.perf_counter() - t0) * 1000.0
    tokens_in = (len(index_text) + len(combined_context)) // 4
    return {
        "question": question,
        "selected_pages": list(pages_loaded.keys()),
        "context": combined_context,
        "latency_ms": round(latency_ms, 3),
        "input_tokens_est": tokens_in,
        "index_tokens_est": len(index_text) // 4,
    }


def main():
    parser = argparse.ArgumentParser(description="Compile and lint the Vespera Maritime LLM Wiki")
    parser.add_argument("--mode", choices=["local", "llm"], default="local")
    parser.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", "http://localhost:8998/v1"))
    parser.add_argument("--model", default=os.environ.get("OPENAI_MODEL", "Qwen3.6-35B-A3B-4bit"))
    args = parser.parse_args()

    stats = ingest_compile(mode=args.mode, base_url=args.base_url, model=args.model)
    lint = run_lint()
    print(f"Compiled {stats['wiki_pages_count']} wiki pages from {stats['raw_docs_total']} raw docs in {stats['compile_ms']:.1f} ms")
    print(f"index.md size: {stats['index_chars']} chars (~{stats['index_tokens_est']} tokens)")
    print(f"Lint: {lint['reconciled_contradictions_count']} contradictions reconciled, {lint['orphan_raw_sources_count']} orphan raw, {lint['stale_pages_count']} stale page, {lint['broken_wikilinks_count']} broken links")


if __name__ == "__main__":
    main()
