# Lesson 34: GraphRAG vs Traditional RAG

> **Video:** [https://youtu.be/4IrpYXTuGKU](https://youtu.be/4IrpYXTuGKU) on [Data for AI](https://www.youtube.com/@data-4-ai)

GraphRAG and traditional (vector) RAG, side by side, hands-on and fully local. Both pipelines index the same 19 short documents
from a fictional e-bike maker, **Halden Cycleworks**, and answer the same six questions with the same local LLM. The answers are
checked automatically against facts from the documents, and every run is kept.

- **Vector RAG:** chunks + `BAAI/bge-small-en-v1.5` embeddings in **LanceDB**, top 4 chunks, one LLM call
- **GraphRAG:** the local LLM extracts typed entities and relationships from every chunk, **NetworkX** holds the knowledge graph,
  **Leiden** (igraph + leidenalg) finds communities, and the LLM writes a report per community. **Local search** follows paths between
  the entities in the question; **global search** maps the question over every community report and reduces the best points
- **Saiku** serves an **Apache OSSIE** package: a semantic model for warranty claims and an ontology (15 concepts, typed relationships).
  The extractor reads the ontology from Saiku's REST API (`/rest/saiku/api/ai/ossie/ontology/{connection}/{model}`); anything outside it
  is dropped. Saiku gives context, not reasoning: the LLM does the work, and the answers are checked

![The architecture](figures/architecture.png)

## The corpus

19 Markdown files in `docs/`: three bike models, two battery packs, two cell suppliers, a May 2026 engineering change notice that adds
a second cell plant (**Sallow Creek**) without changing the outer part number (**PX-48**, internal **revision C**), a June 2026 supplier
audit of that plant (thin separators), four field incidents, five retail partners, firmware, warranty, recycling, a cost memo and
meeting minutes. The facts that answer the multi-hop questions sit in different documents.

## The six questions

| | Type | Question |
|---|---|---|
| q1 | single-hop | What warranty does Halden give on the PX-48 battery pack? |
| q2 | single-hop | What does BMS firmware 3.2 change about charging? |
| q3 | multi-hop | Which retail partners received bikes whose battery packs can contain cells from the plant flagged in the June 2026 supplier audit? |
| q4 | multi-hop | Is field incident INC-0419 connected to the findings of supplier audit QA-2026-031? Explain the chain. |
| q5 | global | What are the main risk themes across all of Halden's 2026 documents? |
| q6 | global | Summarize Halden's supplier relationships and the main risk attached to each supplier. |

Each question has required facts (regular expressions in `checks/questions.yaml`); q3 also has a wrong answer that is subtracted.

## Results (recorded runs, Qwen3 4B Instruct 2507 Q4_K_M on CPU)

| | Type | Vector RAG (facts found, avg) | GraphRAG (facts found, avg) | Tokens per answer, RAG / GraphRAG |
|---|---|---|---|---|
| q1 | single-hop (local search) | 2.0 / 2 | 2.0 / 2 | 906 / 2,685 |
| q2 | single-hop (local search) | 2.0 / 2 | 2.0 / 2 | 811 / 2,000 |
| q3 | multi-hop (local search) | 0.0 / 4 | 2.7 / 4 | 798 / 2,791 |
| q4 | multi-hop (local search) | 3.0 / 4 | 4.0 / 4 | 893 / 2,143 |
| q5 | global (global search) | 2.0 / 5 | 3.7 / 5 | 1,045 / 4,896 |
| q6 | global (global search) | 2.0 / 4 | 1.3 / 4 | 951 / 3,877 |

3 runs per question. Index cost: vector RAG 19 chunks, 0 LLM calls, about 1 s; GraphRAG 61 entities, 70 relationships, 19 Leiden communities (modularity 0.539), 7 community reports, 26 LLM calls, 33,680 tokens, 22.4 min on a CPU. The recorded runs are in `checks/recorded_runs/`.

What the runs show (the examples are from run 1, the one in the video):

- **Single-hop (q1, q2):** a tie. Both find the warranty (2 years or 500 cycles) and the firmware change (45 °C cutoff, 3 A above 35 °C).
  GraphRAG uses two to three times the tokens.
- **Multi-hop (q3, q4):** GraphRAG wins. On q3 vector RAG retrieves the distribution table but no chunk links audit, plant, pack and
  retailer, and it answers that the documents don't say. GraphRAG follows audit → Sallow Creek plant → PX-48 revision C → PX-48 →
  Strata C3 → retailers and names Harborline, Pinegate and Northfork, but misses Cedar & Spoke (it sells the Ridgeline T2).
  On q4 both say yes; only GraphRAG names the plant (INC-0419 → revision C → Sallow Creek → QA-2026-031).
- **Global (q5, q6):** split. GraphRAG's global search covers more risk themes (q5), but in one run calls the lower charge cutoff a risk
  when it is the mitigation. On q6 it loses: only two community reports contribute, and the recycler Loopcell Recovery was never
  extracted. GraphRAG can only find what extraction captured.

## Run it

Requirements: Python 3.11+, Docker (for Saiku), curl, and a local OpenAI-compatible LLM on port 8094 for the graph and the questions,
for example [llama.cpp](https://github.com/ggml-org/llama.cpp) with Qwen3 4B Instruct 2507 (Q4_K_M):

```bash
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8094 -c 16384 -np 2 --jinja
./run-local.sh              # data, Saiku, the vector index and the checks (no LLM needed)
./run-local.sh --graph      # build the knowledge graph and community reports (needs the LLM)
./run-local.sh --ask        # ask all six questions to both pipelines, then print the scorecard
./run-local.sh --down       # stop Saiku
```

Step by step:

```bash
python scripts/ask_ontology.py          # the ontology via Saiku's REST API and MCP, asked to the local LLM
python graphrag/index_vector.py         # vector index
python graphrag/index_graph.py          # GraphRAG index (add --reuse to keep cached extractions)
python graphrag/ask.py q4               # one question, both pipelines, side by side
python graphrag/ask.py "your question"  # your own question (add --global for global search)
python graphrag/scorecard.py            # all kept runs
python scripts/claims_check.py          # Saiku (MCP run_ossie_query) vs DuckDB on the claims data
```

Saiku UI: http://127.0.0.1:18084/ui/ (user `admin`; a random local password is generated into `.runtime/saiku_admin_password`).
Choose the `Halden Warranty` OSSIE model in the Query Editor. `LLM_BASE_URL` points the scripts at another OpenAI-compatible server.

## Project layout

| Path | What it is |
|---|---|
| `docs/` | the corpus (19 documents) |
| `graphrag/` | `index_vector.py`, `index_graph.py`, `search.py` (RAG, local and global search), `ask.py`, `scorecard.py` |
| `checks/questions.yaml` | the six questions and their required facts; new runs are kept in `checks/runs/`, the recorded ones in `checks/recorded_runs/` |
| `ossie/` | the Apache OSSIE package: `semantic_model.yaml`, `ontology.yaml` (15 concepts), `mapping.yaml` |
| `saiku/` | Docker Compose file and the Saiku OSSIE datasource |
| `scripts/` | data generator (seeded), serving views, Saiku staging, ontology question, claims check |
| `figures/` | the architecture diagram and the knowledge graph |

## Honest scope

- This is a small, readable implementation of the GraphRAG pattern (extraction, entity resolution, Leiden communities, community
  reports, local and global search), written for this lesson. It is not the Microsoft `graphrag` package and has no hierarchy of
  community levels; with 19 documents one level is enough.
- A 4B model on a CPU makes extraction mistakes: wrong types, missing relationships, entities it never extracts. The ontology type check
  drops or flips some of them; the rest stay in the graph. What extraction misses, GraphRAG cannot find.
- Answers vary between runs, even at temperature 0 with two parallel slots. That is why every run is kept and the scorecard reports all
  of them. The fact checks are regular expressions: they catch missing facts, not every wrong sentence, so read the answers too.
- Saiku serves the OSSIE semantic model and ontology as context (REST and MCP). It is not a reasoning engine.
- Apache OSSIE is incubating at the Apache Software Foundation and has no Apache release yet; its spec may change.
  Incubation does not imply endorsement by the ASF.
- Halden Cycleworks, its suppliers, retailers, incidents and numbers are fictional.

## Sources

- Edge et al., "From Local to Global: A Graph RAG Approach to Query-Focused Summarization", Microsoft Research, 2024:
  https://arxiv.org/abs/2404.16130
- Traag, Waltman, van Eck, "From Louvain to Leiden: guaranteeing well-connected communities", Scientific Reports 9, 5233 (2019)
- General Motors ignition switch: Valukas report (June 5 2014); Reuters, NBC News and The New York Times coverage (June 2014);
  The Detroit News (Aug 24 2015) on the compensation fund
- LanceDB: https://lancedb.com/ · NetworkX: https://networkx.org/ · leidenalg: https://github.com/vtraag/leidenalg ·
  llama.cpp: https://github.com/ggml-org/llama.cpp · fastembed: https://github.com/qdrant/fastembed
- Saiku: https://github.com/spiculedata/saiku · Apache OSSIE (incubating): https://github.com/apache/ossie
