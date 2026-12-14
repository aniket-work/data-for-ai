"""Step 2: weak labeling. Small keyword rules (labeling functions) vote; a rule may abstain."""
import re, collections
from common import *

def lf(label, pattern):
    rx = re.compile(pattern, re.I)
    return (label, pattern, lambda t: label if rx.search(t) else None)

RULES = [
    lf("subscription_change", r"autoship|subscription"),
    lf("shipping_delay", r"where is my order|tracking|delivered|hasn'?t (arrived|shown up)|still waiting"),
    lf("damaged_item", r"broken|damaged|ripped|crushed|wrong item"),
    lf("refund_request", r"refund|money back|charged"),
    lf("product_question", r"^(hi|hello|hey|good morning)?[ ,]*(is|does|what|how)\b"),
    lf("product_question", r"safe for|contain|calories|size"),
]
PRIORITY = ["subscription_change", "damaged_item", "shipping_delay", "product_question", "refund_request"]

def weak_label(text):
    votes = [f(text) for _, _, f in RULES]
    votes = [v for v in votes if v]
    if not votes:
        return "ABSTAIN", 0, 0
    c = collections.Counter(votes)
    top = max(c.values())
    tied = [l for l in c if c[l] == top]
    # ties are broken by a fixed priority: the root problem beats the remedy
    return sorted(tied, key=PRIORITY.index)[0], len(votes), len(c) > 1

if __name__ == "__main__":
    rows, key = pool(), answer_key()
    head("Weak labeling: 6 keyword rules on 632 unlabeled tickets")
    for lab, pat, _ in RULES:
        n = sum(1 for r in rows if re.search(pat, r["text"], re.I))
        print(f"  {A}{lab:20s}{R} fires on {n:3d} tickets   {DIM}{pat[:60]}{R}")
    out, cov, conf, right = [], 0, 0, 0
    for r in rows:
        lab, n, conflict = weak_label(r["text"])
        out.append({"ticket_id": r["ticket_id"], "weak_label": lab})
        if lab != "ABSTAIN":
            cov += 1; conf += bool(conflict); right += lab == key[r["ticket_id"]]
    write_csv(RUNS / "weak_labels.csv", out)
    print(f"\n  coverage  {B}{cov}/{len(rows)} = {cov/len(rows):.0%}{R}   (the rest: no rule fired)")
    print(f"  conflicts {conf} tickets where rules disagreed (fixed priority: root problem first)")
    print(f"  accuracy on covered tickets {B}{right/cov:.1%}{R}  {DIM}(scored with the answer key, which exists only because the data is synthetic){R}")
