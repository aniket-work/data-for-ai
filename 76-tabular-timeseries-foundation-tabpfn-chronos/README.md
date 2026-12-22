# Lesson 76 · Tabular & Time-Series Foundation Models: TabPFN vs XGBoost & Chronos (Hands-On)

**Watch the video:** [Tabular & Time-Series Foundation Models: TabPFN vs XGBoost & Chronos (Hands-On)](https://youtu.be/ZbqzNi3V5zU)

![Lesson 76 Thumbnail](thumbnail.jpg)

> **Predict without training — tested honestly on local CPU with zero paid API keys.**
>
> Can a tabular foundation model really beat tuned XGBoost on your spreadsheet in a single forward pass? And how do zero-shot time-series foundation models (**Chronos-Bolt**) compare against reframing time series as tables (**TabPFN-TS**) on unseen horizons?

---

## Architecture

![Benchmark Architecture](architecture.png)

---

## Part A · Candid Tabular Benchmark (Local CPU)

We benchmark ungated **TabPFN v2** (`ModelVersion.V2`, zero hyperparameter tuning) against **XGBoost (Default)**, **XGBoost (Tuned GridSearchCV)**, and **Random Forest** across three public UCI datasets plus a realistic cold-chain logistics domain (**Harborline ColdChain**):

| Dataset | Rows × Cols | TabPFN v2 ROC-AUC | XGBoost Default AUC | XGBoost Tuned AUC | Random Forest AUC | TabPFN Fold (s) | XGBoost Default Fold (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Wine (Public) | 178 × 13 | **1.0000** | 0.9979 | 0.9973 | 0.9988 | 1.31s | **0.07s** |
| Breast Cancer (Public) | 569 × 30 | **0.9968** | 0.9931 | 0.9938 | 0.9896 | 3.81s | **0.08s** |
| Harborline Spoilage | 1,200 × 12 | **0.9662** | 0.9506 | 0.9484 | 0.9544 | 5.15s | **0.06s** |
| Digits (Public) | 1,797 × 64 | **0.9997** | 0.9989 | 0.9991 | 0.9995 | 14.19s | **0.19s** |

### 20,000-Row Scaling Stress Test (Where XGBoost Wins)

| Model | Train Rows Used | Test Scored | ROC-AUC | Fit Time | Predict / 1,000 Rows |
|---|---:|---:|---:|---:|---:|
| **XGBoost (Full)** | 16,000 | 4,000 | **0.9855** | 0.237s | **0.94 ms** |
| TabPFN v2 (CPU Subsample) | 1,500 | 1,000 | 0.9838 | 0.143s | 4,897.0 ms |

---

## Part B · Zero-Shot Time-Series Forecasting (24-Step Unseen Horizon)

| Series | Model | MAE | RMSE | sMAPE | CPU Latency | 80% PI Coverage |
|---|---|---:|---:|---:|---:|---:|
| Airline Passengers (Public) | **Chronos-Bolt-Tiny (Zero-Shot)** | **36.897** | **48.090** | **7.84%** | **0.303s** | 75.0% |
| Airline Passengers (Public) | TabPFN-TS (Tabular Reframe) | 52.112 | 55.289 | 12.28% | 5.817s | — |
| Airline Passengers (Public) | XGBoost (Calendar/Fourier) | 70.043 | 77.429 | 16.58% | 0.084s | — |
| Mauna Loa CO2 (Public) | **TabPFN-TS (Tabular Reframe)** | **0.366** | **0.445** | **0.10%** | 5.279s | — |
| Mauna Loa CO2 (Public) | Chronos-Bolt-Tiny (Zero-Shot) | 0.640 | 0.685 | 0.17% | **0.604s** | 95.8% |
| Harborline Depot Pallets | **TabPFN-TS (Tabular Reframe)** | **20.107** | **22.895** | **2.63%** | 3.149s | — |
| Harborline Depot Pallets | Chronos-Bolt-Tiny (Zero-Shot) | 36.674 | 42.528 | 4.91% | **0.426s** | 100.0% |
| Harborline Depot Pallets | XGBoost (Calendar/Fourier) | 44.966 | 50.259 | 6.03% | 0.073s | — |

---

## Quick Start (Runs Locally on CPU, Zero Cloud Tokens)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Run Part A: TabPFN v2 vs XGBoost & Random Forest + 20k scaling test
HF_HUB_DISABLE_XET=1 TABPFN_ALLOW_CPU_LARGE_DATASET=1 python src/benchmark_tabular.py

# 2. Run Part B: Chronos-Bolt-Tiny vs TabPFN-TS vs XGBoost vs Seasonal Naive
HF_HUB_DISABLE_XET=1 python src/benchmark_timeseries.py

# 3. Launch the interactive Harborline ColdChain Benchmark Workbench
uvicorn app:app --app-dir src --port 8576
```
