"""Hand-written SQL answers for the demo questions, on the raw tables (no model, no views).

  python checks/gold_answers.py
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "agent"))
from verify import GOLD, gold
LABELS = {1: "Lowest on-time rate, deliveries received in Nov 2026", 2: "Dallas SKUs under 10 days of supply",
          3: "Next open PO for CI-26 at Dallas (ETA, days late)", 4: "PO-26006 ETA in the database"}
for i in GOLD:
    print(LABELS[i]); [print("   ", r) for r in gold(i)]
