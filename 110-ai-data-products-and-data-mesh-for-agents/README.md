# Lesson 110 · AI Data Products & Data Mesh for Agents (Hands-On)

> **Video:** [Watch Lesson 110 on YouTube](https://youtu.be/IEC71YOlMbw)

> **Publish reusable, discoverable, SLA-governed business data products so AI agents stop guessing over raw warehouse tables.**

## What You Will Build (100% Local CPU · Zero Paid APIs)

For fictional enterprise **Bramwell Industrial Group** (200 B2B accounts across 6 months and 4 regions), we compare **42 raw/staging/legacy warehouse tables** (`tmp_rev_v2_final`, `legacy_arr_manual_fix`, `raw_invoices_unfiltered`, `telemetry_raw_dups`, etc.) against **8 certified AI Data Products** owned by **4 domain teams**:

| Domain Team | Raw Tables Replaced | Certified AI Data Products |
|---|---|---|
| **Revenue & Billing** | 11 | `dp_arr_monthly`, `dp_invoice_collections` |
| **Supply Chain & Inventory** | 11 | `dp_order_fulfillment`, `dp_warehouse_stock_risk` |
| **Customer Success** | 10 | `dp_account_health`, `dp_support_sla` |
| **Product Telemetry** | 10 | `dp_fleet_uptime`, `dp_feature_adoption` |

Each certified AI Data Product publishes:
1. A machine-readable **`data-product.yaml`** descriptor (domain owner & escalation channel, semantic KPI glossary & exclusions, typed output port schema, certified join keys `account_id`, `month_key`, `region_code`, freshness/quality SLA thresholds, and `allowed_agent_scopes`).
2. A materialized **Parquet output port** (`output_port.parquet`) queried directly by **DuckDB**.

## Architecture

![Federated AI Data Product Mesh Architecture](diagrams/federated_mesh_architecture.png)

## 3-Experiment Local CPU Benchmark Results

### Live Numeric Drift (Dec 2026 ARR across Bramwell Industrial Group)
- Certified `dp_arr_monthly`: **$64.25M**
- `raw_invoices_unfiltered`: **$88.92M** (**+38.39%** inflation from voided/EUR/test rows)
- `legacy_arr_manual_fix`: **$69.98M** (**+8.91%** inflation from double-counted renewals)
- `tmp_rev_v2_final`: **$42.60M** (**-33.70%** undercount from dropped EMEA rows)

### Exp 1 · Raw Warehouse Discovery vs Certified AI Data Product Mesh (30 Cross-Domain Questions)

| Strategy | Source Selection Accuracy | Deprecated / Wrong Table Usage | Cross-Agent Metric Consistency |
|---|---:|---:|---:|
| Raw Warehouse (42 Tables) | 20.0% | 100.0% | 10.0% |
| Raw + Name Heuristics | 16.7% | 100.0% | 10.8% |
| **Certified AI Data Product Mesh (8 Products)** | **100.0% (30/30)** | **0.0%** | **100.0% (30/30)** |

![Exp 1 Discovery & Metric Consistency](charts/exp1_discovery_consistency.png)

### Exp 2 · Automated SLA Freshness, Contract & Scope Gatekeeper (20 Queries: 15 Incidents + 5 Controls)

| Strategy | Bad Read Prevention | Owner Escalation Coverage | Healthy Pass-Through |
|---|---:|---:|---:|
| Unguarded Raw Reads | 0.0% (0/15) | 0.0% | 100.0% (5/5) |
| **Data Product Mesh Gatekeeper** | **100.0% (15/15)** | **100.0% (15/15)** | **100.0% (5/5)** |

![Exp 2 SLA & Scope Gatekeeper](charts/exp2_sla_scope_gatekeeper.png)

### Exp 3 · Cross-Domain Product Composition & Discovery Efficiency (150 DuckDB Runs)
- **Context Token Reduction:** **2,091** raw 42-table schema tokens -> **269.3** avg certified YAML descriptor tokens (**-87.1%** reduction; **-93.6%** 1-domain, **-87.5%** 2-domain, **-80.2%** 3-domain).
- **Discovery + Gatekeeper + DuckDB Parquet Join Latency:** **21.77 ms p50** / **25.98 ms p95** (1-domain: 18.80 ms, 2-domain: 21.58 ms, 3-domain: 24.18 ms).

![Exp 3 Composition Efficiency](charts/exp3_composition_efficiency.png)

## Interactive AI Data Product Mesh Portal (Port 8612)

![AI Data Product Mesh Portal - Healthy 3-Domain Composition](screenshots/portal_catalog_compose.png)

![AI Data Product Mesh Portal - Stale SLA Breach Blocked & Escalated](screenshots/portal_gatekeeper_blocked.png)

## Quick Start (100% Local CPU)

```bash
git clone https://github.com/aniket-work/data-for-ai.git
cd data-for-ai/110-ai-data-products-and-data-mesh-for-agents
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Generate 42 raw warehouse tables + 8 certified YAML/Parquet Data Products
python src/data_mesh_registry.py

# 2. Run the 3-experiment benchmark and regenerate charts
python src/benchmark.py
python src/gen_charts.py

# 3. Launch the FastAPI AI Data Product Mesh Portal on http://127.0.0.1:8612
python src/app.py
```
