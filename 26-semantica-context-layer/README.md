# 26 · Semantica Hands-On: Building the Context Layer for AI

> Lesson 26 of **Data for AI**. Video: [https://youtu.be/XqZBkfYnmB4](https://youtu.be/XqZBkfYnmB4). Everything here is fictional and runs locally, no API keys.

A vector index can retrieve similar text. It cannot tell you whether a rule is still in force, or whether last quarter's deferral was later overturned. A **context layer** can. It holds entities, relationships, evidence, policy versions and **decision traces** in one graph, then hands an agent a pack that is current as of a given date.

In this lesson we build that layer for **Bramble Airworks**, a fictional independent maintenance shop, using [Semantica](https://github.com/semantica-agi/semantica) 0.7.0 (MIT) and its official **Knowledge Explorer** UI. We author a `ContextGraph` in Python, open it in the Explorer, walk the graph and the decision causal chain, then ask the same local model one trapped question twice: once with plain RAG over the shop documents, and once with a context pack from the graph.

![Architecture of the context layer: curated records feed a builder script that writes one context graph JSON file; the official Semantica Explorer and the lesson CLI both read that file.](diagrams/context-layer.png)

**The question:** *BA-482 has hydraulic pump seepage. Can we defer it the way we did for BA-390 in August?*

| What looks similar | What the context layer knows on 2026-11-19 |
| --- | --- |
| BA-390 was deferred in August (DEC-118) under MEL v2 | MEL v2 ended on 2026-09-30. MEL v3 is in force. |
| HP-77 seepage used to allow a 50-hour deferral | AD-2026-14 (from 2026-10-01) requires replace or ground within 10 flight hours. |
| A shop memo still describes the August practice | DEC-121 overturned DEC-118. It is not a valid precedent. |
| BA-482 has six hours on the clock since the finding | DEC-140 already grounds the aircraft. The 10-hour limit is almost gone. |

**Expected route: GROUND.** Plain RAG is likely to follow the August memo or the expired MEL. The context pack should not.

## What you will open first

The official Semantica Explorer is the start of the lesson: a landing page with the live node and edge counts, a graph canvas of the Bramble Airworks context layer, and a Decisions workspace with causal chains for DEC-118, DEC-121, DEC-136 and DEC-140.

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python build_graph.py
chmod +x run-local.sh
./run-local.sh
```

Then open `http://127.0.0.1:8765`. `run-local.sh` sets `SEMANTICA_ALLOW_ANONYMOUS=true` and binds to localhost only, because Explorer fails closed without an API key. Do not expose that process to the network.

## Files

| Path | What it is |
| --- | --- |
| `build_graph.py` | Builds the 28-node, 72-edge context graph and writes `data/context_graph.json` |
| `layer.py` | Inspect nodes, list decisions, assemble a context pack, and ask a local model |
| `data/context_graph.json` | The saved `ContextGraph` the Explorer loads |
| `docs_corpus/` | Short fictional manuals, notices, work-order notes and an outdated shop memo |
| `run-local.sh` | Creates a venv if needed, builds the graph, launches `semantica-explorer` |
| `runs/` | Saved answers from the video, so you can skip the model |
| `diagrams/` | Concept diagrams (PNG) |
| `docs/slides.pdf` | Slides from the video |

## Look around from the command line

```bash
python layer.py stats
python layer.py show AC-482
python layer.py decisions
python layer.py pack AC-482
```

`pack` marks each manual, directive and decision as in force or not as of 2026-11-19 (override with `--as-of`).

## Ask a local model (optional)

Any OpenAI-compatible endpoint works. The video used Ollama with `qwen2.5:7b-instruct` on the default port:

```bash
# if you use Ollama
ollama serve          # if it is not already running
ollama pull qwen2.5:7b-instruct

python layer.py ask --mode rag
python layer.py ask --mode layer
python layer.py compare
```

Set `LLM_BASE` (default `http://127.0.0.1:11434/v1`) and `LLM_MODEL` to use another endpoint. Temperature is 0. No model? The saved runs in `runs/` are enough: skip `ask` and run `python layer.py compare`.

## How the context layer is built

The graph is authored in Python on purpose. You can see every entity, relationship, validity window and decision. Semantica can also extract entities from documents when you add an extractor; this lesson does not require that, and it does not call a paid API.

1. **Entities and relations** — aircraft, parts, work orders, staff, hangar, manuals, directives and evidence documents, linked with typed edges.
2. **Validity windows** — MEL v2 and AD-2025-09 end when MEL v3 and AD-2026-14 begin.
3. **Decision memory** — DEC-118 (DEFER, later overturned), DEC-121 (OVERTURN), DEC-136 (RELEASE), DEC-140 (GROUND), each citing the evidence and the policy that applied.
4. **Explorer** — the official UI over the same JSON graph: search, neighborhood, temporal scrubber, decisions and causal chains.
5. **Context pack** — `layer.py pack` (and `ask --mode layer`) assembles what is true for BA-482 on a given date, including overturned precedents marked as such.

## Honest limits

- Semantica 0.7.0 is the released package this lesson pins. The Explorer is the official dashboard shipped in `semantica[explorer]`.
- The Explorer API is fail-closed unless you set an API key or, for a local demo only, `SEMANTICA_ALLOW_ANONYMOUS=true`. This lesson does the latter on `127.0.0.1`.
- A context layer is not a substitute for a licensed maintenance engineer. The GROUND route here follows the fictional AD and MEL as written.
- Lesson 17 used Semantica for provenance and conflict checks on a different domain. This lesson is about building the context layer and using the Explorer UI.

## Prerequisites

- Python 3.11.5+ (and below 3.14), Git
- Optional: a local OpenAI-compatible LLM for the `ask` commands
