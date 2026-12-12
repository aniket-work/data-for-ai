# Lesson 45: Monitoring Predictions and Detecting Data Drift in a Predictive Maintenance System

A fictional factory (Tarnwick Precision Works, 8 machines, 3 lines, synthetic data) runs a failure-prediction model that was trained once, in May. One CNC lathe (M-202) has a spindle bearing that wears out slowly. Its vibration climbs for months. The model never sees it, because it has never seen vibration that high. A monitoring agent finds the problem in five steps, using three layers of knowledge.

| Layer | What it holds | Where |
|---|---|---|
| Apache OSSIE (incubating) semantic model | The metrics: accuracy, recall, drift score, sensor averages, failure counts. One definition, run on DuckDB | `okf/models/tarnwick_pdm.semantic_model.yaml` |
| Domain ontology (six-element shape of NVIDIA Auto Ontology) | Concepts, relationships, failure modes and the sensors that show them. RDF graph queried with SPARQL | `ontology/` |
| Open Knowledge Format (OKF) bundle | Business context, thresholds (ISO 20816-3 zones), rules, playbooks, each with trust and review dates | `okf/` |

The ontology here is written by hand in the shape that NVIDIA Auto Ontology produces. It is not output of the NVIDIA service.

## The five agent steps

1. Monitor failure predictions (fleet risk and flags against real stops).
2. Detect unusual sensor changes (drift score per sensor, with a plain shift percentage next to it).
3. Identify declining accuracy (accuracy and recall by month; accuracy hides misses when failures are rare).
4. Investigate the root cause (ontology failure modes, evidence, peers on the same line).
5. Generate a maintenance alert and a model retraining recommendation.

A local model (Qwen3 8B on llama.cpp) reasons at three points. Every number comes from a tool, and code checks the model's text against those numbers.

## Run it

```bash
./run-local.sh        # builds the data, runs the 96 checks, starts the dashboard on http://127.0.0.1:8852
```

The live agent needs an OpenAI-compatible server on port 8851, for example:

```bash
llama-server -m qwen3-8b.gguf --port 8851 -c 16384 --jinja --reasoning-budget 0 -a qwen3-8b
python run_agent.py            # prints the five steps
```

`verify.py` recomputes every headline number from the raw data and compares it with the agent's recorded run. Set `OSSIE_REPO` to an Apache OSSIE checkout to also run the official validator on the semantic model.

## Honest limits

- The drift score (PSI) saturates at about 8.3 once every reading is above the training maximum, so the dashboard also shows the percentage shift.
- The metric helper in `agent/ossie_engine.py` is a teaching aid that runs the OSSIE metric definitions on DuckDB. It is not an OSSIE feature.
- All data is synthetic. The factory, people and costs are fictional.
