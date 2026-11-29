# 24 — P&C Underwriting KPIs and Ontology from Apache OSSIE: Saiku, DuckDB and a Local LLM

**Stack:** Apache OSSIE (incubating) package → `scripts/bind_ossie_for_saiku.py` → Saiku 4.9 (OSSIE datasource + Apache Calcite) → DuckDB
**Domain:** a fictional regional P&C underwriting book (all names and figures are made up)
**Valuation:** calendar year 2025, as of 2025-12-31

## Learning objective

Underwriting KPIs are defined once, in an Apache OSSIE **semantic model**. The same package also carries an **ontology**: lines of business, products, coverages, perils, parties and their roles, policies and claims. Saiku consumes that package in two ways:

- The **semantic model** is what you explore in the Query Editor and the dashboard (and in the OSSIE query API).
- The **ontology** is what Saiku serves to AI agents as structured data: `GET /rest/saiku/api/ai/ossie/ontology/{connection}/{model}` and the MCP tool `describe_ossie_ontology`. A script in this folder fetches that payload and can ask a local LLM a question about it.

Saiku makes the ontology readable so an agent can explain business concepts and relationships. It does **not** run an OWL reasoner and it does **not** execute regulatory rules. Need a new KPI? Add it to the OSSIE package and rerun. Never patch it inside Saiku.

## Architecture

![Architecture: Apache OSSIE package, bind step, Saiku on DuckDB, ontology API and MCP, local LLM](docs/saiku-architecture.png)

## What lives where

| What | Defined in | Becomes |
|------|------------|---------|
| KPI formulas | `ossie/semantic_model.yaml` (12 metrics) | measures Saiku runs |
| Concepts, hierarchies and links | `ossie/ontology.yaml` (30 concepts) | Saiku AI API + MCP `describe_ossie_ontology` |
| Concept → dataset | `ossie/mapping.yaml` | ties the two together |
| The rows | `data/*.csv` | DuckDB tables and a policy-grain fact view |
| Tables and views | `scripts/load_duckdb.py` | `insurance.duckdb` (we create it, not Saiku) |
| Query engine | Saiku 4.9 + Apache Calcite | SQL on DuckDB over JDBC |
| The dashboard | `saiku/dashboards/InsuranceUnderwriting.saikudash` | KPI and chart tiles |
| Ontology check | `scripts/ask_ontology.py` | `checks/ontology_api.json` and an optional LLM answer |

## The metrics (calendar year 2025)

| Metric | Formula (from `semantic_model.yaml`) | Value |
|--------|--------------------------------------|-------|
| `written_premium` | sum of premium on policies issued in 2025 | 1,200,000 |
| `earned_premium` | month pro-rata of term premium for coverage in 2025 | 1,000,000 |
| `incurred_losses` | sum of incurred losses at policy grain | 660,000 |
| `underwriting_expenses` | calendar-year expenses allocated by written premium within product | 240,000 |
| `loss_ratio` | incurred losses / earned premium | 0.66 |
| `expense_ratio` | expenses / written premium (statutory / trade basis) | 0.20 |
| `combined_ratio` | loss ratio + expense ratio | 0.86 |
| `claim_frequency` | claim count / earned policy-year exposures | 0.50 |
| `claim_severity` | incurred losses / claim count | 66,000 |
| `retention_rate` | policies renewed / policies whose term ended in 2025 | 0.80 |
| `natural_peril_losses` | losses caused by natural perils | 300,000 |
| `manmade_peril_losses` | losses caused by manmade perils | 360,000 |

![How the underwriting KPIs are built from the policy-grain fact](docs/underwriting-kpis.png)

Sliced by line of business, the same combined-ratio metric is **0.78** on Personal Lines and **1.04** on Commercial Lines: one book, two stories, one definition.

## The ontology (30 concepts)

Lines of business, products and coverages; a peril taxonomy (natural vs manmade); and a party-role pattern, so the policyholder can be a different party from the named insured.

![Ontology: party roles, line of business hierarchy, products, policy, claim and peril taxonomy](docs/underwriting-ontology.png)

`scripts/bind_ossie_for_saiku.py` writes a bound copy to `saiku/ossie-bound/`: it points each dataset at a DuckDB view, wraps the model in the list Saiku expects, tags each metric's SQL as `ANSI_SQL`, and copies the ontology into that same YAML so the AI API is not empty. The formulas stay the same.

## Run the demo

Prerequisites: Docker with Docker Compose, Python 3.11 or later, network access to pull the image and the Python packages. A local OpenAI-compatible LLM (Ollama, or oMLX on port 8998) is optional, only for the ontology question.

```bash
cd 24-insurance-underwriting-saiku
./run-local.sh                 # package, DuckDB, bind, Saiku, KPI check, ontology API + MCP, optional LLM
./run-local.sh --no-open       # same, without opening a browser
./run-local.sh --no-llm        # skip the local LLM question (API + MCP still run)
./run-local.sh --saiku-only    # restart Saiku on the existing DuckDB + bound model
./run-local.sh --ask-ontology  # ontology REST + MCP check, then a local LLM question
./run-local.sh --smoke-only    # DuckDB + Saiku KPI re-check only
./run-local.sh --down          # stop Saiku
```

That script:

