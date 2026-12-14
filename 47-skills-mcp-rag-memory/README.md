# 47 · Skills vs MCP vs RAG vs Memory: Four Ways to Give an AI Agent Context (Hands-On)

> **Video:** [Watch on YouTube](https://youtu.be/AeH9mK-fqH8)

Part of [Data for AI](../README.md)

Skills, MCP, RAG and memory all put context in front of a model, but they load at different times, are good at different things and fail in different ways. This lesson tests all four, plus a combined route, with **one small local agent** (Qwen3 4B Instruct on llama.cpp, plain CPU) and **one fictional company**, **Kettlewick Tea Co.**, an online tea shop with retail customers and wholesale cafes. All data is synthetic.

![Architecture: a question goes to one local agent, which gets context from skills (SKILL.md files), an MCP server over a read-only SQLite database, a RAG retriever over documents, or a memory store of facts from earlier sessions; a scorer checks every answer](architecture.png)

## The five routes

| Route | What the agent gets | Code |
|---|---|---|
| **skill** | Skill names and descriptions always; it picks one and loads that `SKILL.md` body (a procedure or definition) | `agent/routes.py` `route_skill`, `skills/*/SKILL.md` |
| **mcp** | Live tools from an MCP server: `describe_schema`, `run_sql` (SQLite opened read-only on every call) | `mcp_server.py`, `route_mcp` |
| **rag** | The top 4 document chunks by embedding similarity (BAAI/bge-small-en-v1.5 via fastembed, CPU) | `docs/*.md`, `route_rag` |
| **memory** | The top 4 facts saved from earlier sessions, with their dates | `memory/past_sessions.jsonl`, `route_memory`, `remember()` |
| **combined** | A router step picks the sources it needs (data, docs, memory, skills); we fetch them; if it asked for data, the same MCP tool loop runs | `route_combined` |

## The questions

`questions.py` holds 20 questions: 5 live data, 5 answered in documents, 4 procedures, 3 past decisions (memory) and 3 that need a mix. Each answer is checked automatically: live and computed answers against hand-written SQL in `data/gold.py` (run on the database state the agent saw), the others against fixed facts. A checker result is **correct**, **abstain** ("I don't know from this context") or **wrong**. We read every non-correct answer by eye.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
./run-llm.sh path/to/Qwen3-4B-Instruct-2507-Q4_K_M.gguf     # in a second terminal (llama.cpp llama-server)

python data/make_data.py          # builds data/kettlewick.db (the state of the 08:00 morning report)
python look.py                    # what the agent can use
python ask.py "What discount does a 25 kg wholesale order of one tea get?" --route skill
python ask.py "How many orders are still pending, not shipped yet?" --route mcp
python ask.py "Can a customer return opened tea?" --route rag
python memory_demo.py             # memory write path, then read path in a new session
python ask.py "What would Lark & Pine Cafe pay for a 25 kg wholesale order of Assam Breakfast, before tax?"   # all five routes

python run_eval.py --state base --runs 2           # 20 questions x 5 routes x 2 runs (about 30 min on 8 CPU cores)
python data/change_data.py                         # a busy afternoon: new orders, stock moves, cancellations
python run_eval.py --state after --runs 2 --only L1,L2,L3,L5,C3
python data/make_data.py                           # reset
python scorecard.py
```

The first run downloads the embedding model (about 70 MB) into `.models/`. Our recorded runs are in `runs/` (every answer, the tools it called, tokens and seconds) and `runs/scorecard.json`.

## Results (our runs: 20 questions x 2 runs per route, temperature 0.3)

| Route | All | Live | Docs | Procedure | Memory | Combined Q | Fresh* | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| skill | 25 | 0 | 20 | **100** | 0 | 0 | 0 | 335 | 3.1 |
| mcp | 22 | 80 | 0 | 0 | 0 | 17 | 50 | 964 | 5.8 |
| rag | 50 | **100** | **100** | 0 | 0 | 0 | 0 | 317 | 2.6 |
| memory | 35 | 80 | 0 | 0 | **100** | 0 | 0 | 272 | 2.2 |
| combined | **82** | 80 | **100** | **100** | **100** | 17 | **60** | 1127 | 8.4 |

% correct. Tokens and seconds are averages per question. \* Fresh: % correct on the 5 questions whose answer changed after `data/change_data.py`, with no re-index and no memory update.

**What we learned**
- Each single route won only its own kind of question. The combined route reached 82%, at three to four times the tokens of skills, RAG or memory alone.
- RAG and memory scored on live questions only because the 08:00 morning report and a memory note matched the database. After the afternoon change they were **confidently stale** on every live number (38.5 kg of Sencha Morning instead of 16.75, 4 orders today instead of 13), never saying the number might be old.
- MCP was always fresh, but knew no definitions: net revenue came out as $35,634 and $32,556 instead of $32,366 (discounts ignored or refunds joined wrongly). For the Sencha stock question it guessed a product code (`SENCHA_MORNING`), got no rows and gave up in 3 of 4 tries, even with a hint in the tool's reply.
- The skill knew the 15% wholesale tier but invented the price per kg ($12, $25; the real price is $54).
- The mixed questions were hard for everyone: even combined got 1 of 6, from mental arithmetic ($1,170 and $1,177.50 instead of $1,147.50), a refunds join that skewed revenue, and skipping memory when "the core three" needed it. Let SQL do the math.
- Memory: how a fact is **written** matters. The memory demo saved "Willow Street Deli will receive one combined invoice..."; recall ranked it first, yet the model answered "I don't know". Reworded as "wants", the same model answers.

## When to use which

| If the answer is... | Use |
|---|---|
| a number that changes daily | MCP (read it live, never from a copy) |
| written in a policy or guide | RAG |
| how we define or do something | a skill |
| something we decided together | memory |
| a definition plus data | a combined route, and let SQL do the math |

## Honest notes
- Synthetic data, 20 questions, 2 runs per route: a point or two is noise. The video takes are fresh runs and can differ from the scored runs.
- A 4B model on purpose. Bigger models route and call tools better.
- Design choices we made and that change the numbers: top 4 chunks, top 4 memories, the system prompt asking the model to say "I don't know" when context is missing, a "no rows" hint in `run_sql`, `max_tokens` 300, and the router step in the combined route. Our first combined design offered all four routes as tools; the 4B model often answered without calling any, so we added the router. Forcing a tool call (`tool_choice: required`) broke the model's output in llama.cpp.
- No Saiku or OSSIE in this lesson: none of the four routes needed a semantic layer to make the comparison.

## Files
`data/` (generator, change script, gold SQL) · `docs/` (9 documents) · `skills/` (4 skills) · `memory/` (facts from earlier sessions) · `mcp_server.py` · `agent/` · `questions.py` · `ask.py` · `look.py` · `memory_demo.py` · `run_eval.py` · `rescore.py` · `scorecard.py` · `runs/`
