"""Step 8: train the same tiny classifier on different labels, score every version on the real holdout."""
import json
from sklearn.metrics import f1_score, accuracy_score
from common import *

train = read_csv(RUNS / "train_split.csv")
weak = {r["ticket_id"]: r["weak_label"] for r in read_csv(RUNS / "weak_labels.csv")}
llm = {r["ticket_id"]: r["llm_v2"] for r in read_csv(RUNS / "llm_labels_pool.csv")}
syn = read_csv(RUNS / "synthetic_kept.csv")
syn_all = read_csv(RUNS / "synthetic_all.csv")
hold = holdout(); Xh = [h["text"] for h in hold]; yh = [h["gold_label"] for h in hold]

variants = {
 "A legacy dropdown tags":         [(r["text"], r["legacy_tag"]) for r in train],
 "B keyword rules only":           [(r["text"], weak[r["ticket_id"]]) for r in train if weak[r["ticket_id"]] != "ABSTAIN"],
 "C local model labels":           [(r["text"], llm[r["ticket_id"]]) for r in train],
 "D cleaned labels":               [(r["text"], r["clean_label"]) for r in train],
 "E cleaned + filtered synthetic": [(r["text"], r["clean_label"]) for r in train] + [(s["text"], s["label"]) for s in syn],
 "F synthetic only, unfiltered":   [(s["text"], s["label"]) for s in syn_all],
}
head(f"Same classifier, different training labels. Scored on {len(hold)} real holdout tickets")
print(f"  {'training data':32s} {'n':>5s} {'accuracy':>9s} {'macro F1':>9s} {'F1 autoship':>12s}")
score = {}
for name, data in variants.items():
    m = make_classifier().fit([t for t, _ in data], [l for _, l in data])
    p = m.predict(Xh)
    f1s = f1_score(yh, p, labels=LABELS, average=None)
    score[name] = dict(n=len(data), accuracy=accuracy_score(yh, p), macro_f1=f1_score(yh, p, average="macro"), f1_subscription=f1s[LABELS.index("subscription_change")])
    s = score[name]; c = B if name.startswith(("D", "E")) else ""
    print(f"  {c}{name:32s} {s['n']:5d} {s['accuracy']:9.1%} {s['macro_f1']:9.3f} {s['f1_subscription']:12.3f}{R}")
lp = [r["llm_v2"] for r in read_csv(RUNS / "llm_labels_holdout.csv")]
f1s = f1_score(yh, lp, labels=LABELS, average=None)
score["G local model as classifier, zero-shot"] = dict(n=0, accuracy=accuracy_score(yh, lp), macro_f1=f1_score(yh, lp, average="macro"), f1_subscription=f1s[LABELS.index("subscription_change")])
s = score["G local model as classifier, zero-shot"]
print(f"  {DIM}{'G local 4B model, zero-shot':32s} {'-':>5s} {s['accuracy']:9.1%} {s['macro_f1']:9.3f} {s['f1_subscription']:12.3f}{R}")
json.dump(score, open(RUNS / "scorecard.json", "w"), indent=1)
print(f"\n  {DIM}one seed, 200 tickets: differences of a point or two are noise{R}")
