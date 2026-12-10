# Lesson 40 · How Text-to-SQL Works Inside (Hands-On)

Video: [https://youtu.be/qvJ6XmUhhXQ](https://youtu.be/qvJ6XmUhhXQ) · Part of [Data for AI](../README.md)

A text-to-SQL pipeline you can open up. A plain-English question goes through **nine stages**, and every stage prints (and saves) what it produced: the parsed question, the schema linking scores, the exact prompt, the raw model output, the parse tree, the safety rewrite, the result, the repair message and the checks. The data belongs to a fictional chain of music schools, **Thistledown Music Schools**.

![Architecture: question, parse, link schema with the schema catalog, build prompt with the example bank, local model, validate, safety, execute on a read-only SQLite database, verify, repair loop and answer](architecture.png)

## The nine stages

| # | Stage | File | What it does |
|---|---|---|---|
| 1 | Parse | `t2s/stages.py` `parse_question` | Finds intent words, time ranges and values (for example "October 2026" becomes `billing_month = '2026-10'` and lesson dates `2026-10-01` to `2026-11-01`) |
| 2 | Link schema | `link_schema` | Scores every table by names, business words (`t2s/catalog.py` synonyms) and values found in the data, keeps the best ones and adds bridge tables from foreign keys |
| 3 | Build prompt | `build_prompt` | Rules, the schema slice with join keys and column notes, values and dates from the question, and two solved examples picked by similarity (`t2s/examples.py`) |
| 4 | Generate | `generate` | Calls any OpenAI-compatible endpoint (temperature 0) and extracts the SQL |
| 5 | Validate | `validate` | Parses with sqlglot and resolves every column against the real schema: hallucinated tables and columns, ambiguous columns, all reported at once with hints |
| 6 | Safety | `safety` | One SELECT only, no personal data columns, integer division made decimal, a LIMIT added |
| 7 | Execute | `execute` | Read-only SQLite connection (`mode=ro`, `query_only`, an authorizer, 30 s, 256 MB) |
| 8 | Repair | `repair_message` | Sends the exact error and a hint back to the model, in the same conversation |
| 9 | Verify | `verify` | Rows, NULLs, joins on declared keys, fan-out (double counting), empty answers, the shape of the result; the demo then compares with hand-written gold SQL (`t2s/gold.py`) |

## Setup

Requires Python 3.11+.

```bash
./run-local.sh          # venv, data, failure lab (no model needed)
```

Start any local model with an OpenAI-compatible chat endpoint. The video uses llama.cpp with Qwen2.5 7B Instruct (Q4_K_M) on a CPU:

```bash
llama-server -m qwen2.5-7b-instruct-q4_k_m.gguf --host 127.0.0.1 --port 8799 -c 8192
```

Then:

```bash
.venv/bin/python t2s/ask.py --demo 1 --present      # one stage per screen
.venv/bin/python t2s/ask.py --demo 3                # schema linking switched off
.venv/bin/python t2s/ask.py "Which instrument has the most students?"
```

Use another endpoint with `LLM_URL=http://host:port/v1/chat/completions`. Every run is saved in `runs/<name>/` (the recorded video runs are included).

## The demo runs (recorded results)

| # | Question | What happened | Attempts | Gold check |
|---|---|---|---|---|
| 1 | Top teacher at Kingsbridge, Nov 2026 | Ivy Delgado, 213 lessons | 1 | same answer |
| 2 | Tuition and lessons per campus, Nov 2026 | Attempt 1 joined invoices and lessons in one query (Kingsbridge $498,060); stage 9 flagged fan-out; the repair used two CTEs: Kingsbridge $51,210 and 1,029 lessons | 2 | same answer |
| 3 | Violin tuition, Oct 2026, **no schema linking** | 7 hallucinated columns caught by stage 5; the repaired SQL compared `billing_month` with full dates and returned November's $28,540; every automatic check passed | 2 | **DIFFERENT** (gold $31,605) |
| 4 | The same question, every stage on | `billing_month = '2026-10'`, $31,605 | 1 | same answer |

Runs can vary with a small model; these are the runs in the video.

## The failure lab

`checks/failure_lab.py` plants six typical mistakes by hand (no model) and shows which stage catches each one: a hallucinated column (stage 5), an ambiguous column (5), a wrong join key (9), fan-out (9), a DELETE (6) and personal data (6).

## Honest notes

- The checks are heuristics. The fan-out check only knows declared foreign keys, and a plausible wrong filter (run 3) can pass every automatic check. That is why the demo ends with a hand-written gold check.
- The prompt, hints and repair messages are tuned for a 7B model.
- In production: a read-only database user on a replica, database-side timeouts, a reviewed example bank, logging of every artifact, and gold questions that run on every change.

## Folder

```
40-text-to-sql-internals/
├── t2s/          ask.py, stages.py, catalog.py, examples.py, gold.py
├── checks/       failure_lab.py
├── data/         generate.py (creates thistledown.db)
├── runs/         saved artifacts of the four recorded runs
├── run-local.sh
└── requirements.txt
```

All schools, people and emails in the data are fictional.
