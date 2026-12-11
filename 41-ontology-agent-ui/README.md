# Lesson 41 · Open-Source Ontology Agent with Our Own UI (Hands-On)

Video: [https://youtu.be/hZet-u_zzCA](https://youtu.be/hZet-u_zzCA) · Part of [Data for AI](../README.md)

An **ontology agent** reads plain text, extends an ontology (classes and properties) and writes the facts in that ontology's terms. In this lesson we take an existing open-source ontology agent, **OntoCast**, run it fully locally with a small open model, and build a clean web UI around it that shows every step live: the starter ontology, the terms the agent proposes, the extracted triples, validation (OntoCast's own checks plus SHACL), the knowledge graph, and questions answered with SPARQL.

The data belongs to a fictional bakery chain, **Hollowmere Bakehouse** (synthetic supplier and change notes about products, ingredients, suppliers and allergens).

![Architecture: note, our UI, OntoCast ontology and facts loops, local model, validation, graph, ask](architecture.png)

## Credit: the open-source agent

| | |
|---|---|
| Project | **OntoCast**: agentic, ontology-assisted semantic triple extraction |
| Repository | https://github.com/growgraph/ontocast |
| License | Apache License 2.0 |
| Version used | `ontocast` 0.9.3 from PyPI, used unmodified as a library |

Everything in `app/` (the FastAPI server and the browser UI), the starter ontology, the SHACL shapes and the notes are ours and are released under this repository's license. Other open-source projects we looked at: TrustGraph (ontology-guided extraction platform), OntoRAG projects (ontology-first RAG and MCP agents) and KnowledgeGraphBuilder (OWL-guided extraction with SHACL). We chose OntoCast because it installs with pip, runs in memory with no extra services, and talks to any OpenAI-compatible endpoint, so it runs on a laptop with a local model.

## What the UI shows

| Step | Panel | Where it comes from |
|---|---|---|
| 1 | Starter ontology | `ontology/bakery.ttl` (Product, Ingredient, Allergen, Supplier, Bakery and four properties) |
| 2 | Extend ontology | OntoCast's ontology loop (render and critique); new terms are highlighted |
| 3 | Extract facts | OntoCast's facts loop: triples typed by the ontology |
| 4 | Validate | OntoCast's facts checker plus pySHACL with `shapes/hollowmere_shapes.ttl` |
| 5 | Graph | The knowledge graph so far (Cytoscape.js, MIT) |
| 6 | Ask | The local model writes one SPARQL SELECT from the ontology; rdflib runs it; the rows are shown first and the one-line answer is built from the rows (no second model call) |

## Setup

Requires Python 3.12+ and a local model behind an OpenAI-compatible endpoint. The video uses llama.cpp with Qwen2.5 7B Instruct (Q4_K_M) on a CPU:

```bash
llama-server -m qwen2.5-7b-instruct-q4_k_m.gguf --host 127.0.0.1 --port 8802 -c 16384 -np 2
./run-local.sh          # venv + UI on http://127.0.0.1:8803
```

Load Note 1, choose a mode (**Extend + extract** or **Extract only**), press **Run ontology agent**, then Note 2, then ask questions such as "Which products contain sesame?" or "Which ingredients have no supplier?".

## Honest notes

- A 7B model on a CPU is slow (several minutes per note) and not always right; that is why every step, the validation report and the SPARQL are on screen. Recorded runs are in `runs/`.
- Settings used with the small model: `LLM_JSON_MODE=true`, `LLM_GRAPH_FORMAT=jsonld`, temperature 0 (see `run-local.sh`).
- Runs in the video were executed once off camera and replayed from OntoCast's on-disk LLM cache (sped up); results are exactly what the model produced.
- The ask prompt includes two small worked SPARQL examples and a two-hop hint (product, ingredient, allergen); before querying, the UI gives unlabeled instances a label from their IRI.

## Results from the video (Qwen2.5 7B, temperature 0)

| Run | Task | Outcome | Validation |
|---|---|---|---|
| A | Extend + extract, Note 1 | Added 4 classes that are really instances (two bakeries, a product, an ingredient) and 2 redundant properties; 18 facts | 3 SHACL violations |
| B | Extract only, Note 1 | Clean types, 24 triples; dropped rye flour and every supplier link; typed the company as a supplier | 2 SHACL violations |
| C | Extract only, Note 2 | Right labels but generic ids; the note itself was left untyped, so OntoCast marked the facts loop failed | 6 SHACL violations |
| Q1 | Which products contain sesame? | Rye Sourdough loaf (the tahini link was missed, so the Oat Crumble Bar is absent) | rows shown |
| Q2 | Which ingredients have no supplier? | hazelnut paste, rolled oats, seed mix, sesame seeds, tahini | agrees with SHACL |

Takeaway: an ontology agent is a helpful drafter, not an oracle. Keep the ontology fixed (or review new terms) and let the rules catch what the model leaves out.
