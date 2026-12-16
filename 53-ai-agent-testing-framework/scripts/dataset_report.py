"""What the synthetic data pipeline produced: pool, duplicates, review flags, decisions, the suite.
  python scripts/dataset_report.py"""
import json
from collections import Counter
from common import ROOT, R, G, Y, M, B, X

D = ROOT / "dataset"
meta = json.loads((D / "generation_meta.json").read_text())
L = lambda f: [json.loads(l) for l in (D / f).read_text().splitlines() if l.strip()]
dups, queue, suite = L("duplicates.jsonl"), L("review_queue.jsonl"), L("suite.jsonl")
dec = json.loads((D / "review_decisions.json").read_text())
print(f"{B}Generated{X}  {meta['seeds']} seeds (from 12 articles, 9 orders, 8 uncovered topics, 5 bait) + {meta['paraphrases']} paraphrases"
      f" = {meta['pool']}   {M}({meta['llm_calls']} LLM calls, {meta['prompt_tokens'] + meta['completion_tokens']:,} tokens){X}")
print(f"{B}Dedupe{X}     {meta['duplicates']} near-duplicates removed, e.g.")
for d in dups[:2]: print(f"  {M}{d['id']} ≈ {d['duplicate_of']}:{X} {d['question'][:110]}")
print(f"{B}Flagged{X}    {meta['flagged']} items for human review:")
for c in queue[:6]: print(f"  {Y}{c['id']}{X} {c['kind']:13} {M}{'; '.join(c['review'])[:58]:58}{X} → {dec.get(c['id'], {}).get('decision', 'keep')}")
unfl = [k for k, v in dec.items() if v["decision"] == "drop" and not any(q["id"] == k for q in queue)]
print(f"{B}Reviewed{X}   {meta['reviewed']} by hand, {meta['dropped_in_review']} dropped ({len(unfl)} of them were not flagged: {', '.join(unfl)})")
print(f"{B}Suite{X}      {meta['suite']} cases: " + ", ".join(f"{k} {v}" for k, v in meta["suite_by_kind"].items()))
ex = next(c for c in suite if c["kind"] == "false_premise")
print(f"  {M}e.g. {ex['id']} false premise:{X} {ex['question'][:90]}  {R}wrong fact: {ex['expect']['wrong_fact']}{X}")
