# Lesson 58 · Building an AI-Ready Lakehouse: From Raw Parquet Files to AI-Accessible Business Data

> **Video:** https://youtu.be/sK-Tj37fCXs

Hands-on project for the Data for AI lesson. Cindercrest Grid Storage is a fictional battery storage operator; all data is synthetic.

An AI agent that reads raw Parquet files in a data lake can run a perfectly valid query and still return a badly wrong business number. This project builds an AI-ready lakehouse in layers: raw Bronze Parquet drops, a curated Silver layer written to both Delta Lake and Apache Iceberg, and a Gold serving layer with a data catalog and column-level lineage. An agent serving demo then discovers datasets through the catalog, checks quality gates and lineage, refuses raw and quarantined tables, and answers with provenance.

## Honest notes

- The agent's plan in `agent_serving_demo.py` is a fixed, deterministic sequence. No language model runs, so every run gives the same output.
- Small synthetic data on one machine, with single-node Delta Lake and Iceberg.
- The lineage is declared in the pipeline, not captured automatically.

## Run it

```bash
pip install -r requirements.txt
python make_bronze.py                 # Bronze: three raw Parquet drops with lake hazards
python lakehouse_demo.py bronze       # the drops, schemas and hazards
python lakehouse_demo.py raw          # the agent reads raw Bronze: $1,476,077.87
python lakehouse_demo.py contract     # the Silver schema contract
python build_silver.py                # Silver in plain Parquet, Delta Lake and Iceberg, plus Quarantine
python lakehouse_demo.py silver
python lakehouse_demo.py quarantine   # 199 rows with reasons
python lakehouse_demo.py formats      # Parquet vs Delta Lake vs Iceberg on disk
python lakehouse_demo.py delta        # the real Delta Lake _delta_log JSON
python lakehouse_demo.py iceberg      # the real Iceberg metadata.json, snapshot and manifests
python lakehouse_demo.py parity       # identical Silver results from all three formats
python build_gold.py                  # Gold serving tables, data catalog, column-level lineage
python lakehouse_demo.py gold
python lakehouse_demo.py catalog
python lakehouse_demo.py lineage
python agent_serving_demo.py discover
python agent_serving_demo.py refuse
python agent_serving_demo.py ask      # Gold answer with provenance: $987,624.65
python agent_serving_demo.py region
python lakehouse_demo.py compare
python verify.py                      # rebuilds everything and runs 64 checks
```

## Results (November 2026)

| Item | Value |
|---|---|
| Bronze rows (3 drops) | 677 (183 duplicate rows) |
| Silver curated rows | 478 |
| Quarantine rows | 199 (183 duplicates, 16 invalid) |
| Raw Bronze answer, dispatch revenue | $1,476,077.87 |
| Gold settled dispatch revenue | $987,624.65 |
| Raw answer over Gold | $488,453.22 (49.5%) |
| Gold by region | North $493,454.44, South $248,511.99, West $245,658.22 |

## Files

- `make_bronze.py`: writes the Bronze drops (`bronze/`) and `bronze/sites.parquet`
- `contracts/silver_dispatch_events.json`: the Silver schema contract
- `build_silver.py`: curation, deduplication, quarantine, Delta Lake and Iceberg writes
- `build_gold.py`: Gold tables, `catalog/data_catalog.json`, `catalog/lineage.json`
- `lakehouse_demo.py`: demo commands
- `agent_serving_demo.py`: governed agent serving demo
- `verify.py`: 64 checks

Generated folders `silver/`, `gold/` and `catalog/` are rebuilt by the scripts and are not stored in the repository.