1. Checks the OSSIE package in `ossie/` (semantic model **and** ontology).
2. Loads `data/*.csv` into `insurance.duckdb` and checks the KPI numbers against DuckDB.
3. Binds the model **and** the ontology for Saiku (`scripts/bind_ossie_for_saiku.py`).
4. Stages the datasource, dashboard and DuckDB JDBC driver, starts Saiku in Docker, and checks the metrics over Saiku's query API (`scripts/smoke_saiku_kpis.py` against `checks/expected_kpis.json`).
5. Fetches the ontology from Saiku's AI API and from MCP `describe_ossie_ontology` (`scripts/ask_ontology.py`). If a local LLM is reachable, it asks: *What business concepts are defined in this ontology? How are InsurancePolicy and Coverage related, and how are Wind and Wildfire related to Peril?*

Then open http://127.0.0.1:18080/ui/ → **Query Editor** (cube *Insurance Underwriting*, fact `policy_result`) or **Dashboards** → *Insurance Underwriting*.

**Sign-in:** user `admin`. On first run the script creates a random local password in `.runtime/saiku_admin_password` (git-ignored, never printed). To choose your own, export `SAIKU_ADMIN_PASSWORD` before running.

### Ontology from the command line

```bash
# After Saiku is up (same sign-in as the UI; the script reads the password file):
python scripts/ask_ontology.py
# or:
curl -sS -c /tmp/saiku.cj -b /tmp/saiku.cj \
  -X POST http://127.0.0.1:18080/rest/saiku/session \
  -d "username=admin&password=$(cat .runtime/saiku_admin_password)" >/dev/null
curl -sS -c /tmp/saiku.cj -b /tmp/saiku.cj \
  -H "X-XSRF-TOKEN: $(awk '$6=="XSRF-TOKEN"{print $7}' /tmp/saiku.cj)" \
  "http://127.0.0.1:18080/rest/saiku/api/ai/ossie/ontology/Insurance%20Underwriting/insurance_underwriting"
```

Point an MCP client at `http://127.0.0.1:18080/rest/saiku/api/mcp` with Basic auth and call `describe_ossie_ontology` with `connection=Insurance Underwriting` and `model=insurance_underwriting`. That tool wraps the same endpoint. Set `SAIKU_LLM_BASE_URL` and `SAIKU_LLM_MODEL` (or run Ollama on port 11434, or oMLX on port 8998) if you want the script to ask a local model a question about the payload. For example, with Ollama:

```bash
ollama pull qwen2.5:7b-instruct
export SAIKU_LLM_BASE_URL=http://127.0.0.1:11434/v1 SAIKU_LLM_MODEL=qwen2.5:7b-instruct
./run-local.sh --ask-ontology
```

On a CPU-only machine a 7B model takes a minute or two to answer. The answer is written to `checks/ontology_answer.md`. The model only reads the ontology Saiku returned; local LLM answers vary between runs, so read them as explanations, not as checks (the REST and MCP checks are the checks).

## Real numbers from this folder

| Question | Answer |
|----------|--------|
| Saiku API (book) | written 1,200,000, earned 1,000,000, combined ratio 0.86, retention 0.80 |
| Combined ratio by line of business | Personal Lines 0.78, Commercial Lines 1.04 |
| Losses by peril class | natural 300,000, manmade 360,000 |
| Same model in DuckDB | the same 12 KPI numbers |
| Ontology via REST and MCP | 30 concepts, the same list from both, with extends and verbalized links |

## Try a what-if

Increase the commercial property wind claim, rerun, and watch the combined ratio move:

```bash
sed -i 's/^CLM-2509,POL-2510,CVG-CP-BLDG,PRL-WIND,160000.00,2025-03-22,closed$/CLM-2509,POL-2510,CVG-CP-BLDG,PRL-WIND,260000.00,2025-03-22,closed/' data/claims.csv
./run-local.sh --no-open --no-llm
# Book incurred losses become 760,000, loss ratio 0.76, combined ratio 0.96
# (the check fails on purpose)
git checkout data/claims.csv && ./run-local.sh --no-open --no-llm
```

## Files

| Path | Purpose |
|------|---------|
| `ossie/semantic_model.yaml`, `ontology.yaml`, `mapping.yaml` | The Apache OSSIE package (passes the official OSSIE validator) |
| `data/*.csv` | Policies, products, coverages, perils, parties, roles, claims, expenses |
| `scripts/load_duckdb.py` | DuckDB loader |
| `scripts/bind_ossie_for_saiku.py` | Bound copy of the model **and** ontology for Saiku |
| `scripts/smoke_duckdb_kpis.py`, `scripts/smoke_saiku_kpis.py`, `checks/expected_kpis.json` | KPI checks |
| `scripts/ask_ontology.py`, `checks/expected_ontology.json` | Ontology REST + MCP check, optional local LLM question |
| `scripts/stage_saiku_home.sh`, `scripts/build_underwriting_dashboard.py` | Saiku home staging and dashboard builder |
| `saiku/datasources/insurance-underwriting-ossie.sds`, `saiku/dashboards/`, `saiku/docker-compose.yml` | Saiku datasource, dashboard, stack |
| `run-local.sh`, `requirements.txt` | Local run |

Earlier in the series: Lesson 08, *Semantic Layer with Saiku*; Lesson 23, *Insurance Claim SLA KPIs from Apache OSSIE*.

Part of [Data for AI](https://github.com/aniket-work/data-for-ai). Learn more:
[Apache OSSIE](https://ossie.apache.org) · [Saiku](https://github.com/spiculedata/saiku) · [DuckDB](https://duckdb.org).
