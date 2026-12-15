# Lesson 49: Taxonomy vs Ontology vs Knowledge Graph (Hands-On)

> **Video:** [Watch on YouTube](https://youtu.be/4bIy_cp1j_E)

One small domain built three ways: a **taxonomy** (an is-a tree), an **ontology** (classes, relations and rules) and a **knowledge graph** (instances and facts). We show what each level can answer that the level below cannot, with plain SPARQL and SHACL queries and with a local LLM scored against hand-written gold. Then we open a finished **Apache OSSIE** package that carries both the semantic model and the ontology, and consume it in **Saiku**.

![Architecture](architecture.png)

- **Company:** Larchmere Outfitters, a fictional outdoor gear rental club. 17 gear types, 4 business rules, 36 members (ids only, no personal data), 60 rentals from July to September 2026 with 10 rule breaks planted on purpose. **Everything is invented.**
- **Stack (all local):** Python, rdflib (SPARQL), pySHACL, DuckDB, llama.cpp with Qwen3 4B Instruct (2507, Q4_K_M GGUF), Saiku 4.9.1 in Docker.

## The three levels

| Level | File | What it holds | Answers | Cannot answer |
|---|---|---|---|---|
| Taxonomy | [model/taxonomy.ttl](model/taxonomy.ttl) | SKOS concepts linked by `skos:broader` (is a kind of) | Every kind of Watercraft; is a Packraft touring? | How many PFDs a canoe needs (no seats, no rules) |
| Ontology | [model/ontology.ttl](model/ontology.ttl) + [model/rules.shacl.ttl](model/rules.shacl.ttl) | OWL classes (the same tree as `rdfs:subClassOf`), relations with domain and range, rule annotations, rules as SHACL shapes | A Day Canoe needs 2 PFDs; a Sea Kayak needs the Open Water certificate; a Packraft inherits "after every return" inspection | Which rentals broke a rule (it holds no rentals) |
| Knowledge graph | `data/kg.ttl` (generated) | 1,259 triples: members, zones, rentals and rental lines, typed by the ontology | Which rentals broke which rule (SHACL), who lacked the certificate, how many backcountry trips in August | |

The four rules: (1) a rental with Watercraft needs at least one PFD per seat (canoes have two seats); (2) Touring Watercraft (Sea Kayak, Expedition Canoe) only for members with the Open Water certificate; (3) a Backcountry trip needs a Bear Canister; (4) Watercraft and Stoves are inspected after every return, everything else every fifth return.

## Results (measured, December 2026)

**12 questions** (4 per level) with gold answers written by hand ([scripts/questions.py](scripts/questions.py); knowledge graph answers computed in plain Python from `data/facts.json`, not from the graph). The local LLM was asked each question with four kinds of context, 3 runs each, JSON answers, exact scoring:

| Model given | Taxonomy Qs | Ontology Qs | Knowledge graph Qs | All | Prompt tokens |
|---|---|---|---|---|---|
| No context | 0% | 0% | 0% | 0% | 134 |
| + taxonomy | 75% | 0% | 0% | 25% | 1,116 |
| + ontology | 75% | 50% | 0% | 42% | 2,980 |
| + knowledge graph (all 60 rentals as fact lines) | 75% | 75% | 0% | 50% | 7,363 |
| **Plain queries, no LLM** (SPARQL + SHACL, full graph) | **4/4** | **4/4** | **4/4** | **12/12** | - |

With only the taxonomy, plain queries answer the 4 taxonomy questions and cannot answer the rest; adding the ontology unlocks the 4 ontology questions; adding the knowledge graph unlocks the last 4. The SHACL validator found exactly the 10 planted rule breaks (4 PFD, 3 certificate, 3 bear canister).

What went wrong for the LLM (Qwen3 4B, temperature 0.2):
- Asked "how many gear types under Shelter and Camp Kitchen", it listed the six types instead of answering 6, at every level.
- With the ontology as Turtle, it answered "Bear Canister, 1" for a Day Canoe in all 3 scored runs (a single live run with another seed answered "PFD, 2"), and it never walked up the class tree for the Packraft inspection ("every fifth return").
- With all 60 rentals in the prompt it scored 0 of 36 on the knowledge graph questions: long lists of wrong ids, and ids instead of a count.
- Lesson: context helps the model read; **let the graph and its queries do the logic, and let the model do the language.**

**OSSIE in Saiku:** Saiku's governed metrics over MCP (`run_ossie_query`) match plain Python on the raw facts for all 12 values checked ([scripts/metrics_check.py](scripts/metrics_check.py)). The ontology fetched from Saiku (REST and the MCP tool `describe_ossie_ontology`: 35 concepts and 41 relationships, each written as a sentence) let the local LLM answer the rule questions, including the Packraft inheritance, because the `extends` links are spelled out as sentences.

## Honest framing

- **Saiku gives context, it is not a reasoning engine.** It loads the semantic model (governed metrics in the UI), serves the ontology over REST and MCP, and runs the same metric definitions for every user and agent. It does not infer facts and does not check rules.
- The rule checks ran in the SHACL validator **before** the data reached Saiku: the serving table carries a `rule_broken` flag per rental and Saiku only counts it.
- We walk `rdfs:subClassOf` links in code instead of running a full OWL reasoner. SKOS, OWL and SHACL are one choice among many.
- Tiny invented data, planted rule breaks, one small model on an 8-core CPU (no GPU). Bigger models count better; a model with a query tool is the real fix.

## Run it yourself

Prerequisites: Python 3.11+, Docker (for Saiku), `curl`. For the LLM part: any OpenAI-compatible local server, for example llama.cpp:

~~~bash
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --host 127.0.0.1 --port 8891 -c 16384 -np 1 --jinja
~~~

Steps:

~~~bash
cd 49-taxonomy-ontology-knowledge-graph
./run-local.sh                       # 1) build the KG, plain queries vs gold, serving table, start Saiku, metrics check
python scripts/ladder.py taxonomy    # 2) the is-a tree and what it cannot answer   (use .runtime/venv/bin/python)
python scripts/ladder.py ontology    # 3) relations, rules, inheritance
python scripts/ladder.py kg          # 4) one rental as triples, SHACL validation, a SPARQL count
./run-local.sh --ask                 # 5) ask the local LLM 12 questions x 4 contexts x 3 runs, then the scorecard
python scripts/ask_llm.py --show K4  #    one question at every level, live
python scripts/ask_ontology.py       # 6) fetch the ontology from Saiku (REST + MCP) and let the local LLM read it
./run-local.sh --down                # stop Saiku
~~~

Saiku UI: http://127.0.0.1:18149/ui/ . Sign in as `admin` with the local demo password that `run-local.sh` generated into `.runtime/saiku_admin_password` (never printed, never committed). Pick the data source **Larchmere Outfitters**, drag `gear_category` to Rows, `start_month` to Columns and `revenue_cad` to Values, then Run. Try `rule_broken` on Rows with `rentals` as the value.

Ports used: Saiku 127.0.0.1:18149 (container `larchmere-saiku`, compose project `larchmere-kg-trio`), LLM 127.0.0.1:8891.

## Files

| Path | What it is |
|---|---|
| `model/taxonomy.ttl` | The taxonomy (SKOS) |
| `model/ontology.ttl` | The ontology (OWL classes, relations, rule annotations) |
| `model/rules.shacl.ttl` | The rules as SHACL-SPARQL shapes |
| `scripts/generate_kg.py` | Builds the knowledge graph `data/kg.ttl` and `data/facts.json` (seeded) |
| `scripts/questions.py` | 12 questions and hand-written gold |
| `scripts/graph_answers.py` | Plain SPARQL + SHACL answers, per level |
| `scripts/ladder.py` | The three demos: taxonomy, ontology, kg |
| `scripts/common.py`, `scripts/ask_llm.py`, `scripts/scorecard.py` | LLM contexts, the 4-level test, the scorecard |
| `checks/runs/llm.jsonl`, `checks/scorecard.json` | The recorded answers and scores shown above |
| `ossie/semantic_model.yaml` | Apache OSSIE semantic model `larchmere_rentals`: 1 dataset, taxonomy levels as columns, 4 metrics |
| `ossie/ontology.yaml` | Apache OSSIE ontology `larchmere_gear_ontology`: 35 concepts, rules as verbalized relationships |
| `ossie/mapping.yaml` | Concept to field mapping |
| `scripts/build_serving.py` | Serving table with taxonomy columns and the validator's rule flags |
| `scripts/bind_ossie_for_saiku.py`, `scripts/stage_saiku_home.sh`, `saiku/` | Bind the package to the DuckDB view and run Saiku |
| `scripts/saiku.py`, `scripts/metrics_check.py`, `scripts/ask_ontology.py` | Saiku MCP client, metrics check, ontology for the LLM |

Code: MIT. Data: invented for this lesson.
