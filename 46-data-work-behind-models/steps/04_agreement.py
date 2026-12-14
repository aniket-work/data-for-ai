"""Step 4: agreement. How often do two labelers agree, beyond chance? (Cohen's kappa)"""
import collections
from common import *

rows, key = pool(), answer_key()
legacy = {r["ticket_id"]: r["legacy_tag"] for r in rows}
weak = {r["ticket_id"]: r["weak_label"] for r in read_csv(RUNS / "weak_labels.csv")}
llm = {r["ticket_id"]: r["llm_v2"] for r in read_csv(RUNS / "llm_labels_pool.csv")}
ids = [r["ticket_id"] for r in rows]
cov = [i for i in ids if weak[i] != "ABSTAIN"]

head("Cohen's kappa between labelers (1.0 = perfect, 0 = chance)")
pairs = [("legacy dropdown", legacy, "local model v2", llm, ids),
         ("keyword rules", weak, "local model v2", llm, cov),
         ("legacy dropdown", legacy, "keyword rules", weak, cov)]
for an, a, bn, b, sub in pairs:
    k = cohen_kappa([a[i] for i in sub], [b[i] for i in sub])
    agree = sum(a[i] == b[i] for i in sub) / len(sub)
    print(f"  {an:16s} vs {bn:15s}  kappa {B}{k:.2f}{R}   raw agreement {agree:.0%}  (n={len(sub)})")

head("Where the dropdown and the model disagree most")
conf = collections.Counter((legacy[i], llm[i]) for i in ids if legacy[i] != llm[i])
for (a, b), n in conf.most_common(4):
    print(f"  dropdown {A}{a:20s}{R} model {B}{b:20s}{R} {n:3d} tickets")

head("Does a clearer guideline help? Same 150 tickets, same model")
aud = read_csv(RUNS / "llm_labels_audit_v1_v2.csv")
for v in ("llm_v1", "llm_v2"):
    acc = sum(r[v] == key[r["ticket_id"]] for r in aud) / len(aud)
    k = cohen_kappa([r[v] for r in aud], [key[r["ticket_id"]] for r in aud])
    print(f"  guideline {v[-2:]}: agreement with careful review  kappa {B}{k:.2f}{R}  accuracy {acc:.1%}")
print(f"  {DIM}(v2 adds one rule, label the root problem, plus five edge cases){R}")
