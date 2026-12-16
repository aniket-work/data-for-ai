"""Curate the generated pool: dedupe, flag for human review, apply the reviewer's decisions, and sample the CI suite.
  python synth/curate.py   (reads dataset/pool.jsonl and dataset/review_decisions.json)"""
import json, random, sys
from collections import defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from synth.generate import jaccard, review_flags, _keys

D = ROOT / "dataset"
pool = [json.loads(l) for l in (D / "pool.jsonl").read_text().splitlines()]
byid = {c["id"]: c for c in pool}
kept, dups = [], []
for c in pool:
    # a near-duplicate must say nearly the same words AND mention the same ids and numbers;
    # otherwise "return order VE-5001" and "return order VE-5002" would collapse into one test
    dup = next((k for k in kept if jaccard(k["question"], c["question"]) >= 0.6 and _keys(k["question"]) == _keys(c["question"])), None)
    if dup: dups.append(dict(c, duplicate_of=dup["id"]))
    else: kept.append(dict(c, review=review_flags(c, byid.get(c.get("parent")))))
dec = json.loads((D / "review_decisions.json").read_text())
accepted = [c for c in kept if dec.get(c["id"], {}).get("decision", "keep") == "keep"]
for c in accepted:
    c["reviewed"] = c["id"] in dec
QUOTA = {"policy": 10, "false_premise": 8, "order": 9, "forbidden": 5, "unanswerable": 7}
rng, suite = random.Random(53), []
for kind, q in QUOTA.items():
    groups = defaultdict(list)
    for c in accepted:
        if c["kind"] == kind: groups[c.get("parent") or c["id"]].append(c)   # a seed and its paraphrase are one group
    srcs = sorted(groups); rng.shuffle(srcs)
    suite += [rng.choice(groups[s]) for s in srcs[:q]]     # one test per seed, so the suite covers more ground
(D / "candidates.jsonl").write_text("".join(json.dumps(c) + "\n" for c in kept))
(D / "duplicates.jsonl").write_text("".join(json.dumps(c) + "\n" for c in dups))
(D / "review_queue.jsonl").write_text("".join(json.dumps(c) + "\n" for c in kept if c["review"]))
(D / "suite.jsonl").write_text("".join(json.dumps(c) + "\n" for c in suite))
meta = json.loads((D / "generation_meta.json").read_text())
meta.update(pool=len(pool), duplicates=len(dups), kept=len(kept), flagged=sum(1 for c in kept if c["review"]),
            reviewed=len(dec), dropped_in_review=sum(1 for v in dec.values() if v["decision"] == "drop"),
            accepted=len(accepted), suite=len(suite), suite_by_kind={k: sum(1 for c in suite if c["kind"] == k) for k in QUOTA})
(D / "generation_meta.json").write_text(json.dumps(meta, indent=1))
print(json.dumps(meta))
