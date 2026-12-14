"""Step 6: build fine-tuning data: dedup, decontaminate, split by customer, write instruction and preference files."""
import json, random
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from common import *

FT = ROOT / "ft"; FT.mkdir(exist_ok=True)
SYSTEM = "Classify the Juniper Ridge support ticket into one label: " + ", ".join(LABELS) + "."
rows = read_csv(RUNS / "clean_labels.csv")
hold = holdout()
head("1. Deduplicate")
seen, uniq = set(), []
for r in rows:
    k = norm(r["text"])
    if k not in seen: seen.add(k); uniq.append(r)
print(f"  {len(rows)} -> {B}{len(uniq)}{R} tickets ({len(rows) - len(uniq)} exact duplicates removed)")

head("2. Decontaminate: nothing from the holdout may be in training")
vec = TfidfVectorizer(ngram_range=(1, 2)).fit([r["text"] for r in uniq] + [h["text"] for h in hold])
sim = cosine_similarity(vec.transform([r["text"] for r in uniq]), vec.transform([h["text"] for h in hold])).max(axis=1)
leak = [r for r, s in zip(uniq, sim) if s > 0.8]
uniq = [r for r, s in zip(uniq, sim) if s <= 0.8]
hold_norm = {norm(h["text"]) for h in hold}
exact = sum(norm(r["text"]) in hold_norm for r in leak)
print(f"  removed {B}{len(leak)}{R} tickets too close to a holdout ticket (cosine > 0.8)")
print(f"  {B}{exact}{R} were exact copies (forwarded by a support lead), {len(leak) - exact} near copies (short tickets say the same thing)")
for r in leak[:2]:
    print(f"  {DIM}{r['text'][:90]}{R}")

head("3. Split by customer, so one customer never lands on both sides")
custs = sorted({r["customer_id"] for r in uniq}); random.Random(46).shuffle(custs)
val_c = set(custs[: len(custs) // 10])
train = [r for r in uniq if r["customer_id"] not in val_c]
val = [r for r in uniq if r["customer_id"] in val_c]
print(f"  train {B}{len(train)}{R}   validation {B}{len(val)}{R}   shared customers: {len({r['customer_id'] for r in train} & val_c)}")

def sft(text, label):
    return {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}, {"role": "assistant", "content": label}]}
with open(FT / "sft_train.jsonl", "w") as f:
    for r in train: f.write(json.dumps(sft(r["text"], r["clean_label"])) + "\n")
with open(FT / "sft_val.jsonl", "w") as f:
    for r in val: f.write(json.dumps(sft(r["text"], r["clean_label"])) + "\n")
prefs = [{"prompt": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": r["text"]}],
          "chosen": r["clean_label"], "rejected": r["legacy_tag"]} for r in train if r["legacy_tag"] != r["clean_label"]]
with open(FT / "preferences.jsonl", "w") as f:
    for p in prefs: f.write(json.dumps(p) + "\n")
head("4. Files for any fine-tuning tool")
print(f"  ft/sft_train.jsonl    {len(train)} chat examples")
print(f"  ft/sft_val.jsonl      {len(val)} chat examples (real only)")
print(f"  ft/preferences.jsonl  {len(prefs)} chosen/rejected pairs (the old wrong tag becomes the rejected answer)")
print(f"  {DIM}{json.dumps(prefs[0])[:150]}...{R}" if prefs else "")
write_csv(RUNS / "train_split.csv", [{"ticket_id": r["ticket_id"], "text": r["text"], "legacy_tag": r["legacy_tag"], "clean_label": r["clean_label"]} for r in train])
