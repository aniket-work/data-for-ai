# Lesson 84 — Semantic & Prompt Caching: Cutting LLM Cost Safely (Hands-On)

Can caching really cut your LLM API bill by **up to 90%**—or is that a best-case vendor claim?

This lesson runs a **100% local CPU traffic-replay benchmark** across **900 realistic queries** for a fictional B2B logistics SaaS (**Meridian Parcel Systems**) using `BAAI/bge-small-en-v1.5` (`29.5 ms` measured local CPU embedding latency) to compare **Prompt Caching (KV prefix reuse)**, **Semantic Caching (embedding-indexed response reuse)**, and a **Layered Hybrid Architecture** across **3 real-world traffic profiles**.

---

## Key Benchmark Results (900 Queries · 3 Traffic Profiles)

Token pricing model: uncached input `$3.00/1M`, warm prompt-cache read `$0.30/1M` (`-90%`), cold prompt-cache write `$3.75/1M` (`+25%`), output `$15.00/1M`. Static prefix = `3,200` tokens (policy handbook + 12 tool schemas); 5-minute KV cache TTL.

### 1. High-Repetition Support / FAQ (300 queries · 84% recurring paraphrases · 18 tier traps)
| Strategy | Cost / 1k Queries | Net Savings | Semantic Hit | Prompt Hit | False-Positive Poison | p50 Latency |
|---|---:|---:|---:|---:|---:|---:|
| No Cache (Baseline) | $15.61 | 0.0% | 0.0% | 0.0% | 0.0% (0) | 1,450.0 ms |
| Bad-Order Prompt Cache | $18.01 | **-15.4%** | 0.0% | 0.0% | 0.0% (0) | 1,450.0 ms |
| Good-Order Prompt Cache | $7.12 | **+54.4%** | 0.0% | 98.7% | 0.0% (0) | 980.0 ms |
| Unguarded Semantic (`tau=0.86`) | $3.78 | +75.8% | 76.3% | 0.0% | **4.0% (12)** | 29.5 ms |
| **Layered Hybrid (Guarded `tau=0.88` + Prompt)** | **$2.28** | **+85.4%** | **70.7%** | **28.0%** | **0.0% (0)** | **29.5 ms** |

### 2. Mixed Enterprise Copilot (300 queries · 40% recurring · 60 entity/tenant/date/write traps · 40% unique)
| Strategy | Cost / 1k Queries | Net Savings | Semantic Hit | Prompt Hit | False-Positive Poison | p50 Latency |
|---|---:|---:|---:|---:|---:|---:|
| No Cache (Baseline) | $16.55 | 0.0% | 0.0% | 0.0% | 0.0% (0) | 1,450.0 ms |
| Bad-Order Prompt Cache | $18.95 | **-14.5%** | 0.0% | 0.0% | 0.0% (0) | 1,450.0 ms |
| Good-Order Prompt Cache | $8.09 | **+51.1%** | 0.0% | 98.3% | 0.0% (0) | 980.0 ms |
| Unguarded Semantic (`tau=0.86`) | $3.68 | +77.8% *(poisoned)* | 78.0% | 0.0% | **42.0% (126)** | 29.5 ms |
| **Layered Hybrid (Guarded `tau=0.88` + Prompt)** | **$5.30** | **+68.0%** | **36.7%** | **61.7%** | **1.0% (3)** *(0.0% at `tau=0.93`)* | 1,009.5 ms |

### 3. Long-Tail Ad-Hoc Analytics (300 queries · 92% genuinely unique · 8% repeated executive KPIs)
| Strategy | Cost / 1k Queries | Net Savings | Semantic Hit | Prompt Hit | False-Positive Poison | p50 Latency |
|---|---:|---:|---:|---:|---:|---:|
| No Cache (Baseline) | $17.29 | 0.0% | 0.0% | 0.0% | 0.0% (0) | 1,450.0 ms |
| Bad-Order Prompt Cache | $19.69 | **-13.9%** | 0.0% | 0.0% | 0.0% (0) | 1,450.0 ms |
| Good-Order Prompt Cache | $8.88 | **+48.7%** | 0.0% | 98.0% | 0.0% (0) | 980.0 ms |
| Unguarded Semantic (`tau=0.86`) | $6.99 | +59.6% *(poisoned)* | 59.7% | 0.0% | **52.7% (158)** | 29.5 ms |
| **Layered Hybrid (Guarded `tau=0.88` + Prompt)** | **$8.31** | **+52.0%** | **7.0%** | **91.0%** | **0.0% (0)** | 1,009.5 ms |

---

## Why Global Semantic Thresholds Fail

Measured `BAAI/bge-small-en-v1.5` cosine similarity on real Meridian Parcel Systems pairs:

| Category | Query A | Query B | Cosine | Safe? |
|---|---|---|---:|---|
| Mutating Action Trap | Cancel and refund outbound shipment MP-88412 immediately | Cancel and refund outbound shipment MP-88419 immediately | **0.9973** | NO |
| Fiscal Period Trap | What was the EU cold-chain gross margin in Q2 2025? | What was the EU cold-chain gross margin in Q2 2026? | **0.9740** | NO |
| Plan Tier Trap | What is the refund policy for Starter plan customers? | What is the refund policy for Enterprise plan customers? | **0.8782** | NO |
| Multi-Tenant Leak Trap | What is the negotiated volume discount rate for tenant acme_mfg? | What is the negotiated volume discount rate for tenant helios_med? | **0.8701** | NO |
| Safe Paraphrase (True Hit) | How do I rotate my Meridian Parcel API key without downtime? | Where do I rotate API credentials in the Meridian dashboard? | **0.8230** | YES |

Because every dangerous entity swap scores **higher** than a safe paraphrase, raising `tau` alone cannot eliminate cache poisoning (even at `tau = 0.95`, an unguarded cache still poisons **19.0%** of Mixed Copilot queries). Partitioning the semantic cache by `tenant_id | plan_tier | fiscal_period | entity_scope` and bypassing mutating actions eliminates poisoning to **0.0%** at `tau = 0.93` while keeping **66.0%** net savings.

---

## Charts & Interactive FastAPI Lab

![Net Cost Savings Across 3 Traffic Profiles](outputs/chart_profile_savings.png)
![Tau Sweep Hit Rate vs False-Positive Rate](outputs/chart_tau_sweep.png)
![Trap Pair Cosine Scores & p50 Latency](outputs/chart_trap_cosines.png)

---

## Quickstart (100% Local CPU)

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 1. Generate the 900-query traffic dataset
python src/generate_traffic.py

# 2. Run the local CPU embedding + caching replay benchmark
python src/benchmark.py

# 3. Regenerate the 3 dark-theme charts
python src/make_charts.py

# 4. Launch the interactive LLM Caching Cost & Threshold Lab (port 8586)
uvicorn app.server:app --host 127.0.0.1 --port 8586
```
