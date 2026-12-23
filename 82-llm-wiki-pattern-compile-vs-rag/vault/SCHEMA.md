# SCHEMA.md — Vespera Maritime Systems LLM Wiki Operating Manual

This Obsidian vault implements the **3-folder LLM Wiki pattern** (compile knowledge once, maintain via ingest + lint, query without a vector database).

## Folder Contract
1. `raw/` — **Immutable source articles** (specs, engineering bulletins, incidents, calibration logs). The LLM never edits `raw/`.
2. `wiki/` — **LLM-compiled interlinked markdown pages** (`index.md`, `log.md`, and entity/concept pages linked with `[[wikilinks]]`).
3. `outputs/` — **Filed query answers and lint reports** (`lint_report.md`, saved synthesis memos).

## Three Core Operations
- **Ingest:** Read new `raw/` articles, update impacted entity/concept pages in `wiki/`, reconcile superseding advisories (marking older 2025 specs as superseded), refresh `wiki/index.md`, and append an entry to `wiki/log.md`.
- **Query:** Read `wiki/index.md` first, select 1 to 3 relevant compiled wiki pages, follow `[[wikilinks]]` for multi-hop context, synthesize an answer with citations, and optionally save high-value answers to `outputs/`.
- **Lint:** Audit `wiki/` against `raw/` to flag: (1) contradictory numeric specs across sources, (2) unindexed orphan `raw/` notes, (3) broken `[[wikilinks]]`, and (4) stale compiled pages whose `raw/` sources are newer than `last_compiled`.
