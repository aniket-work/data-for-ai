"""Step 7: synthetic data. Generate with the local model, then filter hard and measure what survived."""
import sys, random, itertools
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from common import *

ASK = {
 "subscription_change": "wants to change their autoship (repeat delivery): pause, skip, cancel, change frequency or date, swap or add an item",
 "refund_request": "wants money back for a reason that is not damage or a late parcel: changed mind, double charge, wrong size ordered",
 "shipping_delay": "is waiting for an order that is late, stuck in tracking, or marked delivered but missing",
 "damaged_item": "received an item that is broken, torn, spoiled, leaking, or the wrong item",
 "product_question": "asks a question about a product: ingredients, size, safety, care, calories",
}
BATCHES = {"subscription_change": 10, "refund_request": 3, "shipping_delay": 3, "damaged_item": 3, "product_question": 3}
SYS = "You write realistic, varied customer support messages for an online pet supply store. Plain text only."

def generate():
    out = []
    for lab, nb in BATCHES.items():
        for b in range(nb):
            u = (f"Write 8 different short messages from customers who {ASK[lab]}. Vary tone, length, pet and product. "
                 "Some casual, some with typos. One message per line. No numbering, no quotes, no extra text.")
            txt = chat(SYS, u, temperature=0.9, max_tokens=700, seed=100 + b)
            for line in txt.splitlines():
                line = line.strip().lstrip("-*0123456789. ").strip().strip('"')
                if line: out.append({"text": line, "intended": lab})
    return out

def distinct2(texts):
    bi = [b for t in texts for b in zip(norm(t).split(), norm(t).split()[1:])]
    return len(set(bi)) / max(1, len(bi))

if __name__ == "__main__":
    gen = generate()
    hold = [h["text"] for h in holdout()]
    head(f"Generated {len(gen)} synthetic tickets with the local model")
    for g in [x for x in gen if x["intended"] == "subscription_change"][:2] + [x for x in gen if x["intended"] == "damaged_item"][:1] + [x for x in gen if x["intended"] == "refund_request"][:1]:
        print(f"  [{A}{g['intended']}{R}] {g['text'][:90]}")
    stage = gen
    funnel = [("generated", len(stage))]
    stage = [g for g in stage if 15 <= len(g["text"]) <= 300 and not g["text"].lower().startswith(("here are", "sure"))]
    funnel.append(("format and length", len(stage)))
    seen, s2 = set(), []
    for g in stage:
        k = norm(g["text"])
        if k not in seen: seen.add(k); s2.append(g)
    stage = s2; funnel.append(("exact duplicates removed", len(stage)))
    vec = TfidfVectorizer(ngram_range=(1, 2)).fit([g["text"] for g in stage] + hold)
    M = vec.transform([g["text"] for g in stage]); keep = []
    for n in range(len(stage)):
        if keep and cosine_similarity(M[n], M[keep]).max() > 0.85: continue
        keep.append(n)
    stage = [stage[n] for n in keep]; funnel.append(("near duplicates removed (cosine > 0.85)", len(stage)))
    stage = [g for g in stage if llm_label(g["text"], "v2") == g["intended"]]
    funnel.append(("label check: model re-labels it the same", len(stage)))
    H = vec.transform(hold)
    sim = cosine_similarity(vec.transform([g["text"] for g in stage]), H).max(axis=1)
    stage = [g for g, s in zip(stage, sim) if s <= 0.8]
    funnel.append(("too close to the holdout removed (cosine > 0.8)", len(stage)))
    head("Filter funnel")
    for name, n in funnel:
        print(f"  {name:48s} {B}{n:4d}{R}")
    clean = read_csv(RUNS / "clean_labels.csv")
    head("Diversity check (higher distinct bigrams = more varied)")
    rng = random.Random(1)
    for lab in ("subscription_change", "damaged_item"):
        syn = [g["text"] for g in stage if g["intended"] == lab]
        real = [r["text"] for r in clean if r["clean_label"] == lab]
        k = min(len(syn), len(real))
        if k < 5: continue
        print(f"  {lab:20s} real {distinct2(rng.sample(real, k)):.2f}   synthetic {distinct2(rng.sample(syn, k)):.2f}   (n={k} each)")
    write_csv(RUNS / "synthetic_kept.csv", [{"text": g["text"], "label": g["intended"]} for g in stage])
    import json
    (ROOT / "ft").mkdir(exist_ok=True)
    with open(ROOT / "ft" / "sft_synthetic.jsonl", "w") as f:
        for g in stage:
            f.write(json.dumps({"messages": [{"role": "system", "content": "Classify the Juniper Ridge support ticket into one label: " + ", ".join(LABELS) + "."}, {"role": "user", "content": g["text"]}, {"role": "assistant", "content": g["intended"]}]}) + "\n")
    print(f"\n  kept {B}{len(stage)}{R} synthetic tickets -> ft/sft_synthetic.jsonl (kept apart from real data)")
    write_csv(RUNS / "synthetic_all.csv", [{"text": g["text"], "label": g["intended"]} for g in gen])
