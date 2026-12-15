# Lesson 48: Run Your Own LLM for Private Data (Hands-On)

> **Video:** [Watch on YouTube](https://youtu.be/CH8gSPUeggg)

Redact personal information (PII) with an **open-weight model running on your own machine**, score it against a gold list, measure its speed, and work out what inference really costs next to a hosted API.

![Architecture](architecture.png)

- **Company:** Brindlecove Physiotherapy, a fictional clinic. 40 synthetic intake notes with 280 planted personal details (names, birth dates, phones, emails, addresses, health card numbers). **Every person, phone, email and number is invented** (phones use 555-01xx, emails use example.com / example.org).
- **Model:** Qwen3 4B Instruct (2507) as GGUF, served by **llama.cpp** `llama-server` on `127.0.0.1` (OpenAI-compatible API). Measured on one 8-core CPU machine with **no GPU**.
- **Privacy proof:** `airgap_demo.sh` runs the whole redaction inside a Linux network namespace that has no network at all.

## Results (measured, December 2026)

**Redaction, 40 notes, 280 details, strict scoring** (a name counts as caught only if no word of it is left readable; an address only if its street part is gone):

| Method | Caught | Notes fully clean | Harmless details lost* |
|---|---|---|---|
| Regex only | 60.7% | 0/40 | 40 |
| Model, Q4_K_M | 96.1% | 32/40 | 0 |
| Hybrid, Q4_K_M | 98.2% | 35/40 | 0 |
| Model / Hybrid, Q8_0 | 95.0% / 97.5% | 30 / 33 | 0 |
| Model / Hybrid, Q2_K | 80.7% / 93.2% | 11 / 25 | 0 |

\* visit dates, invoice numbers, pain scores and exercises that must survive (160 in total). Regex treats every date as a birth date.

**Hybrid** = everything the model found + regex for email, phone and health ID + every word of a found name (so a later first-name mention is caught). The 5 remaining Q4 leaks were surnames in all-lowercase notes ("pt tariq vasquez called ...") where the model returned only the first name.

**Quantization, one user** (`llama-bench`, 8 threads, 256-token prompt, 128 generated tokens, 3 repetitions):

| Quant | File | Prompt tok/s | Write tok/s |
|---|---|---|---|
| Q8_0 | 4.3 GB | 209 | 18.6 |
| Q4_K_M | 2.5 GB | 192 | 12.4 |
| Q2_K | 1.7 GB | 125 | 17.0 |

On this server CPU, Q8_0 wrote faster than Q4_K_M: the "fewer bytes = faster" rule holds when memory bandwidth is the limit (typical laptops), not always. Measure on your hardware.

**Concurrency, Q4_K_M, 4 server slots, real redaction requests** (`bench.py`, about 253 tokens in, 193 out):

| Users at once | Total tok/s | Per user tok/s | First token (s) | Latency per request (s) |
|---|---|---|---|---|
| 1 | 11.7 | 11.9 | 0.82 | 16.5 |
| 2 | 13.5 | 6.9 | 0.35 | 28.0 |
| 4 | 20.2 | 5.6 | 1.02 | 37.2 |
| 8 | 29.0 | 6.0 | 12.44 | 36.3 |

The machine is shared, so read these as roughly ±30% (an earlier run gave 27.9 for 4 users and 24.8 for 8).

**Cost** (`cost.py`, list prices in `pricing_assumptions.json`, checked 2026-12-14):

| Option | Per 1,000 notes | Raw PII leaves the machine? |
|---|---|---|
| Self-hosted on an 8 vCPU cloud VM ($0.357/h), at the measured 29 tok/s | $0.66 | No |
| Hosted small model API ($0.25 in / $2.00 out per 1M tokens) | $0.45 | Yes |

Break-even: the CPU machine would need about 43 output tokens/s; a one-GPU cloud machine ($0.805/h) about 96 tokens/s. **We did not measure a GPU.** Kept on 24/7, the CPU VM costs about $261 a month, used or not: utilization is your real price.

## vLLM and SGLang (explained, not run here)
- **vLLM:** PagedAttention stores the attention (KV) cache in small pages, so far more requests fit in GPU memory; continuous batching lets new requests join every step.
- **SGLang:** RadixAttention reuses the cache for shared prompt prefixes; fast structured output; also continuous batching.
- Both mainly target NVIDIA/AMD GPUs and expose an OpenAI-style API, so moving up from llama.cpp is mostly a base URL change. This lesson did not benchmark them (no GPU).

## Run it yourself
```bash
python -m venv venv && . venv/bin/activate && pip install -r requirements.txt
python data/make_notes.py                     # 40 synthetic notes + gold list
mkdir -p models  # put Qwen3-4B-Instruct-2507-Q4_K_M.gguf here (Hugging Face)
./run-llm.sh models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf 8881 4   # llama-server on 127.0.0.1:8881
python look.py                                # what is in the notes
python redact.py --method regex --only N02 --show
python redact.py --method llm --only N02 --show
python eval_llm.py --out runs/q4_llm.jsonl    # all 40 notes
python score.py runs/q4_llm.jsonl             # regex vs model vs hybrid
python bench.py --out runs/bench_q4.json      # 1, 2, 4, 8 users
python cost.py                                # money, from your measurements
./airgap_demo.sh N05                          # the whole thing with no network
```
`quants.py` compares quantizations from `runs/llama_bench.json` (`llama-bench -m ... -p 256 -n 128 -t 8 -r 3 -o json`). Edit `pricing_assumptions.json` with your own prices.

## Files
- `data/make_notes.py`, `data/intake_notes.jsonl`: synthetic notes and the gold list
- `common.py`: prompt, output grammar, redaction, hybrid; `pii_regex.py`: regex baseline
- `redact.py`, `eval_llm.py`, `score.py`, `bench.py`, `cost.py`, `quants.py`, `look.py`, `airgap_demo.sh`, `run-llm.sh`
- `runs/`: every recorded run. `runs/first_pass/` keeps our first pass (JSON schema output, lenient scoring), where Q8_0 sometimes filled its 400-token budget with whitespace; `runs/compact_try/` keeps a "compact JSON" prompt variant that lowered recall. Both are why the final version uses a grammar with bounded whitespace.

## Honest notes
- 40 synthetic notes in four templates, temperature 0, one pass per note. Real notes are messier; 98% on this set is not a guarantee. Keep a leak test and human review.
- One shared CPU machine. A GPU changes every speed and cost number.
- Prices are dated list-price assumptions; discounts, batch APIs and hardware you already own change the math.
- The opening story: Samsung restricted staff use of generative AI tools in May 2023 after sensitive code was uploaded to a public chatbot (reported by Bloomberg).
