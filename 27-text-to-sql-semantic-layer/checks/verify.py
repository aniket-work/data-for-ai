"""Check the semantic-layer SQL against Finance's hand-written close numbers."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent.agents import run_sql  # noqa: E402
from agent.semantic_layer import compile_metric  # noqa: E402

sql_text = (Path(__file__).parent / "cfo_verified.sql").read_text()
blocks = {b.split("\n", 1)[0].strip(): b.split("\n", 1)[1] for b in sql_text.split("-- name: ")[1:]}
cfo = {k: float(run_sql(blocks[k])[1][0][0]) for k in ("q3_nrr", "q3_enterprise_arr")}
layer = {
    "q3_nrr": float(run_sql(compile_metric({"name": "nrr", "group_by": [], "filters": {}}, "2026-Q3"))[1][0][0]),
    "q3_enterprise_arr": float(run_sql(compile_metric(
        {"name": "arr", "group_by": [], "filters": {"segment": "Enterprise"}}, "2026-Q3"))[1][0][0]),
}
ok = True
for k in cfo:
    same = abs(cfo[k] - layer[k]) < 1e-9
    ok &= same
    print(f"{k:<20} CFO {cfo[k]:>14,.4f}   semantic layer {layer[k]:>14,.4f}   {'MATCH' if same else 'DIFF'}")
sys.exit(0 if ok else 1)
