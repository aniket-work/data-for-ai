# Lesson 75 — Turn Messy Text into Structured Data with LLMs (LangExtract vs Pydantic AI)

**Watch the video:** [Messy Text to Structured Data with LLMs: LangExtract vs Pydantic AI (Hands-On)](https://youtu.be/GsJwPngzBx4)

![Thumbnail](thumbnail.jpg)

A 100% local, zero-cloud-key hands-on project for the fictional **Northstar MedSupply** comparing two complementary Python structured-extraction libraries:

- **LangExtract**: extracts verbatim entities from long, messy documents with **exact character-offset source grounding** (`char_interval`), exports **JSONL**, and generates an **interactive HTML review page** (`lx.visualize()`) with inline highlights.
- **Pydantic AI**: enforces strict **Pydantic v2** schemas (`output_type`), ISO-8601 dates, regex patterns, cross-field math checks, and **automatic validation retries** (`RetryPromptPart`).

## Architecture

![Architecture](architecture.png)

## Measured Local Benchmark (Northstar MedSupply Corpus)

| Approach | Corpus / Scope | Key Metric | Artifacts | Local Runtime |
|---|---|---|---|---|
| **LangExtract** | 2-page PDF supplier contract + procurement email thread + clinical field notes | **45 / 45 (100.0%)** exact character-offset grounded spans | `outputs/extractions.jsonl`, `outputs/langextract_review.html` | **11.1 ms** |
| **Pydantic AI** | 5 structured PO & clinical inspection records (4 realistic Pass 1 schema bugs) | **20.0% → 100.0%** schema validity via **4 automatic retries** | `outputs/pydantic_validated.json`, `outputs/pydantic_orders.csv` | **79.6 ms** |

## Quickstart (Runs Locally, Zero Paid API Keys)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 1. Generate the PDF supplier contract, email thread, and clinical field notes
python src/generate_corpus.py

# 2. Run both LangExtract and Pydantic AI pipelines + side-by-side benchmark
python src/benchmark_compare.py

# 3. Launch the interactive local workbench (http://127.0.0.1:8575)
uvicorn src.workbench_app:app --host 127.0.0.1 --port 8575
```

Optional live LLM mode: set `LANGEXTRACT_API_KEY` (or point `LANGEXTRACT_MODEL` at a local Ollama model) and pass `use_live_llm=True` in `src/langextract_pipeline.py`.

## Practical Decision Rule

- **Use LangExtract** for long, messy, unstructured documents (multi-page PDFs, legal contracts, clinical notes) where human reviewers need exact character-offset source grounding and an interactive HTML review page.
- **Use Pydantic AI** for shorter, predictable inputs (emails, intake forms, API payloads) where you must guarantee hard Pydantic v2 types, cross-field math, and automatic validation retries before loading SQL/CSV tables.
- **Use Both (Hybrid)** on high-stakes regulated ETL: extract grounded evidence spans with LangExtract first, then feed those spans into Pydantic AI to emit strict warehouse rows.
