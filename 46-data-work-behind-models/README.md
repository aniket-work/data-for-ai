# 46 · The Data Work Behind AI Models: Labeling, Fine-Tuning Data and Synthetic Data (Hands-On)

> **Video:** [https://youtu.be/m_puvAQantg](https://youtu.be/m_puvAQantg) on [Data for AI](https://www.youtube.com/@data-4-ai)

Part of [Data for AI](../README.md)

Model quality is mostly data work. This lesson does that work end to end, fully local on a CPU, for **Juniper Ridge Pet Supply**, a fictional online pet store. Its support lead wants to route tickets into five labels: refund request, shipping delay, damaged item, subscription (autoship) change and product question. Every ticket is synthetic.

![Architecture: tickets, rules and a local model, agreement and review, clean labels, dedup and decontamination, training files, synthetic generation and filtering, a tiny classifier and the real holdout scorecard](architecture.png)

## The data

| File | What it is |
|---|---|
| `data/tickets_pool.csv` | 632 logged tickets with the tag a busy helpdesk dropdown gave them (`legacy_tag`) |
| `data/holdout_gold.csv` | 200 separate tickets with checked gold labels. Never used for training |
| `data/answer_key.csv` | The true label of every pool ticket. It exists only because the data is synthetic: it scores the cleaning and stands in for a human reviewer |
| `data/make_tickets.py` | Regenerates all three files (fixed seeds) |

The pool contains realistic trouble: 24 exact duplicates, systematic tag mistakes (a damaged item where the customer asks for a refund is often tagged *refund*), 8 holdout tickets forwarded into the pool, and a rare label (autoship changes).

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# a local model server (llama.cpp) with a small Qwen3 4B instruct model
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8861 -c 8192 --jinja

cd steps
python 01_look_at_data.py        # look before you model
python 02_weak_labels.py         # weak labels from 6 keyword rules
python 03_llm_labels.py          # label everything with the local model (about 8 min on CPU, cached in runs/)
python 04_agreement.py           # Cohen's kappa between labelers; guideline v1 vs v2
python 05_clean_labels.py        # consensus, review queue, confident learning, review budget
python 06_build_ft_data.py       # dedup, decontaminate, split by customer, SFT and preference JSONL
python 07_synthetic.py           # generate with the local model, filter, diversity check
python 08_train_eval.py          # same classifier, different data, scored on the real holdout
python 09_collapse_toy.py        # a toy picture of model collapse
```

Set `LLM_URL` if the server runs on another port. Steps 03 and 07 call the model; every call is cached in `runs/llm_cache.jsonl`, so the recorded outputs replay without the server.

## The steps

| Part | Step | What it shows |
|---|---|---|
| Labeling | 01 | Class balance, duplicates, a few tickets |
| Labeling | 02 | Weak supervision: 6 keyword rules, abstain allowed. Coverage 504/632 (80%), 86.5% right where they fire |
| Labeling | 03 | The local model labels with the written guideline (`guidelines/labeling_guidelines_v2.md`) |
| Labeling | 04 | Cohen's kappa: dropdown vs model 0.71, rules vs model 0.75. Guideline v1 kappa 0.84, v2 0.88 on the same 150 tickets |
| Labeling | 05 | Accept where two labelers agree, review the rest (70 tickets, 11%): 99.7%. Confident learning flags 120 dropdown tags, 97 truly wrong. With 60 reviews, random fixes 12 wrong tags, least confident first fixes 59 |
| Fine-tuning data | 06 | 24 duplicates removed, 57 tickets too close to the holdout removed (10 exact copies), split by customer 498 train / 53 validation, `ft/sft_train.jsonl`, `ft/sft_val.jsonl`, `ft/preferences.jsonl` (87 chosen/rejected pairs) |
| Synthetic data | 07 | 176 generated, 161 kept after the label check (`ft/sft_synthetic.jsonl`) |
| Evaluation | 08 | The scorecard below |
| Synthetic data | 09 | Train on your own output ten times: distinct words 359 to 180, rare words 127 to 14 |

## Before and after on 200 real holdout tickets

Same tiny classifier every time (TF-IDF, word and character n-grams, logistic regression). One seed.

| Training data | Examples | Accuracy | Macro F1 | F1 autoship |
|---|---|---|---|---|
| A legacy dropdown tags | 498 | 87.0% | 0.870 | 0.880 |
| B keyword rules only | 409 | 75.0% | 0.750 | 0.775 |
| C local model labels | 498 | 87.0% | 0.868 | 0.907 |
| D cleaned labels | 498 | 92.5% | 0.925 | 0.919 |
| E cleaned + filtered synthetic | 659 | 97.5% | 0.975 | 1.000 |
| F synthetic only, unfiltered | 176 | 65.0% | 0.643 | 0.696 |
| G local 4B model, zero-shot | no training | 94.0% | 0.941 | 1.000 |

Reading it: cleaning the labels lifts accuracy from 87.0% to 92.5%. Adding filtered synthetic tickets reaches 97.5%, in part because the holdout uses some phrasings the pool never saw and the generated tickets covered a few of them. Synthetic data alone does worst (65.0%). The 4B model answering directly gets 94.0%, but it is bigger and slower. Differences of a point or two are noise on 200 tickets.

## Honest limits

- The tickets come from templates, which is the only reason an answer key exists. Real tickets are messier.
- The review step uses the answer key as a stand-in for a person.
- The classifier stands in for a LoRA fine-tune, which was not run on this CPU machine. The JSONL files are in the usual chat and preference formats and would feed one.
- The label check that filters synthetic data is itself a model, and some of its 15 drops were the checker's mistakes.
- Here the synthetic tickets look more varied than the real ones, because the real ones come from templates. In a real company it is usually the other way round.

## Why no semantic model here

This lesson is about training data, not about querying business data, so it does not use a semantic model or ontology.
