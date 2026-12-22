# Lesson 78 — Build & Share AI Data Apps Fast: marimo vs Streamlit vs Gradio (Hands-On)

**Watch the video:** [Build & Share AI Data Apps Fast: marimo vs Streamlit vs Gradio (Hands-On)](https://youtu.be/5iNv9oW7zIw)

> **Practical Question:** *"How do I actually show my AI data project to people without asking them to run Python notebooks?"*

At the fictional **Solstice ColdChain**, data scientists trained a local `scikit-learn` `GradientBoostingClassifier` on **1,200 vaccine & biologics shipments** to predict cold-chain spoilage risk (temperature excursion, humidity, door-open minutes, transit hours, compressor vibration, ambient temp).

In this folder, we build the **exact same interactive AI data app** across **marimo**, **Streamlit**, and **Gradio** — 100% locally on CPU with **zero paid API keys** — and benchmark every trade-off side by side.

![Lesson 78 Architecture](architecture.png)

## 📊 Measured Local CPU Benchmarks

| Metric | marimo (`8578`) | Streamlit (`8579`) | Gradio (`8580`) |
| --- | --- | --- | --- |
| **Cold-Start to HTTP 200** | **1.06 s** | **0.81 s** (fastest) | 3.21 s |
| **App Code Size (Non-Blank LOC)** | 133 LOC | **112 LOC** (shortest) | 127 LOC |
| **Execution Model** | Reactive DAG (1 of 5 cells reruns on predictor tweak) | Top-to-bottom script rerun + `@st.cache_data` / `@st.cache_resource` | Event-driven `gr.Blocks` callbacks |
| **Notebook → App Migration Steps** | **0** (same `.py` runs via `python`, `marimo edit`, `marimo run`) | 1 (rewrite notebook into script) | 1 (wrap inference fn in `gr.Blocks`) |
| **Git Diff for 1-Line Threshold Edit** | **2 lines** (`.py`) vs **20 lines** (`.ipynb`) — **10× cleaner** | Clean `.py` | Clean `.py` |
| **Auto-Generated REST API** | No | No | **Yes** (`/gradio_api/info` in **9.9 ms**, 3 endpoints incl. `/predict_spoilage`) |
| **Hugging Face Spaces Ready** | Manual Docker/SDK | Supported | **Main SDK** (3-file `apps/hf_space/` bundle ready) |

![Local Benchmark Chart](outputs/chart_benchmarks.png)

## 🗂️ Folder Structure

```text
78-data-apps-marimo-streamlit-gradio/
├── src/
│   ├── core_model.py              # Shared 1,200-shipment generator + scikit-learn GradientBoosting model (ROC-AUC 0.787)
│   └── benchmark_apps.py          # Reproducible local cold-start, LOC, REST API & Jupyter Git-diff benchmark
├── apps/
│   ├── marimo_app/
│   │   ├── coldchain_marimo.py    # Pure Python reactive notebook -> script -> web app (zero migration)
│   │   └── coldchain_jupyter.ipynb # Equivalent .ipynb used for the 1-line threshold Git-diff comparison
│   ├── streamlit_app/
│   │   └── app.py                 # Executive KPI dashboard with sidebar, multi-tabs & caching
│   ├── gradio_app/
│   │   └── app.py                 # gr.Blocks AI model playground + auto-generated REST API
│   └── hf_space/
│       ├── README.md              # Hugging Face Spaces YAML frontmatter (sdk: gradio)
│       ├── app.py                 # Self-contained Gradio app ready to push to HF Spaces
│       └── requirements.txt       # Minimal Python dependencies
├── data/
│   └── model_metrics.json         # Deterministic model evaluation metrics
├── outputs/
│   ├── benchmark_results.json     # Measured local benchmark JSON
│   ├── chart_benchmarks.png       # Cold-start, LOC & Git-diff chart
│   ├── shot_marimo.png            # Live marimo app screenshot (port 8578)
│   ├── shot_streamlit.png         # Live Streamlit dashboard screenshot (port 8579)
│   └── shot_gradio.png            # Live Gradio playground screenshot (port 8580)
├── architecture.png               # System & framework comparison diagram
└── requirements.txt               # Local CPU dependencies
```

## 🚀 Run Locally (100% CPU, Zero Paid API Keys)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Generate dataset & train shared scikit-learn model
python src/core_model.py

# 2. Run marimo in all 3 modes (same .py file, zero migration!)
python apps/marimo_app/coldchain_marimo.py          # plain Python script
marimo edit apps/marimo_app/coldchain_marimo.py     # reactive notebook
marimo run apps/marimo_app/coldchain_marimo.py --port 8578  # shareable web app

# 3. Run Streamlit executive dashboard
streamlit run apps/streamlit_app/app.py --server.port 8579

# 4. Run Gradio AI playground + auto-generated REST API
python apps/gradio_app/app.py  # serves UI + /gradio_api/info on port 8580
```

## ☁️ Deploy AI App on Hugging Face Spaces

Copy the 3 files inside `apps/hf_space/` (`README.md`, `app.py`, `requirements.txt`) into a new Hugging Face Space (SDK: Gradio) and run `git push`. Hugging Face builds and hosts your interactive AI playground automatically in under 2 minutes.

## 🧭 Candid Decision Guide

- **Choose marimo** when your work starts in notebooks, you want clean Git diffs and zero stale hidden state, and you want **zero migration** from notebook to shareable app.
- **Choose Streamlit** when stakeholders want executive **data dashboards**, KPI scorecards, sidebar filters, and multi-tab business reporting.
- **Choose Gradio** when you are sharing an **AI model playground**, want an **auto-generated REST API**, or want to deploy in minutes on **Hugging Face Spaces**.
