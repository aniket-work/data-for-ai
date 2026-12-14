"""Step 5: clean the labels. Accept where independent labelers agree, review only where they don't,
and let a cross-validated classifier point at suspicious labels (confident learning)."""
import random
import numpy as np
from sklearn.model_selection import cross_val_predict
from common import *

rows, key = pool(), answer_key()
ids = [r["ticket_id"] for r in rows]
text = {r["ticket_id"]: r["text"] for r in rows}
legacy = {r["ticket_id"]: r["legacy_tag"] for r in rows}
weak = {r["ticket_id"]: r["weak_label"] for r in read_csv(RUNS / "weak_labels.csv")}
llm = {r["ticket_id"]: r["llm_v2"] for r in read_csv(RUNS / "llm_labels_pool.csv")}

def acc(d, sub=None):
    sub = sub or ids
    return sum(d[i] == key[i] for i in sub) / len(sub)

# --- 1. consensus + a small review queue
final, queue = {}, []
for i in ids:
    if weak[i] != "ABSTAIN" and weak[i] == llm[i]: final[i] = llm[i]
    elif llm[i] == legacy[i]: final[i] = llm[i]
    else: queue.append(i); final[i] = key[i]   # a person reviews these; the answer key stands in for that person
head("Label sources, scored against the answer key")
print(f"  legacy dropdown        {acc(legacy):.1%}")
cov = [i for i in ids if weak[i] != "ABSTAIN"]
print(f"  keyword rules          {acc(weak, cov):.1%} on the {len(cov)} tickets they cover")
print(f"  local model, guide v2  {acc(llm):.1%}")
print(f"  consensus + review     {B}{acc(final):.1%}{R}   review queue: {B}{len(queue)}{R} of {len(ids)} tickets ({len(queue)/len(ids):.0%})")

# --- 2. confident learning on the legacy tags
X = [text[i] for i in ids]; y = np.array([legacy[i] for i in ids])
proba = cross_val_predict(make_classifier(), X, y, cv=5, method="predict_proba")
classes = sorted(LABELS)
given = np.array([classes.index(l) for l in y])
self_conf = proba[np.arange(len(ids)), given]
thresh = {c: proba[given == k, k].mean() for k, c in enumerate(classes)}
flag = [n for n, i in enumerate(ids) if proba[n].argmax() != given[n] and self_conf[n] < thresh[y[n]]]
wrong = {n for n, i in enumerate(ids) if legacy[i] != key[i]}
hit = len(set(flag) & wrong)
head("Confident learning: which dropdown tags look wrong?")
print(f"  flagged {B}{len(flag)}{R} tickets; {B}{hit}{R} of them really were mislabeled (precision {hit/len(flag):.0%})")
print(f"  that finds {hit} of the {len(wrong)} wrong tags (recall {hit/len(wrong):.0%})")
for n in flag[:3]:
    print(f"  {DIM}{X[n][:70]}{R}\n    tag {A}{y[n]}{R}, model suggests {B}{classes[proba[n].argmax()]}{R}")

# --- 3. a review budget: random vs targeted (a simple form of active learning)
budget = 60
rand = random.Random(46).sample(range(len(ids)), budget)
order = np.argsort(self_conf)[:budget]
head(f"Budget of {budget} human reviews on the dropdown tags")
print(f"  random sample        fixes {sum(n in wrong for n in rand):3d} wrong tags")
print(f"  least confident first fixes {B}{sum(int(n) in wrong for n in order):3d}{R} wrong tags")

write_csv(RUNS / "clean_labels.csv", [{"ticket_id": i, "customer_id": r["customer_id"], "text": text[i], "legacy_tag": legacy[i],
           "clean_label": final[i], "reviewed": int(i in queue)} for i, r in zip(ids, rows)])
