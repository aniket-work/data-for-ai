"""Compare quantizations of the same model: file size, speed (llama-bench) and PII caught (score.py)."""
import json, os
from rich.console import Console
from rich.table import Table

bench = json.load(open("runs/llama_bench.json"))
sc = json.load(open("runs/scorecard.json"))
con = Console(width=150)
t = Table(title="Qwen3 4B Instruct, three quantizations, same 8-core CPU (no GPU)")
for c in ["quant", "bits/weight", "file size", "read prompt tok/s", "write tok/s", "PII caught (model)", "notes clean (hybrid)"]:
    t.add_column(c, justify="right")
for q, tag, bits in [("Q8_0", "q8", "8.5"), ("Q4_K_M", "q4", "4.9"), ("Q2_K", "q2", "3.4")]:
    rows = [b for b in bench if q in os.path.basename(b["model_filename"])]
    pp = next(b["avg_ts"] for b in rows if b["n_prompt"] > 0)
    tg = next(b["avg_ts"] for b in rows if b["n_gen"] > 0)
    size = rows[0]["model_size"] / 1e9
    llm, hyb = sc[f"{tag} llm"], sc[f"{tag} hybrid"]
    t.add_row(q, bits, f"{size:.1f} GB", f"{pp:.0f}", f"{tg:.1f}", f"{llm['recall']}%", f"{hyb['clean_notes']}/{hyb['notes']}")
con.print(t)
