# Lesson 105: Multimodal Data Infrastructure for Enterprise AI (Hands-On)

> **Video:** [Watch Lesson 105 on YouTube](https://youtu.be/ecp8CVK4H_E)

**Combining PDFs, Field Inspection Images, Sensor Tables & Structured ERP SQL Records on 100% Local CPU**

Real enterprise investigations never live in a single modality: a single industrial inspection or warranty claim spans a **multi-page PDF report**, **field inspection images**, **CSV/Parquet sensor measurement tables**, and **structured ERP SQL records**. Text-only RAG misses visual defects, scrambles multi-column PDF tables, and cannot join unstructured findings with SQL records — whereas **Unified Multimodal Data Infrastructure** fuses all 4 modalities with full artifact-level provenance.

This lesson implements a **100% local CPU Unified Multimodal Enterprise Data Lakehouse & Cross-Modal Query Engine** in Python, DuckDB, `pdfplumber`, `Pillow`, `RapidOCR`, and FastAPI for **Northcrest Industrial Inspection & Energy Services** across **40 complete multimodal cases**.

![Architecture Diagram](diagrams/architecture.png)

## What You Build

- **40 Complete 4-Modality Enterprise Cases** (`src/multimodal_lakehouse.py` — 18.88s full generation, extraction & DuckDB build):
  - **40 Multi-Page PDF Reports** (`reportlab` + `pdfplumber`): Page-1 executive narrative & metadata + Page-2 structured 5-row component tolerance table (**800 numeric/status cells** total, including realistic wrapped 2-line component labels)
  - **40 Field Inspection Images** (`Pillow` 1280x720 + local CV + `RapidOCR`): Industrial thermal/optical inspection plates with color-coded visual defect bounding boxes (`CRITICAL_HOTSPOT`, `CRITICAL_CRACK`, `THERMAL_DRIFT`, `SURFACE_CORROSION`, `NOMINAL_PASS`) and stamped serial plates (`SN NC-TRB-4001`, etc.)
  - **40 Sensor Measurement Tables** (`CSV` + `Parquet`): **960 hourly telemetry readings** scanned directly by DuckDB (`read_parquet(..., filename=true)`) with vibration, temperature, pressure, and threshold breach flags
  - **1,200 Structured ERP SQL Records** (`DuckDB`): 40 vendors (`erp_vendors`), 160 assets (`erp_assets`), 600 work orders (`erp_work_orders`), and 400 warranty claims (`erp_warranty_claims`)
- **Canonical Entity Linking & Unified Cross-Modal Index**: Joins all 4 modalities via `(case_id, asset_id, serial_number, vendor_id)` into `cross_modal_case_index` with exact 4-modality provenance pointers (`PDF#page,row`, `IMG#bbox,tag`, `CSV#row`, `SQL primary key`).
- **3-Experiment Local CPU Benchmark** (`src/benchmark.py`)
- **Interactive FastAPI Multimodal Enterprise Data Workbench** (`src/app.py` on port `8607`)

## Local CPU Benchmark Results

### Experiment 1: 30 Cross-Modal Enterprise Questions (PDF + Image + Telemetry + ERP SQL)

| System | Cross-Modal Answer Accuracy | Modality Coverage | Missing-Evidence / Hallucination Rate |
|---|---:|---:|---:|
| Text-Only PDF RAG (`BM25` over PDF chunks) | 0.0% (0/30) | 30.6% | 100.0% |
| SQL-Only Structured ERP (`erp_*` tables) | 0.0% (0/30) | 30.6% | 100.0% |
| **Unified 4-Modality Linked Index (DuckDB)** | **100.0% (30/30)** | **100.0%** | **0.0%** |

![Experiment 1 Chart](charts/exp1_cross_modal_retrieval.png)

### Experiment 2: Naive Flat Text Dump vs Modality-Aware Extraction (40 Cases)

| Extraction Pipeline | PDF Numeric Table Cell Accuracy | Image Defect & Serial-Plate Recall | Cross-Modal Entity Link Rate |
|---|---:|---:|---:|
| Naive Flat Text Dump (`pypdf` only) | 40.0% (320/800) | 0.0% (0/80) | 50.0% (80/160) |
| **Layout-Aware PDF (`pdfplumber`) + CV/RapidOCR** | **100.0% (800/800)** | **100.0% (80/80)** | **100.0% (160/160)** |

![Experiment 2 Chart](charts/exp2_extraction_pipeline.png)

### Experiment 3: Artifact-Level Provenance & DuckDB Query Latency

| Metric | Measured Local CPU Result |
|---|---:|
| Unified Indexed Cross-Modal View (`p50` / `p95`) | **0.94 ms** / **1.41 ms** |
| Live 4-Table DuckDB Join (`p50` / `p95`) | **2.67 ms** / **3.39 ms** |
| Verified 4-Modality Source Citations (`PDF` + `IMG` + `CSV` + `SQL`) | **100.0% (30/30)** |

![Experiment 3 Chart](charts/exp3_provenance_latency.png)

## Interactive FastAPI Multimodal Workbench (Port 8607)

Inspect all 4 modalities side-by-side and compare Text-Only PDF RAG vs SQL-Only ERP vs Unified 4-Modality Linked Index live:

![Workbench Case Viewer](screenshots/workbench_case001.png)

![Workbench Cross-Modal Query Runner](screenshots/workbench_query_runner.png)

## Quickstart (100% Local CPU)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 1. Generate 40 PDFs, 40 inspection images, 40 CSV/Parquet tables + 1,200 ERP SQL records & run extractors
python src/multimodal_lakehouse.py

# 2. Run the 3-experiment local CPU benchmark & regenerate charts
python src/benchmark.py

# 3. Launch the interactive FastAPI Multimodal Workbench on http://127.0.0.1:8607
python src/app.py
```

## Repository Contents

- `src/multimodal_lakehouse.py` — Synthetic Northcrest 4-modality generator, `pdfplumber` + local CV + `RapidOCR` extractors, canonical entity linker, and DuckDB lakehouse builder
- `src/benchmark.py` — 3-experiment benchmark runner and matplotlib chart/diagram generator
- `src/app.py` — FastAPI Multimodal Enterprise Data Workbench (port `8607`)
- `data/benchmark_results.json` — Measured local CPU benchmark JSON output
- `charts/` — Publication-grade benchmark charts (`exp1`, `exp2`, `exp3`)
- `diagrams/architecture.png` — End-to-end multimodal lakehouse architecture diagram
- `screenshots/` — FastAPI Workbench screenshots (`workbench_case001.png`, `workbench_query_runner.png`)
- `requirements.txt` — Python dependencies
