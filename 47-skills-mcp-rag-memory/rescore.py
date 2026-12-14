"""Re-checks every saved answer with the current checker (questions.py). Live answers use gold for the state they ran in:
base = data/make_data.py state, after = after data/change_data.py. Builds both states in a temp copy, never touches data/kettlewick.db."""
import sys, os, json, glob, shutil, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from questions import Q, check
from data.gold import gold
tmp = tempfile.mkdtemp(); here = os.path.dirname(os.path.abspath(__file__))
shutil.copytree(os.path.join(here, "data"), os.path.join(tmp, "data"), ignore=shutil.ignore_patterns("*.db"))
subprocess.run([sys.executable, "data/make_data.py"], cwd=tmp, check=True, capture_output=True); G = {"base": gold(os.path.join(tmp, "data/kettlewick.db"))}
subprocess.run([sys.executable, "data/change_data.py"], cwd=tmp, check=True, capture_output=True); G["after"] = gold(os.path.join(tmp, "data/kettlewick.db"))
qd = {q["id"]: q for q in Q}; changed = 0
for state in G:
    for p in sorted(glob.glob(f"runs/{state}/run*.jsonl")):
        rows = [json.loads(l) for l in open(p)]
        for r in rows:
            v = check(qd[r["id"]], r["answer"], G[state]); changed += v != r["verdict"]; r["verdict"] = v
        open(p, "w").write("".join(json.dumps(r) + "\n" for r in rows))
print("verdicts changed:", changed)
