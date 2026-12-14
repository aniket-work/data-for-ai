"""Step 1: look at the data before touching a model."""
import collections
from common import *

rows, hold = pool(), holdout()
head("Juniper Ridge Pet Supply: support tickets (fictional, synthetic)")
print(f"  training pool  {B}{len(rows)}{R} logged tickets, tagged by the old helpdesk dropdown (legacy_tag)")
print(f"  holdout        {B}{len(hold)}{R} separate tickets with checked gold labels, never used for training")
c = collections.Counter(r["legacy_tag"] for r in rows)
head("Legacy tags in the pool")
for l in LABELS:
    print(f"  {l:20s} {c[l]:4d}  {A}{'#' * (c[l] // 6)}{R}")
dupes = len(rows) - len({norm(r['text']) for r in rows})
print(f"\n  exact duplicate texts in the pool: {B}{dupes}{R}")
head("Three tickets")
for r in rows[3:6]:
    print(f"  [{A}{r['legacy_tag']}{R}] {r['text']}")
