# Lesson 92 · Finding and License-Checking Open Datasets for AI

> **Video:** [Watch Lesson 92 on YouTube](https://youtu.be/ftxmT1w81Ds)

> **Core takeaway:** Hugging Face (980,000+ datasets) and Kaggle are great discovery hubs, **not** legal clearinghouses — they carry no license clearance. And raw web archives like **Common Crawl** (March 2026 snapshot: ~1.97 billion pages) mix public domain content with copyrighted material and unfiltered opt-outs. Always audit **SPDX licenses**, **OSI tiers**, and **upstream provenance** before you train or index.

---

## What You Will Build & Measure (100% Local CPU)

For the fictional **CopperFolio Labs**, we build a runnable **Open Dataset License & Provenance Auditor + Data-BOM Generator** (`src/license_auditor.py`) and evaluate **60 realistic candidate dataset cards** across:
- **Public Domain (OSI):** Project Gutenberg, USPTO patents, Free Law Project court opinions, US Census, NOAA, SEC EDGAR (`Public-Domain`, `CC0-1.0`)
- **Open Permissive (OSI):** Common Pile, Common Corpus, MIT, Apache-2.0, BSD-3-Clause, CC-BY-4.0
- **Open ShareAlike / Copyleft:** Wikipedia (`CC-BY-SA-4.0`), Stack Exchange (`CC-BY-SA-4.0`), OpenStreetMap (`ODbL-1.0`), GPL-3.0
- **Restricted / Non-Commercial:** `CC-BY-NC-4.0`, `CC-BY-NC-SA-4.0`, `Custom-Research-Only`
- **Missing / Unknown License:** `Unknown`, `Other`, `NOASSERTION` (*no license = All Rights Reserved*)
- **16 License-Laundered Traps:** Top-level hub tag claims `MIT`, `Apache-2.0`, or `CC-BY-4.0`, while upstream provenance or README snippets reveal hidden `CC-BY-NC`, `CC-BY-SA` / `GPL-3.0`, Proprietary API synthetic-output ToS bans, or unfiltered March 2026 web crawls.

---

## Local CPU Benchmark Results

### Experiment 1 · Naive Hub-Tag Filter vs Automated SPDX + Provenance Auditor (60 Datasets, Commercial Pretraining)

| Method | Approved for Commercial Training | Traps Slipped Through | Contamination Rate | Violation Catch Rate | Laundered Traps Caught | Full 60-Card Scan Time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Naive Hub-Tag Filter Only** | 36 | **16** | **44.44%** | 60.0% (24/40) | 0 / 16 | — |
| **Automated SPDX + Provenance Auditor** | 20 | **0** | **0.00%** | **100.0% (40/40)** | **16 / 16** | **1.06 ms** |

![Experiment 1: Hub Tag vs Provenance Auditor](charts/exp1_hub_vs_auditor.png)

### Experiment 2 · Use-Case Policy Matrix (Same 60 Datasets Across 3 Policies)

| Target Policy Profile | PASS | REVIEW | BLOCK | Cleared Volume |
| --- | ---: | ---: | ---: | ---: |
| **Commercial Pretraining / Fine-Tuning** | 20 | 0 | 40 | 543.4 GB |
| **Commercial RAG / Retrieval Index** | 20 | 12 *(ShareAlike w/ citations)* | 28 | 543.4 GB |
| **Non-Commercial Research / Portfolio** | 46 | 6 *(API ToS + raw web crawl)* | 8 *(Missing/Unknown)* | 846.1 GB |

![Experiment 2: Use-Case Policy Matrix](charts/exp2_policy_matrix.png)

### Experiment 3 · OSI Tier Distribution & Automated Data-BOM CI Gate

| Pull Request Manifest | Policy | Datasets | PASS | BLOCK | CI Gate Verdict |
| --- | --- | ---: | ---: | ---: | --- |
| `data/manifest_clean.yaml` | `commercial_pretraining` | 8 | 8 | 0 | **PASS_BUILD** |
| `data/manifest_contaminated.yaml` (PR #412) | `commercial_pretraining` | 8 | 4 | 4 | **BLOCK_BUILD** |

![Experiment 3: OSI Tiers and CI Gate](charts/exp3_osi_tiers_and_ci.png)

---

## Interactive FastAPI Auditor UI (Port 8594)

Inspect all 60 audited datasets, switch policies live, filter the 16 license-laundered traps, and trace exact upstream provenance chains:

![FastAPI License-Laundering Trap Inspector](screenshots/ui_traps_inspector.png)

![FastAPI Commercial RAG Policy Mode](screenshots/ui_policy_rag.png)

---

## Quickstart (Run Locally on CPU)

```bash
cd 92-finding-and-license-checking-open-datasets
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 1. Regenerate all 60 dataset cards & CI manifests
python src/generate_catalog.py

# 2. Run all 3 benchmarks + generate data/data_bom.json & data/DATA_BOM.md
python src/run_benchmarks.py

# 3. Regenerate benchmark charts
python src/make_charts.py

# 4. Launch the interactive FastAPI Auditor UI on port 8594
cd src && uvicorn app:app --host 127.0.0.1 --port 8594
```

---

## Folder Layout

| Path | Description |
| --- | --- |
| `src/generate_catalog.py` | Generates 60 deterministic YAML dataset cards + 2 CI PR manifests |
| `src/license_auditor.py` | SPDX normalizer, OSI tier mapper, provenance DAG walker, snippet scanner, Data-BOM & CI gate |
| `src/run_benchmarks.py` | Runs Experiments 1-3 and saves `data/benchmark_results.json` |
| `src/make_charts.py` | Generates the 3 dark-theme PNG benchmark charts |
| `src/app.py` | Interactive FastAPI Open Dataset License & Provenance Auditor (port 8594) |
| `data/DATA_BOM.md` | Generated Markdown Data Bill of Materials for all 60 datasets |
| `data/data_bom.json` | Machine-readable JSON Data-BOM |
