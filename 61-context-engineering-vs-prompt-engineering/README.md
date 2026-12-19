# Lesson 61: The Rise of Context Engineering: Why Managing Context Beats Prompt Engineering

> **Video:** coming soon

Same eight questions, same data, two AI agents. A **prompt engineered** agent with a long, carefully tuned prompt gets
**4 of 8** right and uses **305,556** input tokens. A **context engineered** agent with a short prompt gets **8 of 8**
right with **6,461** tokens, **97.9 percent fewer**. The example is **Northstar Fleet Logistics**, a fictional
refrigerated fleet in the middle of a cold chain incident (all data is synthetic).

~~~
User turn -> Context router
   -> Write:    typed scratchpad in SQLite (decisions, active constraints, verified facts; superseded versions evicted)
   -> Select:   top K schema cards, policy rules and past episodes for this turn
   -> Compress: 400 row telemetry dump -> 6 line verified summary; older turns -> rolling summary
   -> Isolate:  noisy depot log read in a scoped worker window -> one line structured verdict
   -> Token budget gate (1,500 tokens per turn) -> Model -> verified answer with citations
~~~

## What you will see

1. **The prompt engineering ceiling.** Baseline A keeps an 820 token tuned prompt that still states cold chain rule v1,
   the full chat history, the whole register, catalog and memory, and raw tool dumps. From turn 3 it carries more than
   46,000 tokens and goes over a 12,000 token window on 6 of 8 turns (peak 57,359).
2. **Where Baseline A fails.** Turn 4: the stale rule v1 baked into the prompt wins over the active rule v2. Turn 5: the
   compressor alarm CMP-E17 sits in the middle of a 400 row dump and is lost in the middle, so A picks the door alarm.
   Turn 7: the depot log starts with a stale "Calgary closed" notice. Turn 8 carries those mistakes into the handover.
3. **The four pillars.** Write (scratchpad: 4 verified facts, 1 active constraint v2, v1 superseded and evicted),
   Select (1,117 -> 240 tokens on turn 8), Compress (44,457 -> 172 tokens, 99.6 percent less, provenance event IDs kept)
   and Isolate (10,586 -> 39 tokens, the raw depot log never enters a System B context).
4. **A head to head scorecard** and **verify.py** with 53 automated checks.

## Files

| File | Purpose |
| --- | --- |
| setup_data.py | Builds the synthetic SQLite database: shipment, contract, 14 schema cards, 12 policy versions, 12 episodes, 400 reefer readings, 150 depot log lines |
| context_engine.py | The four pillars: scratchpad (Write), top K selection (Select), compactor and rolling summary (Compress), scoped worker (Isolate), token counting with tiktoken |
| agents.py | The eight turn incident, Baseline A (prompt engineered), System B (context engineered) and the deterministic evaluator |
| benchmark.py | Terminal views: budget, pillars, contexts per turn, scratchpad, scorecard, cold open |
| verify.py | 53 automated checks over the data, each pillar, token reductions, eviction, isolation, determinism and the scorecard |

## Run it

~~~
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python setup_data.py               # build the synthetic data
python benchmark.py budget         # (a) context window budget breakdown
python benchmark.py pillars        # (b) four pillar transformation trace
python benchmark.py scorecard      # (c) 8 turn head to head scorecard
python benchmark.py contexts 4     # turn 4: what each agent sees (also 5 and 7)
python benchmark.py scratchpad     # the Write pillar: typed session state in SQLite
python benchmark.py cold           # same 8 turn incident, two agents
python verify.py                   # 53 / 53 checks passed
~~~

tiktoken downloads its cl100k_base encoding on first use, so the first run needs internet access.

## The study behind the lesson

Liu et al., *Lost in the Middle: How Language Models Use Long Contexts* (TACL 2024). With 20 documents, GPT-3.5-Turbo
scored 75.8 percent when the answer document was first, 53.8 percent when it was in the middle, and 56.1 percent with no
documents at all (closed book). With only the answer document (oracle) it scored 88.3 percent.

## Honest notes

The context engine, scratchpad, selection, compaction, isolation and token counts (tiktoken cl100k_base) are real and run
locally in Python with SQLite. **No language model is called.** Answers come from a deterministic, rule based evaluator
that imitates documented long context failures: trusting a stale rule, missing a fact lost in the middle, and window
overflow. Real models fail more gradually. Pretty printed JSON makes the dumps large, but compact JSON would still be far
over budget. Northstar Fleet Logistics is fictional and all data is synthetic.
