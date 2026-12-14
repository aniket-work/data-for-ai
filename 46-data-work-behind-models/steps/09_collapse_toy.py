"""Step 9: a toy picture of model collapse. Each generation learns word frequencies only from the
previous generation's output, then writes the next corpus. Rare words vanish and never come back."""
import collections
import numpy as np
from common import *

words = [w for r in pool() for w in norm(r["text"]).split()]
rng = np.random.default_rng(46)
corpus = rng.choice(words, size=3000)
head("Train on your own output, ten times")
print(f"  {'generation':>10s} {'distinct words':>15s} {'words seen <= 2 times':>22s}")
for g in range(11):
    c = collections.Counter(corpus)
    print(f"  {g:10d} {B}{len(c):15d}{R} {sum(1 for v in c.values() if v <= 2):22d}")
    vocab, counts = zip(*c.items())
    corpus = rng.choice(vocab, size=3000, p=np.array(counts) / sum(counts))
print(f"\n  {DIM}a toy, not an LLM; the fix is the same: keep real data in every round and keep a real holdout{R}")
