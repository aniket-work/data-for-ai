"""Add the regression gate numbers (v2 vs golden) to reports/summary.json."""
import json, sys
from common import ROOT
from agentcheck.gate import gate
cur = json.loads((ROOT / "reports/v2.json").read_text()); base = json.loads((ROOT / "baseline/golden.json").read_text())
problems, regs, c = gate(cur, base)
s = json.loads((ROOT / "reports/summary.json").read_text())
s["v2"].update(gate_pass_rate=c["pass_rate"], gate_hallu=c["hallucination_failures"], gate_regressions=len(regs), gate="FAIL" if problems else "PASS")
(ROOT / "reports/summary.json").write_text(json.dumps(s, indent=1)); print(s["v2"]["gate"], c, len(regs))
