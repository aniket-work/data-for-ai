"""Turn measured throughput into money, next to a hosted API price.

Every price comes from pricing_assumptions.json (list prices with the date we checked them).
Throughput and tokens per note come from our own runs on an 8-core CPU box with no GPU.
usage: python cost.py
"""
import json
from pathlib import Path
from rich.console import Console
from rich.table import Table

P = json.load(open("pricing_assumptions.json"))
bench = json.load(open("runs/bench_q4.json"))
rows = [json.loads(l) for l in Path("runs/q4_llm.jsonl").read_text().splitlines() if l.strip()]
tin = sum(r["usage"]["prompt_tokens"] for r in rows) / len(rows)
tout = sum(r["usage"]["completion_tokens"] for r in rows) / len(rows)
best = max(bench, key=lambda b: b["agg_out_tok_s"])
cpu, gpu, api = P["cpu_vm"], P["gpu_vm"], P["hosted_api"]

# self-hosted: you pay for the machine's hours; a note costs the time it occupies at the best measured concurrency
sec_per_note = tout / best["agg_out_tok_s"]
cpu_per_1k = 1000 * sec_per_note / 3600 * cpu["usd_per_hour"]
cpu_per_m_out = cpu["usd_per_hour"] / (best["agg_out_tok_s"] * 3600) * 1e6
api_per_1k = 1000 * (tin * api["input_per_million_usd"] + tout * api["output_per_million_usd"]) / 1e6
# how fast would a box have to be to match the API per note? (GPU not measured here)
need_gpu_tok_s = gpu["usd_per_hour"] * tout / 3600 / (api_per_1k / 1000)
need_cpu_tok_s = cpu["usd_per_hour"] * tout / 3600 / (api_per_1k / 1000)
month = cpu["usd_per_hour"] * 730

con = Console(width=150)
con.print(f"[bold #C77DFF]Measured on this box[/]: {tin:.0f} input + {tout:.0f} output tokens per note, "
          f"best throughput {best['agg_out_tok_s']} output tokens/s with {best['users']} users at once")
t = Table(title=f"Cost to redact 1,000 notes (list prices checked {P['checked']})")
for c in ["option", "how it is priced", "per 1,000 notes", "per 1M output tokens", "raw PII leaves the box?"]:
    t.add_column(c)
t.add_row("Self-hosted, CPU", f"${cpu['usd_per_hour']}/h VM, measured speed", f"${cpu_per_1k:.2f}", f"${cpu_per_m_out:.2f}", "[#B8E986]no[/]")
t.add_row("Hosted API", f"${api['input_per_million_usd']} in / ${api['output_per_million_usd']} out per 1M", f"${api_per_1k:.2f}", f"${api['output_per_million_usd']:.2f} (+ input)", "[#C77DFF]yes[/]")
con.print(t)
con.print(f"Break-even: a ${cpu['usd_per_hour']}/h CPU box must make [bold]{need_cpu_tok_s:.0f}[/] output tokens/s to match the API per note (we measured {best['agg_out_tok_s']}).")
con.print(f"            a ${gpu['usd_per_hour']}/h GPU box must make [bold]{need_gpu_tok_s:.0f}[/] output tokens/s (GPU [italic]not measured[/] here).")
con.print(f"Kept on 24/7, the CPU box costs about ${month:.0f} a month whether you send it one note or a million.")
json.dump(dict(tin=round(tin), tout=round(tout), best=best, cpu_per_1k=round(cpu_per_1k, 3), cpu_per_m_out=round(cpu_per_m_out, 2),
               api_per_1k=round(api_per_1k, 3), need_cpu_tok_s=round(need_cpu_tok_s), need_gpu_tok_s=round(need_gpu_tok_s), month=round(month)),
          open("runs/cost.json", "w"), indent=1)
